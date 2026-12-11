"""
Jarvis OS — Personal Productivity Trackers (Habits, Subscriptions, Costs/Invoices, Meetings).

User-scoped persistence backed by `memory_nodes` / `scheduled_jobs` / lightweight JSON store
under `data/personal_trackers.json`, plus deterministic meeting transcript action extraction.
"""

from __future__ import annotations

import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jarvis.config.settings import PROJECT_ROOT

_STORE_PATH = Path(PROJECT_ROOT) / "data" / "personal_trackers.json"

_ACTION_PATTERNS = [
    re.compile(
        r"(?i)^(?:\s*[-*]\s*)?(?:action(?:\s+item)?|todo|task|follow[- ]?up)\s*[:\-]\s*(.+)$"
    ),
    re.compile(r"(?i)\b([A-Z][a-z]+)\s+(?:will|to|needs to|should)\s+([^.!?\n]{5,140})"),
]


class PersonalTrackersService:
    """Manages habits, subscriptions, cloud costs/invoices, and meeting action items."""

    def _load(self) -> dict[str, Any]:
        if _STORE_PATH.is_file():
            try:
                return json.loads(_STORE_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"habits": [], "subscriptions": [], "invoices": []}

    def _save(self, data: dict[str, Any]) -> None:
        _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def add_habit(self, *, user_id: int, name: str, cadence: str = "daily") -> dict[str, Any]:
        data = self._load()
        item = {
            "id": f"hab_{secrets.token_hex(5)}",
            "user_id": user_id,
            "name": name.strip()[:160],
            "cadence": cadence,
            "streak": 0,
            "last_completed_at": None,
            "created_at": datetime.now(UTC).isoformat(),
        }
        data["habits"].append(item)
        self._save(data)
        return item

    def complete_habit(self, *, user_id: int, habit_id: str) -> dict[str, Any]:
        data = self._load()
        for item in data["habits"]:
            if item["id"] == habit_id and item["user_id"] == user_id:
                item["streak"] = int(item.get("streak", 0)) + 1
                item["last_completed_at"] = datetime.now(UTC).isoformat()
                self._save(data)
                return item
        raise KeyError(f"Habit '{habit_id}' not found")

    def add_subscription(
        self,
        *,
        user_id: int,
        vendor: str,
        monthly_cost_usd: float,
        renewal_date: str = "",
        category: str = "software",
    ) -> dict[str, Any]:
        data = self._load()
        item = {
            "id": f"sub_{secrets.token_hex(5)}",
            "user_id": user_id,
            "vendor": vendor.strip()[:120],
            "monthly_cost_usd": round(float(monthly_cost_usd), 2),
            "renewal_date": renewal_date,
            "category": category,
            "active": True,
        }
        data["subscriptions"].append(item)
        self._save(data)
        return item

    def add_invoice(
        self,
        *,
        user_id: int,
        vendor: str,
        amount_usd: float,
        due_date: str = "",
        status: str = "pending",
    ) -> dict[str, Any]:
        data = self._load()
        item = {
            "id": f"inv_{secrets.token_hex(5)}",
            "user_id": user_id,
            "vendor": vendor.strip()[:120],
            "amount_usd": round(float(amount_usd), 2),
            "due_date": due_date,
            "status": status,
            "created_at": datetime.now(UTC).isoformat(),
        }
        data["invoices"].append(item)
        self._save(data)
        return item

    def get_dashboard(self, *, user_id: int) -> dict[str, Any]:
        data = self._load()
        habits = [h for h in data.get("habits", []) if h.get("user_id") == user_id]
        subs = [s for s in data.get("subscriptions", []) if s.get("user_id") == user_id]
        invoices = [i for i in data.get("invoices", []) if i.get("user_id") == user_id]
        monthly_recurring = round(
            sum(float(s.get("monthly_cost_usd", 0)) for s in subs if s.get("active", True)), 2
        )
        pending_invoices_usd = round(
            sum(float(i.get("amount_usd", 0)) for i in invoices if i.get("status") == "pending"), 2
        )
        return {
            "habits": habits,
            "subscriptions": subs,
            "invoices": invoices,
            "totals": {
                "monthly_recurring_usd": monthly_recurring,
                "pending_invoices_usd": pending_invoices_usd,
                "active_habits": len(habits),
            },
        }

    @staticmethod
    def extract_meeting_actions(transcript: str) -> dict[str, Any]:
        """Extract structured summary bullets and action items from a meeting transcript."""
        lines = [ln.strip() for ln in (transcript or "").splitlines() if ln.strip()]
        actions: list[dict[str, str]] = []
        seen: set[str] = set()
        for ln in lines:
            for pat in _ACTION_PATTERNS:
                m = pat.search(ln)
                if m:
                    if len(m.groups()) == 2:
                        owner, task = m.group(1), m.group(2).strip()
                    else:
                        owner, task = "Unassigned", m.group(1).strip()
                    key = task.lower()
                    if key not in seen:
                        seen.add(key)
                        actions.append({"owner": owner, "action": task})
        summary = " ".join(lines[:4])[:600]
        return {"summary": summary, "action_count": len(actions), "actions": actions}


personal_trackers = PersonalTrackersService()
