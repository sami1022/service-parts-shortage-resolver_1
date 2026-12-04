"""Shared utility functions for formatting, validation, and safe conversions."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any


def utc_now() -> datetime:
    """Return a naive UTC datetime for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_id(prefix: str) -> str:
    """Generate a short deterministic-format unique identifier with a prefix."""
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def safe_json_dumps(data: Any) -> str:
    """Serialize Python objects to JSON safely, handling datetimes."""
    return json.dumps(data, default=str)


def safe_json_loads(raw: str | None, default: Any = None) -> Any:
    """Deserialize JSON strings safely, returning default on empty/invalid JSON."""
    if not raw:
        return default if default is not None else {}
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default if default is not None else {}


def format_currency(amount: float | None) -> str:
    """Format a dollar value cleanly."""
    if amount is None:
        return "N/A"
    return f"${amount:,.2f}"


def urgency_rank(urgency: str) -> int:
    """Map urgency labels to numeric priority (lower number = higher priority)."""
    mapping = {
        "Customer Waiting": 1,
        "Critical": 2,
        "High": 3,
        "Standard": 4,
        "Low": 5,
    }
    return mapping.get(urgency, 5)
