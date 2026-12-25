"""Safe background order lifecycle simulator managed via FastAPI lifespan."""

import asyncio
import logging

from app.config import get_settings
from app.services.order_service import advance_due_orders

logger = logging.getLogger(__name__)


class OrderLifecycleSimulator:
    """Periodically advances active orders without blocking the asyncio event loop."""

    def __init__(self, interval_seconds: float | None = None) -> None:
        settings = get_settings()
        self.interval_seconds = max(
            1.0,
            interval_seconds
            if interval_seconds is not None
            else settings.order_lifecycle_interval_seconds,
        )
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    async def _run_loop(self) -> None:
        logger.info(
            "Order lifecycle simulator started (interval=%.1fs).",
            self.interval_seconds,
        )
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.interval_seconds,
                )
                break
            except TimeoutError:
                pass

            try:
                count = await asyncio.to_thread(
                    advance_due_orders,
                    self.interval_seconds,
                )
                if count:
                    logger.info("Order simulator advanced %d order(s).", count)
            except Exception:
                logger.exception("Order lifecycle simulator tick failed safely.")

        logger.info("Order lifecycle simulator stopped.")

    def start(self) -> None:
        """Start the simulator task if not already running."""
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(
                self._run_loop(),
                name="twiggy-order-simulator",
            )

    async def stop(self) -> None:
        """Gracefully signal and await simulator shutdown."""
        if self._task is None:
            return
        self._stop_event.set()
        try:
            await asyncio.wait_for(self._task, timeout=5.0)
        except TimeoutError:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        finally:
            self._task = None
