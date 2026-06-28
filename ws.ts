const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://8.136.124.24:8000";
const WS_URL = BASE_URL.replace(/^http/, "ws");

type EventHandler = (data: any) => void;

class RadioWebSocket {
  private ws: WebSocket | null = null;
  private handlers: Map<string, EventHandler[]> = new Map();
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay = 1000;
  private maxDelay = 30000;
  private token: string | null = null;

  connect() {
    this.token =
      document.cookie
        .split("; ")
        .find((c) => c.startsWith("access_token="))
        ?.split("=")[1] || null;

    if (!this.token) return;

    const url = `${WS_URL}/api/radio/stream?token=${this.token}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.reconnectDelay = 1000;
      this.emit("connected", {});
    };

    this.ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        const type = msg.type || "unknown";
        this.emit(type, msg);
      } catch {}
    };

    this.ws.onclose = () => {
      this.emit("disconnected", {});
      this.scheduleReconnect();
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.ws?.close();
    this.ws = null;
  }

  send(data: Record<string, unknown>) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    }
  }

  sendChat(message: string, stationId?: string) {
    this.send({ type: "chat", message, station_id: stationId });
  }

  sendAction(action: string, payload?: Record<string, unknown>) {
    this.send({ type: "action", action, ...payload });
  }

  on(event: string, handler: EventHandler) {
    if (!this.handlers.has(event)) {
      this.handlers.set(event, []);
    }
    this.handlers.get(event)!.push(handler);
    return () => this.off(event, handler);
  }

  off(event: string, handler: EventHandler) {
    const list = this.handlers.get(event);
    if (list) {
      this.handlers.set(
        event,
        list.filter((h) => h !== handler)
      );
    }
  }

  private emit(event: string, data: any) {
    this.handlers.get(event)?.forEach((h) => h(data));
  }

  private scheduleReconnect() {
    this.reconnectTimer = setTimeout(() => {
      this.reconnectDelay = Math.min(this.reconnectDelay * 2, this.maxDelay);
      this.connect();
    }, this.reconnectDelay);
  }
}

export const radioWs = new RadioWebSocket();
