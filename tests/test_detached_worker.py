"""Exercise crash recovery with an isolated executable simulator, no cloud calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

FAKE = '''
import json, os, pathlib, struct, sys, time
p = pathlib.Path(os.environ['FAKE_COLAB_STATE'])
s = json.loads(p.read_text())
command, *args = sys.argv[3:]
if command == "new":
    s["sessions"]["m-ours"] = args[-1]
elif command == "sessions":
    for endpoint, name in s["sessions"].items():
        print(f"[{name}] {endpoint} | Hardware: CPU | Shape: Standard | Variant: DEFAULT")
    if not s["sessions"]:
        print("[colab] No active sessions found on server.")
    sys.exit(0)
elif command == "exec":
    (p.parent/"exec-started").touch()
    for _ in range(200):
        if (p.parent/"continue").exists(): break
        time.sleep(.025)
    else: sys.exit(2)
elif command == "download":
    pathlib.Path(args[-1]).write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d49484452") + struct.pack(">II",256,256))
elif command == "stop":
    assert args == ["-s", "m-ours"], args
    s["sessions"].pop("m-ours")
    s["stopped"].append(args[-1])
else:
    raise AssertionError(command)
tmp = p.with_suffix(".new")
tmp.write_text(json.dumps(s))
tmp.replace(p)
'''

class DetachedTests(unittest.TestCase):
    def test_host_worker_releases_only_its_runtime_after_caller_is_killed(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fake = root / "colab"
            fake.write_text("#!" + sys.executable + "\n" + FAKE)
            fake.chmod(0o700)
            state = root / "fake.json"
            state.write_text(json.dumps({"sessions":{"m-other":"someone-elses-job"},"stopped":[]}))
            output = root / "output"
            env = {**os.environ, "RENDER_BACKEND":"colab","RENDER_ALLOW_COLAB":"1","RENDER_COLAB_AUTH":"adc",
                   "PATH":str(root)+":"+os.environ["PATH"],"FAKE_COLAB_STATE":str(state),"RENDER_OUTPUT_DIR":str(output)}
            p = subprocess.Popen([sys.executable,str(project/"bridge.py")],env=env,
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                self.wait_for(lambda: (root/"exec-started").exists())
                p.kill()
                p.wait(timeout=5)
                (root/"continue").touch()
                self.wait_for(lambda: any(output.glob("*.json")))
                receipt = json.loads(next(output.glob("*.json")).read_text())
                self.assertEqual(receipt["status"],"ok")
                self.assertEqual(receipt["cleanup"],"released")
                self.assertEqual(json.loads(state.read_text()), {"sessions":{"m-other":"someone-elses-job"}, "stopped":["m-ours"]})
                self.assertFalse((output/".pending-colab-session").exists())
            finally:
                (root/"continue").touch()
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=5)

    def wait_for(self, predicate):
        till=time.monotonic()+10
        while time.monotonic()<till:
            if predicate(): return
            time.sleep(.025)
        self.fail("Detached worker did not reach its expected state")

if __name__ == "__main__":
    unittest.main()
