import base64
import os
import tempfile

# --- File 1: context_builder.py ---
context_builder = '''from __future__ import annotations

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_memory import AgentMemory
from app.models.playback_event import PlaybackEvent
from app.models.station import Station
from app.models.track import Track
from app.models.user import User
from app.services import queue_manager


async def build_context(
    station: Station, user: User, db: AsyncSession, message: str
) -> dict:
    station_state = {
        "station_id": station.station_id,
        "name": station.name,
        "mood": station.mood,
        "energy": station.energy,
        "tempo": station.tempo,
        "vocal_level": station.vocal_level,
        "genres": station.genres or [],
        "discovery_level": station.discovery_level,
    }

    result = await db.execute(
        select(PlaybackEvent)
        .where(PlaybackEvent.station_id == station.station_id)
        .order_by(desc(PlaybackEvent.played_at))
        .limit(20)
    )
    history_events = result.scalars().all()
    track_ids = [pe.track_id for pe in history_events]

    play_history = []
    if track_ids:
        tracks_result = await db.execute(
            select(Track).where(Track.track_id.in_(track_ids))
        )
        tracks_map = {t.track_id: t for t in tracks_result.scalars().all()}
        for pe in history_events:
            t = tracks_map.get(pe.track_id)
            if t:
                play_history.append({
                    "title": t.title,
                    "artist": t.artist,
                    "genres": t.genres,
                    "energy": t.energy,
                    "completion_ratio": pe.completion_ratio,
                })

    result = await db.execute(
        select(AgentMemory)
        .where(AgentMemory.user_id == user.user_id, AgentMemory.confidence > 0.3)
        .order_by(desc(AgentMemory.confidence))
        .limit(5)
    )
    memories = [
        {"type": m.type, "key": m.key, "value": m.value}
        for m in result.scalars().all()
    ]

    current = queue_manager.current_track(station.station_id)
    now_playing = None
    if current:
        now_playing = {
            "title": current.title,
            "artist": current.artist,
            "genres": current.genres,
            "energy": current.energy,
            "bpm": current.bpm,
        }

    upcoming = queue_manager.get_upcoming(station.station_id, count=5)
    upcoming_list = [
        {"title": t.title, "artist": t.artist, "genres": t.genres}
        for t in upcoming
    ]

    return {
        "station": station_state,
        "now_playing": now_playing,
        "upcoming": upcoming_list,
        "play_history": play_history[:10],
        "user_memories": memories,
        "user_message": message,
    }
'''

