/**
 * Flash Navigator — Main Demo Page
 * ==================================
 * Split-screen layout: 70% browser viewport / 30% action log sidebar.
 * Bottom bar has the mic button, status indicator, and text input fallback.
 */

"use client";

import { useCallback, useState } from "react";
import { useWebSocket } from "@/lib/websocket";
import MicButton from "./components/MicButton";
import BrowserViewport from "./components/BrowserViewport";
import ActionLog from "./components/ActionLog";
import StatusBar from "./components/StatusBar";

// Backend URL — configurable via env var or default to localhost
const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8080/ws";
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080";

export default function HomePage() {
  const ws = useWebSocket(WS_BASE_URL);
  const [textInput, setTextInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);

  // ── Start a new session ─────────────────────────────────────────────

  const handleNewSession = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/session/new`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setSessionId(data.session_id);
      ws.connect(data.session_id);
    } catch (err) {
      console.error("Failed to create session:", err);
    }
  }, [ws]);

  // ── Mic recording handlers ──────────────────────────────────────────

  const handleRecordingStart = useCallback(() => {
    ws.sendControl({ type: "start_listening" });
  }, [ws]);

  const handleRecordingStop = useCallback(() => {
    ws.sendControl({ type: "stop_listening" });
  }, [ws]);

  // ── Text command (alternative to voice) ─────────────────────────────

  const handleTextSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      const text = textInput.trim();
      if (!text || !ws.isConnected) return;
      ws.sendControl({ type: "text_command", text });
      setTextInput("");
    },
    [textInput, ws],
  );

  // ── Phase-based flags ───────────────────────────────────────────────

  const isProcessing =
    ws.phase === "thinking" ||
    ws.phase === "acting" ||
    ws.phase === "listening";

  return (
    <div className="h-screen flex flex-col">
      {/* ── Header ──────────────────────────────────────────────────── */}
      <header className="flex items-center justify-between px-6 py-3 border-b border-flash-border bg-flash-surface/50">
        <div className="flex items-center gap-3">
          <span className="text-2xl">⚡</span>
          <div>
            <h1 className="text-lg font-bold text-flash-text">
              Flash Navigator
            </h1>
            <p className="text-xs text-flash-muted">
              Voice-controlled web automation
            </p>
          </div>
        </div>

        {/* New Session button */}
        <button
          onClick={handleNewSession}
          className="px-4 py-2 text-sm font-medium rounded-lg bg-flash-accent hover:bg-flash-accent-bright text-white transition-colors"
        >
          {sessionId ? "New Session" : "Start Session"}
        </button>
      </header>

      {/* ── Main Content (split layout) ─────────────────────────────── */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: Browser Viewport (70%) */}
        <div className="flex-[7] p-4">
          <BrowserViewport screenshot={ws.screenshot} />
        </div>

        {/* Right: Action Log Sidebar (30%) */}
        <div className="flex-[3] p-4 pl-0 border-l border-flash-border">
          <div className="h-full flex flex-col gap-3">
            <h2 className="text-sm font-semibold text-flash-muted uppercase tracking-wider px-1">
              Action Log
            </h2>
            <div className="flex-1 overflow-hidden">
              <ActionLog actions={ws.actions} summary={ws.summary} />
            </div>
          </div>
        </div>
      </div>

      {/* ── Bottom Bar ──────────────────────────────────────────────── */}
      <div className="border-t border-flash-border bg-flash-surface/50 px-6 py-4">
        <div className="flex items-center gap-4 max-w-5xl mx-auto">
          {/* Status */}
          <div className="flex-1">
            <StatusBar
              phase={ws.phase}
              transcript={ws.transcript}
              error={ws.error}
            />
          </div>

          {/* Text input fallback */}
          <form onSubmit={handleTextSubmit} className="flex-1 max-w-md">
            <div className="flex gap-2">
              <input
                type="text"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder={
                  ws.isConnected
                    ? "Or type a command…"
                    : "Start a session first"
                }
                disabled={!ws.isConnected || isProcessing}
                className="flex-1 px-3 py-2 text-sm rounded-lg bg-flash-bg border border-flash-border text-flash-text placeholder:text-flash-muted focus:outline-none focus:ring-2 focus:ring-flash-accent/50 disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!ws.isConnected || isProcessing || !textInput.trim()}
                className="px-4 py-2 text-sm font-medium rounded-lg bg-flash-accent hover:bg-flash-accent-bright text-white disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                Send
              </button>
            </div>
          </form>

          {/* Mic Button */}
          <MicButton
            isReady={ws.isConnected}
            isProcessing={isProcessing && ws.phase !== "listening"}
            onAudioChunk={ws.sendAudio}
            onRecordingStart={handleRecordingStart}
            onRecordingStop={handleRecordingStop}
          />
        </div>
      </div>
    </div>
  );
}
