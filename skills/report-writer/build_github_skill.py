"""Package the GitHub Copilot project skill with its fixed workbook layout."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


SKILL = "experiment-report"
SOURCE = Path("github-copilot") / SKILL
SHARED = Path("evaluation-report-workbook/scripts")
FILES = {
    "SKILL.md": SOURCE / "SKILL.md",
    "references/input.md": SOURCE / "references/input.md",
    "scripts/build_report.py": SOURCE / "scripts/build_report.py",
    "scripts/gif_frames.py": SOURCE / "scripts/gif_frames.py",
    "scripts/layout.py": SHARED / "layout.py",
    "scripts/render_workbook.py": SHARED / "render_workbook.py",
    # build_report.py fills known cells. Never substitute an Agent Builder override.
    "assets/template.xlsx": Path("templates/template.xlsx"),
}


def build():
    root = Path(__file__).resolve().parent
    target = root / "github-copilot-experiment-report.zip"
    for source in FILES.values():
        if not (root / source).is_file():
            raise FileNotFoundError(f"{source} がありません。")
    with TemporaryDirectory(dir=root) as temp:
        output = Path(temp) / target.name
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for name, source in FILES.items():
                archive.write(root / source, f".github/skills/{SKILL}/{name}")
        output.replace(target)
    print(target)


if __name__ == "__main__":
    try:
        build()
    except OSError as exc:
        raise SystemExit(f"ZIPを更新できませんでした。{exc}") from None
