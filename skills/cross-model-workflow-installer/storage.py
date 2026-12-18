"""Read installer targets, save a recovery point and apply a checked file plan."""

import base64
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


BACKUP_ID = re.compile(r"[0-9]{8}T[0-9]{12}Z-[a-f0-9]{8}")
ACTIONS = ("install", "uninstall", "restore")
PREFIX = ".cross-model-workflow-"


@dataclass(frozen=True)
class FileState:
    data: Optional[bytes] = None
    mode: Optional[int] = None


@dataclass(frozen=True)
class Change:
    path: Path
    before: FileState
    after: Optional[bytes]
    # Restore the original permissions when recreating a deleted file on Unix.
    after_mode: Optional[int] = None

    @property
    def action(self):
        if self.before.data == self.after:
            return "UNCHANGED"
        if self.after is None:
            return "DELETE"
        return "CREATE" if self.before.data is None else "UPDATE"


def plain_stat(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    junction = getattr(info, "st_reparse_tag", None) == getattr(
        stat, "IO_REPARSE_TAG_MOUNT_POINT", -1
    )
    if stat.S_ISLNK(info.st_mode) or junction:
        raise ValueError(f"シンボリックリンクまたはジャンクションを検出しました。{path}")
    return info


def _directory_exists(path):
    for parent in [*reversed(path.parents), path]:
        info = plain_stat(parent)
        if info is None:
            return False
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"フォルダーとして使えません。{parent}")
    return True


def file_stat(path):
    if not _directory_exists(path.parent):
        return None
    info = plain_stat(path)
    if info is not None and not stat.S_ISREG(info.st_mode):
        raise ValueError(f"通常のファイルではありません。{path}")
    return info


def read_file(path):
    info = file_stat(path)
    if info is None:
        return FileState()
    return FileState(path.read_bytes(), stat.S_IMODE(info.st_mode))


def _backup_dir(layout):
    return layout.home / ".cross-model-workflow" / "backups"


def backups(layout):
    directory = _backup_dir(layout)
    if not _directory_exists(directory):
        return []
    return sorted(
        (p.stem for p in directory.iterdir()
         if p.suffix == ".json" and BACKUP_ID.fullmatch(p.stem)),
        reverse=True,
    )


def _digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def _checksum(record):
    return _digest(json.dumps(record, sort_keys=True).encode("ascii"))


def _save_backup(layout, changes, action):
    directory = _backup_dir(layout)
    if not _directory_exists(directory):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        _directory_exists(directory)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_id = stamp + "-" + secrets.token_hex(4)
    files = {}
    for change in changes:
        data = change.before.data
        files[str(change.path)] = {
            "before": None if data is None else base64.b64encode(data).decode("ascii"),
            "mode": change.before.mode,
            "after_sha256": _digest(change.after),
        }
    record = {"id": backup_id, "action": action, "files": files}
    record["sha256"] = _checksum(record)
    path = directory / (backup_id + ".json")
    # Backups can contain private instructions. Never overwrite a previous one.
    stream = open(path, "x", encoding="ascii", opener=lambda p, flags: os.open(p, flags, 0o600))
    try:
        with stream:
            json.dump(record, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, KeyboardInterrupt):
        path.unlink(missing_ok=True)
        raise
    return backup_id


def _read_backup(layout, backup_id):
    if not isinstance(backup_id, str) or not BACKUP_ID.fullmatch(backup_id):
        raise ValueError("一覧にあるバックアップ ID を指定してください。")
    raw = read_file(_backup_dir(layout) / (backup_id + ".json")).data
    if raw is None:
        raise ValueError(f"バックアップが見つかりません。{backup_id}")
    try:
        record = json.loads(raw)
    except ValueError as error:
        raise ValueError(f"バックアップを読み取れません。{backup_id}") from error
    if (not isinstance(record, dict) or record.pop("sha256", None) != _checksum(record)
            or record.get("action") not in ACTIONS
            or record.get("id") != backup_id or not isinstance(record.get("files"), dict)
            or not record["files"]):
        raise ValueError(f"バックアップが破損しています。{backup_id}")
    return record


def backup_info(layout, backup_id):
    record = _read_backup(layout, backup_id)
    stamp = datetime.strptime(backup_id.split("-")[0], "%Y%m%dT%H%M%S%fZ")
    local_time = stamp.replace(tzinfo=timezone.utc).astimezone()
    return local_time.strftime("%Y-%m-%d %H:%M:%S"), record["action"]


def restore_plan(layout, backup_id):
    record = _read_backup(layout, backup_id)
    # Resolve paths exclusively from this installation. A backup cannot redirect writes.
    targets = {str(path): path for path in layout.targets}
    changes = []
    for name, entry in record["files"].items():
        if name not in targets:
            raise ValueError(f"現在の配置先とバックアップが一致しません。{name}")
        path = targets[name]
        if not isinstance(entry, dict) or set(entry) != {"before", "mode", "after_sha256"}:
            raise ValueError(f"バックアップの項目が不正です。{path}")
        old, mode = entry["before"], entry["mode"]
        if old is not None:
            if not isinstance(old, str) or type(mode) is not int or not 0 <= mode <= 0o7777:
                raise ValueError(f"バックアップの内容が不正です。{path}")
            old = base64.b64decode(old, validate=True)
        current = read_file(path)
        # A partially completed operation may have left some files in the old state.
        if current.data != old and _digest(current.data) != entry["after_sha256"]:
            raise ValueError(f"操作後に変更されたファイルがあるため復元できません。{path}")
        changes.append(Change(path, current, old, mode))
    return changes


def _check(change):
    if read_file(change.path) != change.before:
        raise ValueError(f"確認後にファイルが変わりました。再度実行してください。{change.path}")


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
    backup_dir = Path(tempfile.mkdtemp(dir=path.parent, prefix=PREFIX))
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
    _check(change)
    if change.after is None:
        change.path.unlink()
        return
    change.path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=change.path.parent, prefix=PREFIX, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(change.after)
        mode = change.before.mode if change.before.mode is not None else change.after_mode
        if mode is not None and os.name != "nt":
            temporary.chmod(mode & 0o777)
        _check(change)
        if os.name == "nt" and change.before.data is not None:
            replace_windows_file(temporary, change.path)
        else:
            os.replace(temporary, change.path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _remove_empty_dirs(layout, deleted):
    for skill in layout.skill_dirs:
        for directory in (skill / "references", skill):
            if any(directory in p.parents for p in deleted) and _directory_exists(directory):
                try:
                    directory.rmdir()
                except OSError as error:
                    if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                        raise


def apply(layout, changes, action):
    if action not in ACTIONS:
        raise ValueError(f"不明な操作です。{action}")
    pending = []
    seen = set()
    for change in changes:
        if change.path not in layout.targets or change.path in seen:
            raise ValueError(f"対象外または重複したパスです。{change.path}")
        seen.add(change.path)
        _check(change)
        if change.action != "UNCHANGED":
            pending.append(change)
    if not pending:
        return None
    backup_id = _save_backup(layout, pending, action)
    done = []
    try:
        for change in pending:
            apply_change(change)
            done.append(change)
        _remove_empty_dirs(layout, [c.path for c in done if c.after is None])
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as error:
        failures = []
        for c in reversed(done):
            try:
                current = read_file(c.path)
                if current.data != c.after:
                    raise ValueError(f"処理中に別の変更があります。{c.path}")
                apply_change(Change(c.path, current, c.before.data, c.before.mode))
            except (OSError, ValueError, RuntimeError) as rollback_error:
                failures.append(str(rollback_error))
        details = " 戻せなかった変更 " + ", ".join(failures) if failures else ""
        raise RuntimeError(f"操作を中断しました。{error} バックアップ ID {backup_id}{details}") from error
    return backup_id
