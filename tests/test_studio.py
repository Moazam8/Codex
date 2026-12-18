import json
import subprocess
from time import monotonic, sleep

import numpy as np
import pytest
from fastapi.testclient import TestClient

import media
from app import app


@pytest.fixture
def client():
    with TestClient(app, headers={"X-Local-Studio": "1"}) as session:
        yield session


def wait_for_result(client, path):
    until = monotonic() + 60
    while monotonic() < until:
        status = client.get(path).json()
        if status["status"] != "processing":
            return status
        sleep(0.1)
    pytest.fail("render timed out")


def test_local_only(client):
    assert "Turn any footage into" in client.get("/new?_stsgnoredir=1").text
    assert (
        client.get("/api/config", headers={"Host": "unknown.example"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/jobs", headers={"X-Local-Studio": "0"}, content=b"video"
        ).status_code
        == 403
    )
    assert client.post("/api/jobs", content=b"").status_code == 400
    assert client.post("/api/jobs?length=99", content=b"video").status_code == 422
    assert (
        client.post(
            "/api/jobs",
            headers={"Content-Type": "text/plain"},
            content=b"https://unknown.example",
        ).status_code
        == 400
    )


def test_bad_media(client):
    key = client.post("/api/jobs", content=b"no media").json()["id"]
    assert wait_for_result(client, f"/api/jobs/{key}")["status"] == "failed"
    assert client.get(f"/api/jobs/{key}/1.mp4").status_code == 404


@pytest.mark.parametrize(
    "url",
    [
        "http://youtu.be/abcdefghijk",
        "https://youtube.com.evil.invalid/watch?v=abcdefghijk",
        "https://example.com@vimeo.com/123",
        "file:///tmp/movie",
        "https://vimeo.com/123/extra",
    ],
)
def test_reject_links(url):
    with pytest.raises(media.MediaError):
        media.public_video(url)


def test_single_public_video():
    assert (
        media.public_video("https://youtu.be/abcdefghijk?list=ignored")
        == "https://www.youtube.com/watch?v=abcdefghijk"
    )
    assert (
        media.public_video("https://player.vimeo.com/video/123?autoplay=1")
        == "https://vimeo.com/123"
    )


def test_silence_has_no_cues():
    assert media.subtitles(np.zeros(32000)) == ""


def test_render_multiple_real_clips(tmp_path, client):
    raw = tmp_path / "example.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x180:r=8:d=36",
            "-f",
            "lavfi",
            "-i",
            "sine=f=440:d=36",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-c:a",
            "aac",
            raw,
        ],
        check=True,
    )
    r = client.post("/api/jobs?length=15&count=5&ratio=16:9", content=raw.read_bytes())
    assert r.status_code == 202
    path = "/api/jobs/" + r.json()["id"]
    result = wait_for_result(client, path)
    assert result["status"] == "ready", result
    assert len(result["clips"]) == 2
    starts = sorted(c["start"] for c in result["clips"])
    assert starts[0] + 15 <= starts[1] <= 21
    for i in (1, 2):
        url = f"{path}/{i}.mp4"
        assert client.get(url, headers={"Range": "bytes=0-255"}).status_code == 206
        clip = tmp_path / f"{i}.mp4"
        clip.write_bytes(client.get(url).content)
        info = json.loads(
            media.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-of",
                    "json",
                    "-show_entries",
                    "stream=codec_name,width,height:format=duration",
                    clip,
                ]
            )
        )
        video, audio = info["streams"]
        assert video == {"codec_name": "h264", "width": 1280, "height": 720}
        assert audio["codec_name"] == "aac"
        assert float(info["format"]["duration"]) == pytest.approx(15, abs=0.1)
        assert client.get(f"{path}/{i}.srt").status_code == 404
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404
    assert client.get(f"{path}/1.mp4").status_code == 404
