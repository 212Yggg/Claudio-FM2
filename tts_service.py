from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

TTS_CACHE_DIR = Path("data/tts_cache")
TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

FISH_API_URL = "https://api.fish.audio/v1/tts"


class TTSService:
    def __init__(self):
        self.api_key = settings.fish_tts_api_key
        self.voice_id = settings.fish_tts_voice_id

    def _cache_key(self, text: str) -> str:
        return hashlib.md5(f"{self.voice_id}:{text}".encode()).hexdigest()

    def _cache_path(self, text: str) -> Path:
        key = self._cache_key(text)
        return TTS_CACHE_DIR / f"{key}.mp3"

    async def synthesize(self, text: str) -> str | None:
        if not self.api_key or not self.voice_id:
            logger.debug("TTS disabled: missing api_key or voice_id")
            return None

        cache_file = self._cache_path(text)
        if cache_file.exists():
            return f"/static/tts/{cache_file.name}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    FISH_API_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "reference_id": self.voice_id,
                        "text": text,
                        "format": "mp3",
                    },
                )
                resp.raise_for_status()
                cache_file.write_bytes(resp.content)
                return f"/static/tts/{cache_file.name}"
        except Exception as e:
            logger.warning(f"TTS synthesis failed: {e}")
            return None


tts_service = TTSService()
