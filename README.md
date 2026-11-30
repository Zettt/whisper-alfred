# Whisper Alfred

## Usage

Dictate into the active app via the `whisper` keyword. Run it once to start recording and again to stop and paste the transcript.

![Whisper Alfred recording window with Stop and Cancel buttons](images/hud.png)

* <kbd>↩</kbd> Stop recording and paste the transcript.
* <kbd>⎋</kbd> Cancel the recording and discard the audio.

Configure the Hotkey for faster triggering. At the recording limit, choose **Transcribe** or **Discard**. The audio stays on your Mac until you choose.

## Install from GitHub

You’ll need Alfred 6 with the Powerpack, Homebrew Python 3.12 or newer, and `ffmpeg`. Install the command-line dependencies with Homebrew.

```sh
brew install python3 ffmpeg
```

Download `Whisper Alfred.alfredworkflow` from [GitHub Releases](https://github.com/Zettt/whisper-alfred/releases) and double-click it to import. If you’re updating an existing copy, read [Upgrading from 0.8.3](#upgrading-from-083) before importing. Allow Alfred to access your microphone on first use. You can change this under **System Settings → Privacy & Security → Microphone**.

## Configure your first recording

Open **Configure Workflow** in Alfred Preferences → Workflows → Whisper Alfred.

1. Under **Transcription Provider**, choose Mistral, Groq, or ElevenLabs and paste that service’s key into **Transcription API Key**. ElevenLabs uses Scribe v3.
2. For your first recording, you can turn **Enable Cleanup** off and paste the raw transcript. To remove filler words and tidy punctuation before pasting, enable cleanup, select Mistral or Groq under **Cleanup Provider**, and enter its key under **Cleanup API Key**. If the same provider handles both stages, you can paste its key into both fields.
3. Put your cursor in a text field and try the `whisper` keyword. Confirm the provider when Whisper Alfred asks before using a new key.

See the [Mistral Console](https://admin.mistral.ai/organization/api-keys), [Groq Console](https://console.groq.com/keys), and [ElevenLabs Speech to Text setup](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/speech-to-text) for API keys.

The transcription provider receives your audio. Cleanup receives transcript text. When you switch a cloud provider, replace its key in the matching field. If transcription fails, Whisper Alfred keeps the recording. If cleanup fails, it reports the error and pastes the raw transcript.

### Local setup

Run an OpenAI-compatible transcription server, such as Whisper.cpp, and select **Local** under **Transcription Provider**. Leave the transcription key blank. The default **Local Transcribe URL** is `http://127.0.0.1:8080/v1/audio/transcriptions`.

For local cleanup, run a compatible server such as Ollama or LM Studio. Set **Cleanup Provider** to **Local** and leave the cleanup key blank. The default **Local Cleanup URL** is `http://127.0.0.1:11434/v1/chat/completions`. Edit either URL if your server uses a different address. To keep the entire workflow on your Mac, use Local for both stages or turn cleanup off.

### Other settings

The transcription and cleanup model settings are optional. The transcription override applies to Mistral, Groq, and Local. **Cleanup Prompt** lets you customize how the cleanup step edits the text. The final group of fields controls the dictation keyword, audio format, maximum recording length, and retention.

## Find and manage recordings

Search, copy, play, or delete stored entries via the `whisper history` keyword.

![Transcript history showing raw and cleaned text side by side](images/history.png)

Manage stored recordings via the `whisper prune` keyword. You can remove audio and keep the text, prune by age or count, or archive both. A full purge asks for confirmation and keeps archived entries.

![Alfred menu for pruning and archiving recordings](images/prune.png)

Use `whisper open` to open the recordings folder in Finder, or `whisper cancel` to discard an active recording.

## Upgrading from 0.8.3

Before importing the update, stop any active recording and save your Mistral and Groq API keys to a password manager. Alfred drops the old provider-specific key fields during the update. Leave **Migrate my workflow customisations** checked and paste your saved keys into **Transcription API Key** and **Cleanup API Key** as applicable.

On first use, Whisper Alfred copies and verifies existing recordings, transcripts, and archived entries. It leaves the original files in place. Check your Hotkey and provider settings after import.

## Build and test

Run `./scripts/package.sh` to build `Whisper Alfred.alfredworkflow` from the sources in `workflow/`. The script embeds the workflow instructions and reads the package version from `VERSION`.

Run `./test/test_workflow.sh` to build the archive and run the workflow and package checks. See the [release checklist](docs/0.9.0-release.md) for Alfred acceptance tests.
