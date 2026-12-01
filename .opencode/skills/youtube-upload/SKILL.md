---
name: YouTube Upload
description: Upload rendered clips to YouTube via Data API v3 resumable upload. Use when publishing finished clips; quota-aware, unlisted-first, verifies processing.
---

# YouTube Upload

Publishes finished clips (`media/out/<job>/clip_NN.mp4`) to the user's channel. Paths relative to workspace root.

## Prerequisites (one time)

- `client_secret.json` in workspace root (OAuth Desktop-app client, installed-app type, chmod 600). Gitignored — never commit, never paste contents anywhere.
- Deps: `google-api-python-client`, `google-auth-oauthlib` (`python3 -m pip install --user …`).
- First run is interactive: `scripts/yt_upload.py --auth-only` prints a Google URL; user opens it, approves (`youtube.upload` + read-only for channel/status checks), token is captured + saved to `token.json` (chmod 600, gitignored, refreshes itself after).

## Rules

- **Quota**: each upload costs **1600 units** of the 10k/day/project pool (~6/day). Check spend before a batch: 5 clips = 8000. Never start a batch that can't finish; verification reads (`videos.list` = 1 unit) are negligible.
- **Privacy first**: default `--privacy unlisted`. `public` ONLY on explicit user call per video.
- **Verify before filing**: after upload, poll `videos.list(part=status)` until `uploadStatus`/`processingStatus` is processed/complete. File only verified IDs.
- **Metadata**: title ≤100 chars (analyst `title` is the source; strip emoji if the channel style is plain). Description template: hook line + source video link + "Shorts cut from <source title>". Tags: from source info-json, max 20. Category `22` (People & Blogs) unless told otherwise. `selfDeclaredMadeForKids: False` is set by the script.
- **Confirm the channel first**: `--auth-only` prints the authed channel — read it back to the user before the first upload of a session.

## Recipes

```bash
# one-time auth + channel check (1 unit)
scripts/yt_upload.py --auth-only

# upload one clip (1600 units)
scripts/yt_upload.py --file media/out/<job>/clip_01.mp4 --title "<analyst title>" \
  --description "<hook + source link>" --tags "tag1,tag2" --privacy unlisted
# -> {"video_id": "...", "url": "https://youtu.be/..."}
```

After each upload: file `{rank, path, video_id, url, privacy}` into the manifest `outputs[]` entry, log quota spend in `notes/experiments.md`.

## Failure modes

- `quotaExceeded` → stop the batch immediately, report how many landed; remainder waits for midnight Pacific reset.
- Auth errors (`invalid_grant`) → delete `token.json` and re-run `--auth-only` (test-mode tokens expire after 7 days until the consent screen leaves testing).
- Never retry a 4xx blindly; 5xx get exponential backoff inside the script (5 attempts).
