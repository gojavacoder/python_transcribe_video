# Video Transcript & Context-Aware Comment Generator

A **fully local** pipeline that converts a video file into a structured transcript and generates context-aware comments in multiple tones — all without any API keys or internet connection.

---

## Architecture Overview

```
┌──────────────┐      ┌──────────┐      ┌─────────────┐      ┌──────────┐
│  Video File  │─────▶│  FFmpeg  │─────▶│   Whisper   │─────▶│  Ollama  │
│  (input/)    │      │  Audio   │      │  Transcribe │      │ Comments │
└──────────────┘      │ Extract  │      └──────┬──────┘      └────┬─────┘
                      └──────────┘             │                  │
                                               ▼                  ▼
                                        ┌─────────────────────────────┐
                                        │       output/ folder        │
                                        │  • transcript.json / .txt   │
                                        │  • comments.json   / .txt   │
                                        └─────────────────────────────┘
```

---

## How It Works — Step by Step

### Step 1: Video Discovery

The script scans the `input/` directory for the first file matching a known video extension (`.mp4`, `.mkv`, `.avi`, `.mov`, `.webm`, `.flv`, `.wmv`). Files are checked alphabetically; the first match is used.

> **Function:** `find_video_file()`

### Step 2: Audio Extraction (FFmpeg)

FFmpeg strips the audio track from the video and re-encodes it to a format optimised for speech recognition:

| Parameter     | Value       | Why                                           |
|---------------|-------------|-----------------------------------------------|
| Codec         | PCM 16-bit  | Lossless, what Whisper expects                |
| Sample rate   | 16 kHz      | Whisper's native sample rate                  |
| Channels      | 1 (mono)    | Speech doesn't need stereo                    |
| Format        | WAV         | Uncompressed, fast to decode                  |

The temporary WAV file is written to `output/extracted_audio.wav` and deleted at the end.

> **Function:** `extract_audio(video_path)`

### Step 3: Transcription (OpenAI Whisper)

