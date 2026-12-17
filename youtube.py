import os
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request
import pickle

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
BASE = Path(__file__).resolve().parent.parent
TOKEN = BASE / "token.pickle"

def youtube_ready():
    return Path(os.getenv("YOUTUBE_CLIENT_SECRET", "client_secret.json")).exists()

def get_youtube():
    if not youtube_ready():
        raise RuntimeError("YouTube is not configured. Add Google OAuth client_secret.json to the project root.")
    creds = None
    if TOKEN.exists():
        with TOKEN.open("rb") as f:
            creds = pickle.load(f)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            os.getenv("YOUTUBE_CLIENT_SECRET", "client_secret.json"), SCOPES)
        creds = flow.run_local_server(port=0)
        with TOKEN.open("wb") as f:
            pickle.dump(creds, f)
    return build("youtube", "v3", credentials=creds)

def upload_to_youtube(video_path):
    youtube = get_youtube()
    title = f"GTA V Best Moment | #shorts"
    body = {
        "snippet": {
            "title": title[:100],
            "description": "GTA V gameplay highlight. #GTA5 #GTAV #Shorts",
            "tags": ["GTA V", "GTA 5", "gaming", "shorts"],
            "categoryId": "20"
        },
        "status": {
            "privacyStatus": os.getenv("YOUTUBE_PRIVACY", "private"),
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    return {"video_id": response.get("id"), "title": title}
