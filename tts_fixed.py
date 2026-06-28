from __future__ import annotations

import asyncio
import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import edge_tts

logger = logging.getLogger(__name__)

STATIC_TTS_DIR = Path("static/tts")
STATIC_TTS_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "zh-CN-YunxiNeural"

_executor = ThreadPoolExecutor(max_workers=2)


def _synthesize_in_thread(text: str, voice: str, output_path: str) -> bool:
    async def _do():
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(output_path)

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_do())
        return True
    except Exception as e:
        logger.warning(f"edge-tts thread synthesis failed: {e}")
        return False
    finally:
        loop.close()


class TTSService:
    def __init__(self, voice: str = VOICE):
        self.voice = voice

    def _cache_key(self, text: str) -> str:
        return hashlib.md5(f"{self.voice}:{text}".encode()).hexdigest()

    def _cache_path(self, text: str) -> Path:
        key = self._cache_key(text)
        return STATIC_TTS_DIR / f"{key}.mp3"

    async def synthesize(self, text: str) -> str | None:
        if not text or not text.strip():
            return None
        cache_file = self._cache_path(text)
        if cache_file.exists() and cache_file.stat().st_size > 100:
            return f"/static/tts/{cache_file.name}"
        try:
            loop = asyncio.get_event_loop()
            success = await asyncio.wait_for(
                loop.run_in_executor(
                    _executor,
                    _synthesize_in_thread,
                    text,
                    self.voice,
                    str(cache_file),
                ),
                timeout=30,
            )
            if not success:
                cache_file.unlink(missing_ok=True)
                return None
            if not cache_file.exists() or cache_file.stat().st_size < 100:
                logger.warning("edge-tts produced empty/missing file")
                cache_file.unlink(missing_ok=True)
                return None
            return f"/static/tts/{cache_file.name}"
        except asyncio.TimeoutError:
            logger.warning("edge-tts synthesis timed out")
            cache_file.unlink(missing_ok=True)
            return None
        except Exception as e:
            logger.warning(f"TTS synthesis failed: {e}")
            cache_file.unlink(missing_ok=True)
            return None


tts_service = TTSService()
