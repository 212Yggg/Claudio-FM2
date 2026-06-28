from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class NCMTrack:
    song_id: int
    title: str
    artist: str
    album: str = ""
    duration_ms: int = 0
    cover_url: str = ""


class NCMService:
    def __init__(self):
        self.base_url = settings.ncm_api_url
        self._url_cache: dict[int, tuple[str, float]] = {}
        self._cache_ttl = 900

    async def search(self, keyword: str, limit: int = 10) -> list[NCMTrack]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/cloudsearch",
                params={"keywords": keyword, "limit": limit, "type": 1},
            )
            resp.raise_for_status()
            data = resp.json()

        songs = data.get("result", {}).get("songs", [])
        tracks = []
        for s in songs:
            artists = "/".join(a["name"] for a in s.get("ar", []))
            album = s.get("al", {}).get("name", "")
            cover = s.get("al", {}).get("picUrl", "")
            tracks.append(NCMTrack(
                song_id=s["id"],
                title=s.get("name", ""),
                artist=artists,
                album=album,
                duration_ms=s.get("dt", 0),
                cover_url=cover,
            ))
        return tracks

    async def get_song_url(self, song_id: int) -> Optional[str]:
        cached = self._url_cache.get(song_id)
        if cached and cached[1] > time.time():
            return cached[0]

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/song/url/v1",
                params={"id": song_id, "level": "standard"},
            )
            resp.raise_for_status()
            data = resp.json()

        songs = data.get("data", [])
        if not songs or not songs[0].get("url"):
            return None

        url = songs[0]["url"]
        self._url_cache[song_id] = (url, time.time() + self._cache_ttl)
        return url

    async def get_song_detail(self, song_id: int) -> Optional[NCMTrack]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/song/detail",
                params={"ids": str(song_id)},
            )
            resp.raise_for_status()
            data = resp.json()

        songs = data.get("songs", [])
        if not songs:
            return None

        s = songs[0]
        artists = "/".join(a["name"] for a in s.get("ar", []))
        album = s.get("al", {}).get("name", "")
        cover = s.get("al", {}).get("picUrl", "")
        return NCMTrack(
            song_id=s["id"],
            title=s.get("name", ""),
            artist=artists,
            album=album,
            duration_ms=s.get("dt", 0),
            cover_url=cover,
        )

    async def get_lyric(self, song_id: int) -> str:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/lyric",
                params={"id": song_id},
            )
            resp.raise_for_status()
            data = resp.json()

        return data.get("lrc", {}).get("lyric", "")

    async def get_recommendations(self, song_id: int, limit: int = 10) -> list[NCMTrack]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/simi/song",
                params={"id": song_id},
            )
            resp.raise_for_status()
            data = resp.json()

        songs = data.get("songs", [])
        tracks = []
        for s in songs[:limit]:
            artists = "/".join(a["name"] for a in s.get("artists", []))
            album = s.get("album", {}).get("name", "")
            tracks.append(NCMTrack(
                song_id=s["id"],
                title=s.get("name", ""),
                artist=artists,
                album=album,
                duration_ms=s.get("duration", 0),
            ))
        return tracks

    async def resolve_tracks(self, keywords: list[dict]) -> list[dict]:
        resolved = []
        for item in keywords:
            query = item.get("keyword", "")
            if item.get("artist"):
                query = f"{item['artist']} {query}"

            tracks = await self.search(query, limit=3)
            if not tracks:
                continue

            track = tracks[0]
            url = await self.get_song_url(track.song_id)
            if not url:
                continue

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
