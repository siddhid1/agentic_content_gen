#!/usr/bin/env python3
"""Pull all comments (threads + replies) for a YouTube video via Data API v3.

Usage:
  scripts/yt_comments.py --video <VIDEO_ID> --out media/work/<job>/comments.json [--max-replies 50]
Cost: ~1 unit per 100 threads + 1 unit per thread-with-replies page.
Token: reuses token.json (needs youtube.readonly or youtube.force-ssl scope).
"""
import argparse
import json
import os
import sys

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # commentThreads.list needs this
]


def get_service():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    if not os.path.exists("token.json"):
        print("ERROR: no token.json — run scripts/yt_upload.py --auth-only first", file=sys.stderr)
        sys.exit(1)
    creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            print("ERROR: token invalid — re-run --auth-only", file=sys.stderr)
            sys.exit(1)
    return build("youtube", "v3", credentials=creds)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-replies", type=int, default=100,
                    help="max replies fetched per thread (0 = top-level only)")
    a = ap.parse_args()
    svc = get_service()

    threads, page = [], None
    while True:
        r = svc.commentThreads().list(part="snippet,replies", videoId=a.video,
                                      maxResults=100, textFormat="plainText",
                                      pageToken=page or "").execute()
        threads.extend(r.get("items", []))
        page = r.get("nextPageToken")
        if not page:
            break

    out = {"video_id": a.video, "thread_count": len(threads), "threads": []}
    for t in threads:
        top = t["snippet"]["topLevelComment"]["snippet"]
        item = {"author": top.get("authorDisplayName"), "likes": top.get("likeCount", 0),
                "published": top.get("publishedAt"), "text": top.get("textDisplay", "")[:2000],
                "reply_count": t["snippet"].get("totalReplyCount", 0), "replies": []}
        if a.max_replies > 0 and item["reply_count"] > 0:
            # replies[] inline may already carry some; fetch full set
            seen, rpage = set(), None
            while len(item["replies"]) < min(item["reply_count"], a.max_replies):
                rr = svc.comments().list(part="snippet", parentId=t["id"],
                                         maxResults=100, textFormat="plainText",
                                         pageToken=rpage or "").execute()
                for c in rr.get("items", []):
                    s = c["snippet"]
                    if c["id"] not in seen:
                        seen.add(c["id"])
                        item["replies"].append({
                            "author": s.get("authorDisplayName"), "likes": s.get("likeCount", 0),
                            "published": s.get("publishedAt"), "text": s.get("textDisplay", "")[:2000]})
                rpage = rr.get("nextPageToken")
                if not rpage:
                    break
        out["threads"].append(item)

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=2, ensure_ascii=False)
    nrep = sum(len(t["replies"]) for t in out["threads"])
    print(json.dumps({"threads": len(out["threads"]), "replies": nrep, "out": a.out}))


if __name__ == "__main__":
    main()