# --- File 2: orchestrator.py ---
orchestrator = '''from __future__ import annotations

import json
import logging
import os
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context_builder import build_context
from app.agent.mock_agent import process_message as mock_process_message
from app.models.agent_memory import AgentMemory
from app.models.station import Station
from app.models.user import User
from app.schemas.agent import AgentResponse
from app.services import queue_manager
from app.services.recommendation import generate_queue
from app.services.sse_manager import sse_manager

logger = logging.getLogger(__name__)

CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
AGENT_TIMEOUT = 15.0

SYSTEM_PROMPT = """You are a music radio DJ assistant. The user is listening to a personalized radio station.
Your job is to adjust the station based on user requests.

Current station state and context will be provided. Use the tools to make changes.

Rules:
- Only adjust parameters the user explicitly or implicitly requests
- Energy, tempo, vocal_level are floats 0.0-1.0; adjust by +-0.1 to 0.2 typically
- Mood is one of: happy, sad, relaxed, focused, excited
- Genres is a list of genre strings
- Always respond in Chinese (the user speaks Chinese)
- Be concise and friendly
- If the user request is unclear, use ask_clarification tool"""

TOOLS = [
    {
        "name": "update_station",
        "description": "Update station parameters like mood, energy, tempo, vocal_level, or genres",
        "input_schema": {
            "type": "object",
            "properties": {
                "mood": {"type": "string", "description": "New mood: happy/sad/relaxed/focused/excited"},
                "energy": {"type": "number", "description": "Absolute energy value 0.0-1.0"},
                "tempo": {"type": "number", "description": "Absolute tempo value 0.0-1.0"},
                "vocal_level": {"type": "number", "description": "Absolute vocal_level 0.0-1.0"},
                "genres": {"type": "array", "items": {"type": "string"}, "description": "New genre list"},
            },
        },
    },
    {
        "name": "refresh_queue",
        "description": "Regenerate the music queue with current station settings",
        "input_schema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "description": "Number of tracks to generate (default 20)"},
            },
        },
    },
    {
        "name": "update_memory",
        "description": "Store a learned preference about the user",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Preference key (e.g. favorite_genre)"},
                "value": {"type": "string", "description": "Preference value"},
                "type": {"type": "string", "description": "Memory type: preference/behavior/context"},
            },
            "required": ["key", "value", "type"],
        },
    },
    {
        "name": "ask_clarification",
        "description": "Ask the user to clarify their request",
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "The clarification question in Chinese"},
            },
            "required": ["question"],
        },
    },
]


def _clamp(val: float) -> float:
    return max(0.0, min(1.0, val))


async def _call_claude(context: dict) -> Optional[dict]:
    if not CLAUDE_API_KEY:
        return None

    user_content = json.dumps(context, ensure_ascii=False)

    payload = {
        "model": CLAUDE_MODEL,
        "max_tokens": 1024,
        "system": SYSTEM_PROMPT,
        "tools": TOOLS,
        "messages": [{"role": "user", "content": user_content}],
    }

    try:
        async with httpx.AsyncClient(timeout=AGENT_TIMEOUT) as client:
            resp = await client.post(
                CLAUDE_API_URL,
                json=payload,
                headers={
                    "x-api-key": CLAUDE_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        logger.warning(f"Claude API call failed: {e}")
        return None


async def _execute_tools(
    tool_calls: list[dict],
    station: Station,
    user: User,
    db: AsyncSession,
) -> tuple[dict, list[dict], list[dict]]:
    state_patch = {}
    actions = []
    memory_updates = []

    for block in tool_calls:
        if block.get("type") != "tool_use":
            continue
        name = block["name"]
        inp = block.get("input", {})

        if name == "update_station":
            for key in ("mood", "energy", "tempo", "vocal_level", "genres"):
                if key in inp:
                    val = inp[key]
                    if key in ("energy", "tempo", "vocal_level"):
                        val = _clamp(float(val))
                    setattr(station, key, val)
                    state_patch[key] = val
            await db.commit()
            await db.refresh(station)

        elif name == "refresh_queue":
            count = inp.get("count", 20)
            played_ids = [t.track_id for t in queue_manager.get_queue(station.station_id)]
            new_tracks = await generate_queue(station, db, exclude_ids=played_ids, count=count)
            queue_manager.set_queue(station.station_id, new_tracks)
            actions.append({"type": "refresh_queue", "count": len(new_tracks)})
            await sse_manager.broadcast(station.station_id, "queue_updated", {
                "count": len(new_tracks),
                "state_patch": state_patch,
            })

        elif name == "update_memory":
            mem = AgentMemory(
                user_id=user.user_id,
                type=inp.get("type", "preference"),
                key=inp["key"],
                value=inp["value"],
                confidence=0.6,
                source="agent",
            )
            db.add(mem)
            await db.commit()
            memory_updates.append({"key": inp["key"], "value": inp["value"]})

        elif name == "ask_clarification":
            pass

    return state_patch, actions, memory_updates


def _extract_text(content: list[dict]) -> str:
    parts = []
    for block in content:
        if block.get("type") == "text":
            parts.append(block["text"])
    return "".join(parts)


def _extract_tool_uses(content: list[dict]) -> list[dict]:
    return [b for b in content if b.get("type") == "tool_use"]


async def process_message(
    message: str, station: Station, user: User, db: AsyncSession
) -> AgentResponse:
    context = await build_context(station, user, db, message)
    response = await _call_claude(context)

    if response is None:
        logger.info("Falling back to mock agent (no API key or API failure)")
        return await mock_process_message(message, station, user, db)

    content = response.get("content", [])
    tool_uses = _extract_tool_uses(content)
    text_response = _extract_text(content)

    if not tool_uses and not text_response:
        return await mock_process_message(message, station, user, db)

    clarification = None
    for block in tool_uses:
        if block["name"] == "ask_clarification":
            clarification = block.get("input", {}).get("question")

    if clarification and not any(b["name"] != "ask_clarification" for b in tool_uses):
        return AgentResponse(
            response_type="clarification",
            message=clarification,
        )

    state_patch, actions, memory_updates = await _execute_tools(
        tool_uses, station, user, db
    )

    if not actions and state_patch:
        played_ids = [t.track_id for t in queue_manager.get_queue(station.station_id)]
        new_tracks = await generate_queue(station, db, exclude_ids=played_ids, count=20)
        queue_manager.set_queue(station.station_id, new_tracks)
        actions.append({"type": "refresh_queue", "count": len(new_tracks)})
        await sse_manager.broadcast(station.station_id, "queue_updated", {
            "count": len(new_tracks),
            "state_patch": state_patch,
        })

    msg = text_response or "已为你调整电台设置。"

    return AgentResponse(
        response_type="state_update",
        message=msg,
        state_patch=state_patch,
        actions=actions,
        memory_updates=memory_updates,
    )
'''

# --- File 3: prompts/v1.yaml ---
prompt_yaml = '''version: v1
description: Music radio DJ agent system prompt

system: |
  You are a music radio DJ assistant. The user is listening to a personalized radio station.
  Your job is to adjust the station based on user requests.

  Current station state and context will be provided as JSON. Use the tools to make changes.

  Rules:
  - Only adjust parameters the user explicitly or implicitly requests
  - Energy, tempo, vocal_level are floats 0.0-1.0; adjust by +-0.1 to 0.2 typically
  - Mood is one of: happy, sad, relaxed, focused, excited
  - Genres is a list of genre strings
  - Always respond in Chinese (the user speaks Chinese)
  - Be concise and friendly, like a real DJ talking to the listener
  - If the user request is unclear, use ask_clarification tool
  - When you update station parameters, also call refresh_queue to apply changes
  - Look at play_history to understand what the user has been listening to
  - Use update_memory to remember strong preferences for future sessions

tools:
  - update_station: Adjust station parameters (mood, energy, tempo, vocal_level, genres)
  - refresh_queue: Regenerate queue with current settings
  - update_memory: Store user preference for future sessions
  - ask_clarification: Ask user to clarify ambiguous requests
'''

# --- File 4: updated __init__.py ---
init_py = '''from app.agent.orchestrator import process_message
from app.agent.intent_parser import parse_intent

__all__ = ["process_message", "parse_intent"]
'''

# Write all files as base64
files = {
    "context_builder.py": context_builder,
    "orchestrator.py": orchestrator,
    "prompts_v1.yaml": prompt_yaml,
    "init.py": init_py,
}

out_dir = tempfile.gettempdir()
for name, content in files.items():
    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    path = os.path.join(out_dir, f"agent_{name}.b64")
    with open(path, "w") as f:
        f.write(encoded)
    print(f"Written {name} -> {path} ({len(content)} bytes)")