[OpenAI Whisper](https://github.com/openai/whisper) is a state-of-the-art open-source speech recognition model that runs entirely on your machine.

- **Model used:** `base` (~139 MB) — good speed/accuracy trade-off.
- **Language detection:** Automatic (no need to specify).
- **Output:** A dict containing full text and per-segment data with start/end timestamps.

Available model sizes (configurable via `WHISPER_MODEL`):

| Model    | Parameters | English-Only Speed | Multilingual |
|----------|------------|-------------------|--------------|
| `tiny`   | 39 M       | ~32× realtime     | ✅            |
| `base`   | 74 M       | ~16× realtime     | ✅            |
| `small`  | 244 M      | ~6× realtime      | ✅            |
| `medium` | 769 M      | ~2× realtime      | ✅            |
| `large`  | 1550 M     | ~1× realtime      | ✅            |

> **Function:** `transcribe_audio(audio_path)`

### Step 4: Structured Transcript Building

The raw Whisper output is transformed into a clean, structured format:

```json
{
  "metadata": {
    "language": "en",
    "model": "base",
    "total_segments": 115,
    "duration": "00:06:59.899"
  },
  "full_text": "Entire transcript as a single string...",
  "segments": [
    {
      "id": 0,
      "start": "00:00:00.000",
      "end": "00:00:00.500",
      "start_seconds": 0.0,
      "end_seconds": 0.5,
      "text": "Chai."
    }
  ]
}
```

Two files are saved:

| File                          | Format | Content                                    |
|-------------------------------|--------|--------------------------------------------|
| `<video>_transcript.json`     | JSON   | Machine-readable structured transcript     |
| `<video>_transcript.txt`      | TXT    | Human-readable with `[HH:MM:SS → HH:MM:SS]` timestamps |

> **Functions:** `build_structured_transcript()`, `save_transcript()`

### Step 5: Comment Generation (Ollama + Llama 3.2)

[Ollama](https://ollama.com/) runs a local LLM ([Llama 3.2 3B](https://ollama.com/library/llama3.2)) to generate **5 context-aware comments per tone**, for a total of 20 comments.

#### The Four Tones

| Tone            | Persona                          | Goal                                              |
|-----------------|----------------------------------|----------------------------------------------------|
| **Supportive**  | Encouraging, positive viewer     | Highlight strengths, encourage the creator          |
| **Critical**    | Constructive critic              | Point out gaps, missing info, areas to improve      |
| **Analytical**  | Domain-expert analyst            | Discuss structure, arguments, deeper implications   |
| **Promotional** | Marketing-savvy promoter         | Create curiosity, encourage others to watch         |

#### How the LLM Is Called

For each tone, the script sends a chat request to Ollama with:

1. **System message** — instructs the LLM to respond only with a JSON array of strings.
2. **User message** — contains the tone-specific instruction + the full transcript text (truncated to 8,000 characters if needed).
3. **Generation parameters** — `temperature: 0.8` for creative variety, `num_predict: 1024` max tokens.

#### Robust Output Parsing

Since local LLMs don't always produce perfect JSON, the script has a **three-tier fallback parser** (`_parse_json_array`):

1. **Direct JSON parse** — works if the LLM followed instructions perfectly.
2. **Regex extraction** — finds the first `[...]` substring and parses it.
3. **Numbered-line split** — extracts lines starting with `1.`, `2.`, etc.

Two files are saved:

| File                       | Format | Content                                   |
|----------------------------|--------|-------------------------------------------|
| `<video>_comments.json`    | JSON   | `{ "supportive": [...], "critical": [...], ... }` |
| `<video>_comments.txt`     | TXT    | Formatted, human-readable grouped by tone |

> **Functions:** `generate_comments()`, `_parse_json_array()`, `save_comments()`

### Step 6: Cleanup

The temporary `extracted_audio.wav` file is deleted after processing.

---

## Project Structure

```
python_video_transcript/
├── bin/
│   ├── setup.sh                    # One-command setup (Linux / macOS)
│   ├── setup.ps1                   # One-command setup (Windows PowerShell)
│   └── server.sh                   # Web UI server control (start/stop/restart/status)
├── doc/
│   └── README.md                   # This file
├── input/                          # Drop video files here
│   └── videoplayback.mp4
├── output/                         # Generated outputs appear here
│   ├── videoplayback_transcript.json
│   ├── videoplayback_transcript.txt
│   ├── videoplayback_comments.json
│   └── videoplayback_comments.txt
├── src/                            # Flask web UI
│   ├── app.py                      # Flask server + full pipeline
│   ├── comment_engine.py           # Template-based comment generator
│   ├── static/
│   │   ├── app.js
│   │   └── style.css
│   └── templates/
│       └── index.html
├── transcribe_and_comment.py       # ← Main CLI script (fully local)
└── requirements.txt
```

---

## Quick Setup (Recommended)

The project includes automated setup scripts that install **all** dependencies, create a virtual environment, and pull the required LLM model — in one command.

### Linux / macOS

```bash
git clone <repo-url> && cd python_transcribe_video
chmod +x bin/setup.sh
./bin/setup.sh
```

### Windows (PowerShell)

```powershell
git clone <repo-url>; cd python_transcribe_video
powershell -ExecutionPolicy Bypass -File bin\setup.ps1
```

> **What the setup scripts do:**
> 1. ✅ Verify Python 3.9+ is installed (with guidance if missing)
> 2. ✅ Check / install **FFmpeg** (via apt, brew, winget, choco, or scoop)
> 3. ✅ Check / install **Ollama** and start the service
> 4. ✅ Pull the **llama3.2:3b** model
> 5. ✅ Create a `.venv` virtual environment and install all Python packages
> 6. ✅ Create `input/` and `output/` directories

To skip optional steps on Windows, use flags:

```powershell
# Skip Ollama install (if you only need transcription)
powershell -ExecutionPolicy Bypass -File bin\setup.ps1 -SkipOllama

# Skip FFmpeg install
powershell -ExecutionPolicy Bypass -File bin\setup.ps1 -SkipFFmpeg
```

---

## Manual Prerequisites

If you prefer to set things up yourself:

### System Dependencies

| Tool     | Purpose               | Install                                    |
|----------|-----------------------|--------------------------------------------|
| **FFmpeg** | Audio extraction      | **Linux:** `sudo apt install ffmpeg`<br>**macOS:** `brew install ffmpeg`<br>**Windows:** `winget install Gyan.FFmpeg` |
| **Ollama** | Local LLM runtime     | **Linux/macOS:** `curl -fsSL https://ollama.com/install.sh \| sh`<br>**Windows:** [ollama.com/download](https://ollama.com/download/windows) |

### Pull the LLM Model

```bash
ollama pull llama3.2:3b
```

### Python Virtual Environment & Dependencies

```bash
# Create & activate venv
python3 -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows

# Install packages
pip install -r requirements.txt
```

---

## Usage

### 1. Place Your Video

Drop any video file into the `input/` folder:

```
input/my_video.mp4
```

### 2a. Run via CLI

```bash
# Activate the virtual environment first
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows

# Run the pipeline
python transcribe_and_comment.py
```

### 2b. Run via Web UI

The project includes a Flask-based web interface for a more interactive experience.

**Linux / macOS:**

```bash
./bin/server.sh start            # Start the server
./bin/server.sh status           # Check if it's running
./bin/server.sh stop             # Stop the server
./bin/server.sh restart          # Restart the server
```

**Windows:**

```powershell
.venv\Scripts\activate
python -m src.app
```

Then open **http://localhost:5500** in your browser.

### 3. Check the Results

All output files will be in the `output/` folder.

---

## Configuration

These constants at the top of `transcribe_and_comment.py` can be adjusted:

| Variable        | Default         | Options                                  |
|-----------------|-----------------|------------------------------------------|
| `WHISPER_MODEL` | `"base"`        | `tiny`, `base`, `small`, `medium`, `large` |
| `OLLAMA_MODEL`  | `"llama3.2:3b"` | Any model available via `ollama list`    |

**Tips:**
- Use `tiny` for fastest transcription on low-end hardware.
- Use `small` or `medium` for better accuracy on accented/noisy audio.
- Use a larger Ollama model (e.g., `llama3.1:8b`) for higher quality comments if your hardware supports it.

---

## Supported Video Formats

`.mp4` · `.mkv` · `.avi` · `.mov` · `.webm` · `.flv` · `.wmv`

Any format that FFmpeg can decode will work.

---

## Troubleshooting

| Problem                              | Solution                                          |
|--------------------------------------|---------------------------------------------------|
| `❌ No video file found`             | Ensure a video file exists in `input/`            |
| `❌ Cannot reach Ollama`             | Run `ollama serve` or check `systemctl status ollama` |
| `FP16 is not supported on CPU`       | Harmless warning — Whisper auto-falls back to FP32 |
| Comments are malformed               | The 3-tier parser handles most cases; try a larger model |
| Transcription is inaccurate          | Switch to `small` or `medium` Whisper model       |
