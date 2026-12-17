# GAME CLIP AI — GTA V local MVP

A personal Windows-PC starter app that:
- accepts gameplay video uploads;
- scans a configured folder on demand;
- detects candidate moments using basic visual-change heuristics;
- renders vertical 1080x1920 MP4 clips with FFmpeg;
- stores jobs/clips in SQLite;
- optionally uploads clips to YouTube through Google OAuth.

## Important limitations

This is a working MVP, not a trained GTA V highlight-recognition model. It does **not** reliably identify kills, missions, police chases, stunts, or funny moments semantically. The first detector samples frames and ranks visual changes, which can produce false positives and miss exciting moments. Center-cropping to 9:16 may cut off HUD/action near the edges. Review clips before publishing.

YouTube upload is manual per clip from the dashboard in this MVP. This is intentional: test privacy and metadata before enabling unattended public publishing. YouTube API project verification/quota and OAuth configuration may apply.

## 1. Requirements

- Windows 10/11, 64-bit
- Python 3.10 or 3.11 recommended
- FFmpeg + FFprobe installed and available on PATH
- Enough disk space for source videos and generated clips

Check:
```powershell
python --version
ffmpeg -version
ffprobe -version
```

Install FFmpeg (example with winget):
```powershell
winget install Gyan.FFmpeg
```
Close and reopen the terminal after installation.

## 2. Start

1. Extract the ZIP to a folder such as `C:\\GameClipAI`.
2. Double-click `launch_windows.bat`.
3. Open `http://127.0.0.1:8000` in your browser.
4. Select a GTA V gameplay recording and click **Upload & analyse**.
5. Wait for processing; generated clips appear in the dashboard.

The first launch creates `.venv`, installs Python dependencies, and copies `.env.example` to `.env`.

## 3. Folder import

Edit `.env` and set:
```env
WATCH_FOLDER=C:\\Users\\YOURNAME\\Videos\\GTA_Recordings
```
Restart the server, then click **Scan folder** in the dashboard. This scans the folder when requested; it is not a continuous background watcher yet.

## 4. Enable YouTube uploads

1. Open Google Cloud Console: https://console.cloud.google.com/
2. Create/select a project and enable **YouTube Data API v3**.
3. Configure the OAuth consent screen.
4. Create an OAuth Client ID of type **Desktop app**.
5. Download the JSON and save it as `client_secret.json` in the project root.
6. Keep `.env` setting `YOUTUBE_CLIENT_SECRET=client_secret.json`.
7. Restart the app.
8. Click **Upload to YouTube** on a clip. A Google sign-in window opens the first time.

Default privacy is `private`. In `.env`, set `YOUTUBE_PRIVACY=unlisted` or `public` only after testing and understanding API/account requirements. Never share `client_secret.json` or `token.pickle`.

## 5. Project layout

```text
game_clip_ai/
├── app/
│   ├── main.py             # FastAPI routes, jobs, SQLite
│   ├── processor.py        # candidate detection + FFmpeg rendering
│   ├── youtube.py          # YouTube OAuth/upload
│   └── static/
│       └── index.html      # dashboard
├── uploads/                # source recordings
├── clips/                  # rendered Shorts
├── data/                   # SQLite database
├── .env.example
├── requirements.txt
├── launch_windows.bat
└── README.md
```

## 6. API endpoints

- `GET /api/status`
- `POST /api/upload` (multipart field: `file`)
- `GET /api/jobs`
- `GET /api/clips`
- `POST /api/folder/scan`
- `POST /api/youtube/upload/{clip_id}`

FastAPI docs: `http://127.0.0.1:8000/docs`

## 7. Before using it for unattended publishing

Add a proper persistent job queue (Celery/RQ), file-size limits, authentication, encrypted OAuth token storage, upload retry/backoff, duplicate detection, monitoring, and a review/approval step. Do not expose this local development server directly to the public internet.

## 8. Next upgrades

1. GTA V-specific event classifier (vehicle crashes, stunts, explosions, combat, mission completion).
2. Face/action-aware vertical reframing instead of center crop.
3. Audio energy and speech/emotion signals.
4. AI title/description generation.
5. True continuous folder watcher and daily upload scheduler.
