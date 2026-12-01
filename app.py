import asyncio
import re
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from gif_engine import ASPECT_RATIOS, EFFECT_CHOICES, convert_image_bytes_to_gif

BASE_DIR = Path(__file__).resolve().parent
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

app = FastAPI(title="gif studio", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _safe_gif_filename(raw_name: str) -> str:
    stem = Path(raw_name or "animation").stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
    return f"{cleaned or 'animation'}.gif"


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "effects": EFFECT_CHOICES,
            "aspects": list(ASPECT_RATIOS.keys()),
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/convert")
async def convert_to_gif(
    request: Request,
    filename: str = Query(default="image.png"),
    effect: str = Query(default="cinematic"),
    focus_x: float = Query(default=0.5, ge=0.0, le=1.0),
    focus_y: float = Query(default=0.5, ge=0.0, le=1.0),
    intensity: float = Query(default=1.0, ge=0.0, le=2.5),
    frames: int = Query(default=36, ge=2, le=72),
    fps: int = Query(default=20, ge=1, le=30),
    max_size: int = Query(default=640, ge=100, le=1000),
    aspect: str = Query(default="original"),
    bg_color: str = Query(default="#ffffff"),
):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_UPLOAD_BYTES:
        return JSONResponse(
            status_code=413,
            content={"detail": "Image exceeds the 15 MB upload limit."},
        )

    image_bytes = await request.body()
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        return JSONResponse(
            status_code=413,
            content={"detail": "Image exceeds the 15 MB upload limit."},
        )

    try:
        gif_bytes, meta = await asyncio.to_thread(
            convert_image_bytes_to_gif,
            image_bytes=image_bytes,
            effect=effect,
            focus_x=focus_x,
            focus_y=focus_y,
            intensity=intensity,
            num_frames=frames,
            fps=fps,
            max_size=max_size,
            aspect=aspect,
            bg_color=bg_color,
        )
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"detail": "Could not process the uploaded file. Please upload a valid JPG, JPEG, or PNG image."},
        )

    download_name = _safe_gif_filename(filename)
    headers = {
        "Content-Disposition": f'attachment; filename="{download_name}"',
        "X-Gif-Width": str(meta["width"]),
        "X-Gif-Height": str(meta["height"]),
        "X-Gif-Size-Bytes": str(meta["size_bytes"]),
        "X-Render-Seconds": str(meta["render_seconds"]),
        "Cache-Control": "no-store",
    }
    return Response(content=gif_bytes, media_type="image/gif", headers=headers)
