from __future__ import annotations

import asyncio
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

TIME_SLOTS = {
    "morning": {"hours": (7, 9), "mood": "excited", "energy": 0.7, "genres": ["pop", "dance"]},
    "work_am": {"hours": (9, 12), "mood": "focused", "energy": 0.4, "genres": ["ambient", "lo-fi"]},
    "lunch": {"hours": (12, 14), "mood": "relaxed", "energy": 0.5, "genres": ["pop", "jazz"]},
    "work_pm": {"hours": (14, 18), "mood": "focused", "energy": 0.45, "genres": ["ambient", "electronic"]},
    "evening": {"hours": (18, 22), "mood": "happy", "energy": 0.6, "genres": ["pop", "rock", "indie"]},
    "night": {"hours": (22, 24), "mood": "relaxed", "energy": 0.3, "genres": ["ambient", "classical"]},
    "late_night": {"hours": (0, 7), "mood": "relaxed", "energy": 0.2, "genres": ["ambient", "lo-fi"]},
}


def get_current_slot() -> dict:
    hour = datetime.now().hour
    for name, slot in TIME_SLOTS.items():
        start, end = slot["hours"]
        if start <= hour < end:
            return {"name": name, **slot}
    return {"name": "default", "hours": (0, 24), "mood": "relaxed", "energy": 0.5, "genres": ["pop"]}


def get_today_plan() -> list[dict]:
    plan = []
    for name, slot in TIME_SLOTS.items():
        start, end = slot["hours"]
        plan.append({
            "slot": name,
            "time_range": f"{start:02d}:00-{end:02d}:00",
            "mood": slot["mood"],
            "energy": slot["energy"],
            "genres": slot["genres"],
        })
    return plan


class Scheduler:
    def __init__(self):
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())
        logger.info("Scheduler started")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Scheduler stopped")

    async def _loop(self):
        while self._running:
            try:
                slot = get_current_slot()
                logger.debug(f"Current time slot: {slot['name']}")
                await asyncio.sleep(900)  # check every 15 minutes
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Scheduler error: {e}")
                await asyncio.sleep(60)


scheduler = Scheduler()
