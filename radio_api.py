from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, Query
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session import get_db
from app.models.agent_memory import AgentMemory
from app.models.playback_event import PlaybackEvent
from app.models.station import Station
from app.models.user import User
from app.security.auth import get_current_user, decode_token
from app.agent.orchestrator import process_message
from app.services.ncm import NCMService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["radio"])

ncm = NCMService()


class ChatRequest(BaseModel):
    message: str
    station_id: Optional[str] = None


class ChatResponse(BaseModel):
    say: str
    play: list[dict] = []
    reason: str = ""
    segue: str = ""
    state_patch: dict = {}
    memory_updates: list[dict] = []


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    station = None
    if req.station_id:
        result = await db.execute(
            select(Station).where(
                Station.station_id == req.station_id,
                Station.user_id == user.user_id,
            )
        )
        station = result.scalar_one_or_none()

    if not station:
        result = await db.execute(
            select(Station)
            .where(Station.user_id == user.user_id, Station.is_active == True)
            .order_by(desc(Station.updated_at))
            .limit(1)
        )
        station = result.scalar_one_or_none()

    if not station:
        station = Station(
            user_id=user.user_id,
            name="My Radio",
            mood="happy",
            energy=0.5,
            tempo=0.5,
            vocal_level=0.5,
            genres=["pop"],
            discovery_level=0.3,
        )
        db.add(station)
        await db.commit()
        await db.refresh(station)

    response = await process_message(req.message, station, user, db)

    return ChatResponse(
        say=response.message,
        play=response.actions,
        reason=response.state_patch.get("_reason", ""),
        segue=response.state_patch.get("_segue", ""),
        state_patch={k: v for k, v in response.state_patch.items() if not k.startswith("_")},
        memory_updates=response.memory_updates,
    )


class NextTrackResponse(BaseModel):
    track_id: Optional[str] = None
    title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    duration_seconds: int = 0
    cover_url: Optional[str] = None
    audio_url: Optional[str] = None
    song_id: Optional[int] = None


@router.get("/next", response_model=NextTrackResponse)
async def next_track(
    station_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    station = None
    if station_id:
        result = await db.execute(
            select(Station).where(
                Station.station_id == station_id,
                Station.user_id == user.user_id,
            )
        )
        station = result.scalar_one_or_none()

    if not station:
        result = await db.execute(
            select(Station)
            .where(Station.user_id == user.user_id, Station.is_active == True)
            .order_by(desc(Station.updated_at))
            .limit(1)
        )
        station = result.scalar_one_or_none()

    if not station:
        return NextTrackResponse()

    genres = station.genres or ["pop"]
    keyword = genres[0] if genres else "pop"

    tracks = await ncm.search(keyword, limit=5)
    if not tracks:
        return NextTrackResponse()

    import random
    track = random.choice(tracks)
    url = await ncm.get_song_url(track.song_id)

    return NextTrackResponse(
        track_id=str(track.song_id),
        title=track.title,
        artist=track.artist,
        album=track.album,
        duration_seconds=track.duration_ms // 1000,
        cover_url=track.cover_url,
        audio_url=url,
        song_id=track.song_id,
    )


class NowPlayingResponse(BaseModel):
    station_id: Optional[str] = None
    station_name: Optional[str] = None
    mood: Optional[str] = None
    energy: Optional[float] = None
    genres: list[str] = []
    is_playing: bool = False


@router.get("/now", response_model=NowPlayingResponse)
async def now_playing(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Station)
        .where(Station.user_id == user.user_id, Station.is_active == True)
        .order_by(desc(Station.updated_at))
        .limit(1)
    )
    station = result.scalar_one_or_none()

    if not station:
        return NowPlayingResponse()

    return NowPlayingResponse(
        station_id=station.station_id,
        station_name=station.name,
        mood=station.mood,
        energy=station.energy,
        genres=station.genres or [],
        is_playing=True,
    )


