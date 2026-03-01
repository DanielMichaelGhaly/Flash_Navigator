/**
 * Flash Navigator — Mic Button Component
 * ========================================
 * Push-to-talk microphone button that captures audio as Opus/WebM chunks
 * via the browser's MediaRecorder API and streams them over WebSocket.
 *
 * The button has three visual states:
 *   • Idle (gray)      — ready to record
 *   • Recording (red)  — capturing audio with a pulsing ring
 *   • Processing (indigo) — STT/agent is working
 */

"use client";

import { useCallback, useRef, useState } from "react";

interface MicButtonProps {
  /** Whether the WebSocket is connected and ready */
  isReady: boolean;
  /** Whether the agent is currently processing */
  isProcessing: boolean;
  /** Send binary audio chunk to backend */
  onAudioChunk: (chunk: ArrayBuffer) => void;
  /** Called when recording starts */
  onRecordingStart: () => void;
  /** Called when recording stops */
  onRecordingStop: () => void;
}

export default function MicButton({
  isReady,
  isProcessing,
  onAudioChunk,
  onRecordingStart,
  onRecordingStop,
}: MicButtonProps) {
  const [isRecording, setIsRecording] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const startRecording = useCallback(async () => {
    if (!isReady || isProcessing) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 48000,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;

      // Use Opus/WebM — Google STT v2 supports WEBM_OPUS natively
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";

      const recorder = new MediaRecorder(stream, {
        mimeType,
        audioBitsPerSecond: 32000, // low bitrate for fast streaming
      });
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          event.data.arrayBuffer().then((buffer) => {
            onAudioChunk(buffer);
          });
        }
      };

      // Send chunks every 250ms for low latency
      recorder.start(250);
      setIsRecording(true);
      onRecordingStart();
    } catch (err) {
      console.error("Microphone access denied:", err);
    }
  }, [isReady, isProcessing, onAudioChunk, onRecordingStart]);

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setIsRecording(false);
    onRecordingStop();
  }, [isRecording, onRecordingStop]);

  const handleClick = useCallback(() => {
    if (isRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  }, [isRecording, startRecording, stopRecording]);

  // Visual state
  const isDisabled = !isReady || isProcessing;
  const buttonColor = isRecording
    ? "bg-red-500 hover:bg-red-600"
    : isDisabled
      ? "bg-gray-700 cursor-not-allowed"
      : "bg-flash-accent hover:bg-flash-accent-bright";

  return (
    <div className="relative flex items-center justify-center">
      {/* Pulsing ring when recording */}
      {isRecording && (
        <>
          <div className="absolute w-20 h-20 rounded-full border-2 border-red-500 mic-ring" />
          <div
            className="absolute w-20 h-20 rounded-full border-2 border-red-500 mic-ring"
            style={{ animationDelay: "0.5s" }}
          />
        </>
      )}

      <button
        onClick={handleClick}
        disabled={isDisabled}
        className={`
          relative z-10 w-16 h-16 rounded-full flex items-center justify-center
          transition-all duration-200 shadow-lg
          ${buttonColor}
          ${isRecording ? "scale-110" : "scale-100"}
        `}
        title={isRecording ? "Stop recording" : "Start recording"}
      >
        {isRecording ? (
          /* Stop icon (square) */
          <svg
            className="w-6 h-6 text-white"
            fill="currentColor"
            viewBox="0 0 24 24"
          >
            <rect x="6" y="6" width="12" height="12" rx="2" />
          </svg>
        ) : (
          /* Mic icon */
          <svg
            className="w-7 h-7 text-white"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"
            />
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M19 10v2a7 7 0 0 1-14 0v-2"
            />
            <line x1="12" y1="19" x2="12" y2="23" />
            <line x1="8" y1="23" x2="16" y2="23" />
          </svg>
        )}
      </button>
    </div>
  );
}
