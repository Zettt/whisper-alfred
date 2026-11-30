"""Own one ffmpeg child and handle Alfred's capture commands."""

import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

import library
import providers

OSASCRIPT = os.environ.get("WHISPER_OSASCRIPT") or "/usr/bin/osascript"


def ffmpeg_path():
    override = os.environ.get("FFMPEG_BIN")
    locations = ["/opt/homebrew/bin", "/usr/local/bin"]
    if platform.machine() != "arm64":
        locations.reverse()
    path = override or shutil.which("ffmpeg", path=os.pathsep.join(locations))
    if not path or not os.access(path, os.X_OK):
        raise ValueError("ffmpeg is required for recording. See the Whisper Alfred workflow README in Alfred.")
    return path


def active_id():
    return library.read_json(library.ACTIVE)


def clear_active(entry):
    if active_id() == entry.name:
        library.ACTIVE.unlink(missing_ok=True)


def wait_for(entry, phases, timeout):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        status = library.state(entry)
        if status["phase"] in phases:
            return status
        if not library.protected(entry):
            status = library.state(entry)
            if status.get("phase") in phases:
                return status
            break
        time.sleep(0.05)
    raise ValueError("The recording worker did not finish. Any remaining audio was kept.")


def control(action, target=""):
    observed = active_id()
    if target:
        entry = library.entry_for(target)
    elif observed:
        entry = library.entry_for(observed)
    else:
        entry = None
    with library.library_lock():
        if entry is None:
            if action != "toggle" or active_id() is not None:
                return "noop", ""
            ffmpeg = ffmpeg_path()
            entry = library.entry_for(uuid4().hex)
            entry.mkdir(parents=True)
            library.update(entry, phase="starting", started=time.time())
            library.write_json(library.ACTIVE, entry.name)
            try:
                subprocess.Popen(
                    [sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("alfred.py")),
                     "worker", entry.name, ffmpeg],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, start_new_session=True,
                )
            except OSError:
                clear_active(entry)
                library.update(entry, phase="failed", error="Could not start the recording worker.")
                raise
            start = True
        else:
            start = False
            status = library.state(entry)
            phase = status.get("phase")
            if active_id() != entry.name:
                return "noop", ""
            if phase == "failed":
                clear_active(entry)
                raise ValueError(status.get("error") or "The recording worker stopped unexpectedly.")
            if not library.protected(entry):
                clear_active(entry)
                library.update(entry, phase="failed")
                raise ValueError("The recording worker stopped unexpectedly. Any remaining audio was kept.")
            if phase == "limit" and not library.worker_alive(entry):
                clear_active(entry)
                library.update(entry, phase="failed")
                raise ValueError("The recording worker stopped unexpectedly. The audio was kept.")
            if action == "toggle":
                action = "stop" if phase == "recording" else "noop"
            if phase == "limit" and action == "cancel" and not target:
                raise ValueError("Recording limit reached. Choose Discard in the recording HUD.")
            if not ((phase == "recording" and action in {"stop", "cancel"}) or
                    (phase == "limit" and action in {"transcribe", "discard"})):
                return "noop", ""
            library.update(entry, phase="stopping", action=action)
    if start:
        result = wait_for(entry, {"recording", "stopping", "limit", "transcribing", "polishing",
                                  "ready", "done", "discarded", "failed"}, 80)
        if result["phase"] == "failed":
            raise ValueError(result["error"])
        return ("start", f"HUD:{entry.name}") if result["phase"] in {"recording", "limit"} else ("noop", "")
    result = wait_for(entry, {"ready", "failed", "discarded"}, 190)
    if result["phase"] == "failed":
        raise ValueError(result["error"])
    if result["phase"] == "ready":
        with library.library_lock():
            stored = library.transcript(entry)
            library.update(entry, phase="done")
        if result.get("warning"):
            notify(result["warning"])
        text = stored.get("cleanup", {}).get("polished_text") or stored["transcription"]["raw_text"]
        return "paste", text
    return "noop", ""


