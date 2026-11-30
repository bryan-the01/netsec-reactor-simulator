"""Record exposed measurements, PLC-written status, and physical state."""
import csv
from datetime import datetime
from pathlib import Path
from uuid import uuid4


class RunLog:
    def __init__(self, mode, directory=None):
        directory = Path(directory) if directory else Path(__file__).parent / "results"
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{mode}-{datetime.now():%Y%m%d-%H%M%S-%f}-{uuid4().hex[:8]}.csv"
        self.file = self.path.open("w", newline="", encoding="utf-8")
        self.writer = None

    def record(self, **row):
        if self.writer is None:
            self.writer = csv.DictWriter(self.file, fieldnames=list(row))
            self.writer.writeheader()
        self.writer.writerow(row)
        self.file.flush()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.file.close()
