"""
Video Transcript & Context-Aware Comment Generator  (fully local)
=================================================================

This script:
1. Extracts audio from a video file using FFmpeg.
2. Transcribes the audio using OpenAI Whisper (local, open-source).
3. Generates a structured transcript with timestamps.
4. Uses Ollama (local LLM – Llama 3.2 3B) to generate context-aware
   comments in four tones: Supportive, Critical, Analytical, Promotional.
5. Saves all outputs as JSON and readable text files in the output folder.

Everything runs 100 % offline — no API keys required.

Requirements:
    pip install openai-whisper ollama
    System: ffmpeg, ollama (with llama3.2:3b pulled)

Usage:
    python transcribe_and_comment.py
"""

import json
import subprocess
import sys
import textwrap
from datetime import timedelta
from pathlib import Path

import ollama
import whisper

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
AUDIO_PATH = OUTPUT_DIR / "extracted_audio.wav"

# Whisper model size – "base" is a good speed/accuracy trade-off.
# Options: tiny, base, small, medium, large
WHISPER_MODEL = "base"

# Ollama model for comment generation
OLLAMA_MODEL = "llama3.2:3b"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def format_timestamp(seconds: float) -> str:
    """Convert seconds to HH:MM:SS.mmm format."""
    td = timedelta(seconds=seconds)
    total_seconds = int(td.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    millis = int((seconds - total_seconds) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def find_video_file() -> Path:
    """Find the first video file in the input directory."""
    video_extensions = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv"}
    for f in sorted(INPUT_DIR.iterdir()):
        if f.suffix.lower() in video_extensions:
            return f
    print("❌  No video file found in the input/ folder.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Step 1 – Extract audio from video using FFmpeg
# ---------------------------------------------------------------------------


def extract_audio(video_path: Path) -> Path:
    """Extract audio track from video to a WAV file via FFmpeg."""
    print(f"\n🎬  Extracting audio from: {video_path.name}")
    AUDIO_PATH.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn",                      # no video
        "-acodec", "pcm_s16le",     # 16-bit PCM
        "-ar", "16000",             # 16 kHz (Whisper's expected sample rate)
        "-ac", "1",                 # mono
        str(AUDIO_PATH),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    print(f"✅  Audio saved to: {AUDIO_PATH.name}")
    return AUDIO_PATH


# ---------------------------------------------------------------------------
# Step 2 – Transcribe with OpenAI Whisper
# ---------------------------------------------------------------------------


def transcribe_audio(audio_path: Path) -> dict:
    """Run Whisper transcription and return the raw result dict."""
    print(f"\n🗣️  Loading Whisper model ({WHISPER_MODEL})…")
    model = whisper.load_model(WHISPER_MODEL)

    print("📝  Transcribing audio (this may take a moment)…")
    result = model.transcribe(
        str(audio_path),
        language=None,      # auto-detect language
        verbose=False,
    )
    print("✅  Transcription complete.")
    return result


# ---------------------------------------------------------------------------
# Step 3 – Build structured transcript
# ---------------------------------------------------------------------------


def build_structured_transcript(whisper_result: dict) -> dict:
    """
    Convert Whisper's output into a clean structured transcript with
    per-segment timestamps and a full-text version.
    """
    segments = []
    for seg in whisper_result.get("segments", []):
        segments.append({
            "id": seg["id"],
            "start": format_timestamp(seg["start"]),
            "end": format_timestamp(seg["end"]),
            "start_seconds": round(seg["start"], 3),
            "end_seconds": round(seg["end"], 3),
            "text": seg["text"].strip(),
        })

    transcript = {
        "metadata": {
            "language": whisper_result.get("language", "unknown"),
            "model": WHISPER_MODEL,
            "total_segments": len(segments),
            "duration": format_timestamp(segments[-1]["end_seconds"]) if segments else "00:00:00.000",
        },
        "full_text": whisper_result.get("text", "").strip(),
        "segments": segments,
    }
    return transcript


def save_transcript(transcript: dict, video_name: str) -> tuple[Path, Path]:
    """Save the structured transcript as both JSON and a readable TXT file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = Path(video_name).stem

    # JSON
    json_path = OUTPUT_DIR / f"{stem}_transcript.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(transcript, f, indent=2, ensure_ascii=False)

    # Human-readable TXT
    txt_path = OUTPUT_DIR / f"{stem}_transcript.txt"
    lines = [
        f"TRANSCRIPT – {video_name}",
        f"Language: {transcript['metadata']['language']}",
        f"Duration: {transcript['metadata']['duration']}",
        f"Segments: {transcript['metadata']['total_segments']}",
        "=" * 72,
        "",
    ]
    for seg in transcript["segments"]:
        lines.append(f"[{seg['start']} → {seg['end']}]")
        lines.append(seg["text"])
        lines.append("")

    lines.append("=" * 72)
    lines.append("FULL TEXT")
    lines.append("=" * 72)
    lines.append(transcript["full_text"])

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"✅  Transcript JSON → {json_path.name}")
    print(f"✅  Transcript TXT  → {txt_path.name}")
    return json_path, txt_path


# ---------------------------------------------------------------------------
# Step 4 – Generate context-aware comments with Ollama (fully local)
# ---------------------------------------------------------------------------

TONE_PROMPTS = {
    "supportive": textwrap.dedent("""\
        You are a supportive and encouraging viewer. Write 5 thoughtful,
        positive comments about this video transcript. Be genuine, highlight
        strengths, and encourage the creator. Each comment should feel like
        it comes from a real person who truly enjoyed the content.
    """),
    "critical": textwrap.dedent("""\
        You are a constructive critic. Write 5 critical but respectful
        comments about this video transcript. Point out weaknesses, logical
        gaps, missing information, or areas for improvement. Be specific
        and fair — the goal is to help the creator improve.
    """),
    "analytical": textwrap.dedent("""\
        You are an analytical viewer with deep domain knowledge. Write 5
        insightful analytical comments about this video transcript. Discuss
        the structure, arguments, data quality, comparisons to other sources,
        and deeper implications. Each comment should add intellectual value.
    """),
    "promotional": textwrap.dedent("""\
        You are a marketing-savvy viewer who wants to help promote this video.
        Write 5 promotional-style comments that would encourage others to
        watch. Use engaging language, highlight key takeaways, and create
        curiosity. These should feel authentic, not spammy.
    """),
}


def _parse_json_array(text: str) -> list[str]:
    """Best-effort extraction of a JSON array from LLM output."""
    import re

    # Strip markdown code fences
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()

    # Try direct JSON parse first
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return [str(c) for c in parsed]
    except json.JSONDecodeError:
        pass

    # Fallback: extract the first JSON array substring
    match = re.search(r'\[.*\]', cleaned, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, list):
                return [str(c) for c in parsed]
        except json.JSONDecodeError:
            pass

    # Last resort: split numbered lines (1. …, 2. …, etc.)
    lines = [
        re.sub(r'^\d+[\.\)]\s*', '', line).strip(' "\'')
        for line in cleaned.splitlines()
        if re.match(r'^\d+[\.\)]', line.strip())
    ]
    if lines:
        return lines

    return [cleaned] if cleaned else ["(no comment generated)"]


def generate_comments(transcript: dict) -> dict:
    """
    Use Ollama (local LLM) to generate context-aware comments for each tone.
    Returns a dict mapping tone → list of comments.
    """
    # Verify Ollama is reachable
    try:
        ollama.list()
    except Exception as e:
        print(f"\n❌  Cannot reach Ollama: {e}")
        print("    Make sure Ollama is running (ollama serve).")
        return {}

    # Prepare a concise version of the transcript for the prompt
    full_text = transcript["full_text"]
    # Truncate if very long to stay within context window
    if len(full_text) > 8000:
        full_text = full_text[:8000] + "\n\n[... transcript truncated for length ...]"

    all_comments: dict[str, list[str]] = {}

    for tone, instruction in TONE_PROMPTS.items():
        print(f"💬  Generating {tone} comments with {OLLAMA_MODEL}…")

        prompt = (
            f"{instruction}\n\n"
            f"VIDEO TRANSCRIPT:\n"
            f"─────────────────\n"
            f"{full_text}\n"
            f"─────────────────\n\n"
            f"Respond ONLY with a valid JSON array of 5 comment strings. "
            f"No markdown, no explanation — just the JSON array."
        )

        try:
            response = ollama.chat(
                model=OLLAMA_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful assistant that writes YouTube-style "
                            "comments. Always respond with a JSON array of strings. "
                            "No other text."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                options={"temperature": 0.8, "num_predict": 1024},
            )
            text = response.message.content.strip()
            all_comments[tone] = _parse_json_array(text)
        except Exception as e:
            print(f"   ⚠️  Error generating {tone} comments: {e}")
            all_comments[tone] = [f"(Error generating comments: {e})"]

    print("✅  Comment generation complete.")
    return all_comments


def save_comments(comments: dict, video_name: str) -> tuple[Path, Path]:
    """Save comments as JSON and a formatted TXT file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = Path(video_name).stem

    # JSON
    json_path = OUTPUT_DIR / f"{stem}_comments.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(comments, f, indent=2, ensure_ascii=False)

    # Human-readable TXT
    txt_path = OUTPUT_DIR / f"{stem}_comments.txt"
    lines = [
        f"CONTEXT-AWARE COMMENTS – {video_name}",
        "=" * 72,
        "",
    ]
    for tone, comment_list in comments.items():
        lines.append(f"{'─' * 72}")
        lines.append(f"  {tone.upper()} COMMENTS")
        lines.append(f"{'─' * 72}")
        for i, comment in enumerate(comment_list, 1):
            wrapped = textwrap.fill(comment, width=70, initial_indent="    ", subsequent_indent="    ")
            lines.append(f"  {i}. {wrapped.strip()}")
            lines.append("")
        lines.append("")

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"✅  Comments JSON → {json_path.name}")
    print(f"✅  Comments TXT  → {txt_path.name}")
    return json_path, txt_path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    print("=" * 72)
    print("  VIDEO TRANSCRIPT & COMMENT GENERATOR")
    print("=" * 72)

    # 1. Find video
    video_path = find_video_file()
    video_name = video_path.name

    # 2. Extract audio
    audio_path = extract_audio(video_path)

    # 3. Transcribe
    whisper_result = transcribe_audio(audio_path)

    # 4. Build & save structured transcript
    transcript = build_structured_transcript(whisper_result)
    save_transcript(transcript, video_name)

    # 5. Generate & save context-aware comments
    comments = generate_comments(transcript)
    if comments:
        save_comments(comments, video_name)

    # Cleanup extracted audio
    if AUDIO_PATH.exists():
        AUDIO_PATH.unlink()
        print("\n🧹  Cleaned up extracted audio file.")

    print("\n" + "=" * 72)
    print("  ✨ ALL DONE! Check the output/ folder for results.")
    print("=" * 72)


if __name__ == "__main__":
    main()
