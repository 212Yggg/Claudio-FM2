from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_memory import AgentMemory
from app.models.playback_event import PlaybackEvent
from app.models.station import Station
from app.models.track import Track
from app.models.user import User


def _get_time_period() -> str:
    hour = datetime.now().hour
    if 6 <= hour < 9:
        return "morning"
    elif 9 <= hour < 12:
        return "work_morning"
    elif 12 <= hour < 14:
        return "lunch"
    elif 14 <= hour < 18:
        return "work_afternoon"
    elif 18 <= hour < 22:
        return "evening"
    else:
        return "night"


def _get_day_type() -> str:
    weekday = datetime.now().weekday()
    return "weekend" if weekday >= 5 else "weekday"


async def build_context(
    station: Station, user: User, db: AsyncSession, message: str
) -> dict:
    # Fragment 1: User profile
    user_profile = {
        "liked_genres": user.liked_genres or [],
        "disliked_genres": user.disliked_genres or [],
        "liked_artists": user.liked_artists or [],
        "disliked_artists": user.disliked_artists or [],
        "preferred_energy": user.preferred_energy,
        "preferred_languages": user.preferred_languages or [],
    }

    # Fragment 2: Environment
    environment = {
        "time": datetime.now().strftime("%H:%M"),
        "period": _get_time_period(),
        "day_type": _get_day_type(),
        "weekday": datetime.now().strftime("%A"),
    }

    # Fragment 3: Station state
    station_state = {
        "mood": station.mood,
        "energy": station.energy,
        "tempo": station.tempo,
        "genres": station.genres or [],
        "discovery_level": station.discovery_level,
    }

    # Fragment 4: Recent plays
    result = await db.execute(
        select(PlaybackEvent)
        .where(PlaybackEvent.station_id == station.station_id)
        .order_by(desc(PlaybackEvent.played_at))
        .limit(10)
    )
    history_events = result.scalars().all()
    track_ids = [pe.track_id for pe in history_events]

    recent_plays = []
    if track_ids:
        tracks_result = await db.execute(
            select(Track).where(Track.track_id.in_(track_ids))
        )
        tracks_map = {t.track_id: t for t in tracks_result.scalars().all()}
        for pe in history_events:
            t = tracks_map.get(pe.track_id)
            if t:
                recent_plays.append({
                    "title": t.title,
                    "artist": t.artist,
                    "genres": t.genres,
                })

    # Fragment 5: Memories
    result = await db.execute(
        select(AgentMemory)
        .where(AgentMemory.user_id == user.user_id, AgentMemory.confidence > 0.3)
        .order_by(desc(AgentMemory.confidence))
        .limit(8)
    )
    memories = [
        {"type": m.type, "key": m.key, "value": m.value}
        for m in result.scalars().all()
    ]

    # Fragment 6: User message
    return {
        "user_profile": user_profile,
        "environment": environment,
        "station": station_state,
        "recent_plays": recent_plays[:10],
        "memories": memories,
        "message": message,
    }
