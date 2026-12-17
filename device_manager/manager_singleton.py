from typing import Any

from device_manager.manager import DeviceManager

_instance: DeviceManager | None = None


def get_device_manager(*args: Any, **kwargs: Any) -> DeviceManager:
    """Return a cached shared DeviceManager instance."""
    global _instance  # noqa: PLW0603
    if _instance is None:
        _instance = DeviceManager(*args, **kwargs)
    return _instance


def reset_device_manager() -> None:
    """Close and clear the cached shared DeviceManager instance."""
    global _instance  # noqa: PLW0603
    if _instance is not None:
        _instance.close()
        _instance = None
