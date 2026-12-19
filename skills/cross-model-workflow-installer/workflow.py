"""Read-only inspection and change planning for workflow clients."""
import codecs
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from storage import Change, file_stat, read_file


HERE = Path(__file__).resolve().parent
VERSION = "1.2.0"
NAME = "cross-model-workflow"
RECORD = ".cross-model-workflow.json"
FILES = ("SKILL.md", "references/profiles.md", "references/prompting.md")
INSTRUCTION_NAMES = {"AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "GEMINI.md"}
OWNER = b"<!-- cross-model-workflow:managed-skill -->"
BEGIN_TAG = b"cross-model-workflow:begin"
END_TAG = b"cross-model-workflow:end"
BEGIN = b"<!-- " + BEGIN_TAG + b" -->"
END = b"<!-- " + END_TAG + b" -->"

# SHA-256 of LF-normalized files from the unversioned installers, in order:
# eae1ef3, 2f5a214, 41b26b5, 81aabff. Only the last included prompting.md.
LEGACY = {
    "SKILL.md": (
        "8df9e729320fcaee539e711392f4cb2e57d3a60b6a79075b18f3f2232a5267af",
        "5067074e8fd48448e7b86a1c7f42f130e7bc2a3f86d260039b3444fd16fd867a",
        "21457dd337dd702a443d1d9ce61bcd3e69f66fa890776f20eddc62bf124a3bf8",
        "42fa493727161c2df9e2c7675044207414502d3104ae31b30f406162b573e350",
    ),
    "references/profiles.md": {
        "c18a812427d4e942c0ba920a6a42b0bc7b0871c95489545875c23cb4d7b2abe8",
        "9876ae59f46686b0890a595573ef3a82415ae6a4cf9bccaabe9607a0fedb4e03",
        "eaa164236cff67e7fc436106fa8a80084a28bb20c74cc5fd2e1d7246c334f055",
        "997fad4da9fe27e197add4d6d80a9b49543c92f13874eedec523d8de1c30ad26",
    },
    "references/prompting.md": {
        "41be4890587c572c5980e24ce3719da89f2977e1a84ab2185c182c5bb8ffe542",
    },
    "short.md": {
        "c68aa76403c252500d2fff6d0460da901660e1e79fcc315eee0c69c356c2d0e9",
        "2de0d029486de6e969dd94c251b9af0deb126af82f024201e07495d281a6dd6e",
        "d6e4c7c08ac6f3630c1c4b253b6da377705f1fe45ab54f3d703dcbee9a3d365b",
        "2852a9b592b441f51ddbe08d52ba871f249be492ca0b9bb4f392eeca92052730",
    },
}


class Layout:
    def __init__(self, home, isolated):
        def config_dir(default, variable):
            value = None if isolated else os.environ.get(variable)
            return Path(value).expanduser().absolute() if value else home / default

        self.home = home
        codex = config_dir(".codex", "CODEX_HOME")
        claude = config_dir(".claude", "CLAUDE_CONFIG_DIR")
        gemini = home / ".gemini"
        self.clients = {
            "Codex": (home / ".agents" / "skills" / NAME,
                      (codex / "AGENTS.override.md", codex / "AGENTS.md")),
            "Claude Code": (claude / "skills" / NAME, (claude / "CLAUDE.md",)),
            "Antigravity": (gemini / "config" / "skills" / NAME, (gemini / "GEMINI.md",)),
        }
        self.aliases = (gemini / "antigravity-cli" / "skills" / NAME / "SKILL.md",
                        gemini / "skills" / NAME / "SKILL.md")
        self.skill_dirs = {directory for directory, _ in self.clients.values()}
        # Neither backup contents nor installed metadata can add a target.
        self.targets = {d / name for d in self.skill_dirs for name in (*FILES, RECORD)}
        for _, paths in self.clients.values():
            self.targets.update(paths)


@dataclass
class Plan:
    status: dict = field(default_factory=dict)
    changes: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def sources():
    payload = {name: (HERE / NAME / name).read_bytes() for name in FILES}
    if OWNER not in payload["SKILL.md"].splitlines():
        raise ValueError(f"配布元の SKILL.md に管理マーカーがありません。{HERE / NAME}")
    short = (HERE / "short.md").read_text(encoding="utf-8-sig").encode("utf-8")
    if not short.strip() or BEGIN_TAG in short or END_TAG in short:
        raise ValueError(f"配布元の指示が不正です。{HERE / 'short.md'}")
    payload["short.md"] = short.rstrip(b"\n") + b"\n"
    return payload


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


def has_override(data):
    # Match Codex's Unicode whitespace check, which retains a BOM and U+001C..1F.
    text = (data or b"").decode("utf-8", errors="replace")
    return any(not c.isspace() or "\x1c" <= c <= "\x1f" for c in text)


def inspect_client(directory, paths, payload, hashes, install, shared):
    record_path = directory / RECORD
    record = read_file(record_path)
    version, previous, originals = parse_record(record_path, record.data)
    # Clients may share a skill directory but have separate rule files.
    originals = shared.setdefault(directory, originals)
    files = {name: read_file(directory / name) for name in FILES}
    skill = files["SKILL.md"].data
    if skill is not None and OWNER not in skill.splitlines():
        raise ValueError(f"同名の別のスキルがあります。{directory / 'SKILL.md'}")

    changes, protected = [], []
    present = set()
    outdated = False

    def check(name, path, data, legacy_write=False):
        nonlocal outdated
        if data is None:
            return False
        actual = digest(data)
        matches = actual == hashes[name]
        known = actual == previous[name] if previous else actual in LEGACY[name] or matches
        if not known:
            unclaimed = (name == "references/prompting.md" and skill is not None
                         and digest(skill) in LEGACY["SKILL.md"][:-1])
            if not previous and name != "short.md" and (skill is None or unclaimed):
                raise ValueError(f"管理元の分からないファイルがあります。{path}")
            # The original installer updated standalone marked instruction blocks.
            if not (legacy_write and not previous and skill is None):
                protected.append(f"手動変更を保護しました。{path}")
        outdated |= not matches
        return matches

    for name, state in files.items():
        path = directory / name
        matches = check(name, path, state.data)
        if state.data is not None:
            present.add(name)
        if install or state.data is not None:
            desired = state.data if matches else payload[name]
            changes.append(Change(path, state, desired if install else None))

    rules = {path: read_file(path) for path in paths}
    active = paths[0] if len(paths) == 1 or has_override(rules[paths[0]].data) else paths[1]
    for path, state in rules.items():
        data = state.data or b""
        write = install and path == active
        if path != active and BEGIN_TAG not in data and END_TAG not in data:
            continue
        old, after = instructions(path, data, payload["short.md"] if write else None, originals)
        if not write and old is None:
            continue
        matches = check("short.md", path, old, legacy_write=write)
        if old is not None:
            present.add("short.md" if path == active else "inactive")
        changes.append(Change(path, state, data if write and matches else after))

    if install or version:
        metadata = {"name": NAME, "version": VERSION, "sha256": hashes}
        if originals:
            metadata["originals"] = originals
        encoded = (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8")
        if record.data and digest(encoded) == digest(record.data):
            encoded = record.data
        changes.append(Change(record_path, record, encoded if install else None))

    if not present and not version:
        return "未インストール", changes, protected
    missing = set(hashes) - present
    newer = version and tuple(map(int, version.split("."))) > tuple(map(int, VERSION.split(".")))
    if protected:
        status = "手動変更"
    elif missing and not (missing == {"references/prompting.md"} and not version and outdated):
        status = "一部不足"
    elif outdated or version != VERSION or "inactive" in present:
        status = "更新あり"
    else:
        status = "インストール済み"
    if newer:
        if status == "更新あり":
            status = "インストール済み"
        status += "（導入版の方が新しい）"
        if install:
            protected.append(f"導入版の方が新しいため、{version} から {VERSION} への変更を止めました。")
    return f"{status} {version or '（版情報なし）'}", changes, protected


def plan(layout, action="install", replace_modified=False):
    if action not in ("install", "uninstall"):
        raise ValueError(f"Unknown action: {action}")
    payload = sources()
    hashes = {name: digest(data) for name, data in payload.items()}
    result = Plan()
    if action == "install":
        for alias in layout.aliases:
            try:
                if file_stat(alias) is not None:
                    result.warnings.append(f"Antigravity CLI で別の同名スキルが優先されます。{alias}")
            except (OSError, ValueError):
                result.warnings.append(f"Antigravity CLI の同名スキルの有無を確認できません。{alias}")
    changes = {}
    shared = {}
    for client, (directory, paths) in layout.clients.items():
        try:
            status, items, protected = inspect_client(directory, paths, payload, hashes, action == "install", shared)
            result.status[client] = status
            for item in items:
                changes[item.path] = item
            if not replace_modified:
                for reason in protected:
                    result.errors.append(f"{client} の{reason}（変更する場合は --replace-modified）")
        except (OSError, ValueError) as error:
            result.status[client] = "競合"
            result.errors.append(f"{client} の状態を確認してください。{error}")
    result.changes = list(changes.values())
    return result
