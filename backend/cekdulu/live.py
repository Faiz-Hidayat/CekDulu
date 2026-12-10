"""Negosiasi NDJSON untuk progres live dan respons JSON untuk klien API."""

import asyncio
import json
import logging
from threading import Event
from time import monotonic

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from cekdulu.progress import RunContext, current_run

LIVE_TIMEOUT = 35
STREAM_TYPE = "application/x-ndjson"


def run_analysis(request, analyze):
    if request is None or STREAM_TYPE not in request.headers.get("accept", ""):
        token = current_run.set(RunContext(lambda _: None, Event(), monotonic() + LIVE_TIMEOUT))
        try:
            return analyze()
        finally:
            current_run.reset(token)

    async def events():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()
        cancelled = Event()

        def publish(event):
            if not cancelled.is_set():
                loop.call_soon_threadsafe(queue.put_nowait, event)

        def work():
            token = current_run.set(RunContext(
                publish,
                cancelled, monotonic() + LIVE_TIMEOUT,
            ))
            try:
                publish({"type": "result", "report": analyze()})
            except HTTPException as error:
                publish({"type": "error", "message": str(error.detail)})
            except Exception as error:
                logging.getLogger(__name__).warning("Pemeriksaan gagal (%s)", type(error).__name__)
                publish({"type": "error", "message": "Pemeriksaan gagal. Coba lagi atau pilih cek lokal."})
            finally:
                current_run.reset(token)

        worker = asyncio.create_task(asyncio.to_thread(work))
        expiry = monotonic() + LIVE_TIMEOUT + 3
        try:
            while True:
                remaining = max(0.01, expiry - monotonic())
                try:
                    event = await asyncio.wait_for(queue.get(), remaining)
                except TimeoutError:
                    event = {"type": "error", "message": "Pemeriksaan melewati batas waktu. Coba lagi atau pilih cek lokal."}
                yield json.dumps(event, ensure_ascii=False) + "\n"
                if event["type"] != "progress":
                    break
        finally:
            cancelled.set()
            if not worker.done():
                worker.cancel()

    return StreamingResponse(events(), media_type=STREAM_TYPE, headers={"Cache-Control": "no-store"})
