/**
 * Flash Navigator — Browser Viewport Component
 * ===============================================
 * Displays the live browser screenshot stream on a <canvas> element.
 * Only repaints when a new screenshot arrives (state-change driven,
 * no polling or fixed framerate).
 */

"use client";

import { useEffect, useRef } from "react";

interface BrowserViewportProps {
  /** Base64 JPEG data URL of the current screenshot, or null */
  screenshot: string | null;
}

export default function BrowserViewport({ screenshot }: BrowserViewportProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!screenshot || !canvasRef.current) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const img = new Image();
    img.onload = () => {
      // Resize canvas to match image aspect ratio within container
      const container = canvas.parentElement;
      if (!container) return;

      const containerWidth = container.clientWidth;
      const containerHeight = container.clientHeight;
      const imgAspect = img.width / img.height;
      const containerAspect = containerWidth / containerHeight;

      let drawWidth: number, drawHeight: number;
      if (imgAspect > containerAspect) {
        drawWidth = containerWidth;
        drawHeight = containerWidth / imgAspect;
      } else {
        drawHeight = containerHeight;
        drawWidth = containerHeight * imgAspect;
      }

      canvas.width = drawWidth;
      canvas.height = drawHeight;

      ctx.clearRect(0, 0, drawWidth, drawHeight);
      ctx.drawImage(img, 0, 0, drawWidth, drawHeight);
    };
    img.src = screenshot;
  }, [screenshot]);

  return (
    <div className="relative w-full h-full flex items-center justify-center bg-black/30 rounded-xl overflow-hidden border border-flash-border">
      {/* Browser chrome mockup */}
      <div className="absolute top-0 left-0 right-0 h-8 bg-flash-surface/80 border-b border-flash-border flex items-center px-3 gap-2 z-10">
        <div className="w-3 h-3 rounded-full bg-red-500/60" />
        <div className="w-3 h-3 rounded-full bg-yellow-500/60" />
        <div className="w-3 h-3 rounded-full bg-green-500/60" />
        <div className="ml-4 flex-1 h-5 bg-flash-bg/50 rounded-md" />
      </div>

      {/* Canvas */}
      <div className="w-full h-full pt-8 flex items-center justify-center">
        {screenshot ? (
          <canvas
            ref={canvasRef}
            className="viewport-canvas max-w-full max-h-full"
          />
        ) : (
          <div className="text-flash-muted text-center">
            <svg
              className="w-16 h-16 mx-auto mb-3 opacity-30"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="1.5"
                d="M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z"
              />
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="1.5"
                d="M9 12l2 2 4-4"
              />
            </svg>
            <p className="text-sm">Browser viewport</p>
            <p className="text-xs mt-1 opacity-60">
              Start a session to see the live view
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
