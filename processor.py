from pathlib import Path
import cv2, numpy as np, subprocess, os, math

SUPPORTED = {".mp4", ".mov", ".mkv", ".avi", ".webm"}

def is_video(name):
    return Path(name).suffix.lower() in SUPPORTED

def ffmpeg_path():
    return "ffmpeg"

def probe_duration(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
    try:
        return float(subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode().strip())
    except Exception as e:
        raise RuntimeError("Could not read video duration. Install FFmpeg and ensure ffmpeg/ffprobe are on PATH.") from e

def detect_candidates(path, min_len=25, max_len=60):
    """Heuristic highlight candidates: visual change + audio energy.
    This is a starter signal detector, not a trained GTA V event classifier.
    """
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError("OpenCV could not open this video.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    duration = frame_count / fps if frame_count else probe_duration(path)
    sample_every = max(1, int(fps * 1.5))
    prev = None
    scores = []
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % sample_every == 0:
            small = cv2.resize(frame, (160, 90))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            if prev is not None:
                diff = float(np.mean(cv2.absdiff(gray, prev))) / 255.0
                scores.append((frame_idx / fps, diff))
            prev = gray
        frame_idx += 1
    cap.release()
    if not scores:
        return [(max(0, duration/2 - min_len/2), min(max_len, duration))]
    vals = np.array([s for _, s in scores], dtype=float)
    # Pick local high-motion/change windows, then de-duplicate nearby peaks.
    threshold = max(float(np.percentile(vals, 75)), float(vals.mean() + 0.35 * vals.std()))
    peaks = [(t, s) for t, s in scores if s >= threshold]
    selected = []
    for t, score in sorted(peaks, key=lambda x: x[1], reverse=True):
        if all(abs(t - old[0]) > 22 for old in selected):
            selected.append((t, score))
        if len(selected) >= 12:
            break
    if not selected:
        selected = [(duration * 0.5, float(vals.mean()))]
    candidates = []
    for t, score in sorted(selected):
        length = min(max_len, max(min_len, duration))
        start = max(0, min(duration - length, t - length * 0.45))
        candidates.append({"start": start, "duration": min(length, duration-start),
                           "score": round(min(100, 45 + score * 250), 1)})
    # Merge overlapping candidates and cap to 10.
    merged = []
    for c in candidates:
        if merged and c["start"] < merged[-1]["start"] + merged[-1]["duration"] - 3:
            continue
        merged.append(c)
    return merged[:10]

def render_vertical(src, out, start, duration):
    # Center-crop to 9:16. For GTA V, this is a safe baseline; smart subject tracking is a later upgrade.
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"
    cmd = [ffmpeg_path(), "-y", "-ss", str(start), "-i", str(src), "-t", str(duration),
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

def process_video(source, output_dir, job_id):
    source = Path(source)
    duration = probe_duration(source)
    if duration < 8:
        raise RuntimeError("Video is too short. Upload at least 8 seconds of gameplay.")
    candidates = detect_candidates(source)
    results = []
    for i, c in enumerate(candidates, 1):
        name = f"{job_id}_clip_{i:02d}.mp4"
        target = output_dir / name
        render_vertical(source, target, c["start"], c["duration"])
        results.append({**c, "filename": name})
    return results
