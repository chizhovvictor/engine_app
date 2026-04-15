import os
import json
import yt_dlp
from pathlib import Path
from typing import Set, List, Dict
import time

CHANNELS = [
    # "https://www.youtube.com/@GANGSTERGANGMUSIC",
    "https://www.youtube.com/@GangsterSquad.Official", 
    # "https://www.youtube.com/@hartnettmedia"
]

DOWNLOAD_DIR = Path("downloads")
STATE_FILE = Path("downloaded_videos.json")

MAX_DOWNLOADS_PER_RUN = 3
MAX_RETRIES = 3


# -------------------------
# STATE MANAGEMENT
# -------------------------

def load_downloaded() -> Set[str]:
    if not STATE_FILE.exists():
        return set()

    try:
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    except json.JSONDecodeError:
        # fallback if file corrupted
        return set()


def save_downloaded(downloaded: Set[str]):
    tmp_file = STATE_FILE.with_suffix(".tmp")

    with open(tmp_file, "w") as f:
        json.dump(sorted(downloaded), f, indent=2)

    tmp_file.replace(STATE_FILE)


# -------------------------
# YT-DLP HELPERS
# -------------------------

def get_latest_videos(channel_url: str, limit: int = 10) -> List[Dict]:
    ydl_opts = {
        "quiet": True,
        "extract_flat": True,
        "playlistend": limit,
        "skip_download": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(channel_url, download=False)
        return info.get("entries", []) or []


def is_valid_video(entry: Dict) -> bool:
    if not entry:
        return False

    video_id = entry.get("id")
    if not video_id:
        return False

    url = entry.get("url", "") or ""

    # basic Shorts filtering (not perfect but practical)
    if "shorts" in url:
        return False

    return True


# -------------------------
# DOWNLOAD CORE
# -------------------------

def download_video(video_url: str, video_id: str):
    DOWNLOAD_DIR.mkdir(exist_ok=True)

    ydl_opts = {
        "format": "bestvideo+bestaudio/best",
        "merge_output_format": "mp4",
        "outtmpl": str(DOWNLOAD_DIR / "%(id)s.%(ext)s"),
        "extractor_args": {
            "youtube": {
                "js_runtimes": "deno"
            }
        }
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([video_url])


def download_with_retry(video_url: str, video_id: str):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            download_video(video_url, video_id)
            return True

        except Exception as e:
            print(f"[Retry {attempt}] Failed {video_url}: {e}")
            time.sleep(2 * attempt)

    return False


# -------------------------
# MAIN PIPELINE
# -------------------------

def main():
    downloaded = load_downloaded()
    downloaded_this_run = 0

    for channel in CHANNELS:
        print(f"\n📡 Checking channel: {channel}")

        try:
            videos = get_latest_videos(channel)
        except Exception as e:
            print(f"❌ Failed to fetch channel: {e}")
            continue

        for video in videos:
            if not is_valid_video(video):
                continue

            video_id = video["id"]

            if video_id in downloaded:
                continue

            video_url = f"https://www.youtube.com/watch?v={video_id}"

            print(f"⬇️ Downloading: {video_url}")

            success = download_with_retry(video_url, video_id)

            if success:
                downloaded.add(video_id)
                save_downloaded(downloaded)

                downloaded_this_run += 1

                if downloaded_this_run >= MAX_DOWNLOADS_PER_RUN:
                    print("\n🚀 Run limit reached")
                    return
            else:
                print(f"❌ Failed permanently: {video_url}")

    print("\n✅ Done")


if __name__ == "__main__":
    main()