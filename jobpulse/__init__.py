__all__ = ["Settings"]


def __getattr__(name: str):
    if name == "Settings":
        from .config import Settings

        return Settings
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
