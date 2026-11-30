## Setup

Run `whisper` once to start a recording. macOS should then ask for microphone access. If you don’t see the prompt, check **System Settings → Privacy & Security → Microphone** and enable Alfred if it’s listed.

## Usage

Dictate into the active app via the `whisper` keyword. Run it once to start recording and again to stop and paste the transcript. You can also stop or cancel from the Alfred recording window using the shortcuts below.

![Whisper Alfred recording window with Stop and Cancel buttons](images/hud.png)

* <kbd>↩</kbd> Stop recording and paste the transcript.
* <kbd>⎋</kbd> Cancel the recording and discard the audio.

Configure the Hotkey for faster triggering. If you reach the recording limit, choose **Transcribe** or **Discard**.

### Supported providers

Choose a provider for each step in the Workflow’s Configuration.

Groq is the default for both steps. A Groq API key can be used in both fields.

- **Transcription** sends your recording to Mistral, Groq, ElevenLabs (Scribe v3), or a local server.
- **Cleanup** is optional and sends the transcript text to Mistral, Groq, or a local server.

On Apple Silicon, the Docker setup runs Parakeet Ultra for Local transcription. Leave **Transcription Model** empty. For optional Local cleanup, enter `gemma4:e2b` in **Cleanup Model** or use the model printed by the launcher. [Local setup instructions](https://github.com/Zettt/whisper-alfred#local-setup)

### Recordings and history

Search saved transcripts via the `whisper history` keyword. Copy the raw or cleaned text, play the recording, or delete the entry.

![Transcript history showing raw and cleaned text side by side](images/history.png)

Manage stored recordings via the `whisper prune` keyword. Choose **Delete Audio Files Only** to keep the transcripts. A full purge asks for confirmation and leaves archived recordings in place.

![Alfred menu for pruning and archiving recordings](images/prune.png)

Open the recordings folder in Finder via the `whisper open` keyword.
