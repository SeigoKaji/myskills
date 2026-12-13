"""Apply and check selected report regions in ordinary openpyxl worksheets.

Widths are estimates in Excel character units. Inspect rendered pages as well,
especially for formulas, number formats, drawings and conditional formatting.
"""
from copy import copy
from math import ceil
from unicodedata import east_asian_width

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, MergedCell
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.cell_range import CellRange


def _width(ws, column):
    dim = ws.column_dimensions.get(get_column_letter(column))
    if dim is None:  # Excel often stores one width for a whole group of columns.
        dim = next((d for d in ws.column_dimensions.values()
                    if d.min and d.min <= column <= d.max), None)
    if dim is None:
        return ws.sheet_format.defaultColWidth or 8.43
    return 0 if dim.hidden else dim.width


def _height(ws, row):
    dim = ws.row_dimensions.get(row)
    if dim and dim.hidden:
        return 0
    if dim and dim.height is not None:
        return dim.height
    return ws.sheet_format.defaultRowHeight


def _units(text):
    return sum(2 if east_asian_width(c) in "WFA" else 1 for c in text)


def _metrics(cell, width):
    size = cell.font.sz or 11
    scale = size / 11 * (1.1 if cell.font.bold else 1)
    margin = 1 + 3 * cell.alignment.indent
    return (width - margin) / scale, ceil(size * 1.3), scale, margin


def _cut(text, capacity, next_capacity):
    """Choose a break near the right margin, keeping numbers and Latin words intact."""
    used = 0
    stop = preferred = middle = 0
    for i, ch in enumerate(text, 1):
        used += _units(ch)
        if used > capacity:
            break
        if i == len(text):
            return i
        following = text[i]
        if ch in "（「『【〈《([" or following in "、。，．！？：；）」』】〉》)]!?.,:;%％":
            continue
        if (ch.isascii() and following.isascii()
                and not ch.isspace() and not following.isspace()):
            continue
        stop = i
        if used >= capacity * 0.65 and (ch in "、。）」" or ch.isspace()):
            preferred = i
        elif used >= capacity * 0.35 and ch in "、。）」":
            middle = i
    # Use an earlier clause break only if the remainder fits on the next row.
    if not preferred and middle and _units(text[middle:]) <= next_capacity:
        return middle
    return preferred or stop


def _box(ws, area):
    box = CellRange(area)
    if box.title is not None and box.title != ws.title:
        raise ValueError(f"{area} はシート {ws.title} の範囲ではない")
    return CellRange(box.coord)


def _grid(ws, area, empty):
    box = _box(ws, area)
    left = box.min_col
    problems = []
    width = sum(_width(ws, col) for col in range(left, box.max_col + 1))
    if not _width(ws, left):
        problems.append(f"{area} 先頭列が非表示")
    for merged in ws.merged_cells.ranges:
        if not box.isdisjoint(merged):
            problems.append(f"{area} 結合セル {merged} と重なる")
    starts = []
    for row in range(box.min_row, box.max_row + 1):
        start = ws.cell(row, left)
        starts.append(start)
        for col in range(left if empty else left + 1, box.max_col + 1):
            cell = ws.cell(row, col)
            if cell.value is not None:
                problems.append(f"{cell.coordinate} 既存の値または数式が表示を遮る")
        if not empty and start.value is None:
            continue
        if start.alignment.horizontal not in (None, "general", "left") or start.alignment.textRotation:
            problems.append(f"{start.coordinate} 横書きの左寄せを確認")
        capacity, line, _, _ = _metrics(start, width)
        if _height(ws, row) < line:
            problems.append(f"{start.coordinate} 行高不足（目安 {line} pt）")
        if not empty:
            text = str(start.value)
            if start.data_type != "s" or "\n" in text or "\r" in text:
                problems.append(f"{start.coordinate} 1行の本文を文字列で記入")
            if start.alignment.wrap_text or start.alignment.shrink_to_fit:
                problems.append(f"{start.coordinate} 折り返しまたは縮小が有効")
            if _units(text) > capacity:
                problems.append(f"{start.coordinate} 右端までの幅が不足")
    return starts, width, problems


