"""Recognize explicit dataset and arithmetic requests without delegating arithmetic to a model."""

from __future__ import annotations

import re
from typing import Any

_NUMBER = r"-?(?:0|[1-9]\d{0,7})(?:\.\d{1,4})?"
_SERIES = re.compile(
    rf"(?:report |calculate |find |what is )?(?:the )?"
    rf"(?P<metric>sum|total|mean|median|average|minimum|maximum)"
    rf"(?: of)?(?: the)?(?: provided)?(?: expenses?| values?| amounts?| numbers?)*"
    rf"[: ]+(?P<data>{_NUMBER}(?:\s*(?:,| and )\s*{_NUMBER}){{1,24}})"
    rf"(?:, no advice)?[.?!]?",
    re.ASCII,
)
_CHANGE = re.compile(
    rf"(?:summarize |calculate |report |what is )?(?:the )?"
    rf"change(?: in [a-z ]{{1,60}})? from ({_NUMBER}) to ({_NUMBER})[.?!]?",
    re.ASCII,
)


def numeric_request(agent: str, goal: str) -> tuple[str, str, dict[str, Any]] | None:
    """Return the metric, an existing read-only tool and arguments, never an executable command."""
    if len(goal) > 500 or agent not in {"Data Science Agent", "Finance Agent", "Analytics Agent"}:
        return None
    text = " ".join(goal.lower().split())
    if agent == "Analytics Agent" and (m := _CHANGE.fullmatch(text)):
        return "Change", "calculator", {"expression": f"({m[2]}) - ({m[1]})"}
    if not (m := _SERIES.fullmatch(text)):
        return None
    values = re.split(r"\s*(?:,| and )\s*", m["data"])
    metric = m["metric"]
    if metric in ("total", "sum") and agent in {"Finance Agent", "Analytics Agent"}:
        # Bound precision before using the general calculator. No implicit currency conversion.
        expression = " + ".join(values)
        if len(expression) <= 256:
            return "Total", "calculator", {"expression": expression}
    if agent == "Data Science Agent" and metric in {
        "median",
        "average",
        "mean",
        "minimum",
        "maximum",
    }:
        return (
            ("mean" if metric == "average" else metric),
            "analyze_dataset",
            {"input": {"values": [float(value) for value in values]}},
        )
    return None


def unsupported_contact_fields(goal: str, output: str) -> bool:
    """Reject contact details in a CRM draft that were never supplied by the operator."""
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", output)
    numbers = re.findall(r"(?<!\w)\+?\d[\d ()-]{6,}\d(?!\w)", output)
    digits = re.sub(r"\D", "", goal)
    return any(email.casefold() not in goal.casefold() for email in emails) or any(
        re.sub(r"\D", "", phone) not in digits for phone in numbers
    )