def notify(message):
    try:
        subprocess.run(
            [OSASCRIPT, "-e", ('on run argv\n'
             'display notification (item 1 of argv) with title "Whisper Alfred"\nend run'), message],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def finish_capture(child):
    if child.poll() is None:
        child.send_signal(signal.SIGINT)
    try:
        return child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        raise ValueError("ffmpeg did not finalize the recording. Any remaining audio was kept.") from None


def drain(pipe, first_packet):
    for line in pipe:
        if not line.startswith(b"#"):
            first_packet.set()


def capture_error(entry, fallback):
    with library.cache_file(entry, "ffmpeg.log").open("rb") as log:
        details = log.readline(1024).decode(errors="replace").strip()
    return ValueError(f"ffmpeg: {details}" if details else fallback)


def capture(entry, ffmpeg, lease):
    format_name = os.environ.get("AUDIO_FORMAT", "m4a").lower()
    if format_name not in {"m4a", "wav"}:
        raise ValueError("Choose M4A or WAV in the Workflow’s Configuration.")
    maximum = int(os.environ.get("MAX_RECORDING_DURATION") or "600")
    if maximum < 0:
        raise ValueError("Maximum recording duration must be zero or greater.")
    audio = entry / f"audio.{format_name}"
    codec = ["-c:a", "pcm_s16le"] if format_name == "wav" else ["-c:a", "aac", "-b:a", "64k"]
    muxer = "wav" if format_name == "wav" else "ipod"
    # If the supervisor dies, FFmpeg's second output loses its reader and the tee aborts.
    outputs = f"[f={muxer}]{audio.name}|[f=framecrc:flush_packets=1:onfail=abort]pipe:1"
    arguments = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                 "-f", "avfoundation", "-i", ":default",
                 "-map", "0:a:0", "-ar", "16000", "-ac", "1", *codec, "-f", "tee", outputs]
    with library.cache_file(entry, "ffmpeg.log").open("wb") as log:
        child = subprocess.Popen(arguments, cwd=entry, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=log, pass_fds=(lease.fileno(),))
    assert child.stdout is not None
    first_packet = Event()
    reader = Thread(target=drain, args=(child.stdout, first_packet), daemon=True)
    reader.start()
    try:
        startup_deadline = time.monotonic() + 75
        while not first_packet.wait(0.05):
            if child.poll() is not None:
                raise capture_error(entry, "ffmpeg exited before producing audio.")
            if time.monotonic() >= startup_deadline:
                raise ValueError("No microphone audio received. Check Alfred’s microphone access and your input device.")
        deadline = time.monotonic() + maximum if maximum else float("inf")
        with library.library_lock():
            library.update(entry, phase="recording", started=time.time())
        while True:
            with library.library_lock():
                action = library.state(entry).get("action")
                at_limit = time.monotonic() >= deadline
                exited = child.poll() is not None
                if not action and at_limit and not exited:
                    library.update(entry, phase="stopping")
            if action:
                status = finish_capture(child)
                if action == "cancel":
                    return action, audio
                break
            if exited and not at_limit:
                raise capture_error(entry, "ffmpeg stopped before the recording finished.")
            if at_limit:
                status = finish_capture(child)
                break
            time.sleep(0.05)
        if status not in (0, 255, -signal.SIGINT) or not audio.is_file() or audio.stat().st_size <= 44:
            raise ValueError("ffmpeg did not produce usable audio. Any remaining audio was kept.")
        if not action:
            with library.library_lock():
                library.update(entry, phase="limit")
            while not (action := library.state(entry).get("action")):
                time.sleep(0.1)
        return action, audio
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        reader.join()
        child.stdout.close()


def worker(recording_id, ffmpeg):
    entry = library.entry_for(recording_id)
    with library.locked(library.cache_file(entry, "worker.lock")) as lease:
        try:
            action, audio = capture(entry, ffmpeg, lease)
            if action in {"cancel", "discard"}:
                with library.library_lock():
                    shutil.rmtree(entry)
                    library.update(entry, phase="discarded")
                return
            with library.library_lock():
                library.update(entry, phase="transcribing")
                clear_active(entry)
            data = {"timestamp": library.timestamp(library.state(entry)["started"]),
                    "transcription": providers.transcribe(audio), "cleanup": {"enabled": False}}
            library.write_json(entry / "transcript.json", data)
            warning = ""
            if os.environ.get("ENABLE_CLEANUP", "true").lower() in {"true", "1"}:
                library.update(entry, phase="polishing")
                try:
                    data["cleanup"] = providers.polish(data["transcription"]["raw_text"])
                    library.write_json(entry / "transcript.json", data)
                except (providers.ProviderError, OSError) as error:
                    warning = f"Cleanup failed. Pasting the raw transcript. {error}"
            library.update(entry, phase="ready", finished=time.time(), warning=warning)
        except (OSError, ValueError, providers.ProviderError) as error:
            library.update(entry, phase="failed", error=str(error))
        finally:
            with library.library_lock():
                clear_active(entry)
