import io
import os
import sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

SPREADSHEET_ID = os.environ.get(
    "SPREADSHEET_ID", "1k8fHTfWAKQjNC13iqynxrLnvSfbCLb4HWD0gMjQaAp8"
)
SHEET_NAME = os.environ.get("SHEET_NAME", "sample-queue.csv")
PRIVACY_STATUS = os.environ.get("YOUTUBE_PRIVACY", "public")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]


def get_credentials() -> Credentials:
    creds = Credentials(
        token=None,
        refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def main() -> None:
    creds = get_credentials()
    sheets = build("sheets", "v4", credentials=creds)
    drive = build("drive", "v3", credentials=creds)
    youtube = build("youtube", "v3", credentials=creds)

    result = (
        sheets.spreadsheets()
        .values()
        .get(spreadsheetId=SPREADSHEET_ID, range=f"'{SHEET_NAME}'!A:D")
        .execute()
    )
    rows = result.get("values", [])
    if len(rows) < 2:
        print("No data rows found in sheet.")
        return

    target_row_index = None
    target_row = None
    for idx, row in enumerate(rows[1:], start=2):
        status = row[3].strip().lower() if len(row) > 3 else ""
        if status == "pending":
            target_row_index = idx
            target_row = row
            break

    if not target_row:
        print("No pending videos found.")
        return

    file_id = target_row[0].strip()
    title = target_row[1].strip() if len(target_row) > 1 else "Untitled #Shorts"
    description = target_row[2].strip() if len(target_row) > 2 else "#Shorts"

    print(f"Downloading video {file_id} (row {target_row_index}): {title}")
    video_path = "/tmp/short_video.mp4"
    request = drive.files().get_media(fileId=file_id)
    with io.FileIO(video_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

    print(f"Uploading to YouTube: {title}")
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": PRIVACY_STATUS,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    upload_response = (
        youtube.videos()
        .insert(part="snippet,status", body=body, media_body=media)
        .execute()
    )
    print(f"Uploaded video ID: {upload_response.get('id')}")

    sheets.spreadsheets().values().update(
        spreadsheetId=SPREADSHEET_ID,
        range=f"'{SHEET_NAME}'!D{target_row_index}",
        valueInputOption="RAW",
        body={"values": [["published"]]},
    ).execute()
    print(f"Marked row {target_row_index} as published.")


if __name__ == "__main__":
    try:
        main()
    except KeyError as exc:
        print(f"Missing required environment variable: {exc}", file=sys.stderr)
        sys.exit(1)
