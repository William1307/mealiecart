// useLogStream — subscribes to the backend WebSocket log stream and keeps the
// last N log lines in state. Auto-reconnects on close.

import { useEffect, useRef, useState } from "react";

const MAX_LINES = 500;

export function useLogStream(maxLines = MAX_LINES) {
  const [logs, setLogs] = useState([]);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef(null);
  const reconnectRef = useRef(null);

  useEffect(() => {
    let closedByUnmount = false;

    function connect() {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/logs`);
      wsRef.current = ws;

      ws.onopen = () => setConnected(true);
      ws.onmessage = (event) => {
        try {
          const line = JSON.parse(event.data);
          setLogs((prev) => {
            const next = [...prev, line];
            return next.length > maxLines ? next.slice(-maxLines) : next;
          });
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closedByUnmount) {
          reconnectRef.current = setTimeout(connect, 2000);
        }
      };
      ws.onerror = () => ws.close();
    }

    connect();

    return () => {
      closedByUnmount = true;
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [maxLines]);

  const clear = () => setLogs([]);
  return { logs, connected, clear };
}
