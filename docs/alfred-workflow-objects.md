# Alfred 6 Workflow Building Blocks Reference

## Workflow Objects Topology

1. The Hotkey, `whisper` keyword, and `toggle_dictation` External Trigger call the same Python entry point. It returns an Alfred workflow result with an argument and a `WHISPER_RESULT` variable. Alfred routes `start` to the HUD, `paste` to Copy to Clipboard and retention, `error` to a notification, and ignores `noop`.
2. The HUD receives the recording ID as a launch argument. Its pulse reads capture and processing state for that recording. Stop and Transcribe send an explicit ID to `toggle_dictation`; Cancel and Discard target the same recording without using the paste path.
3. The Python worker supervises one `ffmpeg` child. It processes only finalized audio. Transcription writes raw text under the recording ID before optional cleanup can add polished text. The recording and metadata live in one directory; transient process state lives in the workflow cache.
4. The `whisper cancel` keyword cancels capture. The `whisper open` keyword opens the recording directory in Finder. `whisper prune` passes the selected action to the Python maintenance command. Full purge requires confirmation; archive and in-flight entries are excluded from automatic retention.
5. The `whisper history` keyword opens Alfred UI. On launch or refresh, Python provides rows for active and archived entries. Copy uses the selected row, and playback and deletion pass its ID to Python. History does not require `ffmpeg`.

## Workflow Configuration Variables

| Variable | Default Value | Description |
| --- | --- | --- |
| `TRANSCRIPTION_PROVIDER` | `mistral` | Transcription backend (`mistral`, `groq`, or `local`) |
| `TRANSCRIPTION_MODEL` | *(empty)* | Optional transcription model override |
| `PARAKEET_ENDPOINT` | `http://127.0.0.1:8080/v1/audio/transcriptions` | Local transcription endpoint URL |
| `MISTRAL_API_KEY` | *(empty)* | Secret key for Mistral AI (`variablesdontexport`) |
| `GROQ_API_KEY` | *(empty)* | Secret key for Groq Cloud (`variablesdontexport`) |
| `ENABLE_CLEANUP` | `true` | Enable LLM text cleanup (`true`/`false`) |
| `CLEANUP_PROVIDER` | `mistral` | Cleanup backend (`mistral`, `groq`, or `local`) |
| `CLEANUP_MODEL` | *(empty)* | Optional cleanup model override |
| `CLEANUP_SYSTEM_PROMPT` | *(empty)* | Optional custom system prompt override |
| `LOCAL_CLEANUP_ENDPOINT` | `http://127.0.0.1:11434/v1/chat/completions` | Local LLM cleanup endpoint URL |
| `AUDIO_FORMAT` | `m4a` | Audio container format (`m4a` or `wav`) |
| `MAX_RECORDING_DURATION` | `600` | Maximum recording length in seconds (`0` disables limit) |
| `RETENTION_DAYS` | `30` | Retention period in days for completed recording entries |
| `MAX_RECORDINGS` | `0` | Maximum recent recordings to retain (`0` disables cap) |
