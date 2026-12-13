"""Embed captioned PNGs and Mathtext in the experiment report's existing grid."""
from copy import copy
from io import BytesIO
from math import ceil
import os
from pathlib import Path
import stat

from openpyxl.drawing.image import Image as Drawing
from PIL import Image

import layout


def png_path(source_dir, name):
    """Check an image path before staging or embedding. Return its path and identity."""
    parts = name.split("/")
    if (":" in name or "\\" in name or not name.lower().endswith(".png")
            or any(not part or part.endswith((" ", ".")) for part in parts)):
        raise ValueError("画像は report.json 配下の PNG を / 区切りの相対パスで指定")
    if source_dir is None:
        raise ValueError("画像の基準となる report.json のフォルダーが必要")
    root = Path(source_dir).resolve(strict=True)
    path = root
    for part in parts:
        path = path / part
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("画像のパスにリンクは使用できない")
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not path.resolve(strict=True).is_relative_to(root)):
        raise ValueError("画像には report.json 配下の通常ファイルを指定")
    return path, info


def _png(source_dir, name):
    path, info = png_path(source_dir, name)
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("画像の確認中にファイルが変更された")
        with Image.open(stream, formats=["PNG"]) as source:
            if source.n_frames != 1:
                raise ValueError("動画から確認した1フレームを PNG に抽出して指定")
            return source.convert("RGBA")


def _formula(expression):
    if "$" in expression or r"\hspace" in expression:
        raise ValueError("数式は $ と手動の幅指定を除いた Mathtext の式を指定")
    try:
        from matplotlib.font_manager import FontProperties
        from matplotlib.mathtext import MathTextParser
    except ImportError as exc:
        raise ValueError("数式の描画には matplotlib が必要") from exc

    # Use Mathtext directly, independently of the user's TeX and pyplot settings.
    text = "$" + expression + "$"
    font = FontProperties(size=15, math_fontfamily="dejavusans")
    shape = MathTextParser("path").parse(text, dpi=96, prop=font)
    # Mathtext uses the currency sign for unavailable glyphs. Never publish a substitution.
    if not shape.glyphs or any(glyph[2] == 0xA4 for glyph in shape.glyphs):
        raise ValueError("表示できない文字を含む。日本語は説明欄に記入")
    if not (0 < shape.width <= 660 and 0 < shape.height <= 336):
        raise ValueError("数式が表示枠に収まらない。式を分けて指定")
    raster = MathTextParser("agg").parse(text, dpi=384, prop=font)
    alpha = Image.fromarray(raster.image)
    image = Image.new("RGBA", alpha.size, "black")
    image.putalpha(alpha)
    return image


def _page(book, prefix, experiment_id, page):
    base = book["2.1 実験概要"]
    ws = book.copy_worksheet(base)
    ws.title = f"{prefix} 図 {page}"
    ws.print_area = "A1:AL33"
    ws.sheet_view.showGridLines = base.sheet_view.showGridLines
    # The overview may already be filled. Reuse only its formatting.
    for cells in ws.iter_rows():
        for cell in cells:
            cell.value = None
    for row in (4, 14, 24):
        ws[f"C{row}"]._style = copy(base["D5"]._style)
        ws.row_dimensions[row].height = base.row_dimensions[5].height
    layout.write_grid(ws, "B2:AJ2", f"{prefix}　実験 {experiment_id} の図（{page}）")
    return ws


def _place(ws, row, label, figure, source_dir):
    if (not isinstance(figure, dict) or set(figure) not in ({"数式", "説明"}, {"画像", "説明"})
            or any(not isinstance(x, str) or not x.strip() or any(ord(c) < 32 for c in x)
                   for x in figure.values())):
        raise ValueError("「数式」「画像」の一方と「説明」を改行のない文字列で指定")
    formula = "数式" in figure
    kind = "数式" if formula else "画像"
    sample = ws.parent["2.1 実験概要"]
    ws[f"C{row}"]._style = copy(sample["C4"]._style)
    ws.row_dimensions[row].height = sample.row_dimensions[4].height
    layout.write_grid(ws, f"C{row}:AJ{row}", f"{label}　{kind}")
    area = f"D{row + 1}:AJ{row + 4}"
    layout.write_grid(ws, area, figure["説明"])
    lines = sum(cell.value is not None for (cell,) in ws[f"D{row + 1}:D{row + 4}"])

    # Each 14-row slot holds a heading, up to four lines, one gap and the drawing.
    # The shipped grid has 21 pt body rows (28 px) and 33 columns from D to AJ.
    image = _formula(figure[kind]) if formula else _png(source_dir, figure[kind])
    scale = min(0.25 if formula else 1, 440 / image.width, (12 - lines) * 28 / image.height)
    if formula and scale * 4 * 15 < 10:
        raise ValueError("数式が10 pt未満になるため式を分けて指定")
    data = BytesIO()
    image.info.clear()
    image.save(data, "PNG")
    data.seek(0)
    drawing = Drawing(data)
    drawing.width, drawing.height = image.width * scale, image.height * scale
    start = row + lines + 2
    ws.add_image(drawing, f"D{start}")
    return start + ceil(drawing.height / 28) + 1


def add_figures(book, prefix, experiment_id, figures, source_dir):
    """Append two figures per page. The caller places the appendix last."""
    if not isinstance(figures, list):
        raise ValueError(f"{prefix} の図は配列を指定")
    for number, figure in enumerate(figures, 1):
        label = f"図 {prefix}-{number}"
        if number % 2:
            ws = _page(book, prefix, experiment_id, (number + 1) // 2)
            row = 4
        try:
            row = _place(ws, row, label, figure, source_dir)
        except (OSError, ValueError, OverflowError, RecursionError, Image.DecompressionBombError) as exc:
            raise ValueError(f"{label}: {exc}") from exc
