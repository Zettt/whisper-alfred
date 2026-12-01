# Optional local AI with Docker

Use this add-on to run Parakeet Ultra for transcription and Ollama for cleanup on the same Mac as Alfred. Docker is optional for Whisper Alfred. You can use cloud providers or connect to your own OpenAI-compatible server.

## Requirements

- macOS on Apple Silicon
- Docker Desktop or another Docker engine running locally
- Python 3.12 or newer
- Alfred and Whisper Alfred

## Start the services

Download the source ZIP that matches your Alfred workflow from the [GitHub releases page](https://github.com/Zettt/whisper-alfred/releases). Extract it, open Terminal in the extracted folder, and run this command.

```bash
./local-ai/local-ai.sh
```

The launcher starts Parakeet Ultra and Ollama, downloads the selected models on first use, waits for both inference services, and prints the Alfred settings to use. These are the default settings.

- Transcription URL: `http://127.0.0.1:8080/v1/audio/transcriptions`
- Cleanup URL: `http://127.0.0.1:11434/v1/chat/completions`
- Cleanup model: `gemma4:e2b`

Both services use CPU inside Docker. If Ollama’s model runner is killed during startup, check the Docker engine’s available memory and retry with more memory available.

In Alfred Preferences, set **Transcription Provider** to **Local** and leave **Transcription Model** empty. For cleanup, select **Local** under **Cleanup Provider**, check **Enable Cleanup**, and set **Cleanup Model** to the model printed by the launcher. **Local Transcribe URL** and **Local Cleanup URL** default to the URLs above.

Use this command to select Qwen 3.5 4B for cleanup.

```bash
CLEANUP_MODEL=qwen3.5:4b ./local-ai/local-ai.sh
```

Set **Cleanup Model** in Alfred to `qwen3.5:4b` for that run.

## Run one service

```bash
./local-ai/local-ai.sh start transcription
./local-ai/local-ai.sh start cleanup
./local-ai/local-ai.sh stop cleanup
```

`start transcription` starts Parakeet Ultra on its own. If Ollama is already running, `stop cleanup` frees its memory while Parakeet stays available. Turn off **Enable Cleanup** in Alfred for transcription-only use. `start cleanup` starts Ollama and sends a sample cleanup request to load and check the selected model. A request can incur that load time again after Ollama unloads the model.

## Update and stop

```bash
./local-ai/local-ai.sh update
./local-ai/local-ai.sh stop
```

Update refreshes the declared service images and selected model, then waits for readiness. Stop keeps the downloaded model files for the next launch. Add `transcription` or `cleanup` after `update` or `stop` to target that service. With no selector, both services are targeted.

## Model storage

The launcher bind-mounts model data to `~/Library/Application Support/Whisper Alfred/Local AI/` and prints the full paths at startup.

- `parakeet-ultra/` contains transcription weights.
- `ollama/` contains cleanup models.

Use Finder’s Get Info to check the folder sizes. Ollama may share model blobs, so the Ollama folder gives total disk use. The update command prints each installed model’s reported size. Set `LOCAL_AI_MODEL_ROOT` to an absolute path to use another folder with the same layout.

## Release checks

Start the default stack and run the Qwen launch command above to download the second cleanup model. Run the integration tests with both services running and `ffmpeg` on your path.

```bash
LOCAL_AI_INTEGRATION=1 uv run --no-project python -m unittest discover -s test -p test_local_ai.py
```

The tests check speech transcription in M4A and WAV and run both cleanup models on the same English and German samples. If you changed `LOCAL_AI_MODEL_ROOT`, pass the same value to the tests so they can find the downloaded speech sample. Then use Alfred’s microphone-to-paste flow once to verify the installed workflow.

If a service is stopped, Alfred reports the provider error. A cleanup failure preserves and pastes the raw transcript. A transcription failure preserves the audio recording.
