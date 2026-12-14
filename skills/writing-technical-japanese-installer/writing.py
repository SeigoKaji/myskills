"""Read every selected target before planning any writes."""

import codecs
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from storage import Change, plain_stat, read_file


HERE = Path(__file__).resolve().parent
VERSION = "1.0.0"
NAME = "writing-technical-japanese"
RECORD = "." + NAME + ".json"
BEGIN_TAG = (NAME + ":begin").encode("ascii")
END_TAG = (NAME + ":end").encode("ascii")
BEGIN = b"<!-- " + BEGIN_TAG + b" -->"
END = b"<!-- " + END_TAG + b" -->"
CLIENTS = ("codex", "claude", "antigravity", "copilot")
INSTRUCTION_NAMES = {"AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "GEMINI.md",
                     "copilot-instructions.md"}

# SHA-256 with LF line endings, from myskills 49a0a34 (unversioned).
LEGACY = {
    "short.md": "84b8665611f1e879ce0831bc62e16686accc49d9bdcef324b02bf035a0b726f2",
    "SKILL.md": "5a6c417e93c991ebec989e9b099faf575a4e7a1db7036e2f565fc1f8531f8aa0",
}


def directory_key(directory):
    """Identify the deepest existing directory and retain the uncreated suffix."""
    key = directory
    for part in (*reversed(directory.parents), directory):
        info = plain_stat(part)
        if info is None:
            break
        if info.st_ino:
            key = (info.st_dev, info.st_ino, directory.relative_to(part))
    return key


class Layout:
    def __init__(self, home, isolated, target="all"):
        def config(client, default, variable):
            value = None if isolated else os.environ.get(variable)
            if not value:
                return home / default
            try:
                return Path(os.path.abspath(Path(value).expanduser()))
            except RuntimeError:
                # An unknown ~user for an unselected app must not prevent other installs.
                if target in ("all", client):
                    raise
                return home / default

        self.home = home
        codex = config("codex", ".codex", "CODEX_HOME")
        claude = config("claude", ".claude", "CLAUDE_CONFIG_DIR")
        gemini = home / ".gemini"
        copilot = config("copilot", ".copilot", "COPILOT_HOME")
        clients = {
            "codex": (home / ".agents" / "skills" / NAME,
                      (codex / "AGENTS.override.md", codex / "AGENTS.md")),
            "claude": (claude / "skills" / NAME, (claude / "CLAUDE.md",)),
            "antigravity": (gemini / "config" / "skills" / NAME, (gemini / "GEMINI.md",)),
            "copilot": (copilot / "skills" / NAME, (copilot / "copilot-instructions.md",)),
        }
        self.clients = clients if target == "all" else {target: clients[target]}
        self.skill_dirs = {directory for directory, _ in self.clients.values()}
        # C:, \\?\C: and \\.\C: share a drive letter. Do not probe unrelated drives or UNC shares.
        drives = {d.drive[-2:].lower() for d in self.skill_dirs if d.drive.endswith(":")}
        owners = {}
        for client, (directory, _) in clients.items():
            key = directory
            if os.name != "nt" or directory.drive[-2:].lower() in drives:
                try:
                    key = directory_key(directory)
                except (OSError, ValueError):
                    if client in self.clients:
                        raise
            owner = owners.setdefault(key, client)
            if owner != client and (owner in self.clients or client in self.clients):
                raise ValueError("複数の導入先が同じフォルダーです。CLAUDE_CONFIG_DIR と COPILOT_HOME を確認してください。")
        self.targets = {d / name for d in self.skill_dirs for name in ("SKILL.md", RECORD)}
        for _, paths in self.clients.values():
            self.targets.update(paths)
        self.aliases = (gemini / "antigravity-cli" / "skills" / NAME / "SKILL.md",
                        gemini / "skills" / NAME / "SKILL.md")


@dataclass
class Plan:
    status: dict = field(default_factory=dict)
    changes: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def sources():
    skill = (HERE / NAME / "SKILL.md").read_text(encoding="utf-8-sig")
    parts = skill.split("\n---\n", 1)
    if (len(parts) != 2 or not parts[0].startswith("---\n")
            or "name: " + NAME not in parts[0].splitlines()
            or not re.search(r"^description: .+", parts[0], re.M)
            or not parts[1].strip() or "\0" in skill):
        raise ValueError(f"配布元の SKILL.md が不正です。{HERE / NAME}")
    short = (HERE / "short.md").read_text(encoding="utf-8-sig").encode("utf-8")
    if not short.strip() or b"\0" in short or BEGIN_TAG in short or END_TAG in short:
        raise ValueError(f"配布元の指示が不正です。{HERE / 'short.md'}")
    return {"SKILL.md": skill.encode("utf-8"), "short.md": short.rstrip(b"\n") + b"\n"}


def parse_record(path, data):
    if data is None:
        return None, {}, {}
    try:
        record = json.loads(data)
        version, hashes = record["version"], record["sha256"]
        originals = record.get("originals", {})
        if (record["name"] == NAME and not set(record) - {"name", "version", "sha256", "originals"}
                and re.fullmatch(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}", version)
                and isinstance(hashes, dict) and set(hashes) == set(LEGACY)
                and isinstance(originals, dict) and set(originals) <= INSTRUCTION_NAMES
                and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (*hashes.values(), *originals.values()))):
            return version, hashes, originals
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    raise ValueError(f"管理情報を確認できません。{path}")


def separator(data, newline):
    if data.startswith(codecs.BOM_UTF8):
        data = data[len(codecs.BOM_UTF8):]
    if not data:
        return b""
    required = b"" if data.endswith((b"\n", b"\r")) else newline
    return required + (newline if data.splitlines()[-1].strip() else b"")


