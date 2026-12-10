"""Peristiwa pekerjaan dan batas waktu untuk pemeriksaan HTTP live."""

from contextvars import ContextVar
from dataclasses import dataclass
from threading import Event
from time import monotonic
from typing import Callable

import requests


@dataclass
class RunContext:
    publish: Callable[[dict], None]
    cancelled: Event
    deadline: float


current_run: ContextVar[RunContext | None] = ContextVar("current_run", default=None)


def progress(label: str, check_id: str = "", status: str | None = "running"):
    context = current_run.get()
    if context and not context.cancelled.is_set():
        event = {"type": "progress", "label": label}
        if check_id:
            event.update(checkId=check_id, status=None if status == "not_checked" else status)
        context.publish(event)


def timeout_for(seconds: float) -> float:
    context = current_run.get()
    if context is None:
        return seconds
    remaining = context.deadline - monotonic()
    if context.cancelled.is_set() or remaining <= 0:
        raise requests.Timeout("Batas waktu pemeriksaan tercapai.")
    return min(seconds, remaining)
