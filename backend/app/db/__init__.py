"""Database metadata exports; importing this package creates no engine or connection."""

from app.models import Base

__all__ = ["Base"]
