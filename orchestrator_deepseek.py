from __future__ import annotations

import json
import re
import logging
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context_builder import build_context
from app.agent.intent_parser import parse_intent
from app.config import settings
from app.models.agent_memory import AgentMemory
from app.models.station import Station
from app.models.user import User
from app.schemas.agent import AgentResponse
from app.services.ncm import NCMService

logger = logging.getLogger(__name__)

AGENT_TIMEOUT = 30.0

SYSTEM_PROMPT = """You are Claudio, a personal AI radio DJ. You speak Chinese naturally and warmly, like a real DJ talking to a friend.

Your job: interpret user requests and decide what music to play next. You have access to a real music library via search.

Output format - always return valid JSON with these fields:
{
  "say": "你要对用户说的话（中文，简短友好）",
  "play": [{"keyword": "搜索关键词", "artist": "可选艺术家名"}],
  "reason": "为什么选这些歌（内部reasoning，不展示给用户）",
  "segue": "播放前的过渡语（可选，如'接下来这首送给你'）",
  "update_taste": {"key": "preference_key", "value": "value"}
}

Rules:
- play array: 3-5 tracks usually. Use Chinese or English keywords depending on what fits.
- say: conversational, short (1-2 sentences). React to what user said.
- segue: optional transition before first song plays. null if not needed.
- update_taste: only when user expresses a clear, lasting preference. null otherwise.
- Look at recent_plays to avoid repeating songs.
- Use environment.period to adjust energy (morning=gentle, work=focused, evening=relaxed, night=calm).
- Respect user_profile preferences (liked/disliked genres and artists).
- If the request is unclear, set play to [] and ask in say field.
"""

TOOLS_OPENAI = [
    {
        "type": "function",
        "function": {
            "name": "search_music",
            "description": "Search the music library for tracks. Returns song IDs and metadata.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "Search keyword (song name, artist, or mood description)"},
                    "limit": {"type": "integer", "description": "Max results (default 5)"},
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recommendations",
            "description": "Get similar tracks based on a song ID",
            "parameters": {
                "type": "object",
                "properties": {
                    "song_id": {"type": "integer", "description": "NCM song ID to get recommendations for"},
                    "limit": {"type": "integer", "description": "Max results (default 5)"},
                },
                "required": ["song_id"],
            },
        },
    },
]


