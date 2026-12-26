#!/usr/bin/env python3
"""User-scoped Astra installer with transactional previous-name migration. Python >=3.11; no third-party packages.

Plan and validate everything before writing; snapshot every change, then apply.
This is a local file installer, not a Codex/model availability or policy probe.
"""
from __future__ import annotations

import argparse
import base64
import copy
import ctypes
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid
from dataclasses import dataclass, field
from typing import Any

if sys.version_info < (3, 11):
    raise SystemExit('Python 3.11 or newer is required. No files were changed.')
import tomllib

VERSION = '2.8.0'
MAX_PARALLEL = 8
CAP_KEY = ('agents', 'max_concurrent_threads_per_session')
NAME = 'astra-sol-orchestrator'  # Stable skill ID, backup path and managed block markers.
PREVIOUS = 'astra-luna-orchestrator'  # Historical ID: migration only, never an active alias.
OLD = 'sol-luna-orchestrator'
RETIRED_NAMES = (OLD, PREVIOUS)
ROOT = Path(__file__).resolve().parent
NEW_AGENTS = ('astra_xhigh_worker', 'astra_xhigh_verifier', 'astra_xhigh_implementation_specialist',
              'astra_xhigh_design_specialist', 'astra_ultra_specialist')
OLD_ONLY = ('sol_xhigh_worker', 'sol_xhigh_verifier', 'sol_xhigh_implementation_specialist',
            'sol_xhigh_design_specialist',
            'sol_max_worker', 'sol_max_verifier', 'sol_max_implementation_specialist',
            'sol_max_design_specialist', 'luna_max_worker', 'luna_max_verifier', 'astra_low_specialist',
            'astra_max_specialist', 'terra_ultra_specialist', 'sol_max_specialist', 'sol_ultra_specialist', 'terra_max_coder',
            'terra_max_reviewer', 'luna_max_explorer', 'luna_max_runner')
ALL_AGENTS = NEW_AGENTS + OLD_ONLY
ASTRA_MODEL = 'gpt-6.3-astra'
ROLE_SETTINGS = {name: (ASTRA_MODEL, 'ultra' if name == 'astra_ultra_specialist' else 'xhigh')
                 for name in NEW_AGENTS}
REMOVE = object()
MAX_BYTES = 64 * 1024 * 1024
MAX_FILES = 4096
BASE_SETTINGS = {
    ('model',): ASTRA_MODEL,
    ('model_reasoning_effort',): 'ultra',
    ('agents', 'enabled'): True,
    CAP_KEY: MAX_PARALLEL,
    ('agents', 'default_subagent_model'): ASTRA_MODEL,
    ('agents', 'default_subagent_reasoning_effort'): 'xhigh',
}


class SafetyError(Exception):
    """Abort before mutation, or retain a recoverable backup on apply failure."""


def encode_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def normhash(data: bytes) -> str:
    try:
        data = data.decode('utf-8-sig').replace('\r\n', '\n').encode('utf-8')
    except UnicodeError:
        pass
    return hashlib.sha256(data).hexdigest()


def file_snapshot(data: bytes, mode: int = 0o600) -> dict:
    return {'kind': 'file', 'mode': mode, 'data': base64.b64encode(data).decode('ascii')}


def contents(snapshot: dict) -> bytes:
    if snapshot.get('kind') != 'file':
        raise SafetyError('Expected a regular file.')
    return base64.b64decode(snapshot['data'], validate=True)


def signature(snapshot: dict) -> str:
    return hashlib.sha256(encode_json(snapshot)).hexdigest()


def is_linklike(path: Path) -> bool:
    if not os.path.lexists(path):
        return False
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def snapshot(path: Path, budget: list[int] | None = None) -> dict:
    budget = [MAX_BYTES, MAX_FILES] if budget is None else budget
    if not os.path.lexists(path):
        return {'kind': 'absent'}
    if is_linklike(path):
        raise SafetyError(f'Symlink/junction/reparse point is not allowed: {path}')
    info = path.lstat()
    if os.name != 'nt' and info.st_uid != os.getuid():
        raise SafetyError(f'Not owned by the current user: {path}')
    if os.name != 'nt' and info.st_mode & 0o022:
        raise SafetyError(f'Group/other-writable target is not allowed: {path}')
    mode = stat.S_IMODE(info.st_mode)
    # Windows chmod exposes only the read-only bit, not POSIX rwx modes.
    if os.name == 'nt':
        mode = (0o700 if stat.S_ISDIR(info.st_mode) else
                (0o600 if info.st_mode & stat.S_IWRITE else 0o400))
    if stat.S_ISREG(info.st_mode):
        if info.st_nlink > 1:
            raise SafetyError(f'Hard-linked file is not allowed: {path}')
        budget[0] -= info.st_size
        budget[1] -= 1
        if min(budget) < 0:
            raise SafetyError(f'Target is unexpectedly large; inspect manually: {path}')
        return file_snapshot(path.read_bytes(), mode)
    if stat.S_ISDIR(info.st_mode):
        return {'kind': 'dir', 'mode': mode,
                'children': {p.name: snapshot(p, budget) for p in sorted(path.iterdir())}}
    raise SafetyError(f'Non-regular filesystem object is not allowed: {path}')


def source_snapshot(path: Path) -> dict:
    if path.is_symlink():
        raise SafetyError(f'Package contains a symlink: {path}')
    if path.is_dir():
        return {'kind': 'dir', 'mode': 0o700,
                'children': {p.name: source_snapshot(p) for p in sorted(path.iterdir())}}
    return file_snapshot(path.read_bytes())


def text_bytes(original: dict, text: str) -> bytes:
    """Keep a text file's existing BOM and newline convention."""
    old = contents(original) if original['kind'] == 'file' else b''
    newline = '\r\n' if b'\r\n' in old else '\n'
    text = text.replace('\r\n', '\n').replace('\n', newline)
    prefix = b'\xef\xbb\xbf' if old.startswith(b'\xef\xbb\xbf') else b''
    return prefix + text.encode('utf-8')


def read_text(snap: dict) -> str:
    if snap['kind'] == 'absent':
        return ''
    try:
        return contents(snap).decode('utf-8-sig').replace('\r\n', '\n')
    except (UnicodeError, ValueError) as exc:
        raise SafetyError('A configuration/instruction file is not valid UTF-8.') from exc


def split_statements(text: str) -> list[str]:
    """Split TOML at unquoted top-level newlines, not inside strings/arrays."""
    result: list[str] = []
    start = i = depth = 0
    quote: str | None = None
    while i < len(text):
        c = text[i]
        if quote:
            if c == '\\' and quote.startswith('"'):
                i += 2
                continue
            if len(quote) == 3 and text.startswith(quote, i):
                j = i
                while j < len(text) and text[j] == quote[0]:
                    j += 1
                i = j
                quote = None
                continue
            if len(quote) == 1 and c == quote:
                quote = None
            i += 1
            continue
        if c == '#':
            end = text.find('\n', i)
            i = len(text) if end < 0 else end
            continue
        if c in ('"', "'"):
            quote = c * 3 if text.startswith(c * 3, i) else c
            i += len(quote)
            continue
        if c in '[{':
            depth += 1
        elif c in ']}':
            depth -= 1
        elif c == '\n' and depth == 0:
            result.append(text[start:i + 1])
            start = i + 1
        i += 1
    if start < len(text):
        result.append(text[start:])
    return result


