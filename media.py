"""Local media analysis, captioning and H.264 export."""

import itertools
import json
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

from setup_model import FILES, MODEL

LIMIT = 1024**3
MAX_SECONDS = 3600
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv"
SAFE = ["-protocol_whitelist", "file", "-format_whitelist", FORMATS]
FF = ["ffmpeg", "-nostdin", "-loglevel", "error", "-threads", "3", *SAFE]


class MediaError(ValueError):
    pass


def run(cmd, **kwargs):
    return subprocess.run(
        cmd, capture_output=True, check=True, timeout=900, **kwargs
    ).stdout


def public_video(url):
    """Only pass canonical single-video URLs to the server-side extractor."""
    parsed = urlsplit(url)
    host = parsed.netloc.lower()
    path = parsed.path
    if parsed.scheme != "https":
        raise MediaError("Use an HTTPS video link.")
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}:
        if path == "/watch":
            key = parse_qs(parsed.query).get("v", [""])[0]
        elif host == "youtu.be" or path.startswith(("/shorts/", "/live/", "/embed/")):
            key = path.rstrip("/").split("/")[-1]
        else:
            key = ""
        if re.fullmatch("[A-Za-z0-9_-]{11}", key):
            return "https://www.youtube.com/watch?v=" + key
    if host in {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}:
        match = re.fullmatch(r"/(?:video/)?(\d{1,14})/?", path)
        if match:
            return "https://vimeo.com/" + match[1]
    raise MediaError("Use a public YouTube or Vimeo video, or upload a file.")


def download(url, directory):
    try:
        run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "--ignore-config",
                "--no-playlist",
                "--no-progress",
                "--no-cache-dir",
                "--max-filesize",
                str(LIMIT),
                "--match-filters",
                f"!is_live & duration <= {MAX_SECONDS}",
                "--retries",
                "1",
                "--socket-timeout",
                "15",
                "--js-runtimes",
                "node",
                "-f",
                "best[height<=1080]/bestvideo[height<=1080]+bestaudio",
                "-o",
                "input.%(ext)s",
                "--",
                public_video(url),
            ],
            cwd=directory,
        )
        files = [
            f
            for f in directory.glob("input.*")
            if f.suffix in {".mp4", ".webm", ".mkv", ".mov"}
        ]
        if len(files) == 1 and files[0].stat().st_size <= LIMIT:
            return files[0]
    except subprocess.CalledProcessError:
        pass
    raise MediaError(
        "Could not import this public video. The provider may restrict downloads. Try uploading a local copy."
    )


def inspect(source):
    try:
        info = json.loads(
            run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    *SAFE,
                    "-show_entries",
                    "stream=codec_type,width,height:format=duration",
                    "-of",
                    "json",
                    source,
                ]
            )
        )
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        seconds = float(info["format"]["duration"])
        if not (
            0 < video["width"] * video["height"] <= 4096 * 2160
            and 0.5 <= seconds <= MAX_SECONDS
        ):
            raise MediaError(
                "Use a video up to 4K, between half a second and one hour long."
            )
        return seconds, any(s["codec_type"] == "audio" for s in info["streams"])
    except (KeyError, StopIteration, subprocess.CalledProcessError) as exc:
        raise MediaError(
            "Could not read the video. Try an MP4, MOV or WebM file."
        ) from exc


def normalize(values):
    return np.clip(values / max(float(np.percentile(values, 95)), 0.001), 0, 1)


def energy(samples, size):
    padded = np.pad(samples, (0, -len(samples) % size))
    return np.sqrt(np.mean(padded.reshape(-1, size) ** 2, axis=1))


def sound(source, start, length, rate):
    raw = run(
        [
            *FF,
            "-ss",
            str(start),
            "-i",
            source,
            "-t",
            str(length),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-f",
            "s16le",
            "-",
        ]
    )
    return np.frombuffer(raw, dtype="<i2").astype("float32") / 32768