def remove_separator(prefix, original_hash, newline):
    # Never trim a user's own whitespace. Reconstruct exactly what was added.
    if original_hash:
        for extra in (newline, newline * 2):
            if not prefix.endswith(extra):
                break
            candidate = prefix[:-len(extra)]
            if (hashlib.sha256(candidate).hexdigest() == original_hash
                    and separator(candidate, newline) == extra):
                return candidate
    return prefix


def instructions(path, original, short, originals):
    """Return the normalized managed body and the proposed full file, preserving neighbors."""
    if b"\0" in original:
        raise ValueError(f"UTF-8 のテキストではありません。{path}")
    try:
        original.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"UTF-8 で読めません。{path}") from error
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    lines = original[len(bom):].splitlines(keepends=True)
    markers = [
        (index, line.rstrip(b"\r\n"))
        for index, line in enumerate(lines)
        if BEGIN_TAG in line or END_TAG in line
    ]

    def ending(line):
        return line[len(line.rstrip(b"\r\n")):]

    if markers:
        if [line for _, line in markers] != [BEGIN, END]:
            raise ValueError(f"指示の管理マーカーが壊れているか、重複しています。{path}")
        (first, _), (last, _) = markers
        old = b"".join(lines[first + 1:last]).replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        newline = ending(lines[first])
        prefix = bom + b"".join(lines[:first])
        block = b""
        if short is not None:
            block = BEGIN + newline + short.replace(b"\n", newline) + END + ending(lines[last])
        else:
            before = originals.pop(path.name, None)
            if last == len(lines) - 1:
                prefix = remove_separator(prefix, before, newline)
        return old, prefix + block + b"".join(lines[last + 1:])

    if short is None:
        return None, original
    newline = (ending(lines[0]) if lines else b"") or b"\n"
    extra = separator(original, newline)
    originals.pop(path.name, None)
    if extra:
        originals[path.name] = hashlib.sha256(original).hexdigest()
    return None, original + extra + BEGIN + newline + short.replace(b"\n", newline) + END + newline


def inspect_client(client, directory, paths, payload, hashes, install):
    record_path = directory / RECORD
    record = read_file(record_path)
    version, previous, originals = parse_record(record_path, record.data)
    if install and version and tuple(map(int, version.split("."))) > tuple(map(int, VERSION.split("."))):
        raise ValueError(f"導入済みの版 {version} の方が新しいため更新できません。{directory}")

    def verify(name, path, data):
        if data is None:
            return
        expected = previous.get(name) if version else LEGACY[name]
        if digest(data) not in (expected, hashes[name]):
            raise ValueError(f"手動で変更されたか、管理元が異なります。{path}")

    skill = directory / "SKILL.md"
    state = read_file(skill)
    detail = state.data is not None
    verify("SKILL.md", skill, state.data)
    changes = []
    if install or state.data is not None:
        desired = payload["SKILL.md"] if install else None
        if install and state.data is not None and digest(state.data) == hashes["SKILL.md"]:
            desired = state.data
        changes.append(Change(skill, state, desired))

    # Determine the effective Codex file without letting an old managed block
    # turn a whitespace-only override into an active override.
    rules = {p: read_file(p) for p in paths}
    active = paths[0]
    if len(paths) > 1:
        _, external = instructions(active, rules[active].data or b"", None, originals.copy())
        if not external.decode("utf-8").strip():
            active = paths[1]

    found = set()
    for path, state in rules.items():
        data = state.data or b""
        insert = install and path == active
        old, after = instructions(path, data, payload["short.md"] if insert else None, originals)
        if old is not None:
            verify("short.md", path, old)
            found.add(path)
        if insert or old is not None:
            changes.append(Change(path, state, after))
        elif install and path == paths[0]:
            # A newly populated override between preview and commit invalidates the plan.
            changes.append(Change(path, state, state.data))

    if install or version:
        metadata = {"name": NAME, "version": VERSION, "sha256": hashes, "originals": originals}
        encoded = (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8")
        changes.append(Change(record_path, record, encoded if install else None))

    # Older installers never targeted Copilot. Matching content alone does not imply ownership.
    if client == "copilot" and detail and not version and not found:
        if not install:
            return "管理対象外の SKILL.md は残します。", []
        return "SKILL.md は管理対象外です。導入すると管理対象になり、アンインストール時に削除します。", changes

    if not found and not detail and not version:
        status = "未インストール"
    elif not detail or not found:
        status = "一部不足"
    elif install and any(c.action != "UNCHANGED" for c in changes):
        status = "更新あり"
    else:
        status = "インストール済み"
    if version or detail or found:
        status += " " + (version or "（版情報なし）")
    return status, changes


def plan(layout, action="install"):
    if action not in ("install", "uninstall"):
        raise ValueError(f"不明な操作です。{action}")
    payload = sources()
    hashes = {name: digest(data) for name, data in payload.items()}
    result = Plan()
    for client, (directory, paths) in layout.clients.items():
        try:
            if client == "antigravity" and action == "install":
                for alias in layout.aliases:
                    if read_file(alias).data is not None:
                        result.warnings.append(f"Antigravity CLI で別の同名スキルが優先されます。{alias}")
            status, changes = inspect_client(client, directory, paths, payload, hashes, action == "install")
            result.status[client] = status
            result.changes.extend(changes)
        except (OSError, ValueError) as error:
            result.status[client] = "競合"
            result.errors.append(f"{client} の状態を確認してください。{error}")
    return result
