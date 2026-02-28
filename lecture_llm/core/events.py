"""
Lightweight in-process event bus.
Allows decoupled components to subscribe to domain events without tight coupling.
Thread-safe via asyncio — all handlers are called as coroutines.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any, Callable, Coroutine, Type, TypeVar

logger = logging.getLogger(__name__)

_HandlerT = Callable[[Any], Coroutine[Any, Any, None]]
_T = TypeVar("_T")


class EventBus:
    """
    Simple publish/subscribe event bus.

    Usage::

        bus = EventBus()

        @bus.subscribe(MyEvent)
        async def handler(event: MyEvent) -> None:
            ...

        await bus.publish(MyEvent(data=...))
    """

    def __init__(self) -> None:
        self._handlers: dict[type, list[_HandlerT]] = defaultdict(list)

    def subscribe(self, event_type: Type[_T]) -> Callable[[_HandlerT], _HandlerT]:
        """Decorator to register an async handler for an event type."""

        def decorator(handler: _HandlerT) -> _HandlerT:
            self._handlers[event_type].append(handler)
            logger.debug("Subscribed %s to %s", handler.__name__, event_type.__name__)
            return handler

        return decorator

    def register(self, event_type: type, handler: _HandlerT) -> None:
        """Programmatic subscription (alternative to decorator)."""
        self._handlers[event_type].append(handler)

    async def publish(self, event: Any) -> None:
        """
        Publish an event. All registered handlers are awaited concurrently.
        Exceptions in individual handlers are logged but do not propagate.
        """
        handlers = self._handlers.get(type(event), [])
        if not handlers:
            return

        async def _safe_call(h: _HandlerT, e: Any) -> None:
            try:
                await h(e)
            except Exception:
                logger.exception(
                    "Unhandled exception in event handler %s for event %s",
                    h.__name__,
                    type(e).__name__,
                )

        await asyncio.gather(*(_safe_call(h, event) for h in handlers))


# ---------------------------------------------------------------------------
# Global singleton — import this in application services
# ---------------------------------------------------------------------------

event_bus = EventBus()
