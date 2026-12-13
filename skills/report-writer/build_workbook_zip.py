"""Build the Agent Builder skill locally with the site's own Excel template."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile


SKILL = "evaluation-report-workbook"
TEMPLATE = "assets/template.xlsx"
FILES = (
    TEMPLATE, "SKILL.md", "references/layout-style.md",
    "scripts/layout.py", "scripts/render_workbook.py",
)


def build():
    root = Path(__file__).resolve().parent
    target = root / (SKILL + ".zip")
    # Never walk the source tree. Other workbooks and working files stay local.
    files = {}
    for name in FILES:
        source = root / SKILL / name
        if not source.is_file():
            raise ValueError(f"{source} がありません。")
        if source.stat().st_size > 25_000_000:
            raise ValueError(f"{name} が25 MBを超えています。")
        files[name] = source.read_bytes()

    with ZipFile(BytesIO(files[TEMPLATE])) as book:
        if not {"[Content_Types].xml", "xl/workbook.xml"} <= set(book.namelist()):
            raise ValueError(f"{TEMPLATE} のExcelブック構造を確認できません。")
    if len(files["SKILL.md"].decode("utf-8")) >= 20_000:
        raise ValueError("SKILL.md は20,000文字未満にしてください。")

    with TemporaryDirectory(dir=root) as temp:
        output = Path(temp) / target.name
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        if output.stat().st_size > 50_000_000:
            raise ValueError("ZIPが50 MBを超えています。")
        output.replace(target)
    print(f"{target}\n{TEMPLATE} SHA-256  {sha256(files[TEMPLATE]).hexdigest()}")


if __name__ == "__main__":
    try:
        build()
    except BadZipFile:
        raise SystemExit(f"ZIPを更新できませんでした。{TEMPLATE} を開けません。") from None
    except (OSError, ValueError) as exc:
        raise SystemExit(f"ZIPを更新できませんでした。{exc}") from None