def leaf_path(value: dict) -> tuple[str, ...]:
    path: list[str] = []
    while isinstance(value, dict) and len(value) == 1:
        key, value = next(iter(value.items()))
        path.append(key)
    return tuple(path)


def equal_index(text: str) -> int:
    quote: str | None = None
    i = 0
    while i < len(text):
        c = text[i]
        if quote:
            if quote == '"' and c == '\\':
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in ('"', "'"):
            quote = c
        elif c == '=':
            return i
        i += 1
    return -1


def walk_get(data: dict, path: tuple[str, ...], default: Any = None) -> Any:
    node: Any = data
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def walk_set(data: dict, path: tuple[str, ...], value: Any) -> None:
    node = data
    for key in path[:-1]:
        existing = node.setdefault(key, {})
        if not isinstance(existing, dict):
            raise SafetyError(f'Not a TOML table: {key}')
        node = existing
    if value is REMOVE:
        node.pop(path[-1], None)
    else:
        node[path[-1]] = value


def toml_scalar(value: Any) -> str:
    if type(value) is bool:
        return 'true' if value else 'false'
    if type(value) is int:
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise SafetyError(f'Unsupported managed TOML value: {type(value).__name__}')


def inline_comment(statement: str) -> str:
    # Only preserve a comment on a single-line assignment; managed values are scalar.
    if '\n' in statement.rstrip('\n'):
        return ''
    quote = None
    i = 0
    while i < len(statement):
        c = statement[i]
        if quote:
            if c == '\\' and quote == '"':
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in ('"', "'"):
            quote = c
        elif c == '#':
            return '  ' + statement[i:].rstrip('\n')
        i += 1
    return ''


def normalized_config(data: dict) -> dict:
    data = copy.deepcopy(data)
    if data.get('agents') == {}:
        del data['agents']
    return data


def edit_config(text: str, updates: dict[tuple[str, ...], Any]) -> str:
    """Conservative TOML editing with a semantic before/after invariant.

    Preserve untouched statements verbatim. Support normal/dotted/quoted keys,
    nested tables, comments and multiline values. Refuse unsupported layouts
    (for example an inline `agents = {...}` table) instead of rewriting broadly.
    """
    try:
        original = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SafetyError(f'config.toml is invalid; no files will change: {exc}') from exc
    expected = copy.deepcopy(original)
    for path, value in updates.items():
        walk_set(expected, path, value)
    pieces = split_statements(text)
    section: tuple[str, ...] = ()
    found: set[tuple[str, ...]] = set()
    agents_header: int | None = None
    first_header: int | None = None
    for i, s in enumerate(pieces):
        stripped = s.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if stripped.startswith('['):
            first_header = i if first_header is None else first_header
            if stripped.startswith('[['):
                section = ('__array_table__',)
            else:
                try:
                    section = leaf_path(tomllib.loads(s))
                except tomllib.TOMLDecodeError as exc:
                    raise SafetyError('Unsupported TOML table header.') from exc
            if section == ('agents',):
                agents_header = i
            continue
        eq = equal_index(s)
        if eq < 0:
            continue
        lhs = s[:eq]
        try:
            local_path = leaf_path(tomllib.loads(lhs + ' = "__managed_key__"'))
        except tomllib.TOMLDecodeError as exc:
            raise SafetyError('Unsupported TOML assignment layout.') from exc
        path = section + local_path
        if path not in updates:
            continue
        value = updates[path]
        found.add(path)
        if value is REMOVE:
            pieces[i] = ''
        elif walk_get(original, path, REMOVE) != value:
            pieces[i] = lhs.rstrip() + ' = ' + toml_scalar(value) + inline_comment(s) + '\n'
    missing = {p: v for p, v in updates.items() if p not in found and v is not REMOVE}
    # A parsed value exists but was not located as its own statement (e.g. inline table).
    for path in updates:
        if path not in found and walk_get(original, path, REMOVE) is not REMOVE:
            raise SafetyError('Unsupported TOML layout for ' + '.'.join(path) +
                              '. Expand inline tables into ordinary assignments first.')
    prefix = ''.join(f'{p[0]} = {toml_scalar(v)}\n' for p, v in missing.items() if len(p) == 1)
    add_agents = {p: v for p, v in missing.items() if len(p) == 2 and p[0] == 'agents'}
    if add_agents:
        if agents_header is not None:
            pieces[agents_header] = pieces[agents_header].rstrip('\n') + '\n' + ''.join(
                f'{p[1]} = {toml_scalar(v)}\n' for p, v in add_agents.items())
        else:
            # With no explicit [agents] section, root dotted keys are safe only if
            # the semantic validation below proves that the complete document agrees.
            prefix += ''.join(f'agents.{p[1]} = {toml_scalar(v)}\n' for p, v in add_agents.items())
    result = prefix + ''.join(pieces)
    try:
        parsed = tomllib.loads(result)
    except tomllib.TOMLDecodeError as exc:
        raise SafetyError(f'Cannot safely merge this TOML layout: {exc}') from exc
    if normalized_config(parsed) != normalized_config(expected):
        raise SafetyError('TOML safety check failed: an unrelated setting would change.')
    return result


def strip_block(text: str, name: str) -> str:
    begin = f'<!-- BEGIN {name} managed block -->'
    end = f'<!-- END {name} managed block -->'
    if text.count(begin) != text.count(end):
        raise SafetyError(f'Unbalanced {name} AGENTS.md markers; no files will change.')
    pattern = re.compile(r'^' + re.escape(begin) + r'\n.*?^' + re.escape(end) + r'(?:\n|$)',
                         re.MULTILINE | re.DOTALL)
    matches = list(pattern.finditer(text))
    if len(matches) != text.count(begin):
        raise SafetyError(f'Unsupported {name} marker placement; inspect manually.')
    for match in matches:
        if match.group().count(begin) != 1:
            raise SafetyError(f'Nested {name} markers are not allowed.')
    return pattern.sub('', text)


def installed_state(data: dict, expected_name: str = NAME) -> dict:
    try:
        obj = json.loads(read_text(data))
    except (ValueError, TypeError) as exc:
        raise SafetyError('Invalid installer state; keep it and inspect the backups.') from exc
    if obj.get('name') != expected_name or obj.get('schema') != 1:
        raise SafetyError('Unrecognized installer state; refusing to overwrite it.')
    return obj


