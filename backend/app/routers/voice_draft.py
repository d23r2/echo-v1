"""Authenticated ephemeral voice draft. Never uses the chat or attachment routes."""

import asyncio
import time
from contextlib import suppress
from threading import Event

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.auth import request_session_valid
from app.db import get_db
from app.models import PersonaSettings
from app.providers.base import DispatchBlocked, ExecutionState, check_execution_deadline, execution_scope
from app.services import local_media, permission_center
from app.tester import get_tester_id

router = APIRouter(prefix="/api", tags=["voice-draft"])
MAX_AUDIO_BYTES = 1024 * 1024
DRAFT_TIMEOUT_SECONDS = 15


class DraftRejected(DispatchBlocked):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


@router.post("/voice-draft")
async def create_voice_draft(
    request: Request, db: Session = Depends(get_db), tester_id: str = Depends(get_tester_id),
):
    if request.headers.get("x-echo-voice-confirmed") != "1":
        raise HTTPException(403, "Confirm sending this recording to your laptop.")
    if not local_media.voice_draft_available():
        raise HTTPException(503, "Laptop transcription is unavailable.")
    mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if mime not in {"audio/mp4", "audio/webm"}:
        raise HTTPException(415, "Unsupported audio format.")

    bind = db.get_bind()
    state = ExecutionState(max_calls=2, deadline=time.monotonic() + DRAFT_TIMEOUT_SECONDS, bind=bind)
    cancelled = Event()

    def check_access():
        if cancelled.is_set():
            raise DraftRejected(499, "Voice draft cancelled.")
        check_execution_deadline()
        if not request_session_valid(request):
            raise DraftRejected(401, "Authentication required.")
        with Session(bind) as policy_db:
            mode = policy_db.scalar(select(PersonaSettings.voice_mode).where(PersonaSettings.tester_id == tester_id))
            if mode == "off" or not permission_center.check(policy_db, "voice_input").allowed:
                raise DraftRejected(403, "Voice input is disabled.")
        state.check_owner_stop()

    async def watch_disconnect():
        while not cancelled.is_set():
            if (await request.receive())["type"] == "http.disconnect":
                cancelled.set()

    def transcribe():
        with execution_scope(state=state, max_calls=2):
            check_access()
            result = local_media.transcribe_upload(bytes(audio), draft_check=check_access)
            check_access()
            return {"text": result["text"]}

    audio = bytearray()
    try:
        await run_in_threadpool(check_access)
        await run_in_threadpool(local_media.require_media_memory, "Local voice transcription")
        async with asyncio.timeout(max(0, state.deadline - time.monotonic())):
            async for chunk in request.stream():
                if len(chunk) > MAX_AUDIO_BYTES - len(audio):
                    raise HTTPException(413, "Voice recording exceeds 1 MiB.")
                audio.extend(chunk)
        has_header = audio[4:8] == b"ftyp" if mime == "audio/mp4" else audio.startswith(b"\x1aE\xdf\xa3")
        if not has_header:
            raise HTTPException(422, "Recording could not be decoded.")
        watcher = asyncio.create_task(watch_disconnect())
        try:
            return await run_in_threadpool(transcribe)
        finally:
            cancelled.set()
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher
    except DraftRejected as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except ClientDisconnect:
        raise HTTPException(499, "Voice draft cancelled.") from None
    except (TimeoutError, DispatchBlocked):
        raise HTTPException(409, "Voice draft stopped by local execution limits.") from None
    except local_media.MediaUnavailable:
        raise HTTPException(422, "Local transcription is unavailable for this recording.") from None
    finally:
        audio.clear()