class TasteResponse(BaseModel):
    liked_genres: list[str] = []
    disliked_genres: list[str] = []
    liked_artists: list[str] = []
    preferred_energy: Optional[float] = None
    discovery_level: Optional[float] = None
    memories: list[dict] = []


@router.get("/taste", response_model=TasteResponse)
async def get_taste(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AgentMemory)
        .where(AgentMemory.user_id == user.user_id, AgentMemory.confidence > 0.3)
        .order_by(desc(AgentMemory.confidence))
        .limit(20)
    )
    memories = [
        {"type": m.type, "key": m.key, "value": m.value, "confidence": m.confidence}
        for m in result.scalars().all()
    ]

    return TasteResponse(
        liked_genres=user.liked_genres or [],
        disliked_genres=user.disliked_genres or [],
        liked_artists=user.liked_artists or [],
        preferred_energy=user.preferred_energy,
        discovery_level=user.preferred_discovery_level,
        memories=memories,
    )


class PlanResponse(BaseModel):
    slots: list[dict] = []


@router.get("/plan/today", response_model=PlanResponse)
async def plan_today(
    user: User = Depends(get_current_user),
):
    from datetime import datetime
    hour = datetime.now().hour

    slots = []
    if hour < 9:
        slots.append({"time": "07:00-09:00", "mood": "excited", "label": "晨间活力"})
    if hour < 12:
        slots.append({"time": "09:00-12:00", "mood": "focused", "label": "专注工作"})
    if hour < 14:
        slots.append({"time": "12:00-14:00", "mood": "relaxed", "label": "午间放松"})
    if hour < 18:
        slots.append({"time": "14:00-18:00", "mood": "focused", "label": "下午专注"})
    if hour < 22:
        slots.append({"time": "18:00-22:00", "mood": "happy", "label": "晚间休闲"})
    slots.append({"time": "22:00-07:00", "mood": "relaxed", "label": "深夜安眠"})

    return PlanResponse(slots=slots)


# WebSocket endpoint
active_connections: dict[str, list[WebSocket]] = {}


@router.websocket("/stream")
async def websocket_stream(
    ws: WebSocket,
    token: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    user = None
    if token:
        try:
            payload = decode_token(token)
            user_id = payload.get("sub")
            if user_id:
                result = await db.execute(
                    select(User).where(User.user_id == user_id)
                )
                user = result.scalar_one_or_none()
        except Exception:
            pass

    if not user:
        await ws.close(code=4001, reason="Unauthorized")
        return

    await ws.accept()

    user_id = user.user_id
    if user_id not in active_connections:
        active_connections[user_id] = []
    active_connections[user_id].append(ws)

    try:
        while True:
            data = await ws.receive_json()
            event_type = data.get("type", "")

            if event_type == "chat":
                message = data.get("message", "")
                station_id = data.get("station_id")

                station = None
                if station_id:
                    result = await db.execute(
                        select(Station).where(
                            Station.station_id == station_id,
                            Station.user_id == user.user_id,
                        )
                    )
                    station = result.scalar_one_or_none()

                if not station:
                    result = await db.execute(
                        select(Station)
                        .where(Station.user_id == user.user_id, Station.is_active == True)
                        .order_by(desc(Station.updated_at))
                        .limit(1)
                    )
                    station = result.scalar_one_or_none()

                if station and message:
                    response = await process_message(message, station, user, db)
                    await ws.send_json({
                        "type": "dj_response",
                        "say": response.message,
                        "state_patch": response.state_patch,
                        "actions": response.actions,
                    })

            elif event_type == "action":
                action = data.get("action", "")
                await ws.send_json({"type": "action_ack", "action": action})

            elif event_type == "ping":
                await ws.send_json({"type": "pong"})

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket error: {e}")
    finally:
        if user_id in active_connections:
            active_connections[user_id] = [
                c for c in active_connections[user_id] if c != ws
            ]


async def broadcast_to_user(user_id: str, event: str, data: dict):
    if user_id in active_connections:
        for ws in active_connections[user_id]:
            try:
                await ws.send_json({"type": event, **data})
            except Exception:
                pass
