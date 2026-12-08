from contextlib import closing
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPOSITORY_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import provision_openplc as prov


def create_fake_openplc_env(
    root: Path,
    *,
    active_program: str = "326339.st",
    num_slaves: int = 2,
    start_run_mode: str = "false",
    include_binary: bool = True,
) -> tuple[Path, Path]:
    webserver_dir = root / "webserver"
    persistent_dir = root / "docker_persistent"
    (webserver_dir / "st_files").mkdir(parents=True)
    (webserver_dir / "core").mkdir(parents=True)
    (persistent_dir / "st_files").mkdir(parents=True)

    (webserver_dir / "active_program").write_text(active_program, encoding="utf-8")
    (persistent_dir / "active_program").write_text(active_program, encoding="utf-8")
    (webserver_dir / "mbconfig.cfg").write_text(
        f'Num_Devices = "{num_slaves}"\n', encoding="utf-8"
    )
    (persistent_dir / "mbconfig.cfg").write_text(
        f'Num_Devices = "{num_slaves}"\n', encoding="utf-8"
    )
    if include_binary:
        (webserver_dir / "core" / "openplc").write_text("stock", encoding="utf-8")

    db_path = persistent_dir / "openplc.db"
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            "CREATE TABLE Programs ("
            "Prog_ID INTEGER PRIMARY KEY AUTOINCREMENT, "
            "Name TEXT NOT NULL, Description TEXT, "
            "File TEXT NOT NULL, Date_upload INTEGER NOT NULL)"
        )
        conn.execute(
            "INSERT INTO Programs (Name, Description, File, Date_upload) "
            "VALUES ('Chemical Reactor', 'Stock', '326339.st', 1000)"
        )
        conn.execute(
            "CREATE TABLE Slave_dev (dev_id INTEGER PRIMARY KEY, dev_name TEXT)"
        )
        for index in range(num_slaves):
            conn.execute(
                "INSERT INTO Slave_dev (dev_id, dev_name) VALUES (?, ?)",
                (index + 1, f"Device {index}"),
            )
        conn.execute(
            "CREATE TABLE Settings (Key TEXT PRIMARY KEY, Value TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO Settings (Key, Value) VALUES ('Start_run_mode', ?)",
            (start_run_mode,),
        )
        conn.commit()
    return webserver_dir, persistent_dir


class OpenPLCProvisioningTests(unittest.TestCase):
    def test_stock_environment_is_provisioned_and_subsequent_run_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            webserver_dir, persistent_dir = create_fake_openplc_env(Path(tmp))
            compiles: list[str] = []
            stops: list[bool] = []

            def fake_compile(wdir: Path, filename: str) -> None:
                compiles.append(filename)
                (wdir / "core" / "openplc").write_text("compiled", encoding="utf-8")

            first = prov.provision_openplc(
                "PROGRAM main\r\nEND_PROGRAM\r\n",
                'Num_Devices = "0"\r\n',
                webserver_dir=webserver_dir,
                persistent_dir=persistent_dir,
                compile_fn=fake_compile,
                stop_runtime_fn=lambda: stops.append(True),
            )
            second = prov.provision_openplc(
                "PROGRAM main\nEND_PROGRAM\n",
                'Num_Devices = "0"\n',
                webserver_dir=webserver_dir,
                persistent_dir=persistent_dir,
                compile_fn=fake_compile,
                stop_runtime_fn=lambda: stops.append(True),
            )

            self.assertTrue(first["changed"])
            self.assertTrue(first["recompiled"])
            self.assertFalse(second["changed"])
            self.assertFalse(second["recompiled"])
            self.assertEqual(compiles, [prov.PROGRAM_FILENAME])
            self.assertEqual(stops, [True])
            self.assertEqual(
                (persistent_dir / "active_program").read_text(encoding="utf-8").strip(),
                prov.PROGRAM_FILENAME,
            )
            self.assertEqual(
                (persistent_dir / "mbconfig.cfg").read_text(encoding="utf-8"),
                'Num_Devices = "0"\n',
            )
            with closing(sqlite3.connect(persistent_dir / "openplc.db")) as conn:
                progs = conn.execute(
                    "SELECT Name, File FROM Programs WHERE File = ?",
                    (prov.PROGRAM_FILENAME,),
                ).fetchall()
                slaves = conn.execute("SELECT COUNT(*) FROM Slave_dev").fetchone()[0]
                start_mode = conn.execute(
                    "SELECT Value FROM Settings WHERE Key = 'Start_run_mode'"
                ).fetchone()[0]
            self.assertEqual(progs, [(prov.PROGRAM_NAME, prov.PROGRAM_FILENAME)])
            self.assertEqual(slaves, 0)
            self.assertEqual(start_mode, "true")

    def test_recreated_container_layer_recompiles_even_with_persisted_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            webserver_dir, persistent_dir = create_fake_openplc_env(Path(tmp))
            compiles: list[str] = []

            def fake_compile(wdir: Path, filename: str) -> None:
                compiles.append(filename)
                (wdir / "core" / "openplc").write_text("compiled", encoding="utf-8")

            prov.provision_openplc(
                "PROGRAM main\nEND_PROGRAM\n",
                'Num_Devices = "0"\n',
                webserver_dir=webserver_dir,
                persistent_dir=persistent_dir,
                compile_fn=fake_compile,
                stop_runtime_fn=lambda: None,
            )

            # Simulate container recreation: container-local st_files/core reset
            # while docker_persistent keeps the database and active_program.
            (webserver_dir / "st_files" / prov.PROGRAM_FILENAME).unlink()
            (webserver_dir / "core" / ".reactor_demo_hash").unlink()

            recreated = prov.provision_openplc(
                "PROGRAM main\nEND_PROGRAM\n",
                'Num_Devices = "0"\n',
                webserver_dir=webserver_dir,
                persistent_dir=persistent_dir,
                compile_fn=fake_compile,
                stop_runtime_fn=lambda: None,
            )

            self.assertTrue(recreated["changed"])
            self.assertTrue(recreated["recompiled"])
            self.assertEqual(len(compiles), 2)

    def test_compile_failure_does_not_write_marker_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            webserver_dir, persistent_dir = create_fake_openplc_env(Path(tmp))

            def failing_compile(_wdir: Path, _filename: str) -> None:
                raise RuntimeError("iec2c failed")

            with self.assertRaises(RuntimeError):
                prov.provision_openplc(
                    "BROKEN",
                    'Num_Devices = "0"\n',
                    webserver_dir=webserver_dir,
                    persistent_dir=persistent_dir,
                    compile_fn=failing_compile,
                    stop_runtime_fn=lambda: None,
                )

            self.assertFalse(
                (webserver_dir / "core" / ".reactor_demo_hash").exists()
            )


if __name__ == "__main__":
    unittest.main()
