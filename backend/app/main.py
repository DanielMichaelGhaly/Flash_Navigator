"""
Flash Navigator — FastAPI Backend Entrypoint
==============================================
Exposes:
  • GET  /health          — Cloud Run health check
  • POST /session/new     — Create a new automation session (REST)
  • WS   /ws/{session_id} — Real-time voice→action→screenshot loop

The WebSocket orchestrates the full pipeline:
  Browser audio (Opus/WebM) → STT → Gemini Agent → Playwright → Screenshot → TTS → Browser

Multiple sessions are supported concurrently.  Each session gets its own
BrowserContext (isolated from others) but shares the single Chromium instance.
"""

from __future__ import annotations

import asyncio
import sys

# Windows: set ProactorEventLoop policy BEFORE uvicorn creates the event loop.
# Required for Playwright's create_subprocess_exec to work on Windows (Python 3.12+).
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
import base64
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agent.action_schema import DoneAction, parse_action
from app.agent.gemini_agent import GeminiAgent
from app.agent.prompts import build_narration_text
from app.audio.stt_stream import STTStream
from app.audio.tts_stream import TTSStream
from app.browser.dom_parser import DOMParser
from app.browser.engine import BrowserEngine
from app.browser.executor import ActionExecutor, ExecutionResult
from app.state.firestore import FirestoreSessionStore
from app.utils.config import get_settings

# ── Logging Setup ────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-35s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("flash_navigator.main")

# ── Shared Singletons (initialized on startup) ──────────────────────────

settings = get_settings()
browser_engine = BrowserEngine(settings)
gemini_agent = GeminiAgent(settings)
tts_client = TTSStream(settings)
firestore_store = FirestoreSessionStore(settings)

# Track active sessions: session_id → SessionState
active_sessions: dict[str, "SessionState"] = {}


class SessionState:
    """Holds per-session runtime state."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.context = None       # Playwright BrowserContext
        self.page = None          # Playwright Page
        self.step_number: int = 0
        self.previous_actions: list[str] = []
        self.user_intent: str = ""
        self.is_running: bool = False


# ── App Lifespan (startup / shutdown) ────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the browser engine on startup, clean up on shutdown."""
    logger.info("═══ Flash Navigator starting ═══")
    await browser_engine.start()
    logger.info("Browser engine ready — accepting sessions")
    yield
    # Shutdown: close all sessions, then the browser
    logger.info("Shutting down — closing %d active sessions…", len(active_sessions))
    for sid, state in list(active_sessions.items()):
        if state.context:
            await browser_engine.close_session(state.context)
    active_sessions.clear()
    await browser_engine.stop()
    logger.info("═══ Flash Navigator stopped ═══")


# ── FastAPI App ──────────────────────────────────────────────────────────

