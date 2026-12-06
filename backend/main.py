from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.core.database import Base, engine, get_db
from backend.core.config import settings
from backend.models import AuditLog, NguoiDung, KyThi
from backend.routers import audit as audit_router
from backend.routers import auth as auth_router
from backend.routers import import_export as import_export_router
from backend.routers import master_data as master_data_router
from backend.routers import schedule as schedule_router

_STARTUP_INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_mon_hoc_ten_mon ON mon_hoc(ten_mon)",
    "CREATE INDEX IF NOT EXISTS idx_sinh_vien_ho_ten ON sinh_vien(ho_ten)",
    "CREATE INDEX IF NOT EXISTS idx_sinh_vien_lop ON sinh_vien(lop_sinh_hoat)",
    "CREATE INDEX IF NOT EXISTS idx_ky_thi_trang_thai ON ky_thi(trang_thai)",
    "CREATE INDEX IF NOT EXISTS idx_phong_thi_ten_phong ON phong_thi(ten_phong)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_action ON audit_log(action)",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine, tables=[AuditLog.__table__])
        with engine.begin() as conn:
            for stmt in _STARTUP_INDEX_STATEMENTS:
                conn.execute(text(stmt))
    except SQLAlchemyError:
        pass
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.1.0",
    lifespan=lifespan,
)

app.include_router(auth_router.router)
app.include_router(audit_router.router)
app.include_router(master_data_router.router)
app.include_router(import_export_router.router)
app.include_router(schedule_router.router)

@app.get("/api/v1/health")
def health_check(db: Session = Depends(get_db)):
    """Kiểm tra trạng thái dịch vụ FastAPI và kết nối tới container PostgreSQL."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {
        "status": "ok",
        "service": "fastapi",
        "database": "connected",
    }
