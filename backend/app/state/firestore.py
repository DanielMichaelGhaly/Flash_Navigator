"""
Flash Navigator — Firestore Session Store
===========================================
Manages session persistence in Google Cloud Firestore.

Data Model:
  sessions/{session_id}
    ├── created_at: timestamp
    ├── intent: str
    ├── status: "active" | "completed" | "error"
    ├── step_count: int
    └── actions/{step_number}
          ├── action_type: str
          ├── target_role: str
          ├── target_name: str
          ├── text: str (optional)
          ├── description: str
          ├── success: bool
          ├── error: str (optional)
          └── timestamp: timestamp
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from google.cloud import firestore

from app.utils.config import Settings, get_settings

logger = logging.getLogger("flash_navigator.state.firestore")


class FirestoreSessionStore:
    """CRUD operations for session state in Firestore.

    Each WebSocket connection creates a session document. Each browser action
    within that session is stored as a sub-document for audit trail / replay.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._db: Optional[firestore.AsyncClient] = None

    async def _ensure_db(self) -> firestore.AsyncClient:
        """Lazily initialize the Firestore async client."""
        if self._db is None:
            self._db = firestore.AsyncClient(
                project=self._settings.gcp_project_id,
                database=self._settings.firestore_database,
            )
            logger.info("Firestore client initialized (project=%s)", self._settings.gcp_project_id)
        return self._db

    # ── Session CRUD ─────────────────────────────────────────────────────

    async def create_session(self, session_id: str, intent: str = "") -> None:
        """Create a new session document.

        Args:
            session_id: Unique session identifier.
            intent: The user's initial spoken command.
        """
        db = await self._ensure_db()
        doc_ref = db.collection("sessions").document(session_id)
        await doc_ref.set({
            "created_at": datetime.now(timezone.utc),
            "intent": intent,
            "status": "active",
            "step_count": 0,
        })
        logger.info("Session created: %s", session_id)

    async def update_session_intent(self, session_id: str, intent: str) -> None:
        """Update the intent after STT transcription completes."""
        db = await self._ensure_db()
        doc_ref = db.collection("sessions").document(session_id)
        await doc_ref.update({"intent": intent})

    async def complete_session(
        self,
        session_id: str,
        status: str = "completed",
        summary: str = "",
    ) -> None:
        """Mark a session as completed or errored.

        Args:
            session_id: Session to update.
            status: "completed" or "error".
            summary: Final summary text.
        """
        db = await self._ensure_db()
        doc_ref = db.collection("sessions").document(session_id)
        await doc_ref.update({
            "status": status,
            "completed_at": datetime.now(timezone.utc),
            "summary": summary,
        })
        logger.info("Session %s → %s", session_id, status)

    # ── Action Logging ───────────────────────────────────────────────────

    async def log_action(
        self,
        session_id: str,
        step_number: int,
        action_data: dict[str, Any],
    ) -> None:
        """Log a single action step within a session.

        Args:
            session_id: Parent session ID.
            step_number: 1-based step index.
            action_data: Dict with action_type, target_role, target_name, etc.
        """
        db = await self._ensure_db()

        # Write the action sub-document
        action_ref = (
            db.collection("sessions")
            .document(session_id)
            .collection("actions")
            .document(str(step_number))
        )
        action_data["timestamp"] = datetime.now(timezone.utc)
        await action_ref.set(action_data)

        # Increment step count on the parent
        session_ref = db.collection("sessions").document(session_id)
        await session_ref.update({"step_count": step_number})

        logger.debug("Logged action step %d for session %s", step_number, session_id)

    # ── Session Retrieval ────────────────────────────────────────────────

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Retrieve a session document.

        Returns:
            Session dict or None if not found.
        """
        db = await self._ensure_db()
        doc = await db.collection("sessions").document(session_id).get()
        return doc.to_dict() if doc.exists else None

    async def get_session_actions(
        self, session_id: str
    ) -> list[dict[str, Any]]:
        """Retrieve all action steps for a session, ordered by step number.

        Returns:
            List of action dicts.
        """
        db = await self._ensure_db()
        actions_ref = (
            db.collection("sessions")
            .document(session_id)
            .collection("actions")
        )
        docs = actions_ref.order_by("timestamp").stream()
        actions = []
        async for doc in docs:
            action = doc.to_dict()
            action["step"] = doc.id
            actions.append(action)
        return actions

    async def delete_session(self, session_id: str) -> None:
        """Delete a session and all its action sub-documents.

        Useful for cleanup / TTL enforcement.
        """
        db = await self._ensure_db()
        session_ref = db.collection("sessions").document(session_id)

        # Delete all action sub-documents first
        actions = session_ref.collection("actions").stream()
        async for doc in actions:
            await doc.reference.delete()

        # Delete the session document
        await session_ref.delete()
        logger.info("Session %s deleted", session_id)
