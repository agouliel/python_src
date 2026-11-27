import argparse
import json
import subprocess
from pathlib import Path


def get_duration_seconds(input_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def compress_to_max_mb(
    input_path: Path,
    output_path: Path,
    max_mb: float = 10.0,
    audio_kbps: int = 96,
    safety_ratio: float = 0.93,
) -> None:
    duration = get_duration_seconds(input_path)
    if duration <= 0:
        raise ValueError("Invalid video duration.")

    target_total_bits = max_mb * 1024 * 1024 * 8 * safety_ratio
    total_kbps = target_total_bits / duration / 1000.0

    video_kbps = max(int(total_kbps - audio_kbps), 100)
    bufsize_kbps = video_kbps * 2

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-c:v",
        "libx264",
        "-b:v",
        f"{video_kbps}k",
        "-maxrate",
        f"{video_kbps}k",
        "-bufsize",
        f"{bufsize_kbps}k",
        "-preset",
        "medium",
        "-c:a",
        "aac",
        "-b:a",
        f"{audio_kbps}k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    subprocess.run(cmd, check=True)

    actual_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"Done: {output_path} ({actual_mb:.2f} MB, target video bitrate: {video_kbps}k)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Re-encode a video with ffmpeg to fit under a target size in MB."
    )
    parser.add_argument("input_video", type=Path, help="Path to the input video file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Path to the output video file (default: <input_stem>_under_<max_mb>mb.mp4)",
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=10.0,
        help="Target maximum file size in MB (default: 10.0)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.input_video.is_file():
        raise FileNotFoundError(f"Input video not found: {args.input_video}")

    if args.output is not None:
        output_path = args.output
    else:
        size_label = f"{args.max_mb:g}".replace(".", "_")
        output_path = args.input_video.with_name(
            f"{args.input_video.stem}_under_{size_label}mb.mp4"
        )

    compress_to_max_mb(args.input_video, output_path, max_mb=args.max_mb)


if __name__ == "__main__":
    main()