@dataclass
class Layout:
    home: Path
    codex: Path

    def __post_init__(self) -> None:
        self.home = Path(os.path.abspath(self.home))
        self.codex = Path(os.path.abspath(self.codex))
        if self.codex == self.home or not self.codex.is_relative_to(self.home):
            raise SafetyError('CODEX_HOME must be a dedicated directory inside your own home.')
        skills = self.home / '.agents'
        if self.codex.is_relative_to(skills) or skills.is_relative_to(self.codex):
            raise SafetyError('CODEX_HOME and ~/.agents must not overlap.')
        for parent in [self.codex, *self.codex.parents]:
            if parent == self.home:
                break
            if (parent / '.git').exists():
                raise SafetyError('CODEX_HOME is inside a repository; user-only installation aborted.')
        self.check(self.codex)
        self.check(self.skill)
        self.check(self.backups)

    @property
    def skill(self) -> Path:
        return self.home / '.agents' / 'skills' / NAME

    @property
    def old_skill(self) -> Path:
        return self.home / '.agents' / 'skills' / OLD

    @property
    def previous_skill(self) -> Path:
        return self.home / '.agents' / 'skills' / PREVIOUS

    @property
    def previous_state(self) -> Path:
        return self.codex / f'{PREVIOUS}.state.json'

    @property
    def state(self) -> Path:
        return self.codex / f'{NAME}.state.json'

    @property
    def backups(self) -> Path:
        return self.codex / 'backups' / NAME

    def check(self, path: Path) -> None:
        path = Path(os.path.abspath(path))
        if not path.is_relative_to(self.home) or path == self.home:
            raise SafetyError(f'Write outside the dedicated user targets is forbidden: {path}')
        chain = [path]
        parent = path.parent
        while parent != self.home:
            chain.append(parent)
            parent = parent.parent
        chain.append(self.home)
        for part in reversed(chain):
            if is_linklike(part):
                raise SafetyError(f'Symlink/junction/reparse point is not allowed: {part}')
            if part.exists():
                info = part.stat()
                if os.name != 'nt' and info.st_uid != os.getuid():
                    raise SafetyError(f'Not owned by current user: {part}')
                if os.name != 'nt' and info.st_mode & 0o022:
                    raise SafetyError(f'Group/other-writable path is not allowed: {part}')

    def allowed(self) -> set[Path]:
        return {self.skill, self.old_skill, self.previous_skill, self.state, self.previous_state,
                self.codex / 'config.toml', self.codex / 'AGENTS.md', self.codex / 'AGENTS.override.md',
                *[self.codex / f'{n}.config-snippet.toml' for n in RETIRED_NAMES],
                *[self.codex / 'agents' / (n + '.toml') for n in ALL_AGENTS]}

    def relative(self, path: Path) -> str:
        return path.relative_to(self.home).as_posix()

    def journal_path(self, value: str) -> Path:
        rel = Path(value)
        if rel.is_absolute() or '..' in rel.parts or '\\' in value:
            raise SafetyError('Invalid path in backup journal.')
        target = self.home / rel
        if target not in self.allowed():
            raise SafetyError('Backup journal requests a path outside the package allowlist.')
        self.check(target)
        return target


def resolve_state(layout: Layout) -> tuple[dict, dict | None, Path]:
    """Validate exactly one active namespace; never merge conflicting state files."""
    for path in (layout.state, layout.previous_state):
        layout.check(path)
    current = snapshot(layout.state)
    previous = snapshot(layout.previous_state)
    if current['kind'] != 'absent' and previous['kind'] != 'absent':
        raise SafetyError('Both current and previous installer states exist. Resolve the conflict before migration; nothing changed.')
    path, snap, expected = ((layout.state, current, NAME) if current['kind'] != 'absent'
                            else (layout.previous_state, previous, PREVIOUS))
    if snap['kind'] == 'absent':
        return current, None, layout.state
    state = installed_state(snap, expected)
    if state.get('codex_home_relative') != layout.relative(layout.codex):
        raise SafetyError('Installer state belongs to a different CODEX_HOME; nothing changed.')
    return snap, state, path


def real_layout() -> Layout:
    if os.name == 'nt':
        if ctypes.windll.shell32.IsUserAnAdmin():
            raise SafetyError('Run from a normal, non-administrator PowerShell session.')
        # Use Windows' account profile path, not an arbitrary working directory.
        buf = ctypes.create_unicode_buffer(32768)
        result = ctypes.windll.shell32.SHGetFolderPathW(None, 0x0028, None, 0, buf)
        if result != 0 or not buf.value:
            raise SafetyError('Could not resolve the current Windows user profile.')
        home = Path(buf.value)
        if str(home).startswith('\\\\'):
            raise SafetyError('Network/UNC home profiles need manual review; installer will not write.')
    else:
        import pwd
        if os.geteuid() == 0 or os.environ.get('SUDO_USER'):
            raise SafetyError('Run as your own Linux/WSL user, without sudo/root.')
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        if Path.home() != home:
            raise SafetyError('HOME differs from the login account home; refusing ambiguous scope.')
        if str(home).startswith('/mnt/'):
            raise SafetyError('Use the WSL Linux home, not a shared Windows-mounted home.')
    codex = Path(os.environ.get('CODEX_HOME') or (home / '.codex')).expanduser()
    if not codex.is_absolute():
        raise SafetyError('CODEX_HOME must be an absolute path inside your user home.')
    return Layout(home, codex)


@dataclass
class Change:
    path: Path
    before: dict
    after: dict
    reason: str


@dataclass
class Plan:
    layout: Layout
    action: str
    changes: list[Change] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    prunable: set[Path] = field(default_factory=set)

    def add(self, path: Path, after: dict, reason: str) -> None:
        if path not in self.layout.allowed():
            raise SafetyError(f'Path is not managed by this package: {path}')
        self.layout.check(path)
        before = snapshot(path)
        if before != after:
            if before['kind'] == 'file' and not before.get('mode', 0) & 0o200:
                raise SafetyError(f'Read-only target will not be changed: {path}')
            self.changes.append(Change(path, before, after, reason))

    def text(self, path: Path, value: str, reason: str, remove_empty: bool = False) -> None:
        before = snapshot(path)
        if remove_empty and not value.strip():
            after = {'kind': 'absent'}
        elif not value and before['kind'] == 'absent':
            return
        else:
            after = file_snapshot(text_bytes(before, value), before.get('mode', 0o600))
        self.add(path, after, reason)

    def display(self) -> None:
        print(f'Package   : {NAME} v{VERSION}')
        print(f'Action    : {self.action}')
        print(f'User home : {self.layout.home}')
        print(f'CODEX_HOME: {self.layout.codex}')
        for change in self.changes:
            verb = 'REMOVE' if change.after['kind'] == 'absent' else (
                'CREATE' if change.before['kind'] == 'absent' else 'UPDATE')
            print(f'{verb:6} {change.path}\n       {change.reason}')
        for warning in self.warnings:
            print('NOTICE: ' + warning)
        print(f'Planned changes: {len(self.changes)}')