async def _call_deepseek(context: dict) -> Optional[dict]:
    if not settings.claude_api_key:
        return None

    user_content = json.dumps(context, ensure_ascii=False)

    payload = {
        "model": settings.claude_model,
        "max_tokens": 1024,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "tools": TOOLS_OPENAI,
        "tool_choice": "auto",
    }

    try:
        async with httpx.AsyncClient(timeout=AGENT_TIMEOUT) as client:
            resp = await client.post(
                "https://api.deepseek.com/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {settings.claude_api_key}",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        logger.warning(f"DeepSeek API call failed: {e}")
        return None


def _extract_json_from_text(text: str) -> Optional[dict]:
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    return None


def _extract_tool_calls(message: dict) -> list[dict]:
    return message.get("tool_calls", []) or []


async def _resolve_tracks(play_list: list[dict], ncm: NCMService) -> list[dict]:
    resolved = []
    for item in play_list[:5]:
        keyword = item.get("keyword", "")
        artist = item.get("artist", "")
        query = f"{keyword} {artist}".strip() if artist else keyword
        if not query:
            continue

        tracks = await ncm.search(query, limit=3)
        if tracks:
            track = tracks[0]
            url = await ncm.get_song_url(track.song_id)
            if url:
                resolved.append({
                    "song_id": track.song_id,
                    "title": track.title,
                    "artist": track.artist,
                    "album": track.album,
                    "duration_ms": track.duration_ms,
                    "cover_url": track.cover_url,
                    "play_url": url,
                })
    return resolved


def _extract_search_query(message: str) -> str:
    """Extract meaningful search keywords from natural language requests."""
    msg = message.strip()
    prefixes = [
        r"^(来点|播放|放|听|我想听|给我来|给我放|帮我放|帮我找|推荐|来首|来一首|搜索|找)",
        r"^(play|search|find|recommend)\s+",
    ]
    for p in prefixes:
        msg = re.sub(p, "", msg)
    suffixes = [
        r"(的歌|的音乐|的曲子|的专辑|吧|呗|好吗|可以吗|行吗)$",
    ]
    for s in suffixes:
        msg = re.sub(s, "", msg)
    return msg.strip() or message.strip()

_INTENT_MESSAGES = {
    "adjust_energy_down": "好的，来点安静的。",
    "adjust_energy_up": "收到，加点能量！",
    "adjust_vocal_down": "切到纯音乐模式。",
    "adjust_vocal_up": "多来些有人声的歌。",
    "adjust_tempo_down": "放慢节奏。",
    "adjust_tempo_up": "加快节奏！",
    "change_mood_happy": "切换到欢快氛围。",
    "change_mood_sad": "换成伤感曲风。",
    "change_mood_relaxed": "进入放松模式。",
    "change_mood_focused": "专注模式开启。",
    "change_mood_excited": "来点让人兴奋的！",
    "change_genre_jazz": "切换到爵士。",
    "change_genre_rock": "换成摇滚！",
    "change_genre_electronic": "切到电子音乐。",
    "change_genre_classical": "来点古典。",
    "change_genre_hiphop": "说唱走起。",
}


async def process_message(
    message: str, station: Station, user: User, db: AsyncSession
) -> AgentResponse:
    context = await build_context(station, user, db, message)
    ncm = NCMService()

    response = await _call_deepseek(context)

    if response is None:
        return await _fallback_response(message, ncm)

    choices = response.get("choices", [])
    if not choices:
        return await _fallback_response(message, ncm)

    msg = choices[0].get("message", {})
    tool_calls = _extract_tool_calls(msg)

    if tool_calls:
        tool_results = []
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}

            if name == "search_music":
                tracks = await ncm.search(args.get("keyword", ""), limit=args.get("limit", 5))
                result = json.dumps([
                    {"song_id": t.song_id, "title": t.title, "artist": t.artist}
                    for t in tracks
                ], ensure_ascii=False)
            elif name == "get_recommendations":
                tracks = await ncm.get_recommendations(args.get("song_id", 0), limit=args.get("limit", 5))
                result = json.dumps([
                    {"song_id": t.song_id, "title": t.title, "artist": t.artist}
                    for t in tracks
                ], ensure_ascii=False)
            else:
                result = "{}"

            tool_results.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })

        try:
            user_content = json.dumps(context, ensure_ascii=False)
            payload2 = {
                "model": settings.claude_model,
                "max_tokens": 1024,
                "temperature": 0.7,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                    msg,
                    *tool_results,
                ],
            }
            async with httpx.AsyncClient(timeout=AGENT_TIMEOUT) as client:
                resp2 = await client.post(
                    "https://api.deepseek.com/chat/completions",
                    json=payload2,
                    headers={
                        "Authorization": f"Bearer {settings.claude_api_key}",
                        "Content-Type": "application/json",
                    },
                )
                resp2.raise_for_status()
                response = resp2.json()
                choices = response.get("choices", [])
                if choices:
                    msg = choices[0].get("message", {})
        except Exception as e:
            logger.warning(f"DeepSeek second call failed: {e}")

    text_content = msg.get("content", "") or ""
    parsed = _extract_json_from_text(text_content)

    if not parsed:
        if text_content:
            return AgentResponse(
                response_type="state_update",
                message=text_content[:200],
            )
        return await _fallback_response(message, ncm)

    say = parsed.get("say", "")
    play_list = parsed.get("play", [])
    segue = parsed.get("segue")
    taste_update = parsed.get("update_taste")

    resolved_tracks = await _resolve_tracks(play_list, ncm)

    memory_updates = []
    if taste_update and isinstance(taste_update, dict):
        key = taste_update.get("key")
        value = taste_update.get("value")
        if key and value:
            mem = AgentMemory(
                user_id=user.user_id,
                type="preference",
                key=key,
                value=str(value),
                confidence=0.7,
                source="agent",
            )
            db.add(mem)
            await db.commit()
            memory_updates.append({"key": key, "value": value})

    actions = []
    if resolved_tracks:
        actions.append({"type": "play_tracks", "tracks": resolved_tracks})
    if segue:
        actions.insert(0, {"type": "dj_segue", "text": segue})

    return AgentResponse(
        response_type="state_update",
        message=say or "已为你安排好音乐。",
        state_patch={},
        actions=actions,
        memory_updates=memory_updates,
    )


async def _fallback_response(message: str, ncm: NCMService) -> AgentResponse:
    intent = parse_intent(message)
    if intent:
        query = _extract_search_query(message)
        tracks = await ncm.search(query, limit=5)
        resolved = []
        for t in tracks:
            url = await ncm.get_song_url(t.song_id)
            if url:
                resolved.append({
                    "song_id": t.song_id,
                    "title": t.title,
                    "artist": t.artist,
                    "album": t.album,
                    "duration_ms": t.duration_ms,
                    "cover_url": t.cover_url,
                    "play_url": url,
                })
        msg = _INTENT_MESSAGES.get(intent.intent_type, "已调整。")
        return AgentResponse(
            response_type="state_update",
            message=msg,
            state_patch=intent.state_patch,
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )

    query = _extract_search_query(message)
    tracks = await ncm.search(query, limit=5)
    resolved = []
    for t in tracks:
        url = await ncm.get_song_url(t.song_id)
        if url:
            resolved.append({
                "song_id": t.song_id,
                "title": t.title,
                "artist": t.artist,
                "album": t.album,
                "duration_ms": t.duration_ms,
                "cover_url": t.cover_url,
                "play_url": url,
            })
    if resolved:
        return AgentResponse(
            response_type="state_update",
            message="为你找到了一些歌曲。",
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )
    return AgentResponse(
        response_type="clarification",
        message="我不太确定你想听什么，可以告诉我心情或者喜欢的歌手。",
    )
