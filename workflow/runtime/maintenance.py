"""History and storage commands exposed by Alfred."""

import json
import os
import re
import shutil
import subprocess
import time

import library
from recording import OSASCRIPT


def history_rows():
    rows = []
    records = [(entry, False) for entry in library.entries()]
    records.extend((entry, True) for entry in library.entries(library.ARCHIVE))
    records.sort(key=lambda record: library.entry_date(record[0]), reverse=True)
    for entry, archived in records:
        data = library.transcript(entry)
        audio = library.audio_for(entry)
        if not data and not audio:
            continue
        transcription = data.get("transcription") or {}
        cleanup = data.get("cleanup") or {}
        raw = transcription.get("raw_text") or ""
        final = cleanup.get("polished_text") or raw
        preview = " ".join(final.split())
        if len(preview) > 90:
            preview = preview[:90] + "..."
        date = data.get("timestamp") or library.timestamp(library.entry_date(entry))
        date = date.replace("T", " ").replace("Z", " UTC")
        provider = transcription.get("provider") or "unknown"
        model = transcription.get("model") or "default"
        audio_status = "Available" if audio else "Unavailable"
        if archived:
            audio_status += " (archived)"
        key = f"{entry.name}:archive" if archived else entry.name
        rows.append({
            "uid": key,
            "cellTitle.text": f"{date}  •  {provider} ({model})",
            "cellSubtitle.text": preview or "(no transcript)",
            "cellPolished.text": final,
            "cellRaw.text": raw,
            "cellMeta.text": f"Timestamp: {date} | Provider: {provider} ({model}) | "
                             f"Cleanup: {cleanup.get('provider') or 'off'} | Playback: {audio_status}",
            "cellAudio.text": key if audio else "",
            "cellJson.text": key,
        })
    return rows


def history(action, key=""):
    with library.library_lock():
        if action in {"delete", "play"} and key:
            recording_id, _, scope = key.partition(":")
            if scope not in {"", "archive"}:
                raise ValueError("Invalid history location.")
            entry = library.entry_for(recording_id, library.ARCHIVE if scope else library.RECORDINGS)
            if not scope and library.protected(entry):
                raise ValueError("This recording is still being processed.")
            if action == "delete" and entry.is_dir():
                shutil.rmtree(entry)
            if action == "play":
                audio = library.audio_for(entry)
                if not audio:
                    raise ValueError("Audio is unavailable for this transcript.")
                subprocess.Popen(["/usr/bin/afplay", str(audio)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
                return {}
        rows = history_rows()
    return {
        "update": {"ids": {"historyList": {"data": {"type": "basic", "src": rows, "filter": {
            "type": "basic",
            "args": ["cellTitle.text", "cellSubtitle.text", "cellPolished.text", "cellRaw.text"],
            "match": "{var:HISTORY_SEARCH}",
        }}}}},
        "functions": {"ids": {"historyList": ["filterdata", "selectfirst"]}},
    }


def integer_setting(key, default):
    value = int(os.environ.get(key) or default)
    if value < 0:
        raise ValueError(f"{key} must be zero or greater.")
    return value


def prune_menu(query=""):
    with library.library_lock():
        selected = library.eligible_entries()
        audio, transcripts = library.counts(selected)
        size = sum(path.stat().st_size for entry in selected for path in entry.iterdir()
                   if path.is_file() and not path.is_symlink())
    days = integer_setting("RETENTION_DAYS", 30)
    rows = [
        ("recordings", "Delete Audio Files Only", f"Delete {audio} audio files and preserve {transcripts} transcripts"),
        ("auto", f"Auto Retention Prune (> {days} days)", f"{audio} audio files, {transcripts} transcripts ({size:,} bytes)"),
        ("keep 10", "Keep Latest 10 Recordings", "Delete eligible entries beyond the 10 most recent"),
        ("archive", "Archive All Recordings", "Move eligible recordings and transcripts to the archive"),
        ("force", "Purge All Recordings and Transcripts", f"Review deletion of {audio} recordings and {transcripts} transcripts"),
    ]
    query = query.strip().lower()
    if re.fullmatch(r"[1-9][0-9]*", query):
        rows[:0] = [
            (query, f"Prune Recordings Older Than {query} Days", "Delete recordings and transcripts"),
            (f"keep {query}", f"Keep Latest {query} Recordings", "Delete older entries"),
        ]
    elif query:
        rows = [row for row in rows if any(query in field.lower() for field in row)] or rows
    return {"items": [{"uid": arg, "arg": arg, "title": title, "subtitle": detail}
                      for arg, title, detail in rows]}


def confirm_purge(audio, transcripts):
    message = f"Permanently delete {audio} recordings and {transcripts} transcripts? Archived items are kept."
    result = subprocess.run(
        [OSASCRIPT, "-e", ('on run argv\n'
         'tell application id "com.runningwithcrayons.Alfred" to activate\n'
         'display dialog (item 1 of argv) buttons {"Cancel", "Delete"} default button "Cancel" '
         'cancel button "Cancel" with title "Whisper Alfred" with icon caution\nend run'), message],
        text=True, capture_output=True, check=False,
    )
    if result.returncode == 0:
        return True
    if "(-128)" in result.stderr:
        return False
    raise OSError("Alfred could not show the purge confirmation.")


def prune(action="auto"):
    action = " ".join(action.lower().split())
    if action in {"force", "all", "purge", "0"}:
        with library.library_lock():
            selected = library.eligible_entries()
            count = library.counts(selected)
        if selected and confirm_purge(*count):
            with library.library_lock():
                if selected != library.eligible_entries() or count != library.counts(selected):
                    raise ValueError("The recordings changed during confirmation. Open the prune menu and try again.")
                for entry in selected:
                    shutil.rmtree(entry)
        return
    with library.library_lock():
        selected = library.eligible_entries()
        if action in {"recordings", "m4a", "wav", "audio"}:
            for entry in selected:
                for extension in library.AUDIO_FORMATS:
                    path = entry / f"audio{extension}"
                    path.unlink(missing_ok=True)
        elif action == "archive":
            library.ARCHIVE.mkdir(parents=True, exist_ok=True)
            for entry in selected:
                destination = library.entry_for(entry.name, library.ARCHIVE)
                if destination.exists():
                    raise OSError(f"An archive entry already exists for {entry.name}.")
                entry.rename(destination)
        elif keep := re.fullmatch(r"(?:keep|max) ([1-9][0-9]*)", action):
            for entry in selected[int(keep[1]):]:
                shutil.rmtree(entry)
        else:
            days = int(action) if re.fullmatch(r"[1-9][0-9]*", action) else integer_setting("RETENTION_DAYS", 30)
            maximum = integer_setting("MAX_RECORDINGS", 0)
            minimum = integer_setting("MIN_KEEP_RECORDINGS", 0)
            cutoff = time.time() - days * 86400
            for index, entry in enumerate(selected):
                if (index >= minimum and library.entry_date(entry) < cutoff) or (maximum and index >= maximum):
                    shutil.rmtree(entry)


def emit(value):
    print(json.dumps(value, ensure_ascii=False))