def flatten_files(snap: dict, prefix: str = '') -> dict[str, str]:
    if snap['kind'] == 'file':
        return {prefix: normhash(contents(snap))}
    result: dict[str, str] = {}
    if snap['kind'] == 'dir':
        for name, child in snap['children'].items():
            result.update(flatten_files(child, prefix + ('/' if prefix else '') + name))
    return result


def ensure_owned(path: Path, old: dict, source_key: str, legacy: dict,
                 state: dict | None, layout: Layout, replace_modified: bool,
                 desired: dict | None = None) -> None:
    if old['kind'] == 'absent':
        return
    if desired is not None and flatten_files(old) == flatten_files(desired):
        return
    recorded = (state or {}).get('managed', {}).get(layout.relative(path))
    if recorded == signature(old):
        return
    known = True
    files = flatten_files(old)
    if not files:
        known = False
    for rel, digest in files.items():
        key = source_key + ('/' + rel if rel else '')
        if digest not in legacy.get(key, []):
            known = False
            break
    if known:
        return
    # The exact path alone is not proof of ownership. Require the expected internal name.
    recognizable = bool(recorded)
    try:
        if path in (layout.skill, layout.old_skill, layout.previous_skill) and old['kind'] == 'dir':
            skill = read_text(old['children'].get('SKILL.md', {'kind': 'absent'}))
            expected_name = path.name
            recognizable |= bool(re.search(r'^name:\s*[\"\']?' + re.escape(expected_name) +
                                           r'[\"\']?\s*$', skill, re.M))
        elif path.suffix == '.toml' and path.stem in ALL_AGENTS:
            recognizable |= tomllib.loads(read_text(old)).get('name') == path.stem
        elif path.name in {f'{n}.config-snippet.toml' for n in RETIRED_NAMES}:
            expected_model = 'gpt-5.6-sol' if path.name.startswith(OLD) else 'gpt-6-astra'
            recognizable |= tomllib.loads(read_text(old)).get('model') == expected_model
    except (ValueError, KeyError, TypeError):
        recognizable = bool(recorded)
    if replace_modified and recognizable:
        return
    suffix = (' Use --replace-modified only after inspecting it; a backup will be made.'
              if recognizable else ' It cannot be identified as this package; resolve manually.')
    raise SafetyError(f'Modified or conflicting file/directory: {path}.{suffix}')


def load_package() -> tuple[dict, dict[str, dict]]:
    expected = json.loads((ROOT / 'PAYLOAD-SHA256.json').read_text(encoding='utf-8'))
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'payload').rglob('*') if p.is_file()}
    actual.add('legacy-hashes.json')
    if set(expected) != actual:
        raise SafetyError('Package payload file list differs from its checksum manifest.')
    for rel, digest in expected.items():
        p = ROOT / rel
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise SafetyError(f'Package integrity check failed: {rel}')
    legacy = json.loads((ROOT / 'legacy-hashes.json').read_text(encoding='utf-8'))['sha256_utf8_lf']
    agents: dict[str, dict] = {}
    for name in NEW_AGENTS:
        p = ROOT / 'payload' / 'agents' / (name + '.toml')
        data = tomllib.loads(p.read_text(encoding='utf-8'))
        if data.get('name') != name or not data.get('developer_instructions'):
            raise SafetyError(f'Invalid custom agent: {name}')
        if (data.get('model'), data.get('model_reasoning_effort')) != ROLE_SETTINGS[name]:
            raise SafetyError(f'Unexpected model/reasoning for custom agent: {name}')
        if data.get('agents', {}).get('enabled') is not False:
            raise SafetyError(f'Nested delegation must be disabled: {name}')
        agents[name] = source_snapshot(p)
    return legacy, agents


def known_default_four(layout: Layout, state: dict | None, legacy: dict) -> bool:
    """Recognize the previous package's default 4, not arbitrary personal caps.

    v2.0.0 records the installed value. When no state exists, require an
    unmodified known v1/v2 skill tree, not merely a matching directory name.
    This does not infer the user's intent if they deliberately kept the same
    value 4; --max-parallel 4 can explicitly retain it during migration.
    """
    if state is not None:
        recorded = state.get('settings', {}).get('.'.join(CAP_KEY))
        return (state.get('version') == '2.0.0' and type(recorded) is int
                and recorded == 4)
    for path, name in ((layout.old_skill, OLD), (layout.previous_skill, PREVIOUS), (layout.skill, NAME)):
        tree = snapshot(path)
        files = flatten_files(tree)
        if tree['kind'] != 'dir' or 'SKILL.md' not in files:
            continue
        if all(digest in legacy.get(f'default-four-skill/{name}/{rel}', [])
               for rel, digest in files.items()):
            return True
    return False


def choose_parallel_cap(agent_table: dict, layout: Layout, state: dict | None,
                        legacy: dict, requested: int | None, plan: Plan) -> int:
    for key in (CAP_KEY[-1], 'max_threads'):
        if key in agent_table and (type(agent_table[key]) is not int or agent_table[key] <= 0):
            raise SafetyError(f'The existing agents.{key} cap is not a positive integer.')
    current = agent_table.get(CAP_KEY[-1], agent_table.get('max_threads', MAX_PARALLEL))
    if ('max_threads' in agent_table and CAP_KEY[-1] in agent_table
            and agent_table['max_threads'] != current):
        raise SafetyError('Both concurrency keys exist with different values; resolve manually.')
    if requested is not None:
        if type(requested) is not int or not 1 <= requested <= MAX_PARALLEL:
            raise SafetyError(f'--max-parallel must be an integer from 1 to {MAX_PARALLEL}.')
        desired = requested
    elif current == 4 and known_default_four(layout, state, legacy):
        desired = MAX_PARALLEL
        plan.warnings.append('Migrating the previous package default: child-thread cap 4 -> 8.')
    else:
        desired = min(MAX_PARALLEL, current)
    if desired < MAX_PARALLEL:
        plan.warnings.append(
            f'Preserved/selected lower child-thread cap {desired}. '
            'To explicitly select 8, use --max-parallel 8 (PowerShell: -MaxParallel 8).')
    if current != desired:
        plan.warnings.append(f'Child-thread cap: {current} -> {desired}; primary thread excluded.')
    return desired


