import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api } from "@/lib/api";
import { radioWs } from "@/lib/ws";

export interface Track {
  track_id: string;
  title: string;
  artist: string;
  album: string | null;
  duration_seconds: number;
  cover_url: string | null;
  audio_url: string | null;
  song_id: number | null;
}

interface PlayerState {
  currentTrack: Track | null;
  isPlaying: boolean;
  progress: number;
  duration: number;
  volume: number;
  loading: boolean;

  fetchNext: () => Promise<void>;
  play: () => void;
  pause: () => void;
  skip: () => void;
  setProgress: (p: number) => void;
  setVolume: (v: number) => void;
  setTrack: (t: Track) => void;
  reset: () => void;
}

export const usePlayerStore = create<PlayerState>()(
  persist(
    (set, get) => ({
      currentTrack: null,
      isPlaying: false,
      progress: 0,
      duration: 0,
      volume: 80,
      loading: false,

      fetchNext: async () => {
        set({ loading: true });
        try {
          const res = await api.get<Track>("/api/radio/next");
          const track = res.data;
          if (track && track.audio_url) {
            set({ currentTrack: track, progress: 0, duration: track.duration_seconds, loading: false });
          } else {
            set({ loading: false });
          }
        } catch {
          set({ loading: false });
        }
      },

      play: () => set({ isPlaying: true }),
      pause: () => set({ isPlaying: false }),

      skip: () => {
        radioWs.sendAction("skip");
        get().fetchNext();
      },

      setProgress: (p) => set({ progress: p }),
      setVolume: (v) => set({ volume: Math.max(0, Math.min(100, v)) }),
      setTrack: (t) => set({ currentTrack: t, progress: 0, duration: t.duration_seconds }),
      reset: () => set({ currentTrack: null, isPlaying: false, progress: 0, duration: 0 }),
    }),
    {
      name: "player-storage",
      partialize: (state) => ({ volume: state.volume }),
    }
  )
);
