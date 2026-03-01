/**
 * Flash Navigator — WebSocket Hook
 * ==================================
 * Custom React hook that manages the WebSocket lifecycle to the backend.
 * Handles connect, reconnect, binary/text message dispatch, and cleanup.
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";

// ── Types ───────────────────────────────────────────────────────────────

export type Phase =
  | "idle"
  | "connecting"
  | "connected"
  | "listening"
  | "thinking"
  | "acting"
  | "done"
  | "error";

export interface ActionStep {
  step: number;
  description: string;
  success: boolean;
}

export interface WSMessage {
  type: string;
  [key: string]: any;
}

interface UseWebSocketReturn {
  /** Current agent phase */
  phase: Phase;
  /** Whether the WebSocket is connected */
  isConnected: boolean;
  /** Latest screenshot as base64 JPEG data URL */
  screenshot: string | null;
  /** Ordered list of action steps */
  actions: ActionStep[];
  /** Latest transcript (interim or final) */
  transcript: string;
  /** Final done summary */
  summary: string | null;
  /** Error message if any */
  error: string | null;
  /** Send a binary audio chunk */
  sendAudio: (chunk: ArrayBuffer) => void;
  /** Send a JSON control message */
  sendControl: (msg: WSMessage) => void;
  /** Connect to a session */
  connect: (sessionId: string) => void;
  /** Disconnect */
  disconnect: () => void;
}

// ── Hook ────────────────────────────────────────────────────────────────

export function useWebSocket(baseUrl: string): UseWebSocketReturn {
  const wsRef = useRef<WebSocket | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);

  const [phase, setPhase] = useState<Phase>("idle");
  const [isConnected, setIsConnected] = useState(false);
  const [screenshot, setScreenshot] = useState<string | null>(null);
  const [actions, setActions] = useState<ActionStep[]>([]);
  const [transcript, setTranscript] = useState("");
  const [summary, setSummary] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // ── Connect ─────────────────────────────────────────────────────────

  const connect = useCallback(
    (sessionId: string) => {
      // Clean up existing connection
      if (wsRef.current) {
        wsRef.current.close();
      }

      setPhase("connecting");
      setActions([]);
      setTranscript("");
      setSummary(null);
      setError(null);

      const url = `${baseUrl}/${sessionId}`;
      const ws = new WebSocket(url);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onopen = () => {
        setIsConnected(true);
        setPhase("connected");
      };

      ws.onclose = () => {
        setIsConnected(false);
        if (phase !== "done") {
          setPhase("idle");
        }
      };

      ws.onerror = (e) => {
        console.error("WebSocket error:", e);
        setError("Connection failed. Check if the backend is running.");
        setPhase("error");
      };

      ws.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          // Binary frame = TTS audio (OGG/Opus)
          playAudio(event.data);
          return;
        }

        // Text frame = JSON message
        try {
          const msg: WSMessage = JSON.parse(event.data);
          handleMessage(msg);
        } catch (e) {
          console.error("Failed to parse WS message:", e);
        }
      };
    },
    [baseUrl],
  );

  // ── Message Handler ─────────────────────────────────────────────────

  const handleMessage = useCallback((msg: WSMessage) => {
    switch (msg.type) {
      case "status":
        setPhase(msg.phase as Phase);
        break;

      case "transcript":
        setTranscript(msg.text);
        break;

      case "screenshot":
        setScreenshot(`data:image/jpeg;base64,${msg.data}`);
        break;

      case "action":
        setActions((prev) => [
          ...prev,
          {
            step: msg.step,
            description: msg.description,
            success: msg.success,
          },
        ]);
        break;

      case "done":
        setSummary(msg.summary);
        setPhase("done");
        break;

      case "error":
        setError(msg.message);
        setPhase("error");
        break;

      default:
        console.log("Unknown WS message:", msg);
    }
  }, []);

  // ── Audio Playback (TTS) ────────────────────────────────────────────

  const playAudio = useCallback((audioData: ArrayBuffer) => {
    try {
      const blob = new Blob([audioData], { type: "audio/ogg; codecs=opus" });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => URL.revokeObjectURL(url);
      audio.play().catch((e) => console.warn("Audio playback failed:", e));
    } catch (e) {
      console.warn("Failed to play TTS audio:", e);
    }
  }, []);

  // ── Send Methods ────────────────────────────────────────────────────

  const sendAudio = useCallback((chunk: ArrayBuffer) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(chunk);
    }
  }, []);

  const sendControl = useCallback((msg: WSMessage) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    }
  }, []);

  // ── Disconnect ──────────────────────────────────────────────────────

  const disconnect = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setIsConnected(false);
    setPhase("idle");
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  return {
    phase,
    isConnected,
    screenshot,
    actions,
    transcript,
    summary,
    error,
    sendAudio,
    sendControl,
    connect,
    disconnect,
  };
}
