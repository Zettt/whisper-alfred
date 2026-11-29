"""Entry points used by Alfred workflow objects and Alfred UI callbacks."""

import os
import subprocess
import sys
import time

import library
import maintenance
import recording

FINISH = {"pulse": {"interval": 0}, "finish": {}}


def hud(action="pulse"):
    action = action.lower()
    query = os.environ.get("RECORDING_QUERY", "")
    if not query.startswith("HUD:"):
        return FINISH
    entry = library.entry_for(query.removeprefix("HUD:"))
    state = library.state(entry)
    phase = state.get("phase")
    if action != "pulse":
        expected = {"stop": "recording", "cancel": "recording",
                    "transcribe": "limit", "discard": "limit"}.get(action)
        if not expected or phase != expected:
            return {}
        if action in {"cancel", "discard"}:
            recording.control(action, entry.name)
            return FINISH if library.state(entry).get("phase") == "discarded" else {}
        subprocess.Popen(
            [recording.OSASCRIPT, "-e", ('on run argv\n'
             'tell application id "com.runningwithcrayons.Alfred" to run trigger "toggle_dictation" '
             'in workflow "com.zettt.whisper-alfred" with argument (item 1 of argv)\nend run'),
             f"{action}:{entry.name}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
        )
        return {}
    if phase == "failed":
        recording.notify(state.get("error") or "The recording worker stopped unexpectedly.")
        return FINISH
    if not phase or phase in {"ready", "done", "discarded"}:
        return FINISH
    if not library.worker_alive(entry):
        recording.notify("The recording worker stopped unexpectedly. Any remaining audio was kept.")
        return FINISH
    elapsed = max(0, int(time.time() - state["started"]))
    labels = {
        "recording": ("Recording...", f"{elapsed // 60:02}:{elapsed % 60:02}", "systemRedColor"),
        "stopping": ("Finishing recording...", "", "systemOrangeColor"),
        "limit": ("Recording limit reached", "Choose what to do with the audio", "systemOrangeColor"),
        "transcribing": ("Transcribing...", "Processing audio", "systemOrangeColor"),
        "polishing": ("Polishing...", "Cleaning text", "systemPurpleColor"),
    }
    label, detail, color = labels.get(phase, labels["stopping"])
    return {"update": {"ids": {
        "statusLabel": {"text": label},
        "timerLabel": {"text": detail},
        "statusIcon": {"contenttintcolour": color},
        "stopBtn": {"enabled": phase in {"recording", "limit"}, "text": "Transcribe" if phase == "limit" else "Stop"},
        "cancelBtn": {"enabled": phase in {"recording", "limit"}, "text": "Discard" if phase == "limit" else "Cancel"},
    }}}


def workflow_result(kind, value=""):
    maintenance.emit({"alfredworkflow": {"arg": value, "variables": {"WHISPER_RESULT": kind}}})


def main(command, *args):
    if command == "worker":
        recording.worker(*args)
        return
    if command == "hud":
        maintenance.emit(hud(*args))
        return
    library.transfer()
    if command == "toggle":
        value = args[0] if args else ""
        action, _, target = value.partition(":")
        if action in {"stop", "transcribe"} and target:
            outcome = recording.control(action, target)
        else:
            outcome = recording.control("toggle")
        kind, text = outcome
        workflow_result(kind, text)
    elif command == "cancel":
        recording.control("cancel")
    elif command == "history":
        maintenance.emit(maintenance.history(*args))
    elif command == "open":
        library.RECORDINGS.mkdir(parents=True, exist_ok=True)
        subprocess.run(["/usr/bin/open", str(library.RECORDINGS)], check=True)
    elif command == "prune-menu":
        maintenance.emit(maintenance.prune_menu(*args))
    elif command == "prune":
        maintenance.prune(*args)


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    try:
        main(command, *arguments)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        message = str(error)
        if command == "toggle":
            workflow_result("error", message)
        elif command == "prune-menu":
            maintenance.emit({"items": [{"title": message, "valid": False}]})
        elif command in {"history", "hud"}:
            recording.notify(message)
            maintenance.emit({})
        else:
            recording.notify(message)
