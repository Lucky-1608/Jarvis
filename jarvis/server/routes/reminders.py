"""Telegram reminder ingress and owner receipt lookup."""

from __future__ import annotations

import asyncio
import hmac
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field

from jarvis.automation.reminders import ReminderStore, ReminderWorker, ScheduleError

router = APIRouter()
INGRESS_PATH = "/api/telegram/reminders"


@dataclass(frozen=True)
class TelegramReminders:
    store: ReminderStore
    owner: str
    bridge_token: str = field(repr=False)

    def authenticate(self, supplied: str) -> None:
        if not hmac.compare_digest(supplied.encode(), self.bridge_token.encode()):
            raise HTTPException(401, "Invalid Telegram bridge credential")


@asynccontextmanager
async def reminder_lifespan(app: FastAPI) -> AsyncIterator[ReminderWorker | None]:
    if os.getenv("JARVIS_TELEGRAM_REMINDERS", "false").lower() != "true":
        yield None
        return

    token = os.getenv("TELEGRAM_REMINDER_BRIDGE_TOKEN", "")
    owner = os.getenv("TELEGRAM_OWNER_ID", "")
    if len(token) < 32 or token == os.getenv("JARVIS_SECRET_KEY"):
        raise RuntimeError("Configure a dedicated TELEGRAM_REMINDER_BRIDGE_TOKEN")
    if not re.fullmatch(r"[1-9][0-9]{0,19}", owner):
        raise RuntimeError("Configure a numeric TELEGRAM_OWNER_ID for reminders")
    if os.getenv("TELEGRAM_BRIDGE_HOST", "127.0.0.1") != "127.0.0.1":
        raise RuntimeError("Telegram reminders require a loopback Telegram bridge")
    port = int(os.getenv("TELEGRAM_BRIDGE_PORT", "3003"))
    if not 1 <= port <= 65535:
        raise RuntimeError("Invalid TELEGRAM_BRIDGE_PORT")
    path = Path(os.getenv("JARVIS_REMINDER_DB", "data/reminders.sqlite3"))
    store = ReminderStore(path)
    await asyncio.to_thread(store.migrate)
    app.state.telegram_reminders = TelegramReminders(store, owner, token)

    try:
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            headers={"X-Telegram-Reminder-Token": token},
            trust_env=False,
        ) as client:
            yield ReminderWorker(store, owner, client)
    finally:
        app.state.telegram_reminders = None


class TelegramReminderRequest(BaseModel):
    sender_id: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    chat_id: str = Field(pattern=r"^-?[1-9][0-9]{0,19}$")
    message_id: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    chat_type: str = Field(max_length=32)
    text: str = Field(min_length=1, max_length=1100)


@router.post("/telegram/reminders")
async def create_telegram_reminder(request: Request, update: TelegramReminderRequest):
    service: TelegramReminders | None = getattr(request.app.state, "telegram_reminders", None)
    if service is None:
        raise HTTPException(503, "Telegram reminders are disabled")
    service.authenticate(request.headers.get("X-Telegram-Reminder-Token", ""))
    if not (
        update.chat_type == "private" and update.sender_id == update.chat_id == service.owner
    ):
        raise HTTPException(403, "Reminders are restricted to the owner's private Telegram chat")

    try:
        return await asyncio.to_thread(
            service.store.schedule, service.owner, update.message_id, update.text
        )
    except ScheduleError as exc:
        raise HTTPException(400, str(exc)) from None
    except RuntimeError:
        raise HTTPException(503, "The saved reminder could not be verified") from None


@router.get("/reminders/{reminder_id}")
async def reminder_receipt(request: Request, reminder_id: UUID):
    return await receipt_for_connection(request, reminder_id)


async def receipt_for_connection(request: Request | WebSocket, reminder_id: UUID) -> dict:
    service: TelegramReminders | None = getattr(request.app.state, "telegram_reminders", None)
    principal = getattr(request.state, "principal", None)
    if service and principal and principal.user_id == 1 and principal.is_admin:
        receipt = await asyncio.to_thread(service.store.receipt, service.owner, str(reminder_id))
        if receipt is not None:
            return receipt
    raise HTTPException(404, "Reminder not found")


async def reminder_chat_reply(connection: Request | WebSocket, message: str) -> str | None:
    """Resolve JARVIS's deterministic reminder commands inside the grounded request pipeline."""
    parts = message.strip().split(maxsplit=1)
    if not parts:
        return None
    if parts[0] == "/remind":
        return "Schedule reminders using /remind in the owner's private Telegram chat."
    if parts[0] != "/reminder":
        return None
    try:
        reminder_id = UUID(parts[1])
    except (ValueError, IndexError):
        return "Use /reminder followed by the reminder ID."
    try:
        receipt = await receipt_for_connection(connection, reminder_id)
    except HTTPException:
        return "Reminder not found."
    states = {
        "scheduled": "Schedule saved and verified.",
        "running": "Delivery in progress.",
        "verified": "Delivery independently verified.",
        "failed": "The bridge rejected delivery before sending.",
        "unknown": "Delivery could not be independently verified.",
    }
    state = states[receipt["state"]]
    if receipt["evidence"] == "provider_accepted":
        state += " Telegram acknowledged acceptance."
    return f"{state} Reminder {reminder_id}, due {receipt['offset_time']}."
