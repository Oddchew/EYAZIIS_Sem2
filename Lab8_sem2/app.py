#!/usr/bin/env python3
"""
Автоматизированная система синтеза речи.
Лабораторная работа №8 · Вариант 7.

Язык: немецкий (Deutsch).
Предметная область: сочинения по литературе.

Технологии:
  - FastAPI + Jinja2 (веб-интерфейс в стиле Lab3)
  - gTTS (Google Text-to-Speech API) — синтез речи
  - Кэширование аудио по хэшу параметров
"""

import base64
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from models.tts_engine import SUPPORTED_LANGS, TTSEngine, VOICE_VARIANTS

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SAMPLES = BASE / "samples"
CACHE = DATA / "audio_cache"
DATA.mkdir(exist_ok=True)
CACHE.mkdir(exist_ok=True)

templates = Jinja2Templates(directory=str(BASE / "templates"))

engine = TTSEngine(cache_dir=CACHE)
history: List[dict] = []
HISTORY_FILE = DATA / "history.json"


def _load_history():
    global history
    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            history = []


def _save_history():
    HISTORY_FILE.write_text(
        json.dumps(history[-80:], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _load_samples() -> List[dict]:
    """Загружает образцы текстов из samples/."""
    items = []
    if not SAMPLES.exists():
        return items
    for path in sorted(SAMPLES.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        title = path.stem
        lang = "en"
        domain = ""
        body_lines = []
        for line in text.splitlines():
            if line.startswith("Title:"):
                title = line[6:].strip()
            elif line.startswith("Language:"):
                lang = line[9:].strip().lower()
            elif line.startswith("Domain:"):
                domain = line[7:].strip()
            elif line.strip() and not line.startswith(("Title:", "Language:", "Domain:")):
                body_lines.append(line)
        body = "\n".join(body_lines).strip()
        items.append({
            "id": path.stem,
            "title": title,
            "language": lang,
            "domain": domain,
            "text": body,
            "preview": body[:160] + ("…" if len(body) > 160 else ""),
        })
    return items


SAMPLES_LIST = _load_samples()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_history()
    yield


app = FastAPI(
    title="Система синтеза речи",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")


def _render(request: Request, name: str, **ctx):
    context = {"request": request}
    context.update(ctx)
    return templates.TemplateResponse(request, name, context)


def _audio_b64(result) -> str:
    return base64.b64encode(result.audio_bytes).decode("ascii")


def _add_history(result, source_id: str = ""):
    history.append({
        "ts": datetime.now().isoformat(timespec="seconds"),
        "source": source_id or result.source,
        "title": result.title,
        "language": result.language,
        "voice": result.voice_label,
        "slow": result.slow,
        "chars": result.char_count,
    })
    _save_history()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return _render(
        request, "index.html",
        active="home",
        samples=SAMPLES_LIST,
        languages=SUPPORTED_LANGS,
        history_count=len(history),
    )


@app.get("/synthesize", response_class=HTMLResponse)
async def synthesize_page(request: Request):
    return _render(
        request, "synthesize.html",
        active="synthesize",
        languages=SUPPORTED_LANGS,
        voices=VOICE_VARIANTS,
        default_lang="de",
        default_tld="de",
    )


@app.post("/synthesize", response_class=HTMLResponse)
async def synthesize_submit(
    request: Request,
    text: Optional[str] = Form(None),
    language: Optional[str] = Form("en"),
    tld: Optional[str] = Form("com"),
    slow: Optional[str] = Form(None),
    title: Optional[str] = Form("Синтез"),
    file: Optional[UploadFile] = File(None),
):
    content = ""
    src_name = (title or "Синтез").strip() or "Синтез"

    if file and file.filename:
        raw = await file.read()
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            content = raw.decode("latin-1", errors="replace")
        src_name = file.filename
    elif text and text.strip():
        content = text.strip()
    else:
        return _render(
            request, "synthesize.html",
            active="synthesize",
            languages=SUPPORTED_LANGS,
            voices=VOICE_VARIANTS,
            default_lang=language or "de",
            default_tld=tld or "de",
            error="Введите текст или загрузите файл (.txt).",
        )

    is_slow = slow in ("1", "true", "on", "yes")

    try:
        result = engine.synthesize(
            text=content,
            language=language or "de",
            tld=tld or "de",
            slow=is_slow,
            title=src_name,
            source="upload" if file and file.filename else "manual",
        )
    except Exception as exc:
        return _render(
            request, "synthesize.html",
            active="synthesize",
            languages=SUPPORTED_LANGS,
            voices=VOICE_VARIANTS,
            default_lang=language or "de",
            default_tld=tld or "de",
            error=str(exc),
            text=content,
        )

    _add_history(result, source_id=src_name)
    audio_b64 = _audio_b64(result)

    return _render(
        request, "result.html",
        active="synthesize",
        result=result,
        audio_b64=audio_b64,
        languages=SUPPORTED_LANGS,
    )


@app.get("/sample/{sample_id}", response_class=HTMLResponse)
async def synthesize_sample(
    request: Request,
    sample_id: str,
    language: Optional[str] = None,
    tld: Optional[str] = None,
    slow: Optional[str] = None,
):
    sample = next((s for s in SAMPLES_LIST if s["id"] == sample_id), None)
    if not sample:
        return _render(
            request, "index.html",
            active="home",
            samples=SAMPLES_LIST,
            languages=SUPPORTED_LANGS,
            history_count=len(history),
            error="Образец не найден.",
        )

    lang = language or sample["language"]
    is_slow = slow in ("1", "true", "on", "yes")
    voice_tld = tld or "de"

    try:
        result = engine.synthesize(
            text=sample["text"],
            language=lang,
            tld=voice_tld,
            slow=is_slow,
            title=sample["title"],
            source=sample["id"],
        )
    except Exception as exc:
        return _render(
            request, "index.html",
            active="home",
            samples=SAMPLES_LIST,
            languages=SUPPORTED_LANGS,
            history_count=len(history),
            error=str(exc),
        )

    _add_history(result, source_id=sample["id"])
    return _render(
        request, "result.html",
        active="home",
        result=result,
        audio_b64=_audio_b64(result),
        sample=sample,
        languages=SUPPORTED_LANGS,
    )


@app.get("/audio/{sample_id}")
async def audio_endpoint(
    sample_id: str,
    language: str = "de",
    tld: str = "de",
    slow: str = "0",
):
    """Прямая отдача MP3 (для <audio src=...>)."""
    sample = next((s for s in SAMPLES_LIST if s["id"] == sample_id), None)
    if not sample:
        return Response(content=b"", status_code=404)

    is_slow = slow in ("1", "true", "on", "yes")
    try:
        result = engine.synthesize(
            text=sample["text"],
            language=language or sample["language"],
            tld=tld,
            slow=is_slow,
            title=sample["title"],
            source=sample["id"],
        )
    except Exception:
        return Response(content=b"", status_code=500)

    return Response(
        content=result.audio_bytes,
        media_type="audio/mpeg",
        headers={"Content-Disposition": f'inline; filename="{sample_id}.mp3"'},
    )


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request):
    return _render(
        request, "history.html",
        active="history",
        history=list(reversed(history)),
        languages=SUPPORTED_LANGS,
    )


@app.get("/help", response_class=HTMLResponse)
async def help_page(request: Request):
    return _render(
        request, "help.html",
        active="help",
        languages=SUPPORTED_LANGS,
        voices=VOICE_VARIANTS,
    )


@app.get("/api/voices/{lang}")
async def api_voices(lang: str):
    """JSON: список голосов (tld) для выбранного языка."""
    return {"lang": lang, "voices": VOICE_VARIANTS.get(lang, [("com", "Default")])}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
