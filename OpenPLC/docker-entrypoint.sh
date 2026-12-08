#!/bin/bash
set -euo pipefail

PERSIST_DIR="/docker_persistent"
WEBSERVER_DIR="/workdir/webserver"
ST_SOURCE="${OPENPLC_ST_SOURCE:-/reactor_program/main.st}"
PROGRAM_FILENAME="reactor_main.st"
PYTHON_BIN="/workdir/.venv/bin/python3"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="python3"
fi

mkdir -p "$PERSIST_DIR/st_files"
[ -f "$PERSIST_DIR/dnp3.cfg" ] || cp "$WEBSERVER_DIR/dnp3_default.cfg" "$PERSIST_DIR/dnp3.cfg"
[ -f "$PERSIST_DIR/openplc.db" ] || cp "$WEBSERVER_DIR/openplc_default.db" "$PERSIST_DIR/openplc.db"
[ -f "$PERSIST_DIR/active_program" ] || cp "$WEBSERVER_DIR/active_program_default" "$PERSIST_DIR/active_program"
cp -n "$WEBSERVER_DIR/st_files_default/"* "$PERSIST_DIR/st_files/" 2>/dev/null || true
[ -f "$PERSIST_DIR/persistent.file" ] || touch "$PERSIST_DIR/persistent.file"

cat > "$PERSIST_DIR/mbconfig.cfg" <<'EOF'
Num_Devices = "0"
Polling_Period = "100"
Timeout = "1000"
EOF

if [ -f "$ST_SOURCE" ]; then
    cp "$ST_SOURCE" "$PERSIST_DIR/st_files/$PROGRAM_FILENAME"
    printf '%s\n' "$PROGRAM_FILENAME" > "$PERSIST_DIR/active_program"

    "$PYTHON_BIN" - "$PERSIST_DIR/openplc.db" "$PROGRAM_FILENAME" <<'PY'
import sqlite3
import sys
import time

db_path, prog_file = sys.argv[1], sys.argv[2]
conn = sqlite3.connect(db_path)
cur = conn.cursor()

cur.execute("SELECT Prog_ID FROM Programs WHERE File = ?", (prog_file,))
if cur.fetchone() is None:
    cur.execute(
        "INSERT INTO Programs (Name, Description, File, Date_upload) VALUES (?, ?, ?, ?)",
        (
            "Reactor Thermal Controller",
            "3-sensor voting, coolant pump speed control, and FUXA SCADA alarms",
            prog_file,
            int(time.time()),
        ),
    )

cur.execute("DELETE FROM Slave_dev")

settings = {
    "Start_run_mode": "true",
    "Modbus_port": "502",
    "Dnp3_port": "disabled",
}
for key, value in settings.items():
    cur.execute("UPDATE Settings SET Value = ? WHERE Key = ?", (value, key))
    if cur.rowcount == 0:
        cur.execute("INSERT INTO Settings (Key, Value) VALUES (?, ?)", (key, value))

conn.commit()
conn.close()
PY

    CURRENT_HASH="$(sha256sum "$PERSIST_DIR/st_files/$PROGRAM_FILENAME" | awk '{print $1}')"
    COMPILED_HASH=""
    if [ -f "/workdir/webserver/core/.compiled_sha256" ]; then
        COMPILED_HASH="$(cat /workdir/webserver/core/.compiled_sha256)"
    fi

    if [ ! -x "$WEBSERVER_DIR/core/openplc" ] || [ "$CURRENT_HASH" != "$COMPILED_HASH" ]; then
        echo "[OpenPLC] Compiling $PROGRAM_FILENAME..."
        (
            cd "$WEBSERVER_DIR/scripts"
            ./compile_program.sh "$PROGRAM_FILENAME"
        )
        printf '%s' "$CURRENT_HASH" > "$WEBSERVER_DIR/core/.compiled_sha256"
    fi
fi

if [ "${1:-}" = "--precompile-only" ]; then
    cp "$PERSIST_DIR/openplc.db" "$WEBSERVER_DIR/openplc_default.db"
    cp "$PERSIST_DIR/active_program" "$WEBSERVER_DIR/active_program_default"
    cp "$PERSIST_DIR/st_files/$PROGRAM_FILENAME" "$WEBSERVER_DIR/st_files_default/$PROGRAM_FILENAME"
    echo "[OpenPLC] Precompilation complete."
    exit 0
fi

cd "$WEBSERVER_DIR"
exec "$PYTHON_BIN" webserver.py
