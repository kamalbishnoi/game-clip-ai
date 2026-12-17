from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from datetime import datetime
import sqlite3, uuid, shutil, os, threading, subprocess
from dotenv import load_dotenv

from app.processor import process_video, is_video
from app.youtube import upload_to_youtube, youtube_ready

load_dotenv()
BASE = Path(__file__).resolve().parent.parent
UPLOADS = BASE / "uploads"
CLIPS = BASE / "clips"
DATA = BASE / "data"
for p in (UPLOADS, CLIPS, DATA):
    p.mkdir(exist_ok=True)
DB = DATA / "game_clip_ai.db"

app = FastAPI(title="GAME CLIP AI", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(BASE / "app" / "static")), name="static")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, filename TEXT, status TEXT, message TEXT,
            created_at TEXT, clips_count INTEGER DEFAULT 0)""")
        con.execute("""CREATE TABLE IF NOT EXISTS clips(
            id TEXT PRIMARY KEY, job_id TEXT, filename TEXT, start REAL,
            duration REAL, score REAL, uploaded INTEGER DEFAULT 0,
            created_at TEXT)""")
init_db()

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "app" / "static" / "index.html").read_text(encoding="utf-8")

def set_job(job_id, status, message, count=None):
    with db() as con:
        if count is None:
            con.execute("UPDATE jobs SET status=?, message=? WHERE id=?", (status, message, job_id))
        else:
            con.execute("UPDATE jobs SET status=?, message=?, clips_count=? WHERE id=?", (status, message, count, job_id))

def run_job(job_id, source_path):
    try:
        set_job(job_id, "processing", "Scanning gameplay for candidate highlights…")
        results = process_video(source_path, CLIPS, job_id)
        with db() as con:
            for item in results:
                con.execute("""INSERT INTO clips(id,job_id,filename,start,duration,score,created_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    (str(uuid.uuid4()), job_id, item["filename"], item["start"],
                     item["duration"], item["score"], datetime.utcnow().isoformat()))
        set_job(job_id, "completed", f"Created {len(results)} clip(s). Review them before publishing.", len(results))
    except Exception as e:
        set_job(job_id, "failed", str(e))

@app.post("/api/upload")
async def upload_video(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    if not file.filename or not is_video(file.filename):
        raise HTTPException(400, "Please upload a supported video: MP4, MOV, MKV, AVI or WEBM.")
    suffix = Path(file.filename).suffix.lower()
    job_id = str(uuid.uuid4())[:8]
    target = UPLOADS / f"{job_id}{suffix}"
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    with db() as con:
        con.execute("INSERT INTO jobs(id,filename,status,message,created_at) VALUES(?,?,?,?,?)",
                    (job_id, file.filename, "queued", "Waiting for processor…", datetime.utcnow().isoformat()))
    background_tasks.add_task(run_job, job_id, str(target))
    return {"job_id": job_id, "filename": file.filename, "status": "queued"}

@app.get("/api/jobs")
def jobs():
    with db() as con:
        rows = con.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 50").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/clips")
def clips():
    with db() as con:
        rows = con.execute("""SELECT clips.*, jobs.filename AS source_name
            FROM clips LEFT JOIN jobs ON clips.job_id=jobs.id
            ORDER BY clips.created_at DESC LIMIT 100""").fetchall()
    return [dict(r) for r in rows]

@app.get("/clips/{filename}")
def get_clip(filename: str):
    path = (CLIPS / filename).resolve()
    if path.parent != CLIPS.resolve() or not path.exists():
        raise HTTPException(404, "Clip not found")
    return FileResponse(path, media_type="video/mp4", filename=filename)

@app.get("/api/status")
def status():
    with db() as con:
        job_count = con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        clip_count = con.execute("SELECT COUNT(*) FROM clips").fetchone()[0]
        uploaded = con.execute("SELECT COUNT(*) FROM clips WHERE uploaded=1").fetchone()[0]
    return {"jobs": job_count, "clips": clip_count, "uploaded": uploaded,
            "youtube_ready": youtube_ready()}

@app.post("/api/youtube/upload/{clip_id}")
def youtube_upload(clip_id: str):
    with db() as con:
        row = con.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Clip not found")
    try:
        result = upload_to_youtube(CLIPS / row["filename"])
        with db() as con:
            con.execute("UPDATE clips SET uploaded=1 WHERE id=?", (clip_id,))
        return {"ok": True, "youtube": result}
    except Exception as e:
        raise HTTPException(400, str(e))

@app.post("/api/folder/scan")
def scan_folder(background_tasks: BackgroundTasks):
    folder = os.getenv("WATCH_FOLDER", "").strip().strip('"')
    if not folder or not Path(folder).exists():
        raise HTTPException(400, "Set a valid WATCH_FOLDER in .env first.")
    found = []
    for path in Path(folder).iterdir():
        if path.is_file() and is_video(path.name):
            found.append(path)
    if not found:
        return {"found": 0, "message": "No supported video files found."}
    # Avoid re-importing files by recording a deterministic ID per path+mtime.
    queued = 0
    for path in found:
        job_id = uuid.uuid5(uuid.NAMESPACE_URL, str(path.resolve()) + str(path.stat().st_mtime)).hex[:8]
        with db() as con:
            exists = con.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone()
            if exists:
                continue
            con.execute("INSERT INTO jobs(id,filename,status,message,created_at) VALUES(?,?,?,?,?)",
                (job_id, path.name, "queued", "Imported from watched folder", datetime.utcnow().isoformat()))
        background_tasks.add_task(run_job, job_id, str(path))
        queued += 1
    return {"found": len(found), "queued": queued}

@app.get("/api/youtube/status")
def yt_status():
    return {"ready": youtube_ready(), "privacy": os.getenv("YOUTUBE_PRIVACY", "private")}

@app.on_event("startup")
def startup():
    init_db()
