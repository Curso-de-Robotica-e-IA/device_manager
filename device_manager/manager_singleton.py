import logging
import threading
from typing import Any

from device_manager.manager import DeviceManager

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_instance: DeviceManager | None = None


def get_device_manager(*args: Any, **kwargs: Any) -> DeviceManager:
    """Return a cached shared DeviceManager instance."""
    global _instance  # noqa: PLW0603
    with _lock:
        if _instance is None:
            _instance = DeviceManager(*args, **kwargs)
        elif args or kwargs:
            logger.warning(
                'get_device_manager() already initialized; ignoring extra arguments.'
            )
        return _instance


def reset_device_manager() -> None:
    """Close and clear the cached shared DeviceManager instance."""
    global _instance  # noqa: PLW0603
    with _lock:
        if _instance is not None:
            _instance.close()
            _instance = None
