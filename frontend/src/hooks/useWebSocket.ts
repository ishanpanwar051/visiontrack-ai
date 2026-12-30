import { useEffect, useRef, useState } from "react";
import { isBackendConfigured, wsUrl } from "@/services/api";

export function useWebSocket<T>(path: string | null, onMessage?: (data: T) => void) {
  const [connected, setConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<T | null>(null);
  const cbRef = useRef(onMessage);
  cbRef.current = onMessage;

  useEffect(() => {
    const isLocal =
      typeof window !== "undefined" &&
      (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
    if (!path || (!isBackendConfigured && !isLocal)) {
      setConnected(false);
      return;
    }
    let active = true;
    let ws: WebSocket | null = null;
    let retryTimer: number | undefined;
    let delay = 1000;

    const connect = () => {
      if (!active) return;
      ws = new WebSocket(wsUrl(path));
      ws.onopen = () => {
        if (!active) return;
        delay = 1000;
        setConnected(true);
      };
      ws.onmessage = (ev) => {
        if (!active) return;
        try {
          const parsed = JSON.parse(ev.data) as T;
          setLastMessage(parsed);
          cbRef.current?.(parsed);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        if (!active) return;
        setConnected(false);
        retryTimer = window.setTimeout(connect, delay);
        delay = Math.min(delay * 1.5, 10000);
      };
      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      active = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [path]);

  return { connected, lastMessage };
}