def legacy_config_references(data: dict) -> list[tuple[tuple[str | int, ...], tuple[str, ...]]]:
    """Find legacy references in parsed settings, not in raw TOML text.

    A direct key of the root `projects` table identifies a project directory,
    not an active skill/agent. Exempt only that directory key when its value
    is a table. Still inspect every setting below it. Do not exempt a string
    value merely because it occurs under `projects`. TOML comments are absent
    after parsing and therefore cannot create a false positive.

    Return locations and known legacy tokens only. Never return full values,
    which may include credentials or private instructions.
    """
    tokens = RETIRED_NAMES + OLD_ONLY
    found: list[tuple[tuple[str | int, ...], tuple[str, ...]]] = []

    def matches(text: str) -> tuple[str, ...]:
        return tuple(token for token in tokens if token in text)

    def visit(node: Any, path: tuple[str | int, ...]) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                child_path = path + (key,)
                is_project_directory = path == ('projects',) and isinstance(value, dict)
                if not is_project_directory:
                    hit = matches(key)
                    if hit:
                        found.append((child_path, hit))
                visit(value, child_path)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                visit(value, path + (index,))
        elif isinstance(node, str):
            hit = matches(node)
            if hit:
                found.append((path, hit))

    visit(data, ())
    return list(dict.fromkeys(found))


def config_reference_location(path: tuple[str | int, ...]) -> str:
    """Render a diagnostic key path without echoing setting values or paths."""
    location = ''
    for index, part in enumerate(path):
        if isinstance(part, int):
            location += f'[{part}]'
            continue
        if index == 1 and path[0] == 'projects':
            label = '<project path>'
        elif re.fullmatch(r'[A-Za-z0-9_-]{1,80}', part):
            label = part
        else:
            # Complex quoted keys can themselves contain private paths/tokens.
            label = '<quoted key>'
        location += ('.' if location else '') + label
    return location or '<root>'


def instruction_file(layout: Layout) -> Path:
    # Match cross-model-workflow and Codex: whitespace-only overrides are
    # inactive. A leading BOM is not whitespace in Codex's UTF-8 decoding.
    override = layout.codex / 'AGENTS.override.md'
    data = snapshot(override)
    if data['kind'] != 'absent':
        text = contents(data).decode('utf-8', errors='replace')
        if any(not ch.isspace() or '\x1c' <= ch <= '\x1f' for ch in text):
            return override
    return layout.codex / 'AGENTS.md'


def previous_workflow(text: str) -> bool:
    # The other installer owns this block. It must never be rewritten here.
    for block in re.findall(r'<!-- cross-model-workflow:begin -->(.*?)<!-- cross-model-workflow:end -->',
                            text, flags=re.S):
        if any(token in block.casefold() for token in ('gpt-6.2', 'gpt-6.1-sol', ' sol ', 'sol_xhigh_')):
            return True
    return False


def personal_parent_keys(config: dict, state: dict | None) -> tuple[str, ...]:
    """Leave a user's Persistent selection outside installer ownership."""
    if config.get('model_reasoning_effort') != 'persistent':
        return ()
    previous = (state or {}).get('settings', {})
    # A model recorded alone was supplied for an existing Persistent setting.
    # If both keys were managed (e.g. v2.7 Ultra), the user chose the pair later.
    supplied_model = previous.get('model') == ASTRA_MODEL and 'model_reasoning_effort' not in previous
    if config.get('model') == ASTRA_MODEL and not supplied_model:
        return ('model_reasoning_effort', 'model')
    return ('model_reasoning_effort',)


def plan_install(layout: Layout, replace_modified: bool = False,
                 max_parallel: int | None = None) -> Plan:
    legacy, agents = load_package()
    plan = Plan(layout, 'install / migrate')
    old_state, state, state_path = resolve_state(layout)
    if state is not None and state_path == layout.previous_state:
        plan.warnings.append('Migrating the previous package identity to ' + NAME + '; old active skill and state will be retired after backup.')
    config_path = layout.codex / 'config.toml'
    config_snap = snapshot(config_path)
    config_text = read_text(config_snap)
    try:
        data = tomllib.loads(config_text)
    except tomllib.TOMLDecodeError as exc:
        raise SafetyError(f'Invalid config.toml; nothing changed: {exc}') from exc
    agent_table = data.get('agents', {})
    if not isinstance(agent_table, dict):
        raise SafetyError('agents must be a TOML table.')
    if agent_table.get('enabled') is False:
        raise SafetyError('agents.enabled=false is set. This installer will not bypass an explicit '
                          'disable/policy. Confirm the setting with its owner first.')
    for name in ALL_AGENTS:
        if name in agent_table:
            raise SafetyError(f'Manual role registration agents.{name} exists. '
                              'Resolve it before installing standalone agents; nothing changed.')
    updates = dict(BASE_SETTINGS)
    personal = personal_parent_keys(data, state)
    for key in personal:
        del updates[(key,)]
    if personal:
        plan.warnings.append(f'Planned configuration: {ASTRA_MODEL} / persistent main. '
                             'User settings left unmanaged: ' + ', '.join(personal) + '.')
    effort = 'persistent' if personal else updates[('model_reasoning_effort',)]
    updates[CAP_KEY] = choose_parallel_cap(agent_table, layout, state, legacy, max_parallel, plan)
    if 'max_threads' in agent_table:
        updates[('agents', 'max_threads')] = REMOVE
    updated_config = edit_config(config_text, updates)
    # Check parsed settings, not comments or project-directory keys. Do not
    # delete trust entries or globally replace historical directory names.
    references = legacy_config_references(tomllib.loads(updated_config))
    if references:
        details = '\n'.join(
            '  - ' + config_reference_location(path) + ': ' + ', '.join(tokens)
            for path, tokens in references[:10])
        if len(references) > 10:
            details += f'\n  ... and {len(references) - 10} more reference locations.'
        raise SafetyError(
            'config.toml contains legacy package references outside the managed defaults. '
            'Review the following setting keys; nothing changed.\n' + details +
            '\nSetting values are not printed. Project-directory keys and TOML comments '
            'alone do not block installation.')
    if any(term in updated_config for term in ('gpt-5.6-sol', 'gpt-5.6-luna')):
        plan.warnings.append('Possible hand-written legacy model instruction remains in config.toml; review it manually.')
    if data.get('profile') or data.get('profiles'):
        plan.warnings.append('Profiles are preserved. A selected profile may override these defaults; '
                             'check /status in a new Codex session.')
    if data.get('model_provider', 'openai') != 'openai':
        plan.warnings.append('Your non-OpenAI model_provider is preserved; verify that it supports all selected models.')
    plan.text(config_path, updated_config,
              f'{ASTRA_MODEL} / {effort} main; {ASTRA_MODEL} / xhigh children; child cap {updates[CAP_KEY]}; preserve unrelated TOML.')

    desired_skill = source_snapshot(ROOT / 'payload' / 'skill' / NAME)
    for path, desired, key in [(layout.old_skill, {'kind': 'absent'}, f'skill/{OLD}'),
                               (layout.previous_skill, {'kind': 'absent'}, f'skill/{PREVIOUS}'),
                               (layout.skill, desired_skill, f'skill/{NAME}')]:
        old = snapshot(path)
        ensure_owned(path, old, key, legacy, state, layout, replace_modified,
                     desired if desired['kind'] != 'absent' else None)
        plan.add(path, desired, 'Install or update the Astra orchestration skill.' if path == layout.skill else 'Retire obsolete active skill after backup; no compatibility alias.')
    for name in ALL_AGENTS:
        path = layout.codex / 'agents' / (name + '.toml')
        desired = agents.get(name, {'kind': 'absent'})
        old = snapshot(path)
        ensure_owned(path, old, 'agents/' + name + '.toml', legacy, state, layout,
                     replace_modified, desired if name in agents else None)
        # Preserve current file permissions for regular existing targets.
        if desired['kind'] == 'file' and old['kind'] == 'file':
            desired = {**desired, 'mode': old['mode']}
        plan.add(path, desired, 'Install current custom role.' if name in agents else 'Remove obsolete package role after backup.')
        if name in agents:
            agents[name] = desired
    for retired_name in RETIRED_NAMES:
        snippet = layout.codex / f'{retired_name}.config-snippet.toml'
        ensure_owned(snippet, snapshot(snippet), 'config-snippet.toml', legacy, state, layout, replace_modified)
        plan.add(snippet, {'kind': 'absent'}, 'Remove obsolete manual-merge snippet after backup.')

    override = layout.codex / 'AGENTS.override.md'
    target = instruction_file(layout)
    block = (ROOT / 'payload' / 'AGENTS.block.md').read_text(encoding='utf-8').strip() + '\n'
    for path in (layout.codex / 'AGENTS.md', override):
        original = read_text(snapshot(path))
        cleaned = original
        for managed_name in (*RETIRED_NAMES, NAME):
            cleaned = strip_block(cleaned, managed_name)
        if any(term in cleaned for term in ('gpt-5.6-sol', 'gpt-5.6-luna')):
            plan.warnings.append(f'Possible hand-written legacy model instruction remains in {path}; review it manually.')
        if path == target and previous_workflow(cleaned):
            plan.warnings.append('Older cross-model-workflow instructions found. Update that installer too before starting new work.')
        if any(name in cleaned for name in RETIRED_NAMES + OLD_ONLY):
            raise SafetyError(f'Unmanaged legacy instructions remain in {path}. '
                              'Review those lines manually; no files were changed.')
        updated = cleaned
        if path == target:
            # A sibling installer may append its own instructions after ours.
            # Avoid moving an already-current block to the end on every update.
            if (original.count(f'<!-- BEGIN {NAME} managed block -->') == 1
                    and block.rstrip('\n') in original
                    and not any(f'<!-- BEGIN {n} managed block -->' in original for n in RETIRED_NAMES)):
                updated = original
            else:
                updated = cleaned.rstrip('\n') + ('\n\n' if cleaned.strip() else '') + block
        if updated != original:
            plan.text(path, updated, 'Replace only package-owned instruction blocks.', remove_empty=True)
    managed = {layout.relative(layout.skill): signature(desired_skill)}
    managed.update({layout.relative(layout.codex / 'agents' / (name + '.toml')): signature(agents[name])
                    for name in NEW_AGENTS})
    new_state = {'schema': 1, 'name': NAME, 'version': VERSION,
                 'codex_home_relative': layout.relative(layout.codex),
                 'guidance_target': layout.relative(target), 'managed': managed,
                 'settings': {'.'.join(k): v for k, v in updates.items() if v is not REMOVE}}
    if state is not None and state_path == layout.previous_state:
        plan.add(layout.previous_state, {'kind': 'absent'}, 'Retire previous namespace state; replacement and rollback are in this transaction.')
    plan.add(layout.state, file_snapshot(encode_json(new_state), old_state.get('mode', 0o600)),
             'Record managed files for safe repeat installs and uninstall.')
    return plan


