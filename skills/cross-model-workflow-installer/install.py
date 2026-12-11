#!/usr/bin/env python3
"""Install the cross-model-workflow skill and user instructions."""

import argparse
import codecs
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


HERE = Path(__file__).resolve().parent
SKILL_NAME = "cross-model-workflow"
OWNER = b"<!-- cross-model-workflow:managed-skill -->"
BEGIN_TAG = b"cross-model-workflow:begin"
END_TAG = b"cross-model-workflow:end"
BEGIN = b"<!-- " + BEGIN_TAG + b" -->"
END = b"<!-- " + END_TAG + b" -->"


@dataclass(frozen=True)
class FileState:
    data: Optional[bytes] = None
    mode: Optional[int] = None


@dataclass(frozen=True)
class Change:
    path: Path
    before: FileState
    after: bytes

    @property
    def action(self):
        if self.before.data is None:
            return "CREATE"
        if self.before.data == self.after:
            return "UNCHANGED"
        return "UPDATE"


def plain_stat(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    junction = getattr(info, "st_reparse_tag", None) == getattr(
        stat, "IO_REPARSE_TAG_MOUNT_POINT", -1
    )
    if stat.S_ISLNK(info.st_mode) or junction:
        raise ValueError(f"Installation target uses a symbolic link or junction: {path}")
    return info


def read_file(path):
    for parent in reversed(path.parents):
        info = plain_stat(parent)
        if info is None:
            return FileState()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Expected a directory: {parent}")
    info = plain_stat(path)
    if info is None:
        return FileState()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    return FileState(path.read_bytes(), stat.S_IMODE(info.st_mode))


def require_utf8(path, data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"Expected UTF-8 Markdown: {path}") from error


def managed_instructions(path, original, short_lines):
    require_utf8(path, original)
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    body = original[len(bom):]
    lines = body.splitlines(keepends=True)
    markers = [
        (index, line.rstrip(b"\r\n"))
        for index, line in enumerate(lines)
        if BEGIN_TAG in line or END_TAG in line
    ]

    def line_ending(line):
        return line[len(line.rstrip(b"\r\n")):]

    if markers:
        if [line for _, line in markers] != [BEGIN, END]:
            raise ValueError(f"Malformed or duplicate {SKILL_NAME} markers: {path}")
        (first, _), (last, _) = markers
        newline = line_ending(lines[first])
        block = newline.join([BEGIN, *short_lines, END])
        prefix = b"".join(lines[:first])
        suffix = b"".join(lines[last + 1:])
        return bom + prefix + block + line_ending(lines[last]) + suffix

    newline = line_ending(lines[0]) if lines else b""
    newline = newline or b"\n"
    separator = b""
    if lines:
        if not line_ending(lines[-1]):
            separator += newline
        if lines[-1].strip():
            separator += newline
    block = newline.join([BEGIN, *short_lines, END, b""])
    return original + separator + block


def config_dir(home, default, variable, isolated):
    value = None if isolated else os.environ.get(variable)
    return Path(value).expanduser().resolve() if value else home / default


def skill_changes(directory, payload):
    skill_path = directory / "SKILL.md"
    skill = read_file(skill_path)
    if (
        skill.data is not None
        and skill.data != payload[Path("SKILL.md")]
        and OWNER not in skill.data.splitlines()
    ):
        raise ValueError(f"A different skill already occupies {skill_path}")
    for relative, contents in payload.items():
        path = directory / relative
        before = skill if path == skill_path else read_file(path)
        if skill.data is None and before.data not in (None, contents):
            raise ValueError(f"An existing file conflicts with the skill: {path}")
        yield Change(path, before, contents)


def install_plan(home, isolated):
    source = HERE / SKILL_NAME
    skill = (source / "SKILL.md").read_bytes()
    if OWNER not in skill.splitlines():
        raise ValueError(f"Missing installer ownership marker: {source / 'SKILL.md'}")
    references = sorted((source / "references").glob("*.md"))
    if not references:
        raise ValueError(f"Missing skill references: {source / 'references'}")
    payload = {Path("SKILL.md"): skill}
    for path in references:
        payload[path.relative_to(source)] = path.read_bytes()

    short_path = HERE / "short.md"
    short = short_path.read_bytes()
    require_utf8(short_path, short)
    if short.startswith(codecs.BOM_UTF8):
        short = short[len(codecs.BOM_UTF8):]
    if not short.strip() or BEGIN_TAG in short or END_TAG in short:
        raise ValueError(f"Invalid instruction block source: {short_path}")
    short_lines = short.rstrip(b"\r\n").splitlines()

    codex = config_dir(home, ".codex", "CODEX_HOME", isolated)
    claude = config_dir(home, ".claude", "CLAUDE_CONFIG_DIR", isolated)
    directories = dict.fromkeys([home / ".agents" / "skills", claude / "skills"])
    changes = {}
    for directory in directories:
        for change in skill_changes(directory / SKILL_NAME, payload):
            changes[change.path] = change

    codex_path = codex / "AGENTS.override.md"
    codex_state = read_file(codex_path)
    # Match Codex's UTF-8 decoding and Rust's Unicode whitespace check, which
    # retain a BOM. Python additionally treats U+001C through U+001F as whitespace.
    override_text = (codex_state.data or b"").decode("utf-8", errors="replace")
    has_override = any(
        not character.isspace() or "\x1c" <= character <= "\x1f"
        for character in override_text
    )
    if not has_override:
        codex_path = codex / "AGENTS.md"
        codex_state = read_file(codex_path)
    claude_path = claude / "CLAUDE.md"
    source_files = {source / relative for relative in payload}
    for path, before in ((codex_path, codex_state), (claude_path, read_file(claude_path))):
        if path in changes or path in source_files:
            raise ValueError(f"Instruction and skill paths overlap: {path}")
        after = managed_instructions(path, before.data or b"", short_lines)
        changes[path] = Change(path, before, after)
    return changes.values()


def still_pending(change):
    current = read_file(change.path)
    if current.data == change.after:
        return False
    if current != change.before:
        raise ValueError(f"File changed while installing. Run the installer again: {change.path}")
    return True


def replace_windows_file(temporary, path):
    import ctypes
    from ctypes import wintypes

    replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
    replace.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID,
    ]
    replace.restype = wintypes.BOOL

    # A backup path keeps the original file available if replacement fails
    # after Windows has removed it from the destination path.
    backup_dir = Path(tempfile.mkdtemp(dir=path.parent, prefix=f".{SKILL_NAME}-"))
    backup = backup_dir / "original"
    try:
        if replace(str(path), str(temporary), str(backup), 0, None, None):
            backup.unlink()
            return
        error = ctypes.WinError(ctypes.get_last_error())
        if backup.exists():
            try:
                os.rename(backup, path)
            except OSError as restore_error:
                raise OSError(
                    f"Could not replace {path}: {error}. Restore failed: {restore_error}. "
                    f"Original file is at {backup}"
                ) from restore_error
        raise OSError(f"Could not replace {path}: {error}") from error
    finally:
        if not backup.exists():
            backup_dir.rmdir()


def apply_change(change):
    if not still_pending(change):
        return
    change.path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=change.path.parent, prefix=f".{SKILL_NAME}-", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(change.after)
        if change.before.mode is not None and os.name != "nt":
            temporary.chmod(change.before.mode)
        if still_pending(change):
            if os.name == "nt" and change.before.data is not None:
                replace_windows_file(temporary, change.path)
            else:
                os.replace(temporary, change.path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write the planned changes")
    parser.add_argument("--home", type=Path, help="use an isolated home for testing")
    args = parser.parse_args()

    try:
        home = (args.home if args.home is not None else Path.home()).expanduser().resolve()
        changes = install_plan(home, args.home is not None)
        for change in changes:
            if args.apply:
                apply_change(change)
            print(f"{change.action:9}  {change.path}")
        if not args.apply:
            print("Use --apply to write the planned changes.")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
