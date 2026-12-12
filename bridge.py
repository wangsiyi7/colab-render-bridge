"""A bounded, one-shot render bridge; no credentials are read or returned."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
from uuid import uuid4

SCENE = Path(__file__).resolve().with_name("render_scene.py")
ALLOWED = {"jade", "amber", "violet"}
GPU = {"T4", "L4", "G4", "A100", "H100"}
LOCK = threading.Lock()
PNG = b"\x89PNG\r\n\x1a\n"

class StageError(RuntimeError):
    pass

def run(args: list[str], stage: str, timeout: int) -> None:
    try:
        subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise StageError(stage) from exc

def cli_prefix() -> list[str]:
    auth = os.getenv("RENDER_COLAB_AUTH", "adc")
    if auth not in ("adc", "oauth2"):
        raise ValueError("RENDER_COLAB_AUTH must be adc or oauth2")
    return ["colab", "--auth", auth]

@contextmanager
def host_lock(root: Path):
    with (root / ".worker.lock").open("a") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True

def remote_job(path: Path, name: str, tmp: Path, size: int, angle: int, palette: str, gpu: str) -> str:
    cli = cli_prefix()
    remote = f"/content/{name}.png"
    scene_code = repr(SCENE.read_text(encoding="utf-8"))
    command = repr(["blender", "--background", "--factory-startup", "--disable-autoexec",
        "--python-exit-code", "1", "-t", "4", "--python", f"/content/{name}.py", "--",
        remote, str(size), str(angle), palette, "gpu" if gpu else "cpu"])
    worker = tmp / "worker.py"
    install = os.getenv("RENDER_COLAB_INSTALL_BLENDER") == "1"
    setup = (
        "if not shutil.which('blender'):\n"
        "    if not " + repr(install) + ": raise RuntimeError('Blender missing; host apt bootstrap disabled')\n"
        "    subprocess.run(['apt-get', 'update', '-qq'], check=True, timeout=75)\n"
        "    subprocess.run(['apt-get', 'install', '-y', '-qq', 'blender'], check=True, timeout=150)\n"
    )
    worker.write_text("from pathlib import Path\nimport shutil, subprocess\n"
                      + setup +
                      f"Path('/content/{name}.py').write_text({scene_code}, encoding='utf-8')\n"
                      f"subprocess.run({command}, check=True, timeout=150)\n", encoding="utf-8")
    target = ["-s", name]
    step = "ok"
    try:
        run(cli + ["new", *target] + (["--gpu", gpu] if gpu else []), "allocate", 120)
        run(cli + ["exec", *target, "--timeout", "240", "-f", str(worker)], "render", 425)
        run(cli + ["download", *target, remote, str(path)], "download", 45)
    except StageError as err:
        step = str(err)
    finally:
        try:
            run(cli + ["stop", *target], "stop", 45)
        except StageError:
            return f"cleanup-unconfirmed:{step}"
    return step

def render(size: int = 256, angle: int = 25, palette: str = "jade") -> dict:
    if type(size) is not int or size not in (256, 512, 768):
        raise ValueError("size must be 256, 512, or 768")
    if type(angle) is not int or not 0 <= angle <= 359:
        raise ValueError("angle must be 0–359")
    if palette not in ALLOWED:
        raise ValueError("unsupported palette")
    mode = os.getenv("RENDER_BACKEND", "local")
    gpu = os.getenv("RENDER_COLAB_GPU", "")
    if mode not in ("local", "colab") or (gpu and gpu not in GPU):
        raise ValueError("Invalid owner backend configuration")
    if mode == "colab" and os.getenv("RENDER_ALLOW_COLAB") != "1":
        raise ValueError("Colab disabled by host operator")
    if mode == "colab" and not shutil.which("colab"):
        raise ValueError("Official Colab CLI not installed on host")
    if mode == "colab":
        cli_prefix()
    if not LOCK.acquire(blocking=False):
        return {"status": "busy"}
    try:
        root = Path(os.getenv("RENDER_OUTPUT_DIR", str(Path.home() / ".colab-render-bridge"))).expanduser().resolve()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with host_lock(root) as acquired:
            if not acquired:
                return {"status": "busy"}
            pending = root / ".pending-colab-session"
            if mode == "colab" and pending.exists():
                prior = pending.read_text(encoding="utf-8").strip()
                if not re.fullmatch(r"render-[0-9a-f]{32}", prior):
                    return {"status": "invalid-cleanup-record"}
                return {"status": "cleanup-required", "cleanup_session": prior}
            ident = uuid4().hex
            session = f"render-{ident}"
            with tempfile.TemporaryDirectory(prefix=".stage-", dir=root) as directory:
                tmp = Path(directory)
                png = tmp / "render.png"
                if mode == "local":
                    try:
                        run(["blender", "--background", "--factory-startup", "--disable-autoexec",
                             "--python-exit-code", "1", "-t", "4", "--python", str(SCENE), "--", str(png),
                             str(size), str(angle), palette, "cpu"], "render", 150)
                        status = "ok"
                    except StageError as err:
                        status = str(err)
                else:
                    pending.write_text(session + "\n", encoding="utf-8")
                    status = remote_job(png, session, tmp, size, angle, palette, gpu)
                    if not status.startswith("cleanup-unconfirmed:"):
                        pending.unlink()
                receipt = {"id": ident, "backend": mode, "status": status}
                if status.startswith("cleanup-unconfirmed:"):
                    receipt["cleanup_session"] = session
                if status == "ok" or status == "cleanup-unconfirmed:ok":
                    if not png.is_file() or not 24 <= png.stat().st_size <= 8 * 1024 * 1024:
                        receipt["artifact_status"] = "invalid"
                    else:
                        payload = png.read_bytes()
                        if payload[:8] != PNG or payload[12:16] != b"IHDR" or struct.unpack(">II", payload[16:24]) != (size, size):
                            receipt["artifact_status"] = "invalid"
                        else:
                            name = f"{ident}.png"
                            png.replace(root / name)
                            receipt.update(artifact_status="saved", artifact=name, bytes=len(payload),
                                           sha256=hashlib.sha256(payload).hexdigest(), width=size, height=size)
                    if receipt["artifact_status"] == "invalid" and status == "ok":
                        receipt["status"] = "artifact-invalid"
            (root / f"{ident}.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            return receipt
    finally:
        LOCK.release()

def artifact(ident: str) -> bytes | None:
    if not re.fullmatch(r"[0-9a-f]{32}", ident):
        return None
    root = Path(os.getenv("RENDER_OUTPUT_DIR", str(Path.home() / ".colab-render-bridge"))).expanduser().resolve()
    p = root / f"{ident}.png"
    if p.is_symlink() or not p.is_file() or not 24 <= p.stat().st_size <= 8 * 1024 * 1024:
        return None
    data = p.read_bytes()
    return data if data.startswith(PNG) else None

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--angle", type=int, default=25)
    p.add_argument("--palette", choices=sorted(ALLOWED), default="jade")
    args = p.parse_args()
    receipt = render(args.size, args.angle, args.palette)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0 if receipt["status"] == "ok" else 1

if __name__ == "__main__":
    raise SystemExit(main())
