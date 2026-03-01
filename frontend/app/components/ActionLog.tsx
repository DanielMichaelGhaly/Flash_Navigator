/**
 * Flash Navigator — Action Log Component
 * ========================================
 * Vertical timeline showing each step the agent has taken, with
 * success/failure indicators and descriptions.
 */

"use client";

import { useEffect, useRef } from "react";
import type { ActionStep } from "@/lib/websocket";

interface ActionLogProps {
  actions: ActionStep[];
  summary: string | null;
}

export default function ActionLog({ actions, summary }: ActionLogProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom when new actions arrive
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [actions, summary]);

  if (actions.length === 0 && !summary) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-flash-muted">
        <svg
          className="w-10 h-10 mb-2 opacity-30"
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.5"
            d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"
          />
        </svg>
        <p className="text-sm">Action log</p>
        <p className="text-xs mt-1 opacity-60">Steps will appear here</p>
      </div>
    );
  }

  return (
    <div ref={scrollRef} className="h-full overflow-y-auto space-y-2 pr-1">
      {actions.map((action) => (
        <div
          key={action.step}
          className="flex items-start gap-3 p-3 rounded-lg bg-flash-surface/50 border border-flash-border/50"
        >
          {/* Step number with status indicator */}
          <div
            className={`
              flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold
              ${
                action.success
                  ? "bg-flash-success/20 text-flash-success border border-flash-success/30"
                  : "bg-flash-error/20 text-flash-error border border-flash-error/30"
              }
            `}
          >
            {action.success ? "✓" : "✗"}
          </div>

          {/* Description */}
          <div className="flex-1 min-w-0">
            <div className="text-xs text-flash-muted mb-0.5">
              Step {action.step}
            </div>
            <div className="text-sm text-flash-text leading-snug">
              {action.description}
            </div>
          </div>
        </div>
      ))}

      {/* Final summary */}
      {summary && (
        <div className="p-3 rounded-lg bg-flash-accent/10 border border-flash-accent/30">
          <div className="text-xs text-flash-accent mb-1 font-medium">
            ✨ Task Complete
          </div>
          <div className="text-sm text-flash-text">{summary}</div>
        </div>
      )}
    </div>
  );
}
