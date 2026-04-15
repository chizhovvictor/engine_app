import subprocess
import random
import shutil
import json
from pathlib import Path

INPUT_DIR = Path("downloads")
TEMP_DIR = Path("temp")
OUT_DIR = Path("processed")
MUSIC = Path("assets/music.wav")

SKIP_FIRST = 25
CLIP_LEN = 2.2
TRANSITION_LEN = 0.18
MIN_FINAL = 15
MAX_FINAL = 25
TARGET_W = 1080
TARGET_H = 1920
FPS = 30


def run(cmd):
    subprocess.run(cmd, check=True)


def init_dirs():
    for d in [TEMP_DIR, OUT_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def cleanup_temp():
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)


def get_videos():
    return sorted(INPUT_DIR.glob("*.mp4"))


def ffprobe_duration(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def base_vertical_filter(extra: str = "") -> str:
    base = (
        f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H}"
    )
    return f"{base},{extra}" if extra else base


def random_clip_effect() -> str:
    extra = random.choice([
        "",
        "eq=contrast=1.08:saturation=1.18:brightness=0.02",
        "scale=1140:2020,crop=1080:1920",
        "gblur=sigma=0.25,eq=contrast=1.06:saturation=1.12",
        "scale=1180:2100,crop=1080:1920,eq=contrast=1.04:saturation=1.15",
    ])
    return base_vertical_filter(extra)


def extract_clip(src: Path, start: float, duration: float, out: Path):
    vf = random_clip_effect()
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(src),
        "-t", str(duration),
        "-vf", vf,
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-vsync", "cfr",
        str(out),
    ]
    run(cmd)


def build_transition(src_clip: Path, out: Path, effect: str):
    # Делаем transition-клип ИЗ КОНЦА предыдущего клипа.
    # Так он выглядит как связка, а не как отдельный чужой кадр.
    clip_dur = ffprobe_duration(src_clip)
    start = max(0.0, clip_dur - TRANSITION_LEN)

    if effect == "flash":
        vf = (
            base_vertical_filter(
                "eq=brightness=0.18:contrast=1.25:saturation=1.4"
            )
        )
    elif effect == "zoom":
        vf = (
            base_vertical_filter(
                "scale=1260:2240,crop=1080:1920,eq=contrast=1.08:saturation=1.18"
            )
        )
    elif effect == "glitch":
        vf = (
            base_vertical_filter(
                "eq=contrast=1.22:saturation=1.45,unsharp=5:5:0.8:5:5:0.0"
            )
        )
    else:
        vf = base_vertical_filter()

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(src_clip),
        "-t", str(TRANSITION_LEN),
        "-vf", vf,
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-vsync", "cfr",
        str(out),
    ]
    run(cmd)


def concat_files(files: list[Path], out: Path):
    list_file = TEMP_DIR / "concat_list.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for item in files:
            f.write(f"file '{item.resolve()}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-vsync", "cfr",
        str(out),
    ]
    run(cmd)


def trim_video(video: Path, out: Path, duration: int):
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video),
        "-t", str(duration),
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-vsync", "cfr",
        str(out),
    ]
    run(cmd)


def add_music(video: Path, out: Path, duration: int):
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video),
        "-i", str(MUSIC),
        "-filter_complex",
        f"[1:a]atrim=0:{duration},asetpts=N/SR/TB,volume=0.9[a1]",
        "-map", "0:v",
        "-map", "[a1]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-ar", "48000",
        "-t", str(duration),
        str(out),
    ]
    run(cmd)


def score_candidate(start_time: float, index: int) -> float:
    # Hook-first без AI: немного случайности, немного приоритета на более ранние/разные моменты.
    return (
        random.uniform(0.0, 1.0)
        + (0.2 if index % 2 == 0 else 0.0)
        + random.uniform(0.0, 0.3)
    )


def select_hook_first_candidates(video: Path, final_len: int) -> list[tuple[float, float]]:
    approx_unit = CLIP_LEN + TRANSITION_LEN
    needed = int(final_len / approx_unit) + 2
    needed = max(6, needed)

    candidates = []
    for i in range(needed * 2):
        start = SKIP_FIRST + random.randint(0, 120)
        score = score_candidate(start, i)
        candidates.append((start, score))

    candidates.sort(key=lambda x: x[1], reverse=True)

    hooks = candidates[:2]
    rest = candidates[2:]
    random.shuffle(rest)

    selected = hooks + rest[:needed - len(hooks)]
    return [(start, score) for start, score in selected]


def process(video: Path):
    final_len = random.randint(MIN_FINAL, MAX_FINAL)

    selected = select_hook_first_candidates(video, final_len)

    rendered_parts: list[Path] = []

    for idx, (start, _score) in enumerate(selected):
        clip_path = TEMP_DIR / f"{video.stem}_clip_{idx}.mp4"
        extract_clip(video, start, CLIP_LEN, clip_path)
        rendered_parts.append(clip_path)

        if idx < len(selected) - 1:
            transition_type = random.choice(["flash", "zoom", "glitch"])
            tr_path = TEMP_DIR / f"{video.stem}_tr_{idx}.mp4"
            build_transition(clip_path, tr_path, transition_type)
            rendered_parts.append(tr_path)

    merged = TEMP_DIR / f"{video.stem}_merged.mp4"
    concat_files(rendered_parts, merged)

    trimmed = TEMP_DIR / f"{video.stem}_trimmed.mp4"
    trim_video(merged, trimmed, final_len)

    final = OUT_DIR / f"short_{video.stem}.mp4"
    add_music(trimmed, final, final_len)

    print(f"🔥 DONE: {final}")


def main():
    init_dirs()
    cleanup_temp()

    videos = get_videos()
    if not videos:
        print("No videos found in downloads/")
        return

    for video in videos:
        print(f"Processing: {video}")
        process(video)

    cleanup_temp()
    print("🧹 temp cleaned")


if __name__ == "__main__":
    main()