"""Bulletproof queue state helper (fixes Skywalker's infinite `cap` retry loop & dead-bot retries)."""
from __future__ import annotations

import time

MAX_ATTEMPTS = 3
DEAD_PROVIDER_COOLDOWN_SEC = 6 * 3600


def should_process(entry: dict | None, now: float | None = None) -> bool:
    if not entry:
        return True
    status = entry.get("status")
    if status in ("done", "dup", "invalid", "skipped"):
        return False
    if int(entry.get("attempts") or 0) >= MAX_ATTEMPTS:
        return False
    if status == "cap_wait" and float(entry.get("next_try_at") or 0.0) > (now or time.time()):
        return False
    return True


def record_failure(entry: dict | None, reason: str, cap_hit: bool = False, now: float | None = None) -> dict:
    """Always increment `attempts` even on repeated cap+dlg loops (prevents infinite retries)."""
    cur = dict(entry or {})
    t = now if now is not None else time.time()
    attempts = int(cur.get("attempts") or 0) + 1
    cur["attempts"] = attempts
    cur["reason"] = reason
    if attempts >= MAX_ATTEMPTS:
        cur["status"] = "failed"
    elif cap_hit:
        cur["status"] = "cap_wait"
        cur["next_try_at"] = t + 3600.0
    else:
        cur["status"] = "retry"
    return cur


def provider_available(state: dict, name: str, now: float | None = None) -> bool:
    t = now if now is not None else time.time()
    dead_until = float(((state.get("dead_providers") or {}).get(name)) or 0.0)
    return t >= dead_until


def mark_provider_dead(state: dict, name: str, cooldown_sec: float = DEAD_PROVIDER_COOLDOWN_SEC, now: float | None = None) -> dict:
    t = now if now is not None else time.time()
    state.setdefault("dead_providers", {})[name] = t + cooldown_sec
    return state
