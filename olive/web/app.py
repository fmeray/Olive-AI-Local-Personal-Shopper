"""Olive public website: server-rendered pages plus a streaming chat API.

Run locally::

    uvicorn olive.web.app:app --reload

In production the Dockerfile runs uvicorn behind a TLS-terminating proxy.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from ..config import get_settings
from ..utils import get_logger
from .runtime import PRICE_TIERS, Runtime, load_runtime
from .security import RateLimiter, SecurityHeadersMiddleware

log = get_logger(__name__)

HERE = Path(__file__).resolve().parent
SESSION_COOKIE = "olive_session"
MAX_MESSAGE_CHARS = 2000
MAX_IMAGES = 4
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
_GERMAN_HINTS = re.compile(r"\b(ich|und|nicht|eine?n?|der|die|das|für|mit|suche|bitte|unter)\b", re.IGNORECASE)
EXAMPLE_PROMPTS = [
    "A warm coat for the Berlin winter",
    "Minimal pieces for a gallery opening",
    "Sustainable jeans for men",
    "Ein Kleid für eine Hochzeit",
]


class Feedback(BaseModel):
    message_id: str = Field(min_length=1, max_length=64)
    rating: int = Field(ge=0, le=1)


def create_app(runtime_factory: Callable[[], Runtime] = load_runtime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.runtime = runtime_factory()
        yield

    app = FastAPI(title="Olive", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.globals["year"] = 2026
    chat_limiter = RateLimiter(limit=20, window_seconds=60)

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SecurityHeadersMiddleware, hsts=get_settings().is_production)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    def runtime(request: Request) -> Runtime:
        return request.app.state.runtime

    def render(request: Request, name: str, status_code: int = 200, **context) -> HTMLResponse:
        return templates.TemplateResponse(request, name, context, status_code=status_code)

    # -- pages ---------------------------------------------------------------

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        rt = runtime(request)
        featured = [b for b in rt.brands if b.profile_status and b.style_tags][:6]
        return render(request, "home.html", prompts=EXAMPLE_PROMPTS,
                      featured=[(rt.slug_by_brand[b.brand_name.casefold()], b) for b in featured],
                      brand_count=sum(1 for b in rt.brands if b.profile_status))

    @app.get("/brands", response_class=HTMLResponse)
    def brands(request: Request, q: str = "", type: str = "", style: str = "", gender: str = "",
               tier: str = ""):
        rt = runtime(request)
        q = q[:100]
        gender = gender if gender in {"womenswear", "menswear"} else ""
        tier = tier if tier in PRICE_TIERS else ""
        results = rt.filter_brands(q=q, product_type=type, style=style, gender=gender, tier=tier)
        return render(request, "brands.html", results=[(rt.slug_by_brand[b.brand_name.casefold()], b) for b in results],
                      facets=rt.facets(), filters={"q": q, "type": type, "style": style, "gender": gender, "tier": tier},
                      total=len(rt.brands))

    @app.get("/brands/{slug}", response_class=HTMLResponse)
    def brand_page(request: Request, slug: str):
        rt = runtime(request)
        brand = rt.brands_by_slug.get(slug)
        if not brand:
            raise HTTPException(404)
        similar = [(rt.slug_by_brand[b.brand_name.casefold()], b) for b in rt.similar_brands(brand)]
        return render(request, "brand.html", brand=brand, similar=similar)

    @app.get("/map", response_class=HTMLResponse)
    def map_page(request: Request):
        return render(request, "map.html", points=runtime(request).map_points())

    @app.get("/healthz")
    def healthz(request: Request):
        rt = runtime(request)
        return {"status": "ok", "brands": len(rt.brands)}

    # -- API -----------------------------------------------------------------

    @app.post("/api/chat")
    async def chat(request: Request, message: str = Form(""), images: list[UploadFile] = File(default=[])):
        rt = runtime(request)
        client = request.client.host if request.client else "unknown"
        if not chat_limiter.allow(client):
            raise HTTPException(429, "Too many messages. Please wait a minute.")
        message = message.strip()
        images = [image for image in images if image.filename]
        if not message and not images:
            raise HTTPException(400, "Write a message or add a photo.")
        if len(message) > MAX_MESSAGE_CHARS:
            raise HTTPException(413, f"Messages are limited to {MAX_MESSAGE_CHARS} characters.")
        if len(images) > MAX_IMAGES:
            raise HTTPException(413, f"Up to {MAX_IMAGES} photos per message.")

        limit = rt.settings.max_upload_mb * 1024 * 1024
        parts: list[dict] = []
        for image in images:
            if image.content_type not in ALLOWED_IMAGE_TYPES:
                raise HTTPException(415, "Photos must be PNG, JPEG or WebP.")
            data = await image.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, f"Photos must be under {rt.settings.max_upload_mb} MB.")
            encoded = base64.b64encode(data).decode("ascii")
            parts.append({"type": "image_url", "image_url": {"url": f"data:{image.content_type};base64,{encoded}"}})
        content: str | list[dict] = (
            [{"type": "text", "text": message or "What would go well with this?"}, *parts] if parts else message
        )

        session = request.cookies.get(SESSION_COOKIE) or ""
        if not re.fullmatch(r"[0-9a-f]{32}", session):
            session = uuid4().hex
        thread_id = f"web-{session}"
        message_id = uuid4().hex

        def events() -> Iterator[str]:
            answer = []
            try:
                for chunk in rt.agent.answer_stream(content, thread_id=thread_id):
                    answer.append(chunk)
                    yield _sse("token", {"text": chunk})
                cards = [rt.card(item) for item in rt.agent.results_for(thread_id)[:12]]
                if cards:
                    yield _sse("results", {"cards": cards})
                yield _sse("done", {"message_id": message_id})
            except Exception:
                log.exception("Chat turn failed for %s", thread_id)
                yield _sse("error", {"message": "Something went wrong on our side. Please try again."})
            finally:
                _log_turn(rt, thread_id, message, len(parts), "".join(answer))

        response = StreamingResponse(events(), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        response.set_cookie(SESSION_COOKIE, session, max_age=60 * 60 * 24 * 30, httponly=True,
                            samesite="lax", secure=rt.settings.is_production)
        return response

    @app.post("/api/chat/reset")
    def reset(request: Request):
        response = JSONResponse({"ok": True})
        response.delete_cookie(SESSION_COOKIE)
        return response

    @app.post("/api/feedback")
    def feedback(request: Request, body: Feedback):
        session = request.cookies.get(SESSION_COOKIE) or "anonymous"
        runtime(request).db.record_feedback(f"web-{session}", body.message_id, body.rating)
        return {"ok": True}

    # -- errors --------------------------------------------------------------

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
        return render(request, "error.html", status_code=exc.status_code, code=exc.status_code,
                      message="This page doesn't exist." if exc.status_code == 404 else "Something went wrong.")

    return app


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _log_turn(rt: Runtime, thread_id: str, text: str, image_count: int, answer: str) -> None:
    """Persist the turn's text only; uploaded photos are never stored."""
    try:
        user = text + (f"\n[{image_count} image(s) omitted]" if image_count else "")
        turn = [{"role": "user", "content": user}]
        if answer:
            turn.append({"role": "assistant", "content": answer})
        language = "de" if len(_GERMAN_HINTS.findall(text)) >= 2 else "en"
        rt.db.log_chat(thread_id, language, turn, rt.agent.tools_for(thread_id), rt.settings.gemini_model)
    except Exception:
        log.exception("Failed to persist chat log")


app = create_app()
