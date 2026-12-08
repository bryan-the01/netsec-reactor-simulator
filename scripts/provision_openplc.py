"""Idempotently provision OpenPLC with the reactor Structured Text program."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import socket
import sqlite3
import subprocess
import time
from pathlib import Path
from typing import Callable

PROGRAM_FILENAME = "reactor_demo.st"
PROGRAM_NAME = "Reactor Thermal Control"
PROGRAM_DESCRIPTION = (
    "Reactor temperature sensor voting, cooling pump control, "
    "and Scada-LTS display mirror."
)
DEFAULT_WEBSERVER_DIR = Path("/workdir/webserver")
DEFAULT_PERSISTENT_DIR = Path("/docker_persistent")


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def compute_state_hash(program_source: str, mbconfig_source: str) -> str:
    """Return a stable SHA-256 digest for the normalized PLC program and config."""
    digest = hashlib.sha256()
    digest.update(_normalize_newlines(program_source).encode("utf-8"))
    digest.update(b"\0")
    digest.update(_normalize_newlines(mbconfig_source).encode("utf-8"))
    return digest.hexdigest()


def _read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    return _normalize_newlines(path.read_text(encoding="utf-8"))


def _write_text_targets(paths: list[Path], content: str) -> None:
    seen: set[Path] = set()
    for target in paths:
        resolved = target.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))


def _stop_openplc_runtime(
    host: str = "127.0.0.1", port: int = 43628, timeout_s: float = 5.0
) -> None:
    """Request a clean stop of the OpenPLC C++ runtime before recompiling."""
    try:
        with socket.create_connection((host, port), timeout=timeout_s) as sock:
            sock.sendall(b"quit()\n")
            sock.settimeout(timeout_s)
            while sock.recv(1024):
                pass
    except OSError:
        return
    time.sleep(0.5)


def _run_compile_script(webserver_dir: Path, st_filename: str) -> None:
    result = subprocess.run(
        ["./scripts/compile_program.sh", st_filename],
        cwd=webserver_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        details = (result.stdout + "\n" + result.stderr).strip()
        raise RuntimeError(f"OpenPLC compilation failed:\n{details}")


def _sync_database(db_path: Path, *, apply_changes: bool) -> bool:
    if not db_path.is_file():
        raise FileNotFoundError(f"OpenPLC database not found at {db_path}")

    with closing(sqlite3.connect(db_path)) as conn:
        cur = conn.cursor()
        changed = False

        cur.execute(
            "SELECT Prog_ID, Name, Description FROM Programs WHERE File = ?",
            (PROGRAM_FILENAME,),
        )
        program_row = cur.fetchone()
        if program_row is None:
            changed = True
            if apply_changes:
                cur.execute(
                    "INSERT INTO Programs (Name, Description, File, Date_upload) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        PROGRAM_NAME,
                        PROGRAM_DESCRIPTION,
                        PROGRAM_FILENAME,
                        int(time.time()),
                    ),
                )
        elif program_row[1] != PROGRAM_NAME or program_row[2] != PROGRAM_DESCRIPTION:
            changed = True
            if apply_changes:
                cur.execute(
                    "UPDATE Programs SET Name = ?, Description = ? WHERE Prog_ID = ?",
                    (PROGRAM_NAME, PROGRAM_DESCRIPTION, program_row[0]),
                )

        cur.execute("SELECT COUNT(*) FROM Slave_dev")
        if int(cur.fetchone()[0]) > 0:
            changed = True
            if apply_changes:
                cur.execute("DELETE FROM Slave_dev")

        cur.execute("SELECT Value FROM Settings WHERE Key = 'Start_run_mode'")
        start_row = cur.fetchone()
        if start_row is None or str(start_row[0]).lower() != "true":
            changed = True
            if apply_changes:
                cur.execute(
                    "INSERT OR REPLACE INTO Settings (Key, Value) "
                    "VALUES ('Start_run_mode', 'true')"
                )

        if apply_changes and changed:
            conn.commit()
    return changed


def provision_openplc(
    program_source: str,
    mbconfig_source: str,
    *,
    webserver_dir: Path = DEFAULT_WEBSERVER_DIR,
    persistent_dir: Path = DEFAULT_PERSISTENT_DIR,
    compile_fn: Callable[[Path, str], None] | None = None,
    stop_runtime_fn: Callable[[], None] | None = None,
) -> dict[str, object]:
    """Ensure OpenPLC has the reactor ST program compiled and active."""
    program_norm = _normalize_newlines(program_source)
    mbconfig_norm = _normalize_newlines(mbconfig_source)
    expected_hash = compute_state_hash(program_norm, mbconfig_norm)

    web_st = webserver_dir / "st_files" / PROGRAM_FILENAME
    persisted_st = persistent_dir / "st_files" / PROGRAM_FILENAME
    web_active = webserver_dir / "active_program"
    persisted_active = persistent_dir / "active_program"
    web_mbconfig = webserver_dir / "mbconfig.cfg"
    persisted_mbconfig = persistent_dir / "mbconfig.cfg"
    db_path = webserver_dir / "openplc.db"
    if not db_path.is_file():
        db_path = persistent_dir / "openplc.db"
    binary_path = webserver_dir / "core" / "openplc"
    marker_path = webserver_dir / "core" / ".reactor_demo_hash"

    active_value = (_read_text(web_active) or "").strip()
    marker_value = (_read_text(marker_path) or "").strip()
    needs_compile = (
        active_value != PROGRAM_FILENAME
        or _read_text(web_st) != program_norm
        or marker_value != expected_hash
        or not binary_path.is_file()
    )
    needs_mbconfig = (
        _read_text(web_mbconfig) != mbconfig_norm
        or _read_text(persisted_mbconfig) != mbconfig_norm
    )
    needs_persisted_st = _read_text(persisted_st) != program_norm
    needs_db = _sync_database(db_path, apply_changes=False)

    if not (needs_compile or needs_mbconfig or needs_persisted_st or needs_db):
        return {
            "changed": False,
            "recompiled": False,
            "reason": "already_provisioned",
            "hash": expected_hash,
        }

    _write_text_targets([web_st, persisted_st], program_norm)
    _write_text_targets([web_mbconfig, persisted_mbconfig], mbconfig_norm)
    _write_text_targets([web_active, persisted_active], PROGRAM_FILENAME + "\n")
    _sync_database(db_path, apply_changes=True)

    for persistent_file in (
        webserver_dir / "persistent.file",
        persistent_dir / "persistent.file",
    ):
        if persistent_file.is_file():
            persistent_file.unlink()

    if needs_compile:
        if marker_path.is_file():
            marker_path.unlink()
        (stop_runtime_fn or _stop_openplc_runtime)()
        (compile_fn or _run_compile_script)(webserver_dir, PROGRAM_FILENAME)
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        marker_path.write_bytes((expected_hash + "\n").encode("utf-8"))

    return {
        "changed": True,
        "recompiled": needs_compile,
        "reason": "provisioned",
        "hash": expected_hash,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--mbconfig", type=Path, required=True)
    parser.add_argument("--webserver-dir", type=Path, default=DEFAULT_WEBSERVER_DIR)
    parser.add_argument(
        "--persistent-dir", type=Path, default=DEFAULT_PERSISTENT_DIR
    )
    args = parser.parse_args()

    result = provision_openplc(
        args.program.read_text(encoding="utf-8"),
        args.mbconfig.read_text(encoding="utf-8"),
        webserver_dir=args.webserver_dir,
        persistent_dir=args.persistent_dir,
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
