## Setup

The workflow needs Homebrew Python 3.12 or newer and uses `ffmpeg` to record audio. For Gallery installs, use [Alfred’s dependency manager](https://www.alfredapp.com/help/kb/dependencies/). For standalone installs, see the [GitHub setup instructions](https://github.com/Zettt/whisper-alfred#setup).

Before updating an existing installation, copy the Mistral and Groq keys you use to a password manager. Alfred does not carry removed key fields into the new configuration. After importing the update, paste each key into the matching **Transcription API Key** or **Cleanup API Key** field. If the same provider handles both steps, paste its key into both fields.

In **Configure Workflow**, choose a transcription provider and enter its key. For ElevenLabs, this is the only ElevenLabs setup required. Whisper Alfred uses Scribe v3 automatically. Choose a cleanup provider and enter its key, or turn **Enable Cleanup** off. Replace a stage's key when changing that stage to a different cloud provider. Before sending audio or text with a key for a new provider, Whisper Alfred asks you to confirm the provider and stage.

Each provider dropdown selects the hosted endpoint automatically. The **Local Transcribe URL** is used only for Local transcription. The **Local Cleanup URL** is used only for Local cleanup. Edit either address only when your local server uses a different endpoint.

To keep both steps on your Mac, select **Local** for transcription and run a local OpenAI-compatible transcription server, such as `whisper-server`. Turn off cleanup or set its provider to **Local** and run a local LLM server, such as Ollama or LM Studio. Selecting **Local** for transcription alone still allows a configured cloud cleanup provider to receive your transcript.

Ensure Alfred has microphone access under **System Settings → Privacy & Security → Microphone**. macOS will also prompt for Microphone permissions on first run.

## Usage

Dictate text into any active application via the `whisper` keyword. Trigger once to start recording, and trigger again to stop, transcribe, clean up, and paste into the frontmost application.

![Recording status HUD](images/hud.png)

Configure the Hotkey for faster triggering. While recording, the status HUD shows progress and lets you stop or cancel:

* <kbd>↩</kbd> Stop recording, transcribe, and paste.
* <kbd>⎋</kbd> Cancel recording and discard audio.

If the recording reaches the configured time limit, choose **Transcribe** or **Discard** in the HUD. Audio is kept on your Mac until you choose.

Alternatively, browse past transcripts via the `whisper history` keyword.

![Transcript history browser](images/history.png)

Manage stored recordings via the `whisper cancel`, `whisper open`, and `whisper prune` keywords.
Audio-only removal keeps transcript text. A full purge asks for confirmation and leaves archived entries alone.

![Pruning stored recordings](images/prune.png)

Customize providers, API keys, local URLs, keyword prefix, audio format, and retention limits in the Workflow’s Configuration.
