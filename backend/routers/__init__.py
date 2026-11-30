"""FastAPI API routers grouped by domain."""

from backend.routers import auth, import_export, master_data

__all__ = ["auth", "import_export", "master_data"]
