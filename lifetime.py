"""Durable, single-runtime cleanup state. No auth tokens or raw CLI output are stored."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

SESSION = re.compile(r"render-[0-9a-f]{32}")
ENDPOINT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}")
ROW = re.compile(r"^\[([^\[\]]+)\]\s+(\S+)\s+\|\s+Hardware:\s*[^|]+\|\s*Shape:\s*[^|]+\|\s*Variant:\s*[A-Z_]+(?:\s+\|.*)?$")
EMPTY = "[colab] No active sessions found on server."

class StageError(RuntimeError):
    pass

def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def save(path: Path, record: dict) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".cleanup-", mode="w",
                                     encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(record, f)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
            sync_dir(path.parent)
        finally:
            tmp.unlink(missing_ok=True)

def clear(path: Path) -> None:
    path.unlink()
    sync_dir(path.parent)

def load(path: Path, auth: str) -> dict:
    raw = path.read_text(encoding="utf-8").strip()
    if SESSION.fullmatch(raw):  # v0.1 plaintext journal
        return {"session": raw, "endpoint": None, "stop_ack": False, "auth": auth}
    record = json.loads(raw)
    if (not isinstance(record, dict) or not SESSION.fullmatch(str(record.get("session", "")))
            or (record.get("endpoint") is not None and not ENDPOINT.fullmatch(str(record["endpoint"])))
            or type(record.get("stop_ack")) is not bool or record.get("auth") != auth):
        raise ValueError("Invalid pending record or auth mode changed.")
    return record

def parse_inventory(stdout: str) -> dict[str, str]:
    lines = [l.strip() for l in stdout.splitlines() if l.strip()]
    if lines == [EMPTY]:
        return {}
    entries = {}
    if not lines:
        raise StageError("inventory-unrecognized")
    for line in lines:
        row = ROW.fullmatch(line)
        if not row or not ENDPOINT.fullmatch(row[2]) or row[2] in entries:
            raise StageError("inventory-unrecognized")
        entries[row[2]] = row[1]
    return entries

def inventory(cli: list[str]) -> dict[str, str]:
    try:
        result = subprocess.run(cli + ["sessions"], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=20, check=True)
    except (OSError, subprocess.SubprocessError, UnicodeError) as e:
        raise StageError("inventory") from e
    # The upstream CLI can fall back to an empty list with exit 0 after
    # authentication fails. No diagnostics are safe to treat as a clean
    # inventory signal; discard their contents rather than returning them.
    if result.stderr.strip():
        raise StageError("inventory-unverified")
    return parse_inventory(result.stdout)

def identify(cli: list[str], path: Path, record: dict) -> None:
    matches = [ep for ep, name in inventory(cli).items() if name == record["session"]]
    if len(matches) != 1:
        raise StageError("assignment-unidentified")
    record["endpoint"] = matches[0]
    save(path, record)

def release(cli: list[str], path: Path, record: dict, run) -> bool:
    target = record["endpoint"] or record["session"]
    # Stop only what this bridge owns. A successful upstream stop is required;
    # absence alone could reflect an account switch or an untracked allocation.
    for attempt in range(2):
        if attempt:
            time.sleep(1)
        try:
            if not record["stop_ack"]:
                run(cli + ["stop", "-s", target], "stop", 35)
                record["stop_ack"] = True
                save(path, record)
            active = inventory(cli)
            if target not in active and record["session"] not in active.values():
                return True
            record["stop_ack"] = False
            save(path, record)
        except StageError:
            continue
    return False