def plan_uninstall(layout: Layout, replace_modified: bool = False) -> Plan:
    legacy, agents = load_package()
    plan = Plan(layout, 'uninstall')
    ss, state, state_path = resolve_state(layout)
    if state is None:
        if any(p.exists() for p in (layout.skill, layout.previous_skill, layout.old_skill)) or any((layout.codex / 'agents' / (n + '.toml')).exists() for n in ALL_AGENTS):
            raise SafetyError('New files exist without installer state; refusing to guess ownership. '
                              'Run install first or inspect manually.')
        plan.warnings.append('No recorded orchestrator installation; no changes.')
        return plan
    active_skill = layout.previous_skill if state_path == layout.previous_state else layout.skill
    paths = [active_skill] + [layout.codex / 'agents' / (n + '.toml') for n in NEW_AGENTS]
    # Uninstall may be invoked before upgrading an old Astra-Luna installation.
    # Retire only old roles explicitly owned by that installation's state.
    for rel in state.get('managed', {}):
        recorded_path = layout.journal_path(rel)
        if (recorded_path.parent == layout.codex / 'agents' and
                recorded_path.stem in OLD_ONLY and recorded_path not in paths):
            paths.append(recorded_path)
    for path in paths:
        before = snapshot(path)
        ensure_owned(path, before, '', {}, state, layout, replace_modified)
        plan.add(path, {'kind': 'absent'}, 'Remove package-owned file/directory; do not reactivate retired roles or names.')
    config = layout.codex / 'config.toml'
    source = read_text(snapshot(config))
    try:
        parsed = tomllib.loads(source)
    except tomllib.TOMLDecodeError as exc:
        raise SafetyError(f'Invalid config.toml: {exc}') from exc
    updates = {}
    personal = personal_parent_keys(parsed, state)
    for key, installed_value in state.get('settings', {}).items():
        path = tuple(key.split('.'))
        if path not in BASE_SETTINGS:
            raise SafetyError('Unexpected managed setting in installer state.')
        if key in personal:
            continue
        current = walk_get(parsed, path, REMOVE)
        if current == installed_value and type(current) is type(installed_value):
            updates[path] = REMOVE
        elif current is not REMOVE:
            plan.warnings.append(f'Preserved later user change to {key}.')
    if personal:
        plan.warnings.append('Preserving personal Persistent settings: ' + ', '.join(personal) + '.')
        if 'model' not in parsed or ('model',) in updates:
            plan.warnings.append('No top-level model will remain. Check that the effective model supports persistent.')
    result = edit_config(source, updates)
    plan.text(config, result, 'Remove unchanged package defaults; retain later user settings.', remove_empty=True)
    for path in (layout.codex / 'AGENTS.md', layout.codex / 'AGENTS.override.md'):
        original = read_text(snapshot(path))
        updated = strip_block(original, state['name'])
        if updated != original:
            plan.text(path, updated, 'Remove only this package managed instruction block.', remove_empty=True)
    plan.add(state_path, {'kind': 'absent'}, 'Remove active package state; keep backups.')
    return plan


def mkdir_private(path: Path, layout: Layout, created: list[Path]) -> None:
    layout.check(path)
    missing: list[Path] = []
    p = path
    while not p.exists():
        missing.append(p)
        p = p.parent
    for p in reversed(missing):
        p.mkdir(mode=0o700)
        created.append(p)