def highlights(source, duration, has_audio, length, count):
    """Rank one candidate per time band for diversity, with half-second resolution."""
    if duration <= length:
        return [(0, duration)]
    count = min(count, int(duration // length))
    frames = run(
        [
            *FF,
            "-i",
            source,
            "-t",
            str(duration),
            "-an",
            "-vf",
            "fps=2,scale=48:27,format=gray",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    images = np.frombuffer(frames, dtype="uint8").reshape(-1, 48 * 27)
    if not len(images):
        raise MediaError("Couldn't decode any video frames.")
    motion = np.abs(np.diff(images.astype("float32"), axis=0, prepend=images[:1])).mean(
        axis=1
    )
    size = int(duration * 2)
    activity = np.zeros(size)
    activity[: min(size, len(motion))] = normalize(motion[:size])
    level = np.zeros(size)
    if has_audio:
        samples = sound(source, 0, duration, 8000)
        if len(samples):
            volume = normalize(energy(samples, 4000))
            level[: min(len(volume), size)] = volume[:size]
    width = length * 2
    scores = np.convolve(
        0.45 * activity + 0.55 * level, np.ones(width) / width, mode="valid"
    )
    # Prefer quieter boundaries so the excerpt is less likely to start mid-sentence.
    scores -= 0.09 * (level[: len(scores)] + level[width - 1 :])
    edges = np.linspace(0, size, count + 1, dtype=int)
    picks = []
    for lo, hi in itertools.pairwise(edges):
        start = lo + int(scores[lo : hi - width + 1].argmax())
        picks.append((float(scores[start]), start / 2, length))
    return [(t, length) for _, t, length in sorted(picks, key=lambda x: -x[0])]


@cache
def recognizer():
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_whisper(
        *(str(MODEL / name) for name in FILES), num_threads=3
    )


def timestamp(seconds):
    whole, millis = divmod(round(seconds * 1000), 1000)
    mins, secs = divmod(whole, 60)
    return f"{mins // 60:02}:{mins % 60:02}:{secs:02},{millis:03}"


def subtitles(samples):
    """Split speech at pauses and distribute short phrases over the audible span."""
    levels = energy(samples, 1600)
    start = 0
    cues = []
    while start < len(levels):
        end = len(levels)
        if end - start > 90:
            end = start + 50 + int(levels[start + 50 : start + 90].argmin()) + 1
        voice = np.flatnonzero(levels[start:end] > 0.005)
        if len(voice):
            stream = recognizer().create_stream()
            stream.accept_waveform(16000, samples[start * 1600 : end * 1600])
            recognizer().decode_stream(stream)
            words = stream.result.text.replace("<", "").replace(">", "").split()
            left, right = (start + voice[0]) / 10, (start + voice[-1] + 1) / 10
            for i in range(0, len(words), 4):
                a = left + (right - left) * i / len(words)
                b = left + (right - left) * min(i + 4, len(words)) / len(words)
                cues.append(
                    f"{len(cues) + 1}\n{timestamp(a)} --> {timestamp(b)}\n{' '.join(words[i : i + 4])}\n"
                )
        start = end
    return "\n".join(cues)


def render(source: Path, number, start, length, ratio, captions, has_audio):
    filters = []
    if ratio == "original":
        filters.append(
            "scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2"
        )
    else:
        size = {"9:16": "720:1280", "1:1": "1080:1080", "16:9": "1280:720"}[ratio]
        filters.extend(
            [f"scale={size}:force_original_aspect_ratio=increase", f"crop={size}"]
        )
    filters.append("setsar=1")
    srt = source.parent / f"{number}.srt"
    if has_audio and captions != "off":
        samples = sound(source, start, length, 16000)
        cues = subtitles(samples) if len(samples) else ""
        if cues:
            srt.write_text(cues, encoding="utf-8")
            color = "&H0000FFFF" if captions == "yellow" else "&H00FFFFFF"
            font = 11 if ratio == "9:16" else 16
            style = f"FontName=Arial,FontSize={font},Bold=1,Outline=1,Shadow=0,MarginV=54,PrimaryColour={color}"
            filters.append(f"subtitles={srt.name}:force_style='{style}'")
    run(
        [
            *FF,
            "-ss",
            str(start),
            "-i",
            source,
            "-t",
            str(length),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-map_metadata",
            "-1",
            "-vf",
            ",".join(filters),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "3",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            f"{number}.mp4",
        ],
        cwd=source.parent,
    )
    return {
        "number": number,
        "start": start,
        "length": length,
        "subtitles": srt.exists(),
    }
