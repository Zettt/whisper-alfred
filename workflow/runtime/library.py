"""The persistent recording library and its coordinated mutations."""

import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

BUNDLE = "com.zettt.whisper-alfred"
DATA = Path(os.environ.get("alfred_workflow_data") or
            Path.home() / "Library/Application Support/Alfred/Workflow Data" / BUNDLE)
CACHE = Path(os.environ.get("alfred_workflow_cache") or
             Path.home() / "Library/Caches/com.runningwithcrayons.Alfred/Workflow Data" / BUNDLE)
RECORDINGS = DATA / "recordings"
ARCHIVE = DATA / "archive"
ACTIVE = CACHE / "capture.json"
AUDIO_FORMATS = (".m4a", ".wav", ".mp4", ".aac")
ID = re.compile(r"[0-9a-f]{32}")


def read_json(path, default=None):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".pending-", delete=False) as staged:
        temporary = Path(staged.name)
        try:
            json.dump(value, staged, ensure_ascii=False)
            staged.flush()
            os.fsync(staged.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def cache_file(entry, suffix):
    return CACHE / f"{entry.name}.{suffix}"


@contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield handle


def library_lock():
    return locked(DATA / ".library.lock")


def state(entry):
    return read_json(cache_file(entry, "state.json"), {})


def update(entry, **changes):
    write_json(cache_file(entry, "state.json"), state(entry) | changes)


def worker_alive(entry):
    path = cache_file(entry, "worker.lock")
    try:
        with path.open() as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        pass
    return False


def entry_for(recording_id, root=RECORDINGS):
    if not isinstance(recording_id, str) or not ID.fullmatch(recording_id):
        raise ValueError("Invalid recording ID.")
    entry = root / recording_id
    if entry.is_symlink():
        raise ValueError("Invalid recording location.")
    return entry


def audio_for(entry):
    for extension in AUDIO_FORMATS:
        path = entry / f"audio{extension}"
        if path.is_file() and not path.is_symlink():
            return path
    return None


def entries(root=RECORDINGS):
    if root.is_dir():
        return [entry for entry in root.iterdir()
                if ID.fullmatch(entry.name) and entry.is_dir() and not entry.is_symlink()]
    return []


def protected(entry):
    status = state(entry)
    phase = status.get("phase")
    if phase == "starting":
        return worker_alive(entry) or time.time() - status["started"] < 10
    if phase == "ready":
        return time.time() - status["finished"] < 30
    return phase in {"recording", "limit", "stopping", "transcribing", "polishing"} and (
        worker_alive(entry) or phase == "limit"
    )


def transcript(entry):
    path = entry / "transcript.json"
    if path.is_symlink():
        return {}
    try:
        result = read_json(path, {})
    except (UnicodeError, json.JSONDecodeError):
        return {}
    return result if isinstance(result, dict) else {}


def timestamp(epoch=None):
    moment = datetime.now(UTC) if epoch is None else datetime.fromtimestamp(epoch, UTC)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def entry_date(entry):
    date = transcript(entry).get("timestamp")
    if date:
        try:
            moment = datetime.fromisoformat(date)
            return (moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)).timestamp()
        except (TypeError, ValueError):
            pass
    audio = audio_for(entry)
    return (audio or entry).stat().st_mtime


def eligible_entries():
    return sorted((entry for entry in entries() if not protected(entry)),
                  key=lambda entry: (entry_date(entry), entry.name), reverse=True)


def counts(selected):
    return (sum(audio_for(entry) is not None for entry in selected),
            sum((entry / "transcript.json").is_file() for entry in selected))


def transferred_name(source):
    return "transcript.json" if source.suffix == ".json" else f"audio{source.suffix}"


def verify_copies(files, destination):
    for source in files:
        target = destination / transferred_name(source)
        if not target.is_file() or target.is_symlink():
            raise OSError(f"Incomplete transfer for {source.name}. Originals were kept.")
        with source.open("rb") as original, target.open("rb") as copy:
            if hashlib.file_digest(original, "sha256").digest() != hashlib.file_digest(copy, "sha256").digest():
                raise OSError(f"Could not verify copied recording: {source.name}")


def transfer():
    """Copy flat 0.8.3 items once without moving or modifying their originals."""
    marker = DATA / ".transfer-0.8.3.json"
    with library_lock():
        if marker.exists():
            return
        for root in (RECORDINGS, ARCHIVE):
            if not root.is_dir():
                continue
            groups = {}
            for path in sorted(root.iterdir()):
                if path.is_file() and not path.is_symlink() and path.suffix in (*AUDIO_FORMATS, ".json"):
                    groups.setdefault(path.stem, []).append(path)
            for stem, files in groups.items():
                key = hashlib.sha256(f"0.8.3:{root.name}:{stem}".encode()).hexdigest()[:32]
                destination = entry_for(key, root)
                if destination.exists():
                    verify_copies(files, destination)
                    continue
                with tempfile.TemporaryDirectory(prefix=".transfer-", dir=root) as temporary:
                    staged = Path(temporary) / "entry"
                    staged.mkdir()
                    for source in files:
                        shutil.copy2(source, staged / transferred_name(source))
                    verify_copies(files, staged)
                    staged.rename(destination)
        write_json(marker, {"verified": True})