def atomic_write(path: Path, data: bytes, mode: int, layout: Layout, created: list[Path]) -> None:
    mkdir_private(path.parent, layout, created)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name + '.tmp-', dir=path.parent)
    temp = Path(tmp)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def validate_snapshot(snap: dict, budget: list[int] | None = None) -> None:
    budget = [MAX_BYTES, MAX_FILES] if budget is None else budget
    kind = snap.get('kind')
    if kind == 'absent':
        return
    mode = snap.get('mode')
    if type(mode) is not int or not 0 <= mode <= 0o777:
        raise SafetyError('Unsafe file permissions in backup snapshot.')
    if kind == 'file':
        raw = contents(snap)
        budget[0] -= len(raw)
        budget[1] -= 1
        if min(budget) < 0:
            raise SafetyError('Backup snapshot is too large.')
    elif kind == 'dir':
        for name, child in snap.get('children', {}).items():
            if name in ('', '.', '..') or '/' in name or '\\' in name or ':' in name:
                raise SafetyError('Invalid child path in backup snapshot.')
            validate_snapshot(child, budget)
    else:
        raise SafetyError('Unknown backup snapshot type.')


def apply_snapshot(path: Path, snap: dict, layout: Layout, created: list[Path]) -> None:
    layout.check(path)
    validate_snapshot(snap)
    current = snapshot(path)  # Also checks descendants for links, owners, hardlinks, etc.
    if current == snap:
        return
    kind = snap['kind']
    if current['kind'] == 'dir':
        shutil.rmtree(path)
    elif current['kind'] != 'absent' and kind != 'file':
        path.unlink()
    if kind == 'absent':
        return
    if kind == 'file':
        atomic_write(path, contents(snap), snap['mode'], layout, created)
    elif kind == 'dir':
        mkdir_private(path, layout, created)
        for name, child in snap['children'].items():
            apply_snapshot(path / name, child, layout, created)
        os.chmod(path, snap['mode'])


def cleanup_empty(paths: list[Path] | set[Path]) -> None:
    for p in sorted(set(paths), key=lambda x: len(x.parts), reverse=True):
        try:
            p.rmdir()
        except OSError:
            pass


def execute(plan: Plan, dry_run: bool = False, fail_after: int | None = None) -> str | None:
    """Apply a prepared plan. fail_after is used by tests only, not exposed by CLI."""
    plan.display()
    if dry_run:
        print('DRY RUN: no files or directories were created, modified, or deleted.')
        return None
    if not plan.changes:
        print('Already matches; nothing changed.')
        return None
    layout = plan.layout
    for change in plan.changes:
        layout.check(change.path)
        if snapshot(change.path) != change.before:
            raise SafetyError(f'Concurrent change detected before apply: {change.path}')
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '-' + uuid.uuid4().hex[:8]
    backup = layout.backups / stamp
    created: list[Path] = []
    lock = layout.codex / f'.{NAME}.install.lock'
    previous_lock = layout.codex / f'.{PREVIOUS}.install.lock'
    for candidate in (lock, previous_lock):
        layout.check(candidate)
        if os.path.lexists(candidate):
            raise SafetyError(f'Another installer (or an interrupted run) holds {candidate}. Do not remove it until no installer is running.')
    migrating = any(c.path in (layout.previous_state, layout.previous_skill) for c in plan.changes)
    locks = [lock] + ([previous_lock] if migrating else [])
    acquired = []
    mkdir_private(layout.codex, layout, created)
    try:
        for candidate in locks:
            candidate.mkdir(mode=0o700)
            acquired.append(candidate)
    except OSError as exc:
        for candidate in reversed(acquired):
            candidate.rmdir()
        raise SafetyError('Could not acquire installer locks; no active files were changed.') from exc
    journal = {'schema': 1, 'name': NAME, 'version': VERSION, 'action': plan.action,
               'home': str(layout.home), 'codex_home_relative': layout.relative(layout.codex),
               'status': 'prepared', 'entries': [
                   {'path': layout.relative(c.path), 'reason': c.reason,
                    'before': c.before, 'after': c.after} for c in plan.changes]}
    applied: list[Change] = []
    try:
        mkdir_private(backup, layout, created)
        journal_path = backup / 'journal.json'
        atomic_write(journal_path, encode_json(journal), 0o600, layout, created)
        # Backup must be readable and exact before changing active files.
        if json.loads(journal_path.read_text(encoding='utf-8')) != journal:
            raise SafetyError('Backup verification failed.')
        print(f'Backup ID : {stamp}\nBackup    : {backup}')
        for i, change in enumerate(plan.changes, 1):
            if snapshot(change.path) != change.before:
                raise SafetyError(f'Concurrent change detected: {change.path}')
            # Include a partially written current operation in automatic rollback.
            applied.append(change)
            apply_snapshot(change.path, change.after, layout, created)
            if snapshot(change.path) != change.after:
                raise SafetyError(f'Post-write verification failed: {change.path}')
            if fail_after is not None and i >= fail_after:
                raise OSError('Injected test failure')
        journal['status'] = 'committed'
        atomic_write(journal_path, encode_json(journal), 0o600, layout, created)
        cleanup_empty(plan.prunable)
        print('SUCCESS: all planned changes applied and verified.')
        return stamp
    except BaseException as exc:
        rollback_errors = []
        for change in reversed(applied):
            try:
                apply_snapshot(change.path, change.before, layout, created)
            except BaseException as rollback_exc:
                rollback_errors.append(f'{change.path}: {rollback_exc}')
        journal['status'] = 'rollback_failed' if rollback_errors else 'rolled_back'
        journal['error'] = str(exc)
        journal['rollback_errors'] = rollback_errors
        try:
            if backup.exists():
                atomic_write(backup / 'journal.json', encode_json(journal), 0o600, layout, created)
        except BaseException:
            pass
        # Keep the backup, but remove empty directories created for active targets.
        cleanup_empty([p for p in created if not p.is_relative_to(layout.codex / 'backups')])
        suffix = 'Automatic rollback completed.' if not rollback_errors else (
            'Automatic rollback was incomplete; keep the backup. ' + '; '.join(rollback_errors))
        raise SafetyError(f'Installation did not complete: {exc}. {suffix} Backup: {backup}') from exc
    finally:
        for candidate in reversed(acquired):
            try:
                candidate.rmdir()
            except OSError:
                pass


