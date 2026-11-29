# Whisper Alfred 🎙️

## Setup

For a standalone install, use Homebrew to install Python 3.12 or newer and `ffmpeg`:

```bash
brew install python3 ffmpeg
```

Double-click `Whisper Alfred.alfredworkflow` in Finder (built at the repository root via `./scripts/package.sh` or downloaded from GitHub Releases) to import or update the workflow in Alfred.

*Note: macOS will prompt for Microphone permissions on first run. Ensure Alfred has microphone access under System Settings → Privacy & Security → Microphone.*

## Usage

Dictate text into any active application via the `whisper` keyword or by configuring the Hotkey.

Press once to start recording, and press again (or click **Stop** / press <kbd>↩︎</kbd> on the status HUD) to stop, transcribe, clean up, and paste the output into your frontmost application.

At the recording limit, capture stops and the HUD offers **Transcribe** or **Discard**. Nothing is sent for transcription until you choose. A limit of `0` disables the cutoff.

![Dictating text with Whisper Alfred](images/usage.png)

Available keywords:

- `whisper`: Start or stop dictation recording manually.
- `whisper cancel`: Abort an active dictation recording and delete partial audio.
- `whisper history`: Open the Transcript History window (`history.alfredui`) to search transcripts, inspect polished and raw text, play back audio, copy text, and delete entries.
- `whisper open`: Open the workflow’s recordings directory in Finder.
- `whisper prune`: Open an interactive Script Filter showing recording counts, storage usage, and prune actions (`auto`, `recordings`, `keep N`, `archive`, `force`, or `<N>` days).

Audio-only pruning preserves transcript text. A full purge needs confirmation and leaves archived recordings alone.

### Features

- ⚡ **Hotkey Toggle:** Press once to start recording, press again to transcribe and paste into your frontmost app.
- 🪟 **Floating Status HUD:** Borderless Alfred UI window (`hud.alfredui`) displaying live recording duration, pipeline stage (`Recording...`, `Transcribing...`, `Polishing...`), Stop (<kbd>↩︎</kbd>), and Cancel (<kbd>⎋</kbd>) buttons. Drag the HUD to any screen position (such as top-center under the notch); Alfred saves that position for subsequent recordings.
- 📜 **Transcript History Browser:** Searchable Alfred UI browser (`history.alfredui`) with side-by-side polished and raw transcripts, audio playback, clipboard copy, and entry deletion.
- 🌐 **Multi-Provider Support:** Switch between Mistral AI, Groq Cloud, and offline Local AI for both transcription and cleanup.
- ✨ **LLM Text Cleanup:** Fixes grammar, removes filler words (*um, uh*), and cleans punctuation before pasting.
- 🔒 **Offline Local Mode:** Run speech recognition locally on Apple Silicon Metal GPU.
- 🧹 **Configurable Retention:** Prunes recordings older than `RETENTION_DAYS` (default: 30 days) and optionally caps stored recordings via `MAX_RECORDINGS`.

## Cloud Setup (Mistral AI & Groq Cloud)

Cloud providers offer fast setup and high accuracy:

- **Mistral AI:** Recommended for EU data residency (`voxtral-mini-latest` for transcription, `mistral-small-latest` for cleanup). Get key at [Mistral Console](https://admin.mistral.ai/organization/api-keys).
- **Groq Cloud:** Recommended for maximum speed and generous free tier (`whisper-large-v3-turbo` for transcription, `llama-3.1-8b-instant` for cleanup). Get key at [Groq Console](https://console.groq.com/keys).

The transcription provider receives audio; the cleanup provider receives text. Both default to Mistral. If transcription fails, the workflow keeps the audio and pastes nothing. If cleanup fails, it notifies you and pastes the raw transcript.

## Local Setup (Offline Mode)

To keep the entire workflow local, choose **Local** for transcription and choose **Local** for cleanup or turn cleanup off. Selecting Local transcription alone does not change the cleanup provider. Run a compatible transcription server, such as:

| Engine | Best For | Setup | Binary / Command |
| --- | --- | --- | --- |
| **Whisper.cpp** | High accuracy (German/English), proper punctuation | Homebrew | `whisper-server -m ~/.models/ggml-base.bin --port 8080` |
| **Faster-Whisper** | Python CTranslate2 engine | `pip install faster-whisper-server` | `faster-whisper-server --port 8080 --model base` |
| **NVIDIA Parakeet** | Ultra-fast inference & low RAM on Apple Silicon | `pip install sherpa-onnx` | `sherpa-onnx-offline-http-server --port=8080` |

## Workflow Configuration

Set provider keys, endpoints, models, and retention settings in the Workflow’s Configuration:

| Environment Variable | Default Value | Description |
| --- | --- | --- |
| **`WHISPER_KEYWORD`** | `whisper` | Keyword prefix for all dictation and management commands. |
| **`TRANSCRIPTION_PROVIDER`** | `mistral` | Transcription backend (`mistral`, `groq`, or `local`). |
| **`TRANSCRIPTION_MODEL`** | *(provider default)* | Override default transcription model string. |
| **`PARAKEET_ENDPOINT`** | `http://127.0.0.1:8080/v1/audio/transcriptions` | Endpoint URL for local server transcription. |
| **`MISTRAL_API_KEY`** | *(empty)* | API Key for Mistral AI backend. |
| **`GROQ_API_KEY`** | *(empty)* | API Key for Groq Cloud backend. |
| **`ENABLE_CLEANUP`** | `true` | Run LLM post-processing to fix grammar and remove filler words. |
| **`CLEANUP_PROVIDER`** | `mistral` | LLM cleanup backend (`mistral`, `groq`, or `local`). |
| **`CLEANUP_MODEL`** | *(provider default)* | Override default LLM text cleanup model string. |
| **`CLEANUP_SYSTEM_PROMPT`** | *(default prompt)* | Optional custom system prompt overriding default cleanup rules. |
| **`LOCAL_CLEANUP_ENDPOINT`** | `http://127.0.0.1:11434/v1/chat/completions` | Endpoint URL for local LLM cleanup (Ollama / LM Studio). |
| **`AUDIO_FORMAT`** | `m4a` | Audio recording container format (`m4a` or `wav`). |
| **`MAX_RECORDING_DURATION`** | `600` | Maximum recording length in seconds (`0` disables limit). |
| **`RETENTION_DAYS`** | `30` | Days to keep local audio recordings and metadata sidecars before auto-pruning. |
| **`MAX_RECORDINGS`** | `0` | Maximum number of recent recordings to retain on disk (`0` disables cap). |

## Development & Packaging

All unpacked workflow source files live in `workflow/` and the workflow version is centralized in `VERSION`:

- `workflow/`: Unpacked Alfred workflow payload, including the Python runtime and Alfred UI definitions.
- `VERSION`: Single source of truth for the workflow version.
- `scripts/package.sh`: Embeds `VERSION` and the workflow README, validates configuration, and outputs `Whisper Alfred.alfredworkflow` at the repository root.
- `test/test_runtime.py`: Workflow entry-point and archive verification suite.

Package the workflow using the current `VERSION` or bump to a new version:

```bash
./scripts/package.sh        # Builds ./Whisper Alfred.alfredworkflow from workflow/
./scripts/package.sh 0.9.0 # Run only after the release candidate passes clean-install and upgrade checks
```

Double-click `Whisper Alfred.alfredworkflow` in Finder to import or update your local Alfred installation.

Run the verification suite:

```bash
./test/test_workflow.sh
```

## Technical & Audio Recording Details

The workflow uses `ffmpeg` to record 16 kHz mono audio in M4A (AAC) or WAV (PCM). A Python worker owns each capture. Audio and transcript data are managed together in a folder per recording.

### Upgrading from 0.8.3

Stop any active recording before importing the new workflow. On first use, the workflow copies and verifies old recordings, transcripts, and archived items. It leaves the original files in place; 0.9.0 maintenance does not touch those flat files. Check your Hotkey and Workflow’s Configuration after import.
