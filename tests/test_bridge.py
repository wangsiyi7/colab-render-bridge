import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import bridge

def fake_png(size=256):
    return bridge.PNG + b"\x00\x00\x00\rIHDR" + struct.pack(">II", size, size)

class BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {"RENDER_OUTPUT_DIR": tmp.name, "RENDER_BACKEND": "local"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_bad_parameters_never_run(self):
        with patch.object(bridge, "run") as run:
            for params in [(False, 1, "jade"), (256, -1, "jade"), (256, 10, "../bad")]:
                with self.assertRaises(ValueError):
                    bridge.render(*params)
            run.assert_not_called()

    def test_artifact_validated(self):
        def simulate(args, stage, timeout):
            Path(args[-5]).write_bytes(fake_png())
        with patch.object(bridge, "run", side_effect=simulate):
            receipt = bridge.render()
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(bridge.artifact(receipt["id"]), fake_png())
        self.assertIsNone(bridge.artifact("../secret"))

    def test_bad_artifact_not_published(self):
        with patch.object(bridge, "run"):
            self.assertEqual(bridge.render()["status"], "artifact-invalid")
        self.assertFalse(list(self.root.glob("*.png")))

    def test_colab_requires_owner_opt_in(self):
        os.environ["RENDER_BACKEND"] = "colab"
        with patch.object(bridge, "run") as run:
            with self.assertRaisesRegex(ValueError, "disabled"):
                bridge.render()
            run.assert_not_called()

    def test_colab_failure_releases(self):
        os.environ.update(RENDER_BACKEND="colab", RENDER_ALLOW_COLAB="1")
        def fail_render(args, stage, timeout):
            self.assertEqual(args[1:3], ["--auth", "adc"])
            if stage == "render":
                raise bridge.StageError(stage)
        with patch.object(bridge.shutil, "which", return_value="/bin/colab"), patch.object(bridge, "run", side_effect=fail_render) as run:
            self.assertEqual(bridge.render()["status"], "render")
            self.assertEqual([c.args[1] for c in run.call_args_list], ["allocate", "render", "stop"])
            self.assertFalse((self.root / ".pending-colab-session").exists())

    def test_missing_cleanup_blocks_next_paid_job(self):
        os.environ.update(RENDER_BACKEND="colab", RENDER_ALLOW_COLAB="1")
        def stop_error(args, stage, timeout):
            if stage == "stop":
                raise bridge.StageError(stage)
        with patch.object(bridge.shutil, "which", return_value="/bin/colab"), patch.object(bridge, "run", side_effect=stop_error) as run:
            first = bridge.render()
            second = bridge.render()
            self.assertEqual(first["status"], "cleanup-unconfirmed:ok")
            self.assertEqual(second["cleanup_session"], first["cleanup_session"])
            self.assertEqual(second["status"], "cleanup-required")
            self.assertEqual(run.call_count, 4)

    def test_host_lock(self):
        with bridge.host_lock(self.root):
            self.assertEqual(bridge.render()["status"], "busy")

if __name__ == "__main__":
    unittest.main()
