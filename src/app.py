"""
Flask web server for Video Transcript & Comment Generator.
Integrates the full pipeline: FFmpeg → Whisper → Ollama → UI.
"""

import json
import os
import subprocess
import sys
import textwrap
import threading
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

# ─── Project paths ────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / "src" / "templates"),
    static_folder=str(PROJECT_ROOT / "src" / "static"),
)
CORS(app)

INPUT_DIR = PROJECT_ROOT / "input"
OUTPUT_DIR = PROJECT_ROOT / "output"

INPUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ─── Configuration ────────────────────────────────────────────────────────────
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "base")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv"}

# ─── Pipeline state (simple in-memory tracker) ───────────────────────────────
pipeline_state = {
    "running": False,
    "step": "",
    "progress": 0,
    "error": None,
    "video": None,
    "logs": [],
}
pipeline_lock = threading.Lock()


def log_pipeline(msg: str, step: str = "", progress: int = -1):
    with pipeline_lock:
        pipeline_state["logs"].append(msg)
        if step:
            pipeline_state["step"] = step
        if progress >= 0:
            pipeline_state["progress"] = progress


# ─── Pipeline helpers (ported from transcribe_and_comment.py) ─────────────────

def format_timestamp(seconds: float) -> str:
    td = timedelta(seconds=seconds)
    total_seconds = int(td.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    millis = int((seconds - total_seconds) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def extract_audio(video_path: Path) -> Path:
    audio_path = OUTPUT_DIR / "extracted_audio.wav"
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(audio_path),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return audio_path


def transcribe_audio(audio_path: Path) -> dict:
    import whisper
    model = whisper.load_model(WHISPER_MODEL)
    result = model.transcribe(str(audio_path), language=None, verbose=False)
    return result


def build_structured_transcript(whisper_result: dict) -> dict:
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
    return {
        "metadata": {
            "language": whisper_result.get("language", "unknown"),
            "model": WHISPER_MODEL,
            "total_segments": len(segments),
            "duration": format_timestamp(segments[-1]["end_seconds"]) if segments else "00:00:00.000",
        },
        "full_text": whisper_result.get("text", "").strip(),
        "segments": segments,
    }


def save_transcript(transcript: dict, video_name: str):
    stem = Path(video_name).stem
    json_path = OUTPUT_DIR / f"{stem}_transcript.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(transcript, f, indent=2, ensure_ascii=False)

    txt_path = OUTPUT_DIR / f"{stem}_transcript.txt"
    lines = [
        f"TRANSCRIPT – {video_name}",
        f"Language: {transcript['metadata']['language']}",
        f"Duration: {transcript['metadata']['duration']}",
        f"Segments: {transcript['metadata']['total_segments']}",
        "=" * 72, "",
    ]
    for seg in transcript["segments"]:
        lines.append(f"[{seg['start']} → {seg['end']}]")
        lines.append(seg["text"])
        lines.append("")
    lines += ["=" * 72, "FULL TEXT", "=" * 72, transcript["full_text"]]
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ─── Ollama comment generation ────────────────────────────────────────────────

TONE_PROMPTS = {
    "supportive": textwrap.dedent("""\
        You are a supportive and encouraging viewer. Write 5 thoughtful,
        positive comments about this video transcript. Be genuine, highlight
        strengths, and encourage the creator."""),
    "critical": textwrap.dedent("""\
        You are a constructive critic. Write 5 critical but respectful
        comments about this video transcript. Point out weaknesses, logical
        gaps, missing information, or areas for improvement."""),
    "analytical": textwrap.dedent("""\
        You are an analytical viewer with deep domain knowledge. Write 5
        insightful analytical comments about this video transcript. Discuss
        structure, arguments, data quality, and deeper implications."""),
    "promotional": textwrap.dedent("""\
        You are a marketing-savvy viewer who wants to help promote this video.
        Write 5 promotional-style comments that would encourage others to
        watch. Use engaging language, highlight key takeaways."""),
}


def _parse_json_array(text: str) -> list:
    import re as _re
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return [str(c) for c in parsed]
    except json.JSONDecodeError:
        pass
    match = _re.search(r'\[.*\]', cleaned, _re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, list):
                return [str(c) for c in parsed]
        except json.JSONDecodeError:
            pass
    lines = [
        _re.sub(r'^\d+[\.\)]\s*', '', line).strip(' "\'')
        for line in cleaned.splitlines()
        if _re.match(r'^\d+[\.\)]', line.strip())
    ]
    return lines if lines else ([cleaned] if cleaned else ["(no comment generated)"])


def generate_ollama_comments(full_text: str, tones: list) -> dict:
    import ollama
    try:
        ollama.list()
    except Exception as e:
        return {"_error": f"Cannot reach Ollama: {e}. Run: ollama serve"}

    if len(full_text) > 8000:
        full_text = full_text[:8000] + "\n\n[… transcript truncated …]"

    all_comments = {}
    for tone in tones:
        instruction = TONE_PROMPTS.get(tone, TONE_PROMPTS["supportive"])
        prompt = (
            f"{instruction}\n\nVIDEO TRANSCRIPT:\n─────────────────\n{full_text}\n─────────────────\n\n"
            "Respond ONLY with a valid JSON array of 5 comment strings."
        )
        try:
            resp = ollama.chat(
                model=OLLAMA_MODEL,
                messages=[
                    {"role": "system", "content": "You write YouTube-style comments. Always respond with a JSON array of strings only."},
                    {"role": "user", "content": prompt},
                ],
                options={"temperature": 0.8, "num_predict": 1024},
            )
            all_comments[tone] = _parse_json_array(resp.message.content.strip())
        except Exception as e:
            all_comments[tone] = [f"(Error: {e})"]
    return all_comments


def save_comments(comments: dict, video_name: str):
    stem = Path(video_name).stem
    json_path = OUTPUT_DIR / f"{stem}_comments.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(comments, f, indent=2, ensure_ascii=False)

    txt_path = OUTPUT_DIR / f"{stem}_comments.txt"
    lines = [f"CONTEXT-AWARE COMMENTS – {video_name}", "=" * 72, ""]
    for tone, clist in comments.items():
        lines += [f"{'─' * 72}", f"  {tone.upper()} COMMENTS", f"{'─' * 72}"]
        for i, c in enumerate(clist, 1):
            wrapped = textwrap.fill(c, width=70, initial_indent="    ", subsequent_indent="    ")
            lines += [f"  {i}. {wrapped.strip()}", ""]
        lines.append("")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ─── Background pipeline runner ──────────────────────────────────────────────

def run_pipeline(video_filename: str, tones: list):
    global pipeline_state
    video_path = INPUT_DIR / video_filename
    video_name = video_path.name
    stem = video_path.stem

    try:
        log_pipeline(f"🎬 Extracting audio from {video_name}…", "extracting", 10)
        audio_path = extract_audio(video_path)
        log_pipeline("✅ Audio extracted.", "extracting", 20)

        log_pipeline(f"🗣️ Transcribing with Whisper ({WHISPER_MODEL})…", "transcribing", 25)
        whisper_result = transcribe_audio(audio_path)
        log_pipeline("✅ Transcription complete.", "transcribing", 55)

        log_pipeline("📝 Building structured transcript…", "building", 60)
        transcript = build_structured_transcript(whisper_result)
        save_transcript(transcript, video_name)
        log_pipeline("✅ Transcript saved.", "building", 65)

        log_pipeline(f"💬 Generating comments with {OLLAMA_MODEL}…", "commenting", 70)
        comments = generate_ollama_comments(transcript["full_text"], tones)
        if "_error" not in comments:
            save_comments(comments, video_name)
            log_pipeline("✅ Comments saved.", "commenting", 95)
        else:
            log_pipeline(f"⚠️ {comments['_error']}", "commenting", 95)

        audio_wav = OUTPUT_DIR / "extracted_audio.wav"
        if audio_wav.exists():
            audio_wav.unlink()

        log_pipeline("✨ Pipeline complete!", "done", 100)

    except Exception as e:
        log_pipeline(f"❌ Error: {e}", "error", -1)
        with pipeline_lock:
            pipeline_state["error"] = str(e)
    finally:
        with pipeline_lock:
            pipeline_state["running"] = False


# ═══════════════════════════════════════════════════════════════════════════════
#  ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/videos", methods=["GET"])
def list_videos():
    videos = []
    for f in sorted(INPUT_DIR.iterdir()):
        if f.suffix.lower() in VIDEO_EXTENSIONS:
            stat = f.stat()
            videos.append({
                "filename": f.name,
                "size_mb": round(stat.st_size / (1024 * 1024), 1),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            })
    return jsonify(videos)


@app.route("/api/videos/upload", methods=["POST"])
def upload_video():
    if "video" not in request.files:
        return jsonify({"error": "No video file in request."}), 400
    f = request.files["video"]
    if not f.filename:
        return jsonify({"error": "Empty filename."}), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in VIDEO_EXTENSIONS:
        return jsonify({"error": f"Unsupported format: {ext}"}), 400
    dest = INPUT_DIR / f.filename
    f.save(str(dest))
    return jsonify({"message": f"Uploaded {f.filename}", "filename": f.filename})


@app.route("/api/pipeline/start", methods=["POST"])
def start_pipeline():
    global pipeline_state
    with pipeline_lock:
        if pipeline_state["running"]:
            return jsonify({"error": "Pipeline is already running."}), 409

    data = request.get_json(force=True)
    video_filename = data.get("video", "")
    tones = data.get("tones", ["supportive", "critical", "analytical", "promotional"])

    video_path = INPUT_DIR / video_filename
    if not video_path.exists():
        return jsonify({"error": f"Video not found: {video_filename}"}), 404

    with pipeline_lock:
        pipeline_state = {
            "running": True, "step": "starting", "progress": 0,
            "error": None, "video": video_filename,
            "logs": [f"🚀 Starting pipeline for {video_filename}…"],
        }

    t = threading.Thread(target=run_pipeline, args=(video_filename, tones), daemon=True)
    t.start()
    return jsonify({"message": "Pipeline started.", "video": video_filename})


@app.route("/api/pipeline/status", methods=["GET"])
def get_pipeline_status():
    with pipeline_lock:
        return jsonify(dict(pipeline_state))


@app.route("/api/outputs", methods=["GET"])
def list_outputs():
    transcript_files = sorted(OUTPUT_DIR.glob("*_transcript.json"), key=os.path.getmtime, reverse=True)
    items = []
    for tf in transcript_files:
        stem = tf.name.replace("_transcript.json", "")
        comments_file = OUTPUT_DIR / f"{stem}_comments.json"
        try:
            with open(tf, "r", encoding="utf-8") as f:
                tdata = json.load(f)
            items.append({
                "stem": stem,
                "language": tdata.get("metadata", {}).get("language", "?"),
                "duration": tdata.get("metadata", {}).get("duration", "?"),
                "segments": tdata.get("metadata", {}).get("total_segments", 0),
                "has_comments": comments_file.exists(),
                "modified": datetime.fromtimestamp(tf.stat().st_mtime).isoformat(),
            })
        except Exception:
            continue
    return jsonify(items)


@app.route("/api/outputs/<stem>/transcript", methods=["GET"])
def get_output_transcript(stem: str):
    fp = OUTPUT_DIR / f"{stem}_transcript.json"
    if not fp.exists():
        return jsonify({"error": "Transcript not found."}), 404
    with open(fp, "r", encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.route("/api/outputs/<stem>/comments", methods=["GET"])
def get_output_comments(stem: str):
    fp = OUTPUT_DIR / f"{stem}_comments.json"
    if not fp.exists():
        return jsonify({"error": "Comments not found."}), 404
    with open(fp, "r", encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.route("/api/outputs/<stem>/generate-comments", methods=["POST"])
def generate_comments_for_output(stem: str):
    fp = OUTPUT_DIR / f"{stem}_transcript.json"
    if not fp.exists():
        return jsonify({"error": "Transcript not found."}), 404
    with open(fp, "r", encoding="utf-8") as f:
        tdata = json.load(f)
    data = request.get_json(force=True)
    tones = data.get("tones", ["supportive", "critical", "analytical", "promotional"])
    comments = generate_ollama_comments(tdata["full_text"], tones)
    if "_error" in comments:
        return jsonify({"error": comments["_error"]}), 500
    save_comments(comments, f"{stem}.mp4")
    return jsonify({"comments": comments})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5500))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
