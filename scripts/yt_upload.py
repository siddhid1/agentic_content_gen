#!/usr/bin/env python3
"""Upload videos to YouTube via Data API v3 (resumable, retrying).

Auth (one time, interactive): run with --auth-only. It prints a Google URL —
open it in a browser, approve, and (local-server flow) the token is captured
automatically. Verifies with channels.list(mine=true) and saves token.json.

Usage:
  scripts/yt_upload.py --auth-only [--client-secrets client_secret.json --token token.json]
  scripts/yt_upload.py --file media/out/<job>/clip_01.mp4 --title "..." [--description ...]
      [--tags a,b,c] [--privacy unlisted|private|public] [--category 22] [--language en]

Costs 1600 quota units per upload (10k/day/project). Prints JSON on success.
Secrets (client_secret*.json, token.json) are gitignored — never commit them.
"""
import argparse
import json
import os
import sys
import time

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # channel check + status polling
    "https://www.googleapis.com/auth/youtube.force-ssl",  # comments read
]
CHUNK = 8 * 1024 * 1024
RETRIABLE = 5


def get_service(client_secrets, token_path):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets, SCOPES)
            try:
                creds = flow.run_local_server(port=0, open_browser=False)
            except Exception:
                creds = flow.run_console()
        with open(token_path, "w") as f:
            f.write(creds.to_json())
        os.chmod(token_path, 0o600)
    return build("youtube", "v3", credentials=creds)


def cmd_auth(args):
    svc = get_service(args.client_secrets, args.token)
    me = svc.channels().list(part="snippet", mine=True).execute()
    items = me.get("items", [])
    if not items:
        print("ERROR: no channel found on this account", file=sys.stderr)
        sys.exit(1)
    ch = items[0]
    print(json.dumps({"channel_id": ch["id"], "channel_title": ch["snippet"]["title"]}, indent=2))


def cmd_upload(args):
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError

    svc = get_service(args.client_secrets, args.token)
    if not os.path.isfile(args.file):
        print(f"ERROR: file not found: {args.file}", file=sys.stderr)
        sys.exit(1)
    body = {
        "snippet": {
            "title": args.title[:100],
            "description": args.description or "",
            "tags": [t.strip() for t in (args.tags or "").split(",") if t.strip()][:20],
            "categoryId": args.category,
            "defaultLanguage": args.language,
        },
        "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(args.file, mimetype="video/mp4", resumable=True, chunksize=CHUNK)
    req = svc.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    attempt = 0
    while resp is None:
        try:
            _, resp = req.next_chunk()
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and attempt < RETRIABLE:
                attempt += 1
                time.sleep(2 ** attempt)
                continue
            raise
    vid = resp["id"]
    print(json.dumps({"video_id": vid, "url": f"https://youtu.be/{vid}"}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-secrets", default="client_secret.json")
    ap.add_argument("--token", default="token.json")
    ap.add_argument("--auth-only", action="store_true")
    ap.add_argument("--file")
    ap.add_argument("--title", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument("--privacy", default="unlisted", choices=["unlisted", "private", "public"])
    ap.add_argument("--category", default="22")
    ap.add_argument("--language", default="en")
    a = ap.parse_args()
    if a.auth_only:
        cmd_auth(a)
    else:
        if not a.file or not a.title:
            ap.error("--file and --title are required (or use --auth-only)")
        cmd_upload(a)


if __name__ == "__main__":
    main()
