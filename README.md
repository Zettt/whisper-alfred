# Whisper Alfred

## Usage

Dictate into any active app via the `whisper` keyword. Run it once to start recording and again to stop and paste the transcript.

![Whisper Alfred recording window with Stop and Cancel buttons](images/hud.png)

* <kbd>↩</kbd> Stop recording and paste the transcript.
* <kbd>⎋</kbd> Cancel the recording and discard the audio.

Configure the Hotkey for faster triggering. At the recording limit, choose **Transcribe** or **Discard**. The audio stays on your Mac until you choose.

## Install from GitHub

You’ll need Alfred 6 with the Powerpack, Homebrew Python 3.12 or newer, and `ffmpeg`. Install the command-line dependencies with Homebrew.

```sh
brew install python3 ffmpeg
```

Download `Whisper Alfred.alfredworkflow` from [GitHub Releases](https://github.com/Zettt/whisper-alfred/releases) and double-click it to import. Allow Alfred to access your microphone on first use. You can change this under **System Settings → Privacy & Security → Microphone**.

Docker is optional. You can use cloud providers or connect to your own OpenAI-compatible server.

## Configure your first recording

Open **Configure Workflow** in Alfred Preferences → Workflows → Whisper Alfred.

Groq is the default for transcription and cleanup.

1. Under **Transcription Provider**, choose Mistral, Groq, or ElevenLabs and paste that service’s key into **Transcription API Key**. ElevenLabs uses Scribe v3.
2. For your first recording, you can turn **Enable Cleanup** off. This will paste the raw transcript. To remove filler words and tidy punctuation before pasting, enable cleanup, select one of the cleanup providers under **Cleanup Provider**, and enter its key under **Cleanup API Key**. If you use the same provider for both stages, paste the same key in both fields.
3. Put your cursor in a text field and try the `whisper` keyword. The first time you use a cloud API key, Whisper Alfred asks you to confirm which provider it belongs to. Click **Use Key** to continue.

See the [Mistral Console](https://admin.mistral.ai/organization/api-keys), [Groq Console](https://console.groq.com/keys), and [ElevenLabs Speech to Text setup](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/speech-to-text) for API keys.

The transcription provider receives your audio. Cleanup receives transcript text. When you switch a cloud provider, replace its key in the matching field. If transcription fails, Whisper Alfred keeps the audio without pasting. If cleanup fails, it reports the error and pastes the raw transcript. Open `whisper history` to play the saved recording or copy any transcript that was produced.

### Local setup

Whisper Alfred supports custom OpenAI-compatible transcription and cleanup endpoints. Choose **Local** for the step you want to configure, then enter your server’s address in **Local Transcribe URL** or **Local Cleanup URL**.

For an optional setup on Apple Silicon, the repository includes a Docker launcher that runs Parakeet Ultra for transcription and can run Gemma 4 E2B through Ollama for cleanup. [Optional Docker setup](local-ai/)

### Other settings

The transcription and cleanup model settings are optional. The transcription override applies to Mistral, Groq, and Local. Edit **Cleanup Prompt** to customize the instructions used for cleanup. The final group of fields controls the dictation keyword, audio format, maximum recording length, and retention.

## Find and manage recordings

Search, copy, play, or delete stored entries via the `whisper history` keyword.

![Transcript history showing raw and cleaned text side by side](images/history.png)

Manage stored recordings via the `whisper prune` keyword. You can delete audio files and keep their transcripts, remove older entries by age or count, or move recordings and transcripts to the archive. A full purge asks for confirmation, then deletes both audio and transcripts for completed, unarchived entries. It keeps both audio and transcripts in the archive and leaves in-progress recordings alone.

![Alfred menu for pruning and archiving recordings](images/prune.png)

Use `whisper open` to open the recordings folder in Finder, or `whisper cancel` to discard an active recording.

## Build and test

Run `./scripts/package.sh` to build `Whisper Alfred.alfredworkflow` from the sources in `workflow/`. The script embeds the workflow instructions and reads the package version from `VERSION`.

Run `./test/test_workflow.sh` to build the archive and run the workflow and package checks. See the [release checklist](docs/0.9.0-release.md) for Alfred acceptance tests.