def plan_restore(layout: Layout, backup_id: str) -> Plan:
    if not re.fullmatch(r'\d{8}T\d{12}Z-[0-9a-f]{8}', backup_id):
        raise SafetyError('Use the exact Backup ID printed by this installer, not a path.')
    choices = [layout.backups / backup_id, layout.codex / 'backups' / PREVIOUS / backup_id]
    for candidate in choices:
        layout.check(candidate)
    found = [p for p in choices if os.path.lexists(p)]
    if len(found) != 1:
        raise SafetyError('Backup ID is missing or ambiguous across current and archived namespaces.')
    backup = found[0]
    expected_name = backup.parent.name
    if expected_name == PREVIOUS and (layout.state.exists() or layout.skill.exists()):
        raise SafetyError('This is a pre-rename archive. First restore the rename transaction using its new Backup ID; do not combine old and new active namespaces.')
    path = backup / 'journal.json'
    journal = json.loads(read_text(snapshot(path)))
    if (journal.get('schema') != 1 or journal.get('name') != expected_name or
            journal.get('home') != str(layout.home) or
            journal.get('codex_home_relative') != layout.relative(layout.codex)):
        raise SafetyError('Backup belongs to a different package/user/CODEX_HOME.')
    if journal.get('status') == 'rolled_back':
        return Plan(layout, 'restore (already rolled back)')
    plan = Plan(layout, 'restore ' + backup_id)
    seen: set[Path] = set()
    for entry in reversed(journal['entries']):
        target = layout.journal_path(entry['path'])
        if target in seen:
            raise SafetyError('Duplicate target in backup journal.')
        seen.add(target)
        before, after = entry['before'], entry['after']
        validate_snapshot(before)
        validate_snapshot(after)
        current = snapshot(target)
        if current == before:
            continue
        if current != after:
            raise SafetyError(f'Later edits conflict with this restore: {target}. '
                              'Nothing changed; inspect journal.json and merge manually.')
        plan.add(target, before, 'Explicit rollback to this transaction\'s previous state.')
    plan.warnings.append('Restore may reactivate previous package names or retired roles from the selected backup. Normal uninstall does not.')
    return plan


def status(layout: Layout) -> int:
    print(f'{NAME} v{VERSION}\nUser home : {layout.home}\nCODEX_HOME: {layout.codex}')
    errors = []
    config = tomllib.loads(read_text(snapshot(layout.codex / 'config.toml')))
    for key, value in BASE_SETTINGS.items():
        got = walk_get(config, key, REMOVE)
        if key == CAP_KEY:
            okay = type(got) is int and 0 < got <= MAX_PARALLEL
        elif key == ('model_reasoning_effort',):
            okay = got in (value, 'persistent')
        else:
            okay = got == value
        print(('OK   ' if okay else 'CHECK') + ' ' + '.'.join(key) + ' = ' +
              (repr(got) if got is not REMOVE else '(not set)'))
        if not okay:
            errors.append('.'.join(key))
    ss = snapshot(layout.state)
    if ss['kind'] == 'absent':
        errors.append('missing installer state')
        previous = snapshot(layout.previous_state)
        if previous['kind'] != 'absent':
            previous_data = installed_state(previous, PREVIOUS)
            print('Installed package version: ' + str(previous_data.get('version', '(unknown)')) + ' (previous namespace)')
            errors.append(f'installed version is not {VERSION}; run this installer to migrate the previous name')
    else:
        state = installed_state(ss)
        print('Installed package version: ' + str(state.get('version', '(unknown)')))
        if state.get('version') != VERSION:
            errors.append(f'installed version is not {VERSION}; run this installer to update')
        for rel, expected in state.get('managed', {}).items():
            path = layout.journal_path(rel)
            okay = signature(snapshot(path)) == expected
            print(('OK   ' if okay else 'CHECK') + ' ' + str(path))
            if not okay:
                errors.append(rel)
    for path in [layout.old_skill, layout.previous_skill, layout.previous_state] + [layout.codex / f'{n}.config-snippet.toml' for n in RETIRED_NAMES] + [layout.codex / 'agents' / (n + '.toml') for n in OLD_ONLY]:
        if os.path.lexists(path):
            errors.append('obsolete file: ' + str(path))
    for name in NEW_AGENTS:
        path = layout.codex / 'agents' / (name + '.toml')
        if not path.exists():
            errors.append(f'missing role: {name}')
            continue
        data = tomllib.loads(read_text(snapshot(path)))
        model, effort = data.get('model'), data.get('model_reasoning_effort')
        print(f'ROLE {name}: {model} / {effort}')
        if data.get('name') != name or data.get('agents', {}).get('enabled') is not False:
            errors.append(f'unexpected role name or delegation setting for {name}')
        if (model, effort) != ROLE_SETTINGS[name]:
            errors.append(f'unexpected model or reasoning effort for {name}')
    override = layout.codex / 'AGENTS.override.md'
    target = instruction_file(layout)
    guidance = read_text(snapshot(target))
    if previous_workflow(guidance):
        errors.append('outdated cross-model-workflow instructions; update that installer too')
    expected_block = (ROOT / 'payload' / 'AGENTS.block.md').read_text(encoding='utf-8').strip()
    if guidance.count(f'<!-- BEGIN {NAME} managed block -->') != 1 or expected_block not in guidance:
        errors.append('active global instruction block is missing or outdated')
    for path in (layout.codex / 'AGENTS.md', override):
        if any(name in read_text(snapshot(path)) for name in RETIRED_NAMES + OLD_ONLY):
            errors.append('legacy instruction: ' + str(path))
    print('Scheduling policy: usually 1-4 children; expand to 5-8 only for independent work, within the effective cap.')
    print('Local files only: this does NOT prove model entitlement or the effective model of an open chat.')
    print('In a new Codex session, verify /status or the model selector and inspect the subagent UI (/subagents in CLI).')
    if errors:
        print('CHECK REQUIRED: ' + '; '.join(errors))
        return 1
    print('Local configuration checks passed.')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--action', choices=['install', 'status', 'uninstall', 'restore'], default='install')
    parser.add_argument('--dry-run', action='store_true', help='Show a validated plan without writing anything.')
    parser.add_argument('--replace-modified', action='store_true',
                        help='Back up and replace modified files that still have recognizable package ownership.')
    parser.add_argument('--backup-id', help='Exact backup ID for --action restore.')
    parser.add_argument('--max-parallel', type=int, choices=range(1, MAX_PARALLEL + 1),
                        help='Explicit child-thread cap for install. Default: 8; preserve lower personal limits, '
                             'but migrate the recognized v1/v2.0.0 package default 4 to 8.')
    args = parser.parse_args()
    if args.action == 'restore' and not args.backup_id:
        parser.error('--action restore requires --backup-id')
    if args.max_parallel is not None and args.action != 'install':
        parser.error('--max-parallel is only valid with --action install')
    try:
        layout = real_layout()
        if args.action == 'status':
            return status(layout)
        if args.action == 'install':
            plan = plan_install(layout, args.replace_modified, args.max_parallel)
        elif args.action == 'uninstall':
            plan = plan_uninstall(layout, args.replace_modified)
        else:
            plan = plan_restore(layout, args.backup_id)
        execute(plan, args.dry_run)
        if not args.dry_run:
            print('Use a new local Codex session to load changes. Existing sessions are not rewritten.')
        return 0
    except (SafetyError, OSError, ValueError, KeyError, TypeError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
