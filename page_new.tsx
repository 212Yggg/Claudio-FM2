"use client";

import { useEffect, useRef, useState } from "react";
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

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    fetchNext();
    radioWs.connect();

    const offConnected = radioWs.on("connected", () => setConnected(true));
    const offDisconnected = radioWs.on("disconnected", () => setConnected(false));

    const offDj = radioWs.on("dj_response", (data) => {
      if (data.say) {
        setMessages((prev) => [
          ...prev,
          { id: crypto.randomUUID(), role: "dj", content: data.say, timestamp: Date.now() },
        ]);
      }
    });

    const offNowPlaying = radioWs.on("now_playing", (data) => {
      if (data.track) setTrack(data.track);
    });

    return () => {
      offConnected();
      offDisconnected();
      offDj();
      offNowPlaying();
      radioWs.disconnect();
    };
  }, []);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !currentTrack?.audio_url) return;

    audio.src = currentTrack.audio_url;
    audio.volume = volume / 100;
    if (isPlaying) {
      audio.play().catch(() => {});
    }
  }, [currentTrack?.audio_url]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (isPlaying) {
      audio.play().catch(() => {});
    } else {
      audio.pause();
    }
  }, [isPlaying]);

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
    radioWs.sendAction("track_ended", { track_id: currentTrack?.track_id });
    fetchNext();
  };

  const handleSend = () => {
    const text = input.trim();
    if (!text || sending) return;

    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: text, timestamp: Date.now() },
    ]);
    setInput("");
    setSending(true);

    radioWs.sendChat(text);
    setTimeout(() => setSending(false), 500);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleLike = () => {
    if (currentTrack) radioWs.sendAction("like", { track_id: currentTrack.track_id });
  };

  const handleDislike = () => {
    if (currentTrack) {
      radioWs.sendAction("dislike", { track_id: currentTrack.track_id });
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

      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center">
            <div className="text-center text-muted-foreground">
              <Radio className="mx-auto mb-3 size-12 opacity-30" />
              <p className="text-sm">和 DJ 聊聊你想听什么</p>
              <p className="mt-1 text-xs opacity-70">试试说"来点轻松的爵士乐"</p>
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
        {/* Chat Input */}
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

        {/* Playback Controls */}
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
              onClick={isPlaying ? pause : play}
              className="flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground"
            >
              {isPlaying ? <Pause className="size-5" /> : <Play className="ml-0.5 size-5" />}
            </button>
            <button onClick={() => skip()} className="p-1.5 text-muted-foreground hover:text-foreground">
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
