"""Auth router: POST /api/v1/auth/login và GET /api/v1/auth/me (UC01)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import (
    UNAUTHORIZED_HEADERS,
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from backend.models import NguoiDung
from backend.schemas.auth import (
    ChangePasswordRequest,
    ChangePasswordResponse,
    LoginRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth (UC01)"])

INVALID_CREDENTIALS_MSG = "MSSV/Email hoặc mật khẩu không chính xác."
# Hash bcrypt cost 12 giả lập dùng khi user không tồn tại để cân bằng thời gian phản hồi (chống timing attack)
_DUMMY_BCRYPT_HASH = "$2b$12$000000000000000000000u6M0f2Q8nP5kS3xZ1vJ4wL7rT9yB2eG."


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Xác thực tài khoản bằng MSSV, Email hoặc tên đăng nhập (bcrypt) và phát hành JWT HS256."""
    identifier = payload.ten_dang_nhap.strip()
    identifier_lower = identifier.lower()
    user = (
        db.query(NguoiDung)
        .filter(
            or_(
                NguoiDung.ten_dang_nhap == identifier,
                func.lower(NguoiDung.mssv) == identifier_lower,
                func.lower(NguoiDung.email) == identifier_lower,
            )
        )
        .first()
    )
    if user is None:
        verify_password(payload.mat_khau, _DUMMY_BCRYPT_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS_MSG,
            headers=UNAUTHORIZED_HEADERS,
        )
    if not verify_password(payload.mat_khau, user.mat_khau_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS_MSG,
            headers=UNAUTHORIZED_HEADERS,
        )

    token = create_access_token(
        {
            "sub": user.ten_dang_nhap,
            "vai_tro": user.vai_tro,
            "mssv": user.mssv,
            "ho_ten": user.ho_ten,
        }
    )
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: NguoiDung = Depends(get_current_user)):
    """Trả về thông tin tài khoản hiện tại dựa trên Bearer JWT hợp lệ."""
    return UserOut.model_validate(current_user)


@router.post("/change-password", response_model=ChangePasswordResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: NguoiDung = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cho phép tài khoản đang đăng nhập (Admin hoặc Sinh viên) tự đổi mật khẩu."""
    if not verify_password(payload.mat_khau_hien_tai, current_user.mat_khau_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu hiện tại không chính xác.",
        )
    if payload.mat_khau_moi == payload.mat_khau_hien_tai:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải khác mật khẩu hiện tại.",
        )

    db_user = db.query(NguoiDung).filter(NguoiDung.id == current_user.id).first()
    if db_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy tài khoản.",
        )
    db_user.mat_khau_hash = get_password_hash(payload.mat_khau_moi)
    from backend.services.audit_service import record_audit_log

    record_audit_log(
        db,
        actor=current_user,
        action="PASSWORD_CHANGE",
        target_entity="nguoi_dung",
        target_id=db_user.id,
        summary=f"Tài khoản '{db_user.ten_dang_nhap}' đã tự đổi mật khẩu.",
    )
    db.commit()
    return ChangePasswordResponse(message="Đổi mật khẩu thành công.")