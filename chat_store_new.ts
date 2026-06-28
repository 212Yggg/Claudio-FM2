import { create } from "zustand";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: number;
  tts_url?: string;
}

interface ChatState {
  messages: ChatMessage[];
  sending: boolean;
  addMessage: (msg: ChatMessage) => void;
  setSending: (v: boolean) => void;
  reset: () => void;
}

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  sending: false,

  addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
  setSending: (v) => set({ sending: v }),
  reset: () => set({ messages: [], sending: false }),
}));
