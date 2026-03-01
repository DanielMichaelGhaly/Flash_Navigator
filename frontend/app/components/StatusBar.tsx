/**
 * Flash Navigator — Status Bar Component
 * ========================================
 * Shows the current agent phase with an appropriate icon and color.
 * Phases: idle, connecting, connected, listening, thinking, acting, done, error
 */

"use client";

import type { Phase } from "@/lib/websocket";

interface StatusBarProps {
  phase: Phase;
  transcript: string;
  error: string | null;
}

const PHASE_CONFIG: Record<
  Phase,
  { icon: string; label: string; color: string; animate?: boolean }
> = {
  idle: {
    icon: "⚡",
    label: "Ready",
    color: "text-flash-muted",
  },
  connecting: {
    icon: "🔌",
    label: "Connecting…",
    color: "text-flash-warning",
    animate: true,
  },
  connected: {
    icon: "✅",
    label: "Connected — Tap the mic to speak",
    color: "text-flash-success",
  },
  listening: {
    icon: "🎤",
    label: "Listening…",
    color: "text-red-400",
    animate: true,
  },
  thinking: {
    icon: "🧠",
    label: "Thinking…",
    color: "text-flash-accent-bright",
    animate: true,
  },
  acting: {
    icon: "🖱️",
    label: "Acting…",
    color: "text-flash-warning",
    animate: true,
  },
  done: {
    icon: "✨",
    label: "Task Complete",
    color: "text-flash-success",
  },
  error: {
    icon: "❌",
    label: "Error",
    color: "text-flash-error",
  },
};

export default function StatusBar({
  phase,
  transcript,
  error,
}: StatusBarProps) {
  const config = PHASE_CONFIG[phase];

  return (
    <div className="flex items-center gap-3 px-4 py-2 bg-flash-surface/80 rounded-lg border border-flash-border">
      {/* Phase indicator */}
      <span
        className={`text-lg ${config.animate ? "animate-pulse" : ""}`}
        role="img"
        aria-label={config.label}
      >
        {config.icon}
      </span>

      <div className="flex-1 min-w-0">
        {/* Phase label */}
        <div className={`text-sm font-medium ${config.color}`}>
          {config.label}
        </div>

        {/* Transcript or error */}
        {transcript && phase === "listening" && (
          <div className="text-xs text-flash-muted truncate mt-0.5">
            &quot;{transcript}&quot;
          </div>
        )}
        {error && phase === "error" && (
          <div className="text-xs text-flash-error truncate mt-0.5">
            {error}
          </div>
        )}
      </div>

      {/* Connection dot */}
      <div
        className={`w-2 h-2 rounded-full ${
          phase === "idle" || phase === "error"
            ? "bg-flash-error"
            : "bg-flash-success"
        }`}
      />
    </div>
  );
}
