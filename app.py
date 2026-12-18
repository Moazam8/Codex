"""Single-user local web app. Media lives in temporary, unguessable job directories."""

import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

import media
import setup_model

STATIC = Path(__file__).resolve().parent / "static"
jobs = {}


@asynccontextmanager
async def lifespan(app):
    with ThreadPoolExecutor(max_workers=1) as pool:
        app.state.pool = pool
        yield
    for job in jobs.values():
        job["temp"].cleanup()
    jobs.clear()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def local_only(request: Request, call_next):
    if (
        request.method in {"POST", "DELETE"}
        and request.headers.get("x-local-studio") != "1"
    ):
        return JSONResponse(
            {"detail": "Use the local app to start or remove a job."}, status_code=403
        )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
@app.get("/new")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def config():
    return {"captions": setup_model.installed(), "limit": media.LIMIT}


def process(job, url, mode, length, count, ratio, captions):
    folder = Path(job["temp"].name)
    source = folder / "input"
    try:
        if url:
            job["message"] = "Importing video"
            source = media.download(url, folder)
        job.update(message="Reading video", progress=7)
        duration, audio = media.inspect(source)
        if mode == "edit":
            if duration > 600:
                raise media.MediaError(
                    "Auto-edit supports up to 10 minutes. Use Get free clips for longer footage."
                )
            cuts = [(0, duration)]
        else:
            job.update(message="Finding highlights", progress=12)
            cuts = media.highlights(source, duration, audio, length, count)
        for i, (start, seconds) in enumerate(cuts, 1):
            job.update(
                message=f"Rendering {i} of {len(cuts)}",
                progress=30 + (i - 1) * 68 // len(cuts),
            )
            clip = media.render(source, i, start, seconds, ratio, captions, audio)
            job["clips"].append(clip)
        job.update(progress=100, message="Video ready", status="ready")
    except media.MediaError as exc:
        job.update(message=str(exc), status="failed")
    except Exception:
        logging.getLogger(__name__).exception("Media processing failed")
        job.update(
            message="Processing failed. Check your FFmpeg installation and source video.",
            status="failed",
        )
    finally:
        source.unlink(missing_ok=True)
        job["finished"] = monotonic()


def clean_expired():
    for key, job in list(jobs.items()):
        if monotonic() - job.get("finished", monotonic()) > 3600:
            jobs.pop(key)["temp"].cleanup()


@app.post("/api/jobs", status_code=202)
async def submit(
    request: Request,
    mode: Literal["clip", "edit"] = "clip",
    length: Literal["15", "30", "60"] = "30",
    count: int = Query(3, ge=1, le=10),
    ratio: Literal["9:16", "16:9", "1:1", "original"] = "9:16",
    captions: Literal["white", "yellow", "off"] = "off",
):
    clean_expired()
    if captions != "off" and not setup_model.installed():
        raise HTTPException(409, "Install the English model or turn captions off.")
    if sum("finished" not in j for j in jobs.values()) >= 3 or len(jobs) >= 20:
        raise HTTPException(
            429, "Too many projects. Finish or remove an older project first."
        )
    key = token_hex(16)
    temp = TemporaryDirectory(prefix="local-clips-")
    job = jobs[key] = {
        "temp": temp,
        "status": "processing",
        "progress": 0,
        "message": "Queued",
        "clips": [],
    }
    try:
        link = request.headers.get("content-type") == "text/plain"
        size, url = 0, ""
        source = Path(temp.name) / "input"
        with source.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > (2048 if link else media.LIMIT):
                    raise HTTPException(413, "Video or link exceeds the upload limit.")
                out.write(chunk)
        if not size:
            raise HTTPException(400, "Choose a nonempty video file.")
        if link:
            try:
                url = media.public_video(source.read_text().strip())
            except ValueError as exc:
                raise HTTPException(
                    400, "Enter a valid public YouTube or Vimeo video link."
                ) from exc
            source.unlink()
        request.app.state.pool.submit(
            process, job, url, mode, int(length), count, ratio, captions
        )
        return {"id": key}
    except BaseException:
        jobs.pop(key)["temp"].cleanup()
        raise


def lookup(key):
    if key not in jobs:
        raise HTTPException(404, "This project is no longer available.")
    return jobs[key]


@app.get("/api/jobs/{key}")
async def status(key: str):
    job = lookup(key)
    return {k: job[k] for k in ("status", "progress", "message", "clips")}


@app.get("/api/jobs/{key}/{number}.{ext}")
async def output(key: str, number: int, ext: Literal["mp4", "srt"]):
    job = lookup(key)
    path = Path(job["temp"].name) / f"{number}.{ext}"
    if not 1 <= number <= len(job["clips"]) or not path.is_file():
        raise HTTPException(404, "Clip unavailable")
    return FileResponse(
        path, media_type="video/mp4" if ext == "mp4" else "application/x-subrip"
    )


@app.delete("/api/jobs/{key}")
async def remove(key: str):
    job = lookup(key)
    if "finished" not in job:
        raise HTTPException(409, "Wait for the job to finish.")
    jobs.pop(key)["temp"].cleanup()
    return {"removed": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=3000)
