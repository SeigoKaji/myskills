"""Rebuild the single-file Agent Builder upload from the same source."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import writing


def build():
    root = Path(__file__).resolve().parent
    destination = root.parent / "report-writer" / (writing.NAME + ".zip")
    data = writing.sources()["SKILL.md"]
    info = ZipInfo("SKILL.md", date_time=(2026, 12, 13, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    with ZipFile(destination, "w") as archive:
        archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(destination)


if __name__ == "__main__":
    build()
