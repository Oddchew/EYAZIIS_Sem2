"""
Движок синтеза речи на основе gTTS (Google Text-to-Speech API).

Вариант 7: немецкий язык, предметная область — сочинения по литературе.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from gtts import gTTS
from gtts.lang import tts_langs


# Вариант 7 — основной язык: немецкий.
SUPPORTED_LANGS: Dict[str, str] = {
    "de": "Deutsch",
    "en": "English",
    "ru": "Русский",
    "fr": "Français",
}

VOICE_VARIANTS: Dict[str, List[Tuple[str, str]]] = {
    "de": [
        ("com", "Default (de)"),
        ("de", "Germany"),
        ("at", "Austria"),
        ("ch", "Switzerland"),
    ],
    "en": [
        ("com", "US (American)"),
        ("co.uk", "UK (British)"),
        ("com.au", "AU (Australian)"),
    ],
    "ru": [
        ("com", "Default (ru)"),
        ("ru", "Russia"),
    ],
    "fr": [
        ("com", "Default (fr)"),
        ("fr", "France"),
        ("ca", "Canada (Québec)"),
    ],
}


@dataclass
class SynthesisResult:
    """Результат синтеза речи."""
    text: str
    language: str
    language_name: str
    tld: str
    voice_label: str
    slow: bool
    audio_bytes: bytes
    audio_format: str = "mp3"
    char_count: int = 0
    source: str = "manual"
    title: str = ""

    def __post_init__(self):
        if not self.char_count:
            self.char_count = len(self.text)


class TTSEngine:
    """
    Обёртка над gTTS для синтеза речи.

    Алгоритм:
      1. Валидация языка и параметров.
      2. Нормализация текста.
      3. Вызов gTTS с выбранным lang / tld / slow.
      4. Получение байтов MP3 в памяти.
      5. Кэширование по хэшу (text + params).
    """

    MAX_CHARS = 4500

    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = cache_dir
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._available = set(tts_langs().keys())

    def available_languages(self) -> Dict[str, str]:
        return {code: name for code, name in SUPPORTED_LANGS.items() if code in self._available}

    def voices_for(self, lang: str) -> List[Tuple[str, str]]:
        return VOICE_VARIANTS.get(lang, [("com", "Default")])

    def _cache_key(self, text: str, lang: str, tld: str, slow: bool) -> str:
        raw = f"{lang}|{tld}|{int(slow)}|{text}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def synthesize(
        self,
        text: str,
        language: str = "de",
        tld: str = "de",
        slow: bool = False,
        title: str = "",
        source: str = "manual",
    ) -> SynthesisResult:
        text = (text or "").strip()
        if not text:
            raise ValueError("Текст для синтеза пуст.")

        if language not in SUPPORTED_LANGS:
            raise ValueError(f"Язык '{language}' не поддерживается. Доступны: {list(SUPPORTED_LANGS)}")

        if language not in self._available:
            raise ValueError(f"Язык '{language}' недоступен в установленной версии gTTS.")

        if len(text) > self.MAX_CHARS:
            text = text[: self.MAX_CHARS] + "…"

        valid_tlds = {v[0] for v in self.voices_for(language)}
        if tld not in valid_tlds:
            tld = "de" if language == "de" else "com"

        voice_label = next(
            (label for code, label in self.voices_for(language) if code == tld),
            tld,
        )

        audio_bytes: Optional[bytes] = None
        cache_path: Optional[Path] = None

        if self.cache_dir:
            key = self._cache_key(text, language, tld, slow)
            cache_path = self.cache_dir / f"{key}.mp3"
            if cache_path.exists():
                audio_bytes = cache_path.read_bytes()

        if audio_bytes is None:
            tts = gTTS(text=text, lang=language, tld=tld, slow=slow)
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            audio_bytes = buf.getvalue()
            if cache_path is not None:
                cache_path.write_bytes(audio_bytes)

        return SynthesisResult(
            text=text,
            language=language,
            language_name=SUPPORTED_LANGS[language],
            tld=tld,
            voice_label=voice_label,
            slow=slow,
            audio_bytes=audio_bytes,
            title=title or "Синтез",
            source=source,
        )
