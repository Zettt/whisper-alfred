## Setup

Run `whisper` once to start a recording. macOS should then ask for microphone access. If you don’t see the prompt, check **System Settings → Privacy & Security → Microphone** and enable Alfred if it’s listed.

## Usage

Start dictating into any active app with the `whisper` keyword or your configured Hotkey. Use the same trigger again to stop and paste the transcript. You can also stop or cancel from the Alfred recording window using the shortcuts below.

![Whisper Alfred recording window with Stop and Cancel buttons](images/hud.png)

* <kbd>↩</kbd> Stop recording and paste the transcript.
* <kbd>⎋</kbd> Cancel the recording and discard the audio.

If you reach the recording limit, choose **Transcribe** or **Discard**.

### Supported providers

Whisper Alfred transcribes your recording and can clean up the transcript before pasting it. Both steps use Groq by default. To use Groq for both, enter the same API key in the two key fields. You can choose a different provider for each step in **Configure Workflow**.

- **Transcription** sends your recording to Mistral, Groq, ElevenLabs (Scribe v3), or a local server.
- **Cleanup** is optional and sends the transcript text to Mistral, Groq, or a local server.

### Dictate offline

On Apple Silicon, you can run transcription and cleanup on your Mac with the Docker setup from the Whisper Alfred GitHub repository. It includes a script to start and stop Parakeet Ultra for transcription and Ollama for optional cleanup. Docker is optional. You can use cloud providers or connect to your own OpenAI-compatible server. [Optional Docker setup](https://github.com/Zettt/whisper-alfred#local-setup)

In **Configure Workflow**, set **Transcription Provider** to **Local** and leave **Transcription Model** empty. For local cleanup, select **Local** under **Cleanup Provider** and enter the model printed by the script in **Cleanup Model**. The default is `gemma4:e2b`. For transcription alone, turn off **Enable Cleanup**.

### Recordings and history

Search saved transcripts via the `whisper history` keyword. Copy the raw or cleaned text, play the recording, or delete the entry.

![Transcript history showing raw and cleaned text side by side](images/history.png)

Manage stored recordings via the `whisper prune` keyword. Choose **Delete Audio Files Only** to keep the transcripts. **Purge All Recordings and Transcripts** asks for confirmation before deleting saved audio and transcripts from your recordings folder. It skips archived items and recordings in progress.

![Alfred menu for pruning and archiving recordings](images/prune.png)

Open the recordings folder in Finder via the `whisper open` keyword.