app = FastAPI(
    title="Flash Navigator",
    description="Voice-controlled web automation agent powered by Gemini 2.5 Flash",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow the Next.js frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST Endpoints ───────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    """Cloud Run health probe — returns 200 if the browser engine is running."""
    return {
        "status": "healthy",
        "browser_running": browser_engine.is_running,
        "active_sessions": len(active_sessions),
        "max_sessions": settings.max_sessions,
    }


@app.post("/session/new")
async def create_session():
    """Create a new automation session and return the session ID.

    The frontend calls this before opening the WebSocket.
    """
    if len(active_sessions) >= settings.max_sessions:
        raise HTTPException(
            status_code=503,
            detail=f"Max sessions ({settings.max_sessions}) reached. Try again later.",
        )

    session_id = str(uuid.uuid4())
    state = SessionState(session_id)

    # Create browser context + page
    state.context, state.page = await browser_engine.new_session()
    active_sessions[session_id] = state

    # Persist to Firestore
    try:
        await firestore_store.create_session(session_id)
    except Exception as e:
        logger.warning("Firestore create_session failed (non-fatal): %s", e)

    logger.info("Session created: %s (active=%d)", session_id, len(active_sessions))
    return {"session_id": session_id}


# ── WebSocket Endpoint ───────────────────────────────────────────────────

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """Main real-time pipeline: voice → STT → agent → browser → screenshot → TTS.

    Protocol:
      Client → Server:
        • Binary frames = Opus/WebM audio chunks (from MediaRecorder)
        • Text frames = JSON control messages:
            {"type": "start_listening"}     — begin STT streaming
            {"type": "stop_listening"}      — end STT, trigger agent loop
            {"type": "stop_session"}        — close the session
            {"type": "text_command", "text": "..."} — skip STT, direct text input

      Server → Client:
        • Text frames = JSON messages:
            {"type": "status", "phase": "listening|thinking|acting|done|error"}
            {"type": "transcript", "text": "...", "is_final": true/false}
            {"type": "screenshot", "data": "<base64 JPEG>"}
            {"type": "action", "step": N, "description": "...", "success": true}
            {"type": "done", "summary": "..."}
            {"type": "error", "message": "..."}
        • Binary frames = OGG/Opus TTS audio
    """
    await websocket.accept()

    # Validate session
    state = active_sessions.get(session_id)
    if not state:
        await websocket.send_json({"type": "error", "message": "Invalid session ID"})
        await websocket.close(code=4000)
        return

    logger.info("WebSocket connected: session=%s", session_id)
    stt: STTStream | None = None

    try:
        # Send initial screenshot of the blank page
        if state.page:
            initial_ss = await browser_engine.screenshot(state.page)
            await _send_screenshot(websocket, initial_ss)

        # Message loop
        while True:
            message = await websocket.receive()

            if message.get("type") == "websocket.disconnect":
                break

            # ── Binary frame: audio chunk ────────────────────────────
            if "bytes" in message and message["bytes"]:
                if stt and stt.is_running:
                    await stt.feed_audio(message["bytes"])
                continue

            # ── Text frame: JSON control message ─────────────────────
            if "text" in message and message["text"]:
                data = json.loads(message["text"])
                msg_type = data.get("type", "")

                if msg_type == "start_listening":
                    # Begin STT streaming
                    await websocket.send_json({"type": "status", "phase": "listening"})

                    def on_transcript(text: str, is_final: bool):
                        """Sync callback → schedule async send."""
                        asyncio.get_event_loop().call_soon_threadsafe(
                            asyncio.create_task,
                            websocket.send_json({
                                "type": "transcript",
                                "text": text,
                                "is_final": is_final,
                            }),
                        )

                    stt = STTStream(settings, on_transcript=on_transcript)
                    await stt.start()

                elif msg_type == "stop_listening":
                    # End STT → get transcript → run agent loop
                    if stt:
                        transcript = await stt.stop()
                        transcript = transcript.strip()
                        stt = None

                        if transcript:
                            await websocket.send_json({
                                "type": "transcript",
                                "text": transcript,
                                "is_final": True,
                            })
                            state.user_intent = transcript

                            # Update Firestore with the intent
                            try:
                                await firestore_store.update_session_intent(
                                    session_id, transcript
                                )
                            except Exception:
                                pass  # non-fatal

                            # Run the agent loop
                            await _run_agent_loop(websocket, state)

                elif msg_type == "text_command":
                    # Direct text input (skip STT) — great for testing
                    text = data.get("text", "").strip()
                    if text:
                        state.user_intent = text
                        await websocket.send_json({
                            "type": "transcript",
                            "text": text,
                            "is_final": True,
                        })
                        try:
                            await firestore_store.update_session_intent(
                                session_id, text
                            )
                        except Exception:
                            pass

                        await _run_agent_loop(websocket, state)

                elif msg_type == "stop_session":
                    break

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: session=%s", session_id)
    except Exception as e:
        logger.error("WebSocket error (session=%s): %s", session_id, e, exc_info=True)
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        # Clean up: stop STT if running
        if stt and stt.is_running:
            await stt.stop()

        # Close browser context
        if state.context:
            await browser_engine.close_session(state.context)
            state.context = None
            state.page = None

        # Remove from active sessions
        active_sessions.pop(session_id, None)

        # Mark session completed in Firestore
        try:
            await firestore_store.complete_session(session_id, "completed")
        except Exception:
            pass

        logger.info(
            "Session %s cleaned up (remaining=%d)",
            session_id, len(active_sessions),
        )


# ── Agent Loop ───────────────────────────────────────────────────────────

async def _run_agent_loop(websocket: WebSocket, state: SessionState) -> None:
    """Execute the plan→act→screenshot loop until done or max steps reached.

    This is the core orchestration: the Gemini agent plans one action at a time,
    the executor runs it, then we screenshot ON STATE CHANGE and loop.
    """
    if not state.page:
        await websocket.send_json({"type": "error", "message": "No browser page"})
        return

    await websocket.send_json({"type": "status", "phase": "thinking"})
    state.step_number = 0
    state.previous_actions = []
    executor = ActionExecutor(state.page)
    error_context: str | None = None

    for step in range(1, settings.agent_max_steps + 1):
        state.step_number = step

        try:
            # 1. Capture current state (screenshot + a11y tree)
            screenshot = await browser_engine.screenshot(state.page)
            raw_snapshot = await browser_engine.accessibility_snapshot(state.page)
            pruned = DOMParser.prune(raw_snapshot)
            a11y_json = DOMParser.serialize(pruned)

            # 2. Ask Gemini for the next action
            await websocket.send_json({"type": "status", "phase": "thinking"})
            action = await gemini_agent.plan_next_action(
                screenshot=screenshot,
                accessibility_tree=a11y_json,
                user_intent=state.user_intent,
                step_number=step,
                previous_actions=state.previous_actions,
                error_context=error_context,
            )
            error_context = None  # reset on successful plan

            # 3. Check if agent says "done"
            if isinstance(action, DoneAction):
                await websocket.send_json({
                    "type": "action",
                    "step": step,
                    "description": action.summary,
                    "success": action.success,
                })
                await websocket.send_json({
                    "type": "done",
                    "summary": action.summary,
                })
                await websocket.send_json({"type": "status", "phase": "done"})

                # Narrate completion via TTS
                await _send_tts(websocket, action.summary)

                # Log to Firestore
                await _log_action(state.session_id, step, action, True)
                await firestore_store.complete_session(
                    state.session_id,
                    "completed" if action.success else "error",
                    action.summary,
                )
                return

            # 4. Execute the action
            await websocket.send_json({"type": "status", "phase": "acting"})
            result = await executor.execute(action)

            # 5. Get description for narration
            desc = result.description
            state.previous_actions.append(desc)

            # Send action result to frontend
            await websocket.send_json({
                "type": "action",
                "step": step,
                "description": desc,
                "success": result.success,
            })

            # 6. Screenshot ON STATE CHANGE (post-action) and send to frontend
            new_screenshot = await browser_engine.screenshot(state.page)
            await _send_screenshot(websocket, new_screenshot)

            # 7. Narrate the action via TTS
            narration = build_narration_text(desc, step)
            await _send_tts(websocket, narration)

            # 8. Log to Firestore
            await _log_action(state.session_id, step, action, result.success, result.error)

            # 9. Handle execution failure → set error context for agent retry
            if not result.success:
                error_context = (
                    f"Action failed at step {step}: {result.error or result.description}. "
                    f"The screenshot shows the current page state after the failure."
                )
                logger.warning("Step %d failed: %s", step, error_context)

        except Exception as e:
            logger.error("Agent loop error at step %d: %s", step, e, exc_info=True)
            error_context = f"Internal error at step {step}: {str(e)}"
            await websocket.send_json({
                "type": "action",
                "step": step,
                "description": f"Error: {e}",
                "success": False,
            })

    # Exhausted max steps
    await websocket.send_json({
        "type": "done",
        "summary": f"Reached maximum steps ({settings.agent_max_steps}). Task may be incomplete.",
    })
    await websocket.send_json({"type": "status", "phase": "done"})


# ── Helpers ──────────────────────────────────────────────────────────────

async def _send_screenshot(websocket: WebSocket, screenshot: bytes) -> None:
    """Send a JPEG screenshot as base64 JSON to the frontend."""
    b64 = base64.b64encode(screenshot).decode("ascii")
    await websocket.send_json({"type": "screenshot", "data": b64})


async def _send_tts(websocket: WebSocket, text: str) -> None:
    """Synthesize TTS and send as binary OGG/Opus to the frontend."""
    try:
        audio = await tts_client.synthesize(text)
        await websocket.send_bytes(audio)
    except Exception as e:
        logger.warning("TTS failed (non-fatal): %s", e)


async def _log_action(
    session_id: str,
    step: int,
    action: Any,
    success: bool,
    error: str | None = None,
) -> None:
    """Log an action to Firestore (best-effort, non-blocking)."""
    try:
        data = {
            "action_type": getattr(action, "action", "unknown"),
            "target_role": getattr(action, "role", ""),
            "target_name": getattr(action, "name", ""),
            "text": getattr(action, "text", ""),
            "description": getattr(action, "description", getattr(action, "summary", "")),
            "success": success,
            "error": error,
        }
        await firestore_store.log_action(session_id, step, data)
    except Exception as e:
        logger.warning("Firestore log_action failed (non-fatal): %s", e)
