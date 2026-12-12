import os
import json
from pathlib import Path
import struct
import subprocess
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

    def cloud(self):
        os.environ.update(RENDER_BACKEND="colab", RENDER_ALLOW_COLAB="1")
        self.addCleanup(patch.stopall)
        patch.object(bridge.shutil, "which", return_value="/bin/colab").start()
        patch.object(bridge.lifetime.time, "sleep").start()

    def test_colab_failure_releases_and_confirms(self):
        self.cloud()
        names = {}
        def fail_render(args, stage, timeout):
            self.assertEqual(args[1:3], ["--auth", "adc"])
            if stage == "allocate":
                names["assigned"] = args[5]
            if stage == "render":
                raise bridge.StageError(stage)
            if stage == "stop":
                self.assertEqual(args[-1], "m-bridge-only")
        reads = iter((lambda: {"m-bridge-only": names["assigned"], "m-other": "?"}, lambda: {"m-other": "?"}))
        with patch.object(bridge.lifetime, "inventory", side_effect=lambda _: next(reads)()), patch.object(bridge, "run", side_effect=fail_render) as run:
            result = bridge.render_once(256, 25, "jade")
        self.assertEqual(result["status"], "render")
        self.assertEqual(result["cleanup"], "released")
        self.assertEqual([c.args[1] for c in run.call_args_list], ["allocate", "render", "stop"])
        self.assertFalse((self.root / ".pending-colab-session").exists())

    def test_missing_cleanup_blocks_next_paid_job(self):
        self.cloud()
        names = {}
        def stop_error(args, stage, timeout):
            if stage == "allocate":
                names["assigned"] = args[5]
            if stage == "stop":
                raise bridge.StageError(stage)
        with patch.object(bridge.lifetime, "inventory", side_effect=lambda _: {"m-bridge": names["assigned"]}), patch.object(bridge, "run", side_effect=stop_error) as run:
            first = bridge.render_once(256, 25, "jade")
            second = bridge.render_once(256, 25, "jade")
        self.assertEqual(first["status"], "cleanup-unconfirmed:ok")
        self.assertEqual(second["cleanup_session"], first["cleanup_session"])
        self.assertEqual(second["status"], "cleanup-required")
        self.assertEqual(run.call_count, 5)

    def test_stop_ack_followed_by_inventory_failure_is_not_success(self):
        self.cloud()
        sid = "render-" + "3"*32
        pending = self.root / ".pending-colab-session"
        bridge.lifetime.save(pending, {"session": sid, "auth": "adc", "stop_ack": False, "endpoint": "m-bridge"})
        with patch.object(bridge, "run") as run, patch.object(bridge.lifetime, "inventory", side_effect=bridge.StageError("inventory")):
            self.assertEqual(bridge.recover()["status"], "cleanup-unconfirmed")
            self.assertTrue(pending.exists())
            self.assertTrue(json.loads(pending.read_text())["stop_ack"])
            run.assert_called_once()
        with patch.object(bridge, "run") as run, patch.object(bridge.lifetime, "inventory", return_value={"m-other":"?"}):
            self.assertEqual(bridge.recover()["status"], "released")
            self.assertFalse(pending.exists())
            run.assert_not_called()

    def test_auth_mode_mismatch_does_not_stop_anything(self):
        self.cloud()
        pending = self.root / ".pending-colab-session"
        bridge.lifetime.save(pending, {"session": "render-"+"a"*32, "auth": "oauth2", "stop_ack": False, "endpoint": "m-x"})
        with patch.object(bridge, "run") as run:
            self.assertEqual(bridge.recover()["status"], "invalid-cleanup-record")
            run.assert_not_called()
        self.assertTrue(pending.exists())

    def test_empty_stdout_with_auth_error_preserves_pending_and_blocks_next_job(self):
        self.cloud()
        sid = "render-" + "5"*32
        pending = self.root / ".pending-colab-session"
        original = {"session": sid, "auth": "adc", "stop_ack": True, "endpoint": "m-bridge"}
        bridge.lifetime.save(pending, original)
        diagnostic = "Application Default Credentials missing: private diagnostic sentinel"
        response = subprocess.CompletedProcess([], 0, bridge.lifetime.EMPTY + "\n", diagnostic)
        with patch.object(bridge.lifetime.subprocess, "run", return_value=response) as cli:
            failure = bridge.recover()
            self.assertEqual(failure, {"status": "cleanup-unconfirmed", "cleanup_session": sid})
            self.assertEqual(bridge.lifetime.load(pending, "adc"), original)
            self.assertEqual(bridge.render_once(256, 25, "jade")["status"], "cleanup-required")
            self.assertEqual([c.args[0][-1] for c in cli.call_args_list], ["sessions", "sessions"])
        clean_response = subprocess.CompletedProcess([], 0, bridge.lifetime.EMPTY + "\n", "")
        with patch.object(bridge.lifetime.subprocess, "run", return_value=clean_response) as cli:
            self.assertEqual(bridge.recover()["status"], "released")
            cli.assert_called_once()
        self.assertFalse(pending.exists())

    def test_inventory_shape_fail_closed(self):
        parse = bridge.lifetime.parse_inventory
        self.assertEqual(parse(bridge.lifetime.EMPTY), {})
        self.assertEqual(parse("[?] m-runtime | Hardware: CPU | Shape: Standard | Variant: DEFAULT"), {"m-runtime":"?"})
        for value in ("", "permission denied", "[colab] No active sessions.", "[?] --all | Hardware: CPU | Shape: Standard | Variant: DEFAULT"):
            with self.assertRaises(bridge.StageError):
                parse(value)

    def test_host_lock(self):
        with bridge.host_lock(self.root):
            self.assertEqual(bridge.render()["status"], "busy")

if __name__ == "__main__":
    unittest.main()
