"""Package the report, delivery and writing skills without project-specific files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


SOURCE = Path("github-copilot")
WRITING = "writing-technical-japanese/SKILL.md"
FILES = {
    f"experiment-report/{name}": SOURCE / "experiment-report" / name
    for name in (
        "SKILL.md", "references/input.md", "references/stages.md",
        "scripts/build_report.py", "scripts/gif_frames.py",
        "scripts/figures.py", "scripts/stage_report.py",
    )
}
FILES.update({
    f"experiment-delivery/{name}": SOURCE / "experiment-delivery" / name
    for name in ("SKILL.md", "references/manifest.md", "scripts/copy_delivery.py")
})
# Install the snippet as a reference. Never overwrite project instructions.
FILES.update({
    "experiment-report/references/AGENTS.snippet.md": SOURCE / "AGENTS.snippet.md",
    "experiment-report/scripts/layout.py": Path("evaluation-report-workbook/scripts/layout.py"),
    "experiment-report/scripts/render_workbook.py": Path("evaluation-report-workbook/scripts/render_workbook.py"),
    # The report generator targets the cells in the bundled workbook.
    "experiment-report/assets/template.xlsx": Path("templates/template.xlsx"),
    # Read the original skill directly. The Agent Builder ZIP may be out of date.
    WRITING: Path("../writing-technical-japanese-installer") / WRITING,
})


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
                archive.write(root / source, f".github/skills/{name}")
        output.replace(target)
    print(target)


if __name__ == "__main__":
    try:
        build()
    except OSError as exc:
        raise SystemExit(f"ZIPを更新できませんでした。{exc}") from None