def write_grid(ws, area, text):
    """Write a paragraph into blank pre-styled rows. Fail before writing if it won't fit."""
    if not isinstance(text, str) or not text.strip() or "\n" in text or "\r" in text:
        raise ValueError("改行のない段落を一つ指定")
    if ILLEGAL_CHARACTERS_RE.search(text):
        raise ValueError("Excelのセルに記入できない制御文字を含む")
    starts, width, problems = _grid(ws, area, empty=True)
    if problems:
        raise ValueError("\n".join(problems))
    lines = []
    capacities = [_metrics(cell, width)[0] for cell in starts]
    for i, cell in enumerate(starts):
        following = capacities[i + 1] if i + 1 < len(starts) else 0
        end = _cut(text, capacities[i], following)
        if not end or (end == 1 and len(text) > 1):
            raise ValueError(f"{cell.coordinate} 語句を置ける幅が不足")
        if end > 32767:
            raise ValueError(f"{cell.coordinate} セルの文字数上限を超過")
        lines.append(text[:end])
        text = text[end:]
        if not text:
            break
    if text:
        raise ValueError(f"{area} 段落を置ける行が不足")
    for cell, line in zip(starts, lines):
        align = copy(cell.alignment)
        align.wrap_text = align.shrink_to_fit = False
        cell.alignment = align
        cell.value = line
        cell.data_type = "s"  # Text starting with '=' must not become a formula.


def check_grid(ws, area):
    """Check a rectangular paragraph whose lines start in the same column."""
    starts, _, problems = _grid(ws, area, empty=False)
    if all(c.value is None for c in starts):
        problems.append(f"{area} 本文なし")
    for first, second in zip(starts, starts[1:]):
        if len(str(first.value)) == len(str(second.value)) == 1:
            problems.append(f"{first.coordinate} から一文字ずつ続く行を確認")
            break
    return problems


def _ink(color):
    if color is None or color.type == "auto" or (color.type == "theme" and color.value == 1
                                               and not color.tint):
        return None
    if color.type == "rgb" and color.value[-6:] == "000000" and not color.tint:
        return None
    return color


def _wrapped_lines(text, capacity):
    # A spare half-width unit at the end of a line cannot fit a full-width glyph.
    lines = 1
    used = 0
    for ch in text:
        size = _units(ch)
        if used and used + size > capacity:
            lines += 1
            used = 0
        used += size
    return lines


def _table_size(cell, width, height, old):
    capacity, line_height, scale, margin = _metrics(cell, width)
    # Raw formulas are not the strings Excel will display.
    text = "" if cell.data_type == "f" else str(cell.value)
    parts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    longest = max(map(_units, parts))
    wrapped = cell.alignment.wrap_text and cell.data_type == "s"
    if cell.alignment.shrink_to_fit:
        yield "縮小が有効"
    if not wrapped and len(parts) > 1:
        yield "セル内改行があり折り返しが無効"
    if not width or (longest > capacity and (not wrapped or capacity < 4)):
        yield f"列幅不足（1行の目安 {ceil(longest * scale + margin)}）"
    if wrapped and len(parts) == 1 and longest <= capacity and not (old and old.alignment.wrap_text):
        yield "1行に収まる欄に折り返しを追加"
    lines = sum(_wrapped_lines(part, capacity) for part in parts) if wrapped else 1
    required = line_height * lines
    if height < required:
        yield f"行高不足（目安 {required} pt）"


def check_table(ws, area, original):
    """Check a table against the same coordinates in the original sheet, or None for plain."""
    box = _box(ws, area)
    problems = []
    for table in ws.tables.values():
        if box.isdisjoint(CellRange(table.ref)):
            continue
        old = original.tables.get(table.name) if original is not None else None
        if old is None or old.tableStyleInfo != table.tableStyleInfo:
            problems.append(f"{table.ref} Excelテーブルの追加またはスタイル変更")
    merges = {(m.min_row, m.min_col): m for m in ws.merged_cells.ranges}
    for row, col in box.cells:
        cell = ws.cell(row, col)
        if isinstance(cell, MergedCell):
            continue
        old = original.cell(row, col) if original is not None else None
        fill = copy(old.fill) if old is not None else PatternFill()
        ink = _ink(old.font.color) if old is not None else None
        if cell.fill != fill or _ink(cell.font.color) != ink:
            problems.append(f"{cell.coordinate} 塗りまたは文字色が原本と異なる")
        if cell.value is None:
            continue
        merged = merges.get((row, col))
        width = _width(ws, col)
        height = _height(ws, row)
        if merged:
            width = sum(_width(ws, i) for i in range(col, merged.max_col + 1))
            height = sum(_height(ws, i) for i in range(row, merged.max_row + 1))
        for issue in _table_size(cell, width, height, old):
            problems.append(f"{cell.coordinate} {issue}")
    return problems
