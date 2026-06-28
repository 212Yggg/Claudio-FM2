"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  Play,
  Pause,
  SkipForward,
  ThumbsUp,
  ThumbsDown,
  Volume2,
  Send,
  Radio,
} from "lucide-react";
import { usePlayerStore, Track } from "@/stores/player";
import { radioWs } from "@/lib/ws";
import { api } from "@/lib/api";
import { AuthGuard } from "@/components/auth-guard";

interface ChatMessage {
  id: string;
  role: "user" | "dj";
  content: string;
  timestamp: number;
}

function formatTime(seconds: number) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function MainPage() {
  const {
    currentTrack,
    isPlaying,
    progress,
    duration,
    volume,
    loading,
    fetchNext,
    play,
    pause,
    skip,
    setProgress,
    setVolume,
    setTrack,
  } = usePlayerStore();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [connected, setConnected] = useState(false);
  const [needsUserPlay, setNeedsUserPlay] = useState(false);
  const [trackQueue, setTrackQueue] = useState<any[]>([]);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const ttsAudioRef = useRef<HTMLAudioElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const audioActivated = useRef(false);

  const reportPlayback = useCallback((trackId: string, title: string, artist: string, ratio: number) => {
    api.post("/api/playback", {
      track_id: trackId,
      title,
      artist,
      completion_ratio: Math.min(1, Math.max(0, ratio)),
    }).catch(() => {});
  }, []);

  const playTrackAudio = useCallback((url: string) => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.src = url;
    audio.volume = volume / 100;
    const p = audio.play();
    if (p) {
      p.then(() => {
        audioActivated.current = true;
        setNeedsUserPlay(false);
        play();
      }).catch(() => {
        setNeedsUserPlay(true);
        play();
      });
    }
  }, [volume, play]);

  const playNextFromQueue = useCallback(() => {
    setTrackQueue((prev) => {
      if (prev.length === 0) return prev;
      const [next, ...rest] = prev;
      setTrack({
        track_id: String(next.song_id),
        title: next.title,
        artist: next.artist,
        album: next.album || null,
        duration_seconds: Math.floor((next.duration_ms || 0) / 1000),
        cover_url: next.cover_url || null,
        audio_url: next.play_url || null,
        song_id: next.song_id,
      });
      if (next.play_url) playTrackAudio(next.play_url);
      return rest;
    });
  }, [setTrack, playTrackAudio]);

  const handlePlayPause = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (isPlaying && !needsUserPlay) {
      audio.pause();
      pause();
    } else {
      audio.play().then(() => {
        audioActivated.current = true;
        setNeedsUserPlay(false);
        play();
      }).catch(() => {});
    }
  }, [isPlaying, needsUserPlay, play, pause]);

  useEffect(() => {
    fetchNext();
    radioWs.connect();

    const offConnected = radioWs.on("connected", () => setConnected(true));
    const offDisconnected = radioWs.on("disconnected", () => setConnected(false));

    const offDj = radioWs.on("dj_response", (data: any) => {
      if (data.say) {
        setMessages((prev) => [
          ...prev,
          { id: Math.random().toString(36).slice(2) + Date.now().toString(36), role: "dj", content: data.say, timestamp: Date.now() },
        ]);
      }
      if (data.tts_url && ttsAudioRef.current) {
        const ttsUrl = data.tts_url.startsWith("http") ? data.tts_url : (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") + data.tts_url;
        ttsAudioRef.current.src = ttsUrl;
        ttsAudioRef.current.play().catch(() => {});
      }
      if (data.actions) {
        const playAction = data.actions.find((a: any) => a.type === "play_tracks");
        if (playAction?.tracks?.length) {
          const [first, ...rest] = playAction.tracks;
          setTrack({
            track_id: String(first.song_id),
            title: first.title,
            artist: first.artist,
            album: first.album || null,
            duration_seconds: Math.floor((first.duration_ms || 0) / 1000),
            cover_url: first.cover_url || null,
            audio_url: first.play_url || null,
            song_id: first.song_id,
          });
          if (first.play_url) playTrackAudio(first.play_url);
          if (rest.length) setTrackQueue(rest);
        }
      }
    });

    const offScheduled = radioWs.on("scheduled_play", (data: any) => {
      if (data.say) {
        setMessages((prev) => [
          ...prev,
          { id: Math.random().toString(36).slice(2) + Date.now().toString(36), role: "dj", content: data.say, timestamp: Date.now() },
        ]);
      }
      if (data.tts_url && ttsAudioRef.current) {
        const ttsUrl = data.tts_url.startsWith("http") ? data.tts_url : (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") + data.tts_url;
        ttsAudioRef.current.src = ttsUrl;
        ttsAudioRef.current.play().catch(() => {});
      }
      if (data.tracks?.length) {
        const [first, ...rest] = data.tracks;
        setTrack({
          track_id: String(first.song_id),
          title: first.title,
          artist: first.artist,
          album: first.album || null,
          duration_seconds: Math.floor((first.duration_ms || 0) / 1000),
          cover_url: first.cover_url || null,
          audio_url: first.play_url || null,
          song_id: first.song_id,
        });
        if (first.play_url) playTrackAudio(first.play_url);
        if (rest.length) setTrackQueue(rest);
      }
    });

    const offNowPlaying = radioWs.on("now_playing", (data: any) => {
      if (data.track) setTrack(data.track);
    });

    return () => {
      offConnected();
      offDisconnected();
      offDj();
      offScheduled();
      offNowPlaying();
      radioWs.disconnect();
    };
  }, []);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !currentTrack?.audio_url) return;
    if (audio.src !== currentTrack.audio_url) {
      audio.src = currentTrack.audio_url;
      audio.volume = volume / 100;
    }
  }, [currentTrack?.audio_url]);

  useEffect(() => {
    const audio = audioRef.current;
    if (audio) audio.volume = volume / 100;
  }, [volume]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleTimeUpdate = () => {
    const audio = audioRef.current;
    if (audio) setProgress(Math.floor(audio.currentTime));
  };

  const handleEnded = () => {
    if (currentTrack) {
      reportPlayback(currentTrack.track_id, currentTrack.title, currentTrack.artist, 1.0);
    }
    radioWs.sendAction("track_ended", { track_id: currentTrack?.track_id });
    if (trackQueue.length > 0) {
      playNextFromQueue();
    } else {
      fetchNext();
    }
  };

  const handleSend = async () => {
    const text = input.trim();
    if (!text || sending) return;

    setMessages((prev) => [
      ...prev,
      { id: Math.random().toString(36).slice(2) + Date.now().toString(36), role: "user", content: text, timestamp: Date.now() },
    ]);
    setInput("");
    setSending(true);

    if (connected) {
      radioWs.sendChat(text);
      setSending(false);
    } else {
      try {
        const res = await api.post<any>("/api/chat", { message: text });
        const data = (res as any).data ?? res;
        if (data.say) {
          setMessages((prev) => [
            ...prev,
            { id: Math.random().toString(36).slice(2) + Date.now().toString(36), role: "dj", content: data.say, timestamp: Date.now() },
          ]);
        }
        if (data.tts_url && ttsAudioRef.current) {
          const ttsUrl = data.tts_url.startsWith("http") ? data.tts_url : (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") + data.tts_url;
          ttsAudioRef.current.src = ttsUrl;
          ttsAudioRef.current.play().catch(() => {});
        }
        if (data.play) {
          const tracks = data.play.find((a: any) => a.type === "play_tracks");
          if (tracks?.tracks?.length) {
            const [first, ...rest] = tracks.tracks;
            setTrack({
              track_id: String(first.song_id),
              title: first.title,
              artist: first.artist,
              album: first.album || null,
              duration_seconds: Math.floor((first.duration_ms || 0) / 1000),
              cover_url: first.cover_url || null,
              audio_url: first.play_url || null,
              song_id: first.song_id,
            });
            if (first.play_url) playTrackAudio(first.play_url);
            if (rest.length) setTrackQueue(rest);
          }
        }
      } catch (e) {
        setMessages((prev) => [
          ...prev,
          { id: Math.random().toString(36).slice(2) + Date.now().toString(36), role: "dj", content: "抱歉，连接出现问题，请稍后再试。", timestamp: Date.now() },
        ]);
      } finally {
        setSending(false);
      }
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleLike = () => {
    if (currentTrack) radioWs.sendAction("like", { track_id: currentTrack.track_id, title: currentTrack.title });
  };

  const handleDislike = () => {
    if (currentTrack) {
      const ratio = duration > 0 ? progress / duration : 0;
      reportPlayback(currentTrack.track_id, currentTrack.title, currentTrack.artist, ratio);
      radioWs.sendAction("dislike", { track_id: currentTrack.track_id, title: currentTrack.title });
    }
    if (trackQueue.length > 0) {
      playNextFromQueue();
    } else {
      skip();
    }
  };

  const handleSkip = () => {
    if (currentTrack) {
      const ratio = duration > 0 ? progress / duration : 0;
      reportPlayback(currentTrack.track_id, currentTrack.title, currentTrack.artist, ratio);
    }
    if (trackQueue.length > 0) {
      playNextFromQueue();
    } else {
      skip();
    }
  };

  return (
    <div className="flex h-screen flex-col bg-background">
      <audio
        ref={audioRef}
        onTimeUpdate={handleTimeUpdate}
        onEnded={handleEnded}
        preload="auto"
      />
      <audio ref={ttsAudioRef} preload="none" />

      {/* Now Playing Bar */}
      <header className="border-b border-border px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-lg bg-muted/50">
            <Radio className="size-5 text-primary" />
          </div>
          <div className="min-w-0 flex-1">
            {currentTrack ? (
              <>
                <p className="truncate text-sm font-medium">{currentTrack.title}</p>
                <p className="truncate text-xs text-muted-foreground">{currentTrack.artist}</p>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">{loading ? "加载中..." : "等待播放"}</p>
            )}
          </div>
          <div className="flex items-center gap-1 text-[10px] text-muted-foreground tabular-nums">
            <span>{formatTime(progress)}</span>
            <span>/</span>
            <span>{formatTime(duration)}</span>
          </div>
        </div>
        {currentTrack && (
          <div className="mt-2 h-0.5 overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary transition-all"
              style={{ width: `${duration > 0 ? (progress / duration) * 100 : 0}%` }}
            />
          </div>
        )}
      </header>

      {needsUserPlay && currentTrack && (
        <div className="bg-amber-500/10 border-b border-amber-500/30 px-4 py-2 text-center">
          <button
            onClick={handlePlayPause}
            className="text-sm text-amber-700 dark:text-amber-300 font-medium"
          >
            点击播放 &ldquo;{currentTrack.title}&rdquo;
          </button>
        </div>
      )}

      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center">
            <div className="text-center text-muted-foreground">
              <Radio className="mx-auto mb-3 size-12 opacity-30" />
              <p className="text-sm">和 DJ 聊聊你想听什么</p>
              <p className="mt-1 text-xs opacity-70">试试说&ldquo;来点轻松的爵士乐&rdquo;</p>
            </div>
          </div>
        )}
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${
                msg.role === "user"
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-foreground"
              }`}
            >
              {msg.content}
            </div>
          </div>
        ))}
        <div ref={chatEndRef} />
      </div>

      {/* Input + Controls */}
      <div className="border-t border-border px-4 py-3 space-y-3">
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="想听什么..."
            className="flex-1 rounded-full border border-border bg-muted/50 px-4 py-2 text-sm outline-none focus:border-primary"
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || sending}
            className="flex size-9 items-center justify-center rounded-full bg-primary text-primary-foreground disabled:opacity-50"
          >
            <Send className="size-4" />
          </button>
        </div>

        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Volume2 className="size-4 text-muted-foreground" />
            <input
              type="range"
              min={0}
              max={100}
              value={volume}
              onChange={(e) => setVolume(Number(e.target.value))}
              className="h-1 w-20 cursor-pointer appearance-none rounded-full bg-muted [&::-webkit-slider-thumb]:size-3 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-primary"
            />
          </div>

          <div className="flex items-center gap-4">
            <button onClick={handleDislike} className="p-1.5 text-muted-foreground hover:text-foreground">
              <ThumbsDown className="size-4" />
            </button>
            <button
              onClick={handlePlayPause}
              className="flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground"
            >
              {isPlaying && !needsUserPlay ? <Pause className="size-5" /> : <Play className="ml-0.5 size-5" />}
            </button>
            <button onClick={handleSkip} className="p-1.5 text-muted-foreground hover:text-foreground">
              <SkipForward className="size-4" />
            </button>
            <button onClick={handleLike} className="p-1.5 text-muted-foreground hover:text-foreground">
              <ThumbsUp className="size-4" />
            </button>
          </div>

          <div className="w-[88px]" />
        </div>
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <AuthGuard>
      <MainPage />
    </AuthGuard>
  );
}
