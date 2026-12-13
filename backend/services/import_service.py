"""Dịch vụ đọc và kiểm tra dữ liệu nhập hàng loạt từ CSV/Excel (UC07 - Ngày 8).

Phụ trách: TV2 (Backend: CSDL & Dữ liệu đầu vào)
Tham chiếu: docs/06. Security and authorization.md & docs/08. Implementation plan.md
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime
import io
import math
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Optional
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, LargeZipFile, ZipFile

from fastapi import UploadFile
import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
import python_multipart  # noqa: F401 - bảo đảm python-multipart sẵn sàng cho UploadFile
from sqlalchemy import func, tuple_
from sqlalchemy.orm import Session
from typing_extensions import Annotated

from backend.schemas.master_data import (
    KyThiCreate,
    MonHocCreate,
    PhongThiCreate,
    SinhVienCreate,
)

MAX_IMPORT_FILE_BYTES = 5 * 1024 * 1024  # 5 MB theo chuẩn OWASP A04 Upload Abuse
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # Chống ZIP bomb khi giải nén .xlsx
UPLOAD_READ_CHUNK_BYTES = 64 * 1024
MAX_IMPORT_ROWS = 50_000
ALLOWED_IMPORT_EXTENSIONS = (".csv", ".xlsx")
FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

ImportEntity = Literal["ky_thi", "mon_hoc", "sinh_vien", "phong_thi", "dang_ky_thi"]
ImportFormat = Literal["csv", "xlsx"]


@dataclass(frozen=True)
class FormulaCellResult:
    """Kết quả vô hiệu hóa Formula Injection cho một giá trị ô văn bản."""

    value: Optional[str]
    neutralized: bool


def neutralize_formula_cell(raw_value: Any) -> FormulaCellResult:
    """Vô hiệu hóa CSV/Excel Formula Injection cho chuỗi mở đầu bằng =, +, -, @, \\t, \\r.

    - Chống bypass qua khoảng trắng thường ('  =1+1') lẫn Unicode whitespace ('\\u00a0=1+1').
    - Thêm tiền tố dấu nháy đơn (') để Excel/Calc xử lý như chuỗi thuần.
    - Lũy đẳng (idempotent): chuỗi đã có dấu nháy đơn mở đầu không bị chèn lặp.
    """
    if raw_value is None:
        return FormulaCellResult(value=None, neutralized=False)

    text = str(raw_value)
    if "\x00" in text:
        raise ValueError("Chuỗi chứa ký tự NUL (\\x00) không hợp lệ.")

    trimmed = text.strip()
    if not trimmed:
        return FormulaCellResult(value="", neutralized=False)

    # Giữ nguyên \t và \r ở đầu sau khi bỏ space ASCII để bắt biến thể trốn tránh control-char
    leading_spaces_removed = text.lstrip(" ")
    if leading_spaces_removed.startswith(("\t", "\r")):
        return FormulaCellResult(
            value=f"'{leading_spaces_removed.rstrip(' ')}",
            neutralized=True,
        )

    # Kiểm tra lại phần đầu của chuỗi đã trim mọi khoảng trắng Unicode (vd: \xa0, \n, \u2003)
    if trimmed.startswith(FORMULA_INJECTION_PREFIXES):
        return FormulaCellResult(value=f"'{trimmed}", neutralized=True)

    return FormulaCellResult(value=trimmed, neutralized=False)


def sanitize_export_cell(raw_value: Any) -> str:
    """Chuẩn hóa an toàn một ô dữ liệu trước khi xuất CSV/Excel (chống Formula Injection)."""
    if raw_value is None:
        return ""
    if isinstance(raw_value, str):
        return neutralize_formula_cell(raw_value).value or ""
    if isinstance(raw_value, (datetime, date)):
        return raw_value.isoformat()
    return str(raw_value)


def sanitize_export_row(row: Iterable[Any]) -> list[str]:
    """Vô hiệu hóa Formula Injection trên toàn bộ các ô của một dòng export CSV/Excel."""
    return [sanitize_export_cell(cell) for cell in row]


class DangKyThiImportRow(BaseModel):
    """Schema kiểm tra từng dòng import Đăng ký thi theo khóa nghiệp vụ."""

    model_config = ConfigDict(extra="forbid")

    ma_ky_thi: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    ma_mon: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    mssv: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


@dataclass(frozen=True)
class EntityImportSpec:
    """Định nghĩa cấu trúc cột, schema Pydantic và khóa duy nhất trong tệp cho từng thực thể."""

    entity: ImportEntity
    label: str
    schema: type[BaseModel]
    allowed_headers: tuple[str, ...]
    required_headers: tuple[str, ...]
    string_fields: frozenset[str] = frozenset()
    int_fields: frozenset[str] = frozenset()
    defaulted_int_fields: frozenset[str] = frozenset()
    date_fields: frozenset[str] = frozenset()
    bool_fields: frozenset[str] = frozenset()
    unique_key_fn: Optional[Callable[[BaseModel], tuple[Any, ...]]] = None


def _entity_specs() -> dict[ImportEntity, EntityImportSpec]:
    """Khởi tạo bảng đặc tả cột cho 5 thực thể hỗ trợ import."""
    return {
        "ky_thi": EntityImportSpec(
            entity="ky_thi",
            label="Kỳ thi",
            schema=KyThiCreate,
            allowed_headers=(
                "ma_ky_thi",
                "ten_ky_thi",
                "ngay_bat_dau",
                "ngay_ket_thuc",
                "so_ca_moi_ngay",
                "trang_thai",
            ),
            required_headers=("ma_ky_thi", "ten_ky_thi", "ngay_bat_dau", "ngay_ket_thuc"),
            string_fields=frozenset({"ma_ky_thi", "ten_ky_thi", "trang_thai"}),
            int_fields=frozenset({"so_ca_moi_ngay"}),
            defaulted_int_fields=frozenset({"so_ca_moi_ngay"}),
            date_fields=frozenset({"ngay_bat_dau", "ngay_ket_thuc"}),
            unique_key_fn=lambda r: (r.ma_ky_thi,),
        ),
        "mon_hoc": EntityImportSpec(
            entity="mon_hoc",
            label="Môn học",
            schema=MonHocCreate,
            allowed_headers=("ma_mon", "ten_mon", "thoi_luong_phut", "so_tin_chi"),
            required_headers=("ma_mon", "ten_mon"),
            string_fields=frozenset({"ma_mon", "ten_mon"}),
            int_fields=frozenset({"thoi_luong_phut", "so_tin_chi"}),
            defaulted_int_fields=frozenset({"thoi_luong_phut", "so_tin_chi"}),
            unique_key_fn=lambda r: (r.ma_mon,),
        ),
        "sinh_vien": EntityImportSpec(
            entity="sinh_vien",
            label="Sinh viên",
            schema=SinhVienCreate,
            allowed_headers=("mssv", "ho_ten", "email", "lop_sinh_hoat"),
            required_headers=("mssv", "ho_ten"),
            string_fields=frozenset({"mssv", "ho_ten", "email", "lop_sinh_hoat"}),
            unique_key_fn=lambda r: (r.mssv,),
        ),
        "phong_thi": EntityImportSpec(
            entity="phong_thi",
            label="Phòng thi",
            schema=PhongThiCreate,
            allowed_headers=("ma_phong", "ten_phong", "suc_chua", "toa_nha", "dang_su_dung"),
            required_headers=("ma_phong", "ten_phong", "suc_chua"),
            string_fields=frozenset({"ma_phong", "ten_phong", "toa_nha"}),
            int_fields=frozenset({"suc_chua"}),
            bool_fields=frozenset({"dang_su_dung"}),
            unique_key_fn=lambda r: (r.ma_phong,),
        ),
        "dang_ky_thi": EntityImportSpec(
            entity="dang_ky_thi",
            label="Đăng ký thi",
            schema=DangKyThiImportRow,
            allowed_headers=("ma_ky_thi", "ma_mon", "mssv"),
            required_headers=("ma_ky_thi", "ma_mon", "mssv"),
            string_fields=frozenset({"ma_ky_thi", "ma_mon", "mssv"}),
            unique_key_fn=lambda r: (r.ma_ky_thi, r.ma_mon, r.mssv),
        ),
    }


ENTITY_IMPORT_SPECS: dict[ImportEntity, EntityImportSpec] = _entity_specs()


@dataclass(frozen=True)
class ImportRowError:
    """Mô tả lỗi kiểm tra dữ liệu tại một dòng cụ thể trong tệp."""

    row_number: int
    messages: list[str]

    def format_message(self) -> str:
        return f"Dòng {self.row_number}: {'; '.join(self.messages)}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "row": self.row_number,
            "errors": list(self.messages),
            "message": self.format_message(),
        }


class ImportValidationError(ValueError):
    """Ngoại lệ khi tệp import sai định dạng, vượt dung lượng, sai cột hoặc chứa dòng lỗi."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        row_errors: Optional[list[ImportRowError]] = None,
    ) -> None:
        super().__init__(message)
        self.detail = message
        self.status_code = status_code
        self.row_errors = list(row_errors or [])

    def to_detail_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"message": self.detail}
        if self.row_errors:
            payload["errors"] = [err.to_dict() for err in self.row_errors]
        return payload


@dataclass
class ImportParseResult:
    """Kết quả đọc và validate từng dòng dữ liệu CSV/Excel."""

    entity: ImportEntity
    file_format: ImportFormat
    filename: str
    headers: list[str]
    total_rows: int
    records: list[BaseModel] = field(default_factory=list)
    row_numbers: list[int] = field(default_factory=list)
    errors: list[ImportRowError] = field(default_factory=list)
    neutralized_count: int = 0

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0

    @property
    def valid_count(self) -> int:
        return len(self.records)

    @property
    def error_count(self) -> int:
        return len(self.errors)

    def raise_for_errors(self) -> None:
        """Ném ImportValidationError (HTTP 422) nếu tồn tại ít nhất một dòng dữ liệu lỗi."""
        if self.errors:
            preview = " | ".join(err.format_message() for err in self.errors[:5])
            suffix = f" (và {len(self.errors) - 5} dòng lỗi khác)" if len(self.errors) > 5 else ""
            raise ImportValidationError(
                f"Dữ liệu {ENTITY_IMPORT_SPECS[self.entity].label} có {len(self.errors)} dòng không hợp lệ: {preview}{suffix}",
                status_code=422,
                row_errors=self.errors,
            )

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "file_format": self.file_format,
            "filename": self.filename,
            "headers": list(self.headers),
            "total_rows": self.total_rows,
            "valid_count": self.valid_count,
            "error_count": self.error_count,
            "neutralized_count": self.neutralized_count,
            "is_valid": self.is_valid,
            "errors": [err.to_dict() for err in self.errors],
        }


@dataclass(frozen=True)
class ImportCommitResult:
    """Kết quả ghi toàn lô dữ liệu hợp lệ vào PostgreSQL trong giao dịch ACID."""

    entity: ImportEntity
    file_format: ImportFormat
    filename: str
    total_rows: int
    imported_count: int
    neutralized_count: int = 0
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "file_format": self.file_format,
            "filename": self.filename,
            "total_rows": self.total_rows,
            "imported_count": self.imported_count,
            "neutralized_count": self.neutralized_count,
            "message": self.message,
        }


def get_entity_spec(entity: str) -> EntityImportSpec:
    """Lấy đặc tả import theo tên thực thể; báo lỗi rõ ràng nếu thực thể không được hỗ trợ."""
    normalized = (entity or "").strip().lower()
    if normalized not in ENTITY_IMPORT_SPECS:
        supported = ", ".join(ENTITY_IMPORT_SPECS.keys())
        raise ImportValidationError(
            f"Thực thể '{entity}' không được hỗ trợ import. Hợp lệ: {supported}.",
            status_code=400,
        )
    return ENTITY_IMPORT_SPECS[normalized]  # type: ignore[index]


def detect_import_format(filename: Optional[str]) -> ImportFormat:
    """Kiểm tra phần mở rộng tệp upload theo allowlist .csv / .xlsx."""
    clean_name = (filename or "").strip()
    if not clean_name:
        raise ImportValidationError("Thiếu tên tệp upload.", status_code=400)

    suffix = Path(clean_name).suffix.lower()
    if suffix not in ALLOWED_IMPORT_EXTENSIONS:
        raise ImportValidationError(
            f"Chỉ hỗ trợ định dạng tệp {', '.join(ALLOWED_IMPORT_EXTENSIONS)} (đã nhận '{suffix or 'không có phần mở rộng'}').",
            status_code=400,
        )
    return "csv" if suffix == ".csv" else "xlsx"


def validate_file_size(content: bytes) -> None:
    """Chặn tệp rỗng hoặc vượt ngưỡng 5 MB."""
    if not content:
        raise ImportValidationError("Tệp tải lên đang rỗng.", status_code=400)
    if len(content) > MAX_IMPORT_FILE_BYTES:
        raise ImportValidationError(
            f"Dung lượng tệp vượt quá giới hạn tối đa {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB.",
            status_code=413,
        )


def _is_blank_cell(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def _is_blank_row(row: Iterable[Any]) -> bool:
    return all(_is_blank_cell(cell) for cell in row)


def _read_csv_rows(content: bytes) -> list[list[Any]]:
    """Đọc toàn bộ dòng từ bytes CSV (hỗ trợ UTF-8 BOM từ Excel)."""
    if b"\x00" in content:
        raise ImportValidationError(
            "Tệp CSV chứa ký tự NUL (\\x00) không hợp lệ.",
            status_code=400,
        )

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportValidationError(
            "Tệp CSV phải được mã hóa chuẩn UTF-8 (hoặc UTF-8 BOM).",
            status_code=400,
        ) from exc

    reader = csv.reader(io.StringIO(text, newline=""))
    rows: list[list[Any]] = []
    try:
        for index, row in enumerate(reader, start=1):
            if index > MAX_IMPORT_ROWS + 1:
                raise ImportValidationError(
                    f"Số dòng dữ liệu vượt quá giới hạn cho phép ({MAX_IMPORT_ROWS} dòng).",
                    status_code=400,
                )
            rows.append(row)
    except csv.Error as exc:
        raise ImportValidationError(
            "Tệp CSV không hợp lệ hoặc sai cấu trúc dấu ngoặc kép.",
            status_code=400,
        ) from exc
    return rows


def _validate_xlsx_zip_safety(content: bytes) -> None:
    """Chặn ZIP bomb trong tệp .xlsx trước khi giải nén XML qua openpyxl."""
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            total_uncompressed = 0
            for info in archive.infolist():
                total_uncompressed += max(0, info.file_size)
                if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise ImportValidationError(
                        "Tệp Excel (.xlsx) có dung lượng giải nén vượt quá giới hạn an toàn.",
                        status_code=413,
                    )
    except ImportValidationError:
        raise
    except (BadZipFile, LargeZipFile, OSError, ValueError) as exc:
        raise ImportValidationError(
            "Tệp Excel (.xlsx) không hợp lệ hoặc bị hỏng cấu trúc.",
            status_code=400,
        ) from exc


def _read_xlsx_rows(content: bytes) -> list[list[Any]]:
    """Đọc sheet đầu tiên từ tệp .xlsx và khôi phục công thức chưa cache (data_only fallback)."""
    _validate_xlsx_zip_safety(content)

    workbook = None
    raw_workbook = None
    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(content),
            read_only=True,
            data_only=True,
        )
        sheet = workbook.active
        if sheet is None:
            raise ImportValidationError("Tệp Excel không có trang tính (worksheet) nào.", status_code=400)

        rows: list[list[Any]] = []
        has_none = False
        for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            if index > MAX_IMPORT_ROWS + 1:
                raise ImportValidationError(
                    f"Số dòng dữ liệu vượt quá giới hạn cho phép ({MAX_IMPORT_ROWS} dòng).",
                    status_code=400,
                )
            row_list = list(row)
            if not has_none and any(cell is None for cell in row_list):
                has_none = True
            rows.append(row_list)

        # Ô công thức mới tạo chưa có cache (<v>) bị data_only=True đọc thành None:
        # mở fallback data_only=False để bắt chuỗi "=..." phục vụ chống Formula Injection.
        if rows:
            raw_workbook = openpyxl.load_workbook(
                io.BytesIO(content),
                read_only=True,
                data_only=False,
            )
            raw_sheet = raw_workbook.active
            if raw_sheet is not None:
                for row_idx, raw_row in enumerate(
                    raw_sheet.iter_rows(max_row=len(rows), values_only=True)
                ):
                    target_row = rows[row_idx]
                    for col_idx, raw_val in enumerate(raw_row):
                        if isinstance(raw_val, str) and raw_val.lstrip().startswith("="):
                            if col_idx >= len(target_row):
                                target_row.extend([None] * (col_idx + 1 - len(target_row)))
                            if target_row[col_idx] is None or has_none:
                                if target_row[col_idx] is None:
                                    target_row[col_idx] = raw_val
        return rows
    except ImportValidationError:
        raise
    except (
        InvalidFileException,
        BadZipFile,
        LargeZipFile,
        ET.ParseError,
        SyntaxError,
        KeyError,
        ValueError,
        OSError,
    ) as exc:
        raise ImportValidationError(
            "Tệp Excel (.xlsx) không hợp lệ hoặc bị hỏng cấu trúc.",
            status_code=400,
        ) from exc
    finally:
        if raw_workbook is not None:
            raw_workbook.close()
        if workbook is not None:
            workbook.close()


def _extract_and_validate_headers(raw_header_row: list[Any], spec: EntityImportSpec) -> list[str]:
    """Chuẩn hóa và kiểm tra cấu trúc cột tiêu đề ở dòng 1."""
    trimmed = list(raw_header_row)
    while trimmed and _is_blank_cell(trimmed[-1]):
        trimmed.pop()

    if not trimmed:
        raise ImportValidationError("Thiếu dòng tiêu đề cột ở dòng 1.", status_code=400)

    normalized_headers: list[str] = []
    seen: set[str] = set()
    duplicates: list[str] = []

    for col_idx, raw_cell in enumerate(trimmed, start=1):
        if _is_blank_cell(raw_cell):
            raise ImportValidationError(
                f"Tên cột tiêu đề ở vị trí thứ {col_idx} đang bị trống.",
                status_code=400,
            )
        col_name = str(raw_cell).strip().lower()
        if col_name in seen and col_name not in duplicates:
            duplicates.append(col_name)
        seen.add(col_name)
        normalized_headers.append(col_name)

    if duplicates:
        raise ImportValidationError(
            f"Cột tiêu đề bị trùng lặp: {', '.join(duplicates)}.",
            status_code=400,
        )

    allowed_set = set(spec.allowed_headers)
    unknown = [col for col in normalized_headers if col not in allowed_set]
    if unknown:
        raise ImportValidationError(
            f"Cột không hợp lệ cho {spec.label}: {', '.join(unknown)}. Các cột cho phép: {', '.join(spec.allowed_headers)}.",
            status_code=400,
        )

    missing = [req for req in spec.required_headers if req not in seen]
    if missing:
        raise ImportValidationError(
            f"Thiếu cột bắt buộc cho {spec.label}: {', '.join(missing)}.",
            status_code=400,
        )

    return normalized_headers


def _coerce_string_cell(raw_value: Any) -> tuple[Any, bool]:
    """Chuẩn hóa ô văn bản (gồm cả số từ Excel) và vô hiệu hóa Formula Injection."""
    if raw_value is None:
        return None, False
    if isinstance(raw_value, bool):
        return raw_value, False  # Để Pydantic từ chối boolean truyền nhầm vào trường chuỗi
    if isinstance(raw_value, int):
        return str(raw_value), False
    if isinstance(raw_value, float):
        if not math.isfinite(raw_value):
            raise ValueError("Giá trị số không hữu hạn (NaN/Infinity) không hợp lệ.")
        return (str(int(raw_value)) if raw_value.is_integer() else str(raw_value)), False
    if isinstance(raw_value, str):
        res = neutralize_formula_cell(raw_value)
        return res.value, res.neutralized
    return raw_value, False


def _coerce_int_cell(raw_value: Any) -> Any:
    """Chuẩn hóa ô số nguyên: giữ nguyên bool/số lẻ để Pydantic bắt lỗi chính xác."""
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        return raw_value
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float):
        if not math.isfinite(raw_value):
            raise ValueError("Giá trị số nguyên không hữu hạn (NaN/Infinity) không hợp lệ.")
        return int(raw_value) if raw_value.is_integer() else raw_value
    if isinstance(raw_value, str):
        if "\x00" in raw_value:
            raise ValueError("Chuỗi số chứa ký tự NUL (\\x00) không hợp lệ.")
        stripped = raw_value.strip()
        if stripped == "":
            return None
        return stripped
    return raw_value


def _coerce_date_cell(raw_value: Any) -> Any:
    """Chuẩn hóa ô ngày: nhận đối tượng date/datetime từ Excel hoặc chuỗi ISO YYYY-MM-DD."""
    if isinstance(raw_value, datetime):
        return raw_value.date()
    if isinstance(raw_value, date):
        return raw_value
    if isinstance(raw_value, bool):
        return raw_value
    if isinstance(raw_value, (int, float)):
        raise ValueError("Ngày phải ở định dạng YYYY-MM-DD hoặc ô ngày Excel hợp lệ.")
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return None
        try:
            return date.fromisoformat(stripped)
        except ValueError as exc:
            raise ValueError("Ngày phải theo đúng định dạng YYYY-MM-DD.") from exc
    return raw_value


def _coerce_bool_cell(raw_value: Any) -> Any:
    """Chuẩn hóa ô boolean: true/false/1/0 hoặc để None nếu rỗng."""
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        return raw_value
    if isinstance(raw_value, int):
        if raw_value in (0, 1):
            return bool(raw_value)
        return raw_value
    if isinstance(raw_value, float):
        if raw_value in (0.0, 1.0):
            return bool(int(raw_value))
        return raw_value
    if isinstance(raw_value, str):
        lowered = raw_value.strip().lower()
        if lowered == "":
            return None
        if lowered in ("true", "1", "yes"):
            return True
        if lowered in ("false", "0", "no"):
            return False
        return raw_value.strip()
    return raw_value


def _build_row_payload(
    headers: list[str],
    raw_row: list[Any],
    spec: EntityImportSpec,
) -> tuple[dict[str, Any], list[str], int]:
    """Ánh xạ một dòng thô thành dict theo header, chống Formula Injection và gom lỗi tiền xử lý."""
    payload: dict[str, Any] = {}
    pre_errors: list[str] = []
    neutralized_in_row = 0

    if len(raw_row) > len(headers) and any(not _is_blank_cell(cell) for cell in raw_row[len(headers) :]):
        pre_errors.append(
            f"Có dữ liệu dư thừa ngoài {len(headers)} cột tiêu đề đã khai báo."
        )

    for col_idx, field_name in enumerate(headers):
        raw_val = raw_row[col_idx] if col_idx < len(raw_row) else None

        if field_name in spec.date_fields:
            try:
                coerced = _coerce_date_cell(raw_val)
            except ValueError as exc:
                pre_errors.append(f"{field_name}: {exc}")
                continue
            payload[field_name] = coerced
        elif field_name in spec.int_fields:
            try:
                coerced = _coerce_int_cell(raw_val)
            except ValueError as exc:
                pre_errors.append(f"{field_name}: {exc}")
                continue
            if coerced is None and field_name in spec.defaulted_int_fields:
                continue  # Dùng giá trị mặc định khai báo trên Pydantic schema
            payload[field_name] = coerced
        elif field_name in spec.bool_fields:
            coerced = _coerce_bool_cell(raw_val)
            if coerced is None and field_name == "dang_su_dung":
                continue  # Mặc định True khi bỏ trống trong CSV/Excel
            payload[field_name] = coerced
        elif field_name in spec.string_fields:
            # Không để tiền tố nháy đơn (') làm chuỗi sai kiểu "@evil.com" vượt qua EMAIL_REGEX
            if field_name == "email" and isinstance(raw_val, str) and raw_val.strip().startswith("@"):
                pre_errors.append("email: Định dạng email không hợp lệ.")
                continue
            try:
                coerced, was_neutralized = _coerce_string_cell(raw_val)
            except ValueError as exc:
                pre_errors.append(f"{field_name}: {exc}")
                continue
            if was_neutralized:
                neutralized_in_row += 1
            # Khi ô string bị bỏ trống nhưng đây là trường tùy chọn (vd: trang_thai mặc định)
            if field_name == "trang_thai" and (coerced is None or coerced == ""):
                continue
            payload[field_name] = coerced
        else:
            payload[field_name] = raw_val

    return payload, pre_errors, neutralized_in_row


def _format_pydantic_error(exc: ValidationError) -> list[str]:
    """Chuyển danh sách lỗi Pydantic ValidationError thành thông báo gọn, rõ tên trường."""
    messages: list[str] = []
    for err in exc.errors():
        loc_parts = [str(part) for part in err.get("loc", ()) if part != "__root__"]
        field_prefix = f"{'.'.join(loc_parts)}: " if loc_parts else ""
        msg = err.get("msg", "Dữ liệu không hợp lệ")
        messages.append(f"{field_prefix}{msg}")
    return messages


def parse_import_bytes(
    entity: str,
    content: bytes,
    filename: str,
    *,
    raise_on_row_errors: bool = False,
) -> ImportParseResult:
    """Đọc bytes CSV/Excel, kiểm tra cấu trúc cột và validate từng dòng bằng Pydantic v2.

    Tham số:
        entity: Tên thực thể ('ky_thi', 'mon_hoc', 'sinh_vien', 'phong_thi', 'dang_ky_thi').
        content: Nội dung nhị phân của tệp đã tải lên.
        filename: Tên tệp gốc dùng để xác định định dạng .csv / .xlsx.
        raise_on_row_errors: Nếu True, tự động ném ImportValidationError (422) khi có dòng lỗi.
    """
    spec = get_entity_spec(entity)
    file_format = detect_import_format(filename)
    validate_file_size(content)

    raw_rows = _read_csv_rows(content) if file_format == "csv" else _read_xlsx_rows(content)
    if not raw_rows:
        raise ImportValidationError("Tệp không có nội dung dòng tiêu đề.", status_code=400)

    headers = _extract_and_validate_headers(raw_rows[0], spec)

    records: list[BaseModel] = []
    row_numbers: list[int] = []
    row_errors: list[ImportRowError] = []
    seen_keys: dict[tuple[Any, ...], int] = {}
    seen_emails: dict[str, int] = {}
    total_data_rows = 0
    total_neutralized = 0

    for row_number, raw_row in enumerate(raw_rows[1:], start=2):
        if _is_blank_row(raw_row):
            continue
        total_data_rows += 1

        payload, pre_errors, row_neutralized = _build_row_payload(headers, raw_row, spec)
        messages: list[str] = list(pre_errors)

        model_obj: Optional[BaseModel] = None
        if not pre_errors:
            try:
                model_obj = spec.schema.model_validate(payload)
            except ValidationError as exc:
                messages.extend(_format_pydantic_error(exc))

        natural_key: Optional[tuple[Any, ...]] = None
        if model_obj is not None and spec.unique_key_fn is not None:
            natural_key = spec.unique_key_fn(model_obj)
            if natural_key in seen_keys:
                first_row = seen_keys[natural_key]
                key_display = ", ".join(str(item) for item in natural_key)
                messages.append(
                    f"Trùng khóa nghiệp vụ ({key_display}) đã xuất hiện ở dòng {first_row}."
                )

        normalized_email: Optional[str] = None
        if model_obj is not None and isinstance(model_obj, SinhVienCreate) and model_obj.email:
            normalized_email = model_obj.email.lower()
            if normalized_email in seen_emails:
                first_row = seen_emails[normalized_email]
                messages.append(
                    f"Trùng email ({model_obj.email}) đã xuất hiện ở dòng {first_row}."
                )

        if messages:
            row_errors.append(ImportRowError(row_number=row_number, messages=messages))
        elif model_obj is not None:
            if natural_key is not None:
                seen_keys[natural_key] = row_number
            if normalized_email is not None:
                seen_emails[normalized_email] = row_number
            records.append(model_obj)
            row_numbers.append(row_number)
            total_neutralized += row_neutralized

    if total_data_rows == 0:
        raise ImportValidationError(
            "Tệp chỉ có dòng tiêu đề, không chứa dòng dữ liệu nào.",
            status_code=400,
        )

    result = ImportParseResult(
        entity=spec.entity,
        file_format=file_format,
        filename=filename,
        headers=headers,
        total_rows=total_data_rows,
        records=records,
        row_numbers=row_numbers,
        errors=row_errors,
        neutralized_count=total_neutralized,
    )
    if raise_on_row_errors:
        result.raise_for_errors()
    return result


async def read_upload_file_bounded(
    upload_file: UploadFile,
    *,
    max_bytes: int = MAX_IMPORT_FILE_BYTES,
) -> tuple[str, bytes]:
    """Đọc UploadFile (qua python-multipart) theo từng chunk để chặn sớm tệp quá dung lượng."""
    filename = (upload_file.filename or "").strip()
    detect_import_format(filename)

    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await upload_file.read(UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            limit_label = (
                f"{max_bytes // (1024 * 1024)} MB"
                if max_bytes >= 1024 * 1024 and max_bytes % (1024 * 1024) == 0
                else f"{max_bytes} bytes"
            )
            raise ImportValidationError(
                f"Dung lượng tệp vượt quá giới hạn tối đa {limit_label}.",
                status_code=413,
            )
        chunks.append(chunk)

    content = b"".join(chunks)
    validate_file_size(content)
    return filename, content


async def parse_upload_file(
    entity: str,
    upload_file: UploadFile,
    *,
    raise_on_row_errors: bool = False,
) -> ImportParseResult:
    """Đọc và kiểm tra tệp FastAPI UploadFile (multipart/form-data) cho UC07."""
    # Kiểm tra thực thể trước khi đọc luồng file lớn
    get_entity_spec(entity)
    filename, content = await read_upload_file_bounded(upload_file)
    return parse_import_bytes(
        entity=entity,
        content=content,
        filename=filename,
        raise_on_row_errors=raise_on_row_errors,
    )


def _get_master_db_model_map() -> dict[ImportEntity, tuple[type[Any], str, str]]:
    """Trả về ánh xạ thực thể -> (ORM Model, tên cột mã nghiệp vụ, nhãn hiển thị)."""
    from backend.models.models import KyThi, MonHoc, PhongThi, SinhVien

    return {
        "ky_thi": (KyThi, "ma_ky_thi", "Mã kỳ thi"),
        "mon_hoc": (MonHoc, "ma_mon", "Mã môn"),
        "sinh_vien": (SinhVien, "mssv", "MSSV"),
        "phong_thi": (PhongThi, "ma_phong", "Mã phòng"),
    }


def _build_master_orm_rows(
    db: Session,
    parse_result: ImportParseResult,
    row_numbers: list[int],
) -> list[Any]:
    """Kiểm tra trùng khóa nghiệp vụ trong DB và dựng danh sách ORM cho 4 danh mục chính."""
    model_cls, key_attr, key_label = _get_master_db_model_map()[parse_result.entity]
    key_col = getattr(model_cls, key_attr)
    incoming_keys = [getattr(record, key_attr) for record in parse_result.records]

    existing_keys = {
        row[0] for row in db.query(key_col).filter(key_col.in_(incoming_keys)).all()
    }
    if existing_keys:
        conflict_errors = [
            ImportRowError(
                row_number=row_num,
                messages=[f"{key_label} '{getattr(record, key_attr)}' đã tồn tại trong CSDL."],
            )
            for row_num, record in zip(row_numbers, parse_result.records)
            if getattr(record, key_attr) in existing_keys
        ]
        preview = " | ".join(err.format_message() for err in conflict_errors[:5])
        raise ImportValidationError(
            f"Phát hiện {len(conflict_errors)} dòng trùng dữ liệu đã tồn tại trong CSDL (đã rollback toàn bộ): {preview}",
            status_code=409,
            row_errors=conflict_errors,
        )

    if parse_result.entity == "sinh_vien":
        incoming_emails = [
            rec.email.lower()
            for rec in parse_result.records
            if getattr(rec, "email", None)
        ]
        if incoming_emails:
            existing_emails = {
                row[0]
                for row in db.query(func.lower(model_cls.email))
                .filter(func.lower(model_cls.email).in_(incoming_emails))
                .all()
                if row[0]
            }
            if existing_emails:
                email_conflicts = [
                    ImportRowError(
                        row_number=row_num,
                        messages=[f"Email '{record.email}' đã tồn tại trong CSDL."],
                    )
                    for row_num, record in zip(row_numbers, parse_result.records)
                    if getattr(record, "email", None)
                    and record.email.lower() in existing_emails
                ]
                preview = " | ".join(err.format_message() for err in email_conflicts[:5])
                raise ImportValidationError(
                    f"Phát hiện {len(email_conflicts)} dòng trùng email đã tồn tại trong CSDL (đã rollback toàn bộ): {preview}",
                    status_code=409,
                    row_errors=email_conflicts,
                )

    valid_cols = set(model_cls.__table__.columns.keys())
    return [
        model_cls(**{k: v for k, v in record.model_dump().items() if k in valid_cols})
        for record in parse_result.records
    ]


def _build_registration_orm_rows(
    db: Session,
    parse_result: ImportParseResult,
    row_numbers: list[int],
) -> list[Any]:
    """Ánh xạ hàng loạt (ma_ky_thi, ma_mon, mssv) -> ID và chống trùng cặp đăng ký."""
    from backend.models.models import DangKyThi, KyThi, MonHoc, SinhVien

    exam_codes = {rec.ma_ky_thi for rec in parse_result.records}
    course_codes = {rec.ma_mon for rec in parse_result.records}
    student_codes = {rec.mssv for rec in parse_result.records}

    exam_id_by_code = dict(
        db.query(KyThi.ma_ky_thi, KyThi.id).filter(KyThi.ma_ky_thi.in_(exam_codes)).all()
    )
    course_id_by_code = dict(
        db.query(MonHoc.ma_mon, MonHoc.id).filter(MonHoc.ma_mon.in_(course_codes)).all()
    )
    student_id_by_mssv = dict(
        db.query(SinhVien.mssv, SinhVien.id).filter(SinhVien.mssv.in_(student_codes)).all()
    )

    missing_fk_errors: list[ImportRowError] = []
    resolved_rows: list[tuple[int, Any, int, int, int]] = []

    for row_num, rec in zip(row_numbers, parse_result.records):
        ky_thi_id = exam_id_by_code.get(rec.ma_ky_thi)
        mon_hoc_id = course_id_by_code.get(rec.ma_mon)
        sinh_vien_id = student_id_by_mssv.get(rec.mssv)

        row_missing: list[str] = []
        if ky_thi_id is None:
            row_missing.append(f"Không tìm thấy kỳ thi '{rec.ma_ky_thi}'")
        if mon_hoc_id is None:
            row_missing.append(f"Không tìm thấy môn học '{rec.ma_mon}'")
        if sinh_vien_id is None:
            row_missing.append(f"Không tìm thấy sinh viên '{rec.mssv}'")

        if row_missing:
            missing_fk_errors.append(ImportRowError(row_number=row_num, messages=row_missing))
        else:
            resolved_rows.append((row_num, rec, ky_thi_id, sinh_vien_id, mon_hoc_id))

    if missing_fk_errors:
        preview = " | ".join(err.format_message() for err in missing_fk_errors[:5])
        raise ImportValidationError(
            f"Có {len(missing_fk_errors)} dòng tham chiếu mã không tồn tại trong CSDL (đã rollback toàn bộ): {preview}",
            status_code=422,
            row_errors=missing_fk_errors,
        )

    incoming_triples = [(eid, sid, cid) for _, _, eid, sid, cid in resolved_rows]
    existing_triples = set(
        db.query(
            DangKyThi.ky_thi_id,
            DangKyThi.sinh_vien_id,
            DangKyThi.mon_hoc_id,
        )
        .filter(
            tuple_(
                DangKyThi.ky_thi_id,
                DangKyThi.sinh_vien_id,
                DangKyThi.mon_hoc_id,
            ).in_(incoming_triples)
        )
        .all()
    )

    if existing_triples:
        conflict_errors = [
            ImportRowError(
                row_number=row_num,
                messages=[
                    f"Sinh viên '{rec.mssv}' đã đăng ký môn '{rec.ma_mon}' trong kỳ thi '{rec.ma_ky_thi}'."
                ],
            )
            for row_num, rec, eid, sid, cid in resolved_rows
            if (eid, sid, cid) in existing_triples
        ]
        preview = " | ".join(err.format_message() for err in conflict_errors[:5])
        raise ImportValidationError(
            f"Phát hiện {len(conflict_errors)} đăng ký thi đã tồn tại trong CSDL (đã rollback toàn bộ): {preview}",
            status_code=409,
            row_errors=conflict_errors,
        )

    return [
        DangKyThi(ky_thi_id=eid, sinh_vien_id=sid, mon_hoc_id=cid)
        for _, _, eid, sid, cid in resolved_rows
    ]


def persist_import_result(
    db: Session,
    parse_result: ImportParseResult,
) -> ImportCommitResult:
    """Nạp toàn bộ bản ghi đã validate vào Session hiện tại (chạy trong transactional_scope).

    Thực hiện `db.flush()` trước khi thoát hàm để bắt sớm lỗi ràng buộc CSDL và kích hoạt rollback
    toàn lô nếu có bất kỳ bản ghi nào xung đột hoặc vi phạm khóa ngoại.
    """
    parse_result.raise_for_errors()
    if not parse_result.records:
        raise ImportValidationError(
            "Không có bản ghi hợp lệ nào để nạp vào CSDL.",
            status_code=400,
        )

    row_numbers = parse_result.row_numbers or list(range(2, 2 + len(parse_result.records)))
    if parse_result.entity == "dang_ky_thi":
        orm_objects = _build_registration_orm_rows(db, parse_result, row_numbers)
    else:
        orm_objects = _build_master_orm_rows(db, parse_result, row_numbers)

    db.add_all(orm_objects)
    db.flush()

    spec = ENTITY_IMPORT_SPECS[parse_result.entity]
    return ImportCommitResult(
        entity=parse_result.entity,
        file_format=parse_result.file_format,
        filename=parse_result.filename,
        total_rows=parse_result.total_rows,
        imported_count=len(orm_objects),
        neutralized_count=parse_result.neutralized_count,
        message=f"Đã import thành công {len(orm_objects)} bản ghi {spec.label}.",
    )


def fetch_export_rows(
    db: Session,
    entity: str,
    *,
    ky_thi_id: Optional[int] = None,
) -> tuple[list[str], list[list[str]]]:
    """Truy vấn dữ liệu danh mục / đăng ký thi theo đúng thứ tự cột chuẩn và chống Formula Injection."""
    from backend.models.models import DangKyThi, KyThi, MonHoc, PhongThi, SinhVien

    spec = get_entity_spec(entity)
    headers = list(spec.allowed_headers)

    if spec.entity == "ky_thi":
        items = db.query(KyThi).order_by(KyThi.id.asc()).all()
        raw_rows = [
            [
                item.ma_ky_thi,
                item.ten_ky_thi,
                item.ngay_bat_dau,
                item.ngay_ket_thuc,
                item.so_ca_moi_ngay,
                item.trang_thai,
            ]
            for item in items
        ]
    elif spec.entity == "mon_hoc":
        items = db.query(MonHoc).order_by(MonHoc.ma_mon.asc(), MonHoc.id.asc()).all()
        raw_rows = [
            [item.ma_mon, item.ten_mon, item.thoi_luong_phut, item.so_tin_chi]
            for item in items
        ]
    elif spec.entity == "sinh_vien":
        items = db.query(SinhVien).order_by(SinhVien.mssv.asc(), SinhVien.id.asc()).all()
        raw_rows = [
            [item.mssv, item.ho_ten, item.email, item.lop_sinh_hoat]
            for item in items
        ]
    elif spec.entity == "phong_thi":
        items = db.query(PhongThi).order_by(PhongThi.ma_phong.asc(), PhongThi.id.asc()).all()
        raw_rows = [
            [
                item.ma_phong,
                item.ten_phong,
                item.suc_chua,
                item.toa_nha,
                "true" if item.dang_su_dung else "false",
            ]
            for item in items
        ]
    else:
        query = (
            db.query(KyThi.ma_ky_thi, MonHoc.ma_mon, SinhVien.mssv)
            .join(DangKyThi, DangKyThi.ky_thi_id == KyThi.id)
            .join(MonHoc, DangKyThi.mon_hoc_id == MonHoc.id)
            .join(SinhVien, DangKyThi.sinh_vien_id == SinhVien.id)
        )
        if ky_thi_id is not None:
            exam_exists = db.query(KyThi.id).filter(KyThi.id == ky_thi_id).first()
            if exam_exists is None:
                raise ImportValidationError(
                    "Không tìm thấy kỳ thi cần xuất dữ liệu đăng ký.",
                    status_code=404,
                )
            query = query.filter(DangKyThi.ky_thi_id == ky_thi_id)
        rows_tuple = query.order_by(
            KyThi.ma_ky_thi.asc(),
            MonHoc.ma_mon.asc(),
            SinhVien.mssv.asc(),
        ).all()
        raw_rows = [list(r) for r in rows_tuple]

    sanitized_rows = [sanitize_export_row(row) for row in raw_rows]
    return headers, sanitized_rows


SAMPLE_TEMPLATE_ROWS: dict[str, list[Any]] = {
    "mon_hoc": ["COMP1701", "Lý thuyết đồ thị và ứng dụng", 90, 3],
    "sinh_vien": ["51.01.104.114", "Nguyễn Minh Khôi", "5101104114@student.hcmue.edu.vn", "51.CNTT.A"],
    "ky_thi": ["KTHK2_2026", "Kỳ thi Học kỳ II 2026", "2026-06-01", "2026-06-15", 4, "khoi_tao"],
    "phong_thi": ["B205", "Phòng thi B205", 50, "Nhà B"],
    "dang_ky_thi": ["KTHK1_2026", "COMP1701", "51.01.104.001"],
}


def export_entity_bytes(
    db: Session,
    entity: str,
    *,
    file_format: str = "xlsx",
    ky_thi_id: Optional[int] = None,
    template: bool = False,
) -> tuple[bytes, str, str]:
    """Kết xuất dữ liệu sao lưu hoặc tệp mẫu định dạng .csv (UTF-8 BOM) hoặc .xlsx (openpyxl Times New Roman)."""
    spec = get_entity_spec(entity)
    fmt = (file_format or "").strip().lower()
    if fmt not in ("csv", "xlsx"):
        raise ImportValidationError(
            "Định dạng xuất chỉ hỗ trợ 'csv' hoặc 'xlsx'.",
            status_code=400,
        )

    if template:
        headers = list(spec.columns)
        sample = SAMPLE_TEMPLATE_ROWS.get(spec.entity, [])
        rows = [sanitize_export_row(sample)] if sample else []
        file_suffix = "template"
    else:
        headers, rows = fetch_export_rows(db, spec.entity, ky_thi_id=ky_thi_id)
        file_suffix = "backup"

    if fmt == "csv":
        text_buf = io.StringIO(newline="")
        writer = csv.writer(text_buf, lineterminator="\r\n")
        writer.writerow(headers)
        writer.writerows(rows)
        # UTF-8 BOM (\ufeff) giúp Microsoft Excel nhận diện đúng dấu tiếng Việt
        content_bytes = ("\ufeff" + text_buf.getvalue()).encode("utf-8")
        return content_bytes, "text/csv; charset=utf-8", f"{spec.entity}_{file_suffix}.csv"

    from backend.services.excel_style import build_styled_xlsx_bytes

    xlsx_bytes = build_styled_xlsx_bytes(
        headers,
        rows,
        sheet_title=spec.label[:31],
    )
    return (
        xlsx_bytes,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        f"{spec.entity}_{file_suffix}.xlsx",
    )


__all__ = [
    "ALLOWED_IMPORT_EXTENSIONS",
    "DangKyThiImportRow",
    "ENTITY_IMPORT_SPECS",
    "EntityImportSpec",
    "FORMULA_INJECTION_PREFIXES",
    "FormulaCellResult",
    "ImportCommitResult",
    "ImportEntity",
    "ImportFormat",
    "ImportParseResult",
    "ImportRowError",
    "ImportValidationError",
    "MAX_IMPORT_FILE_BYTES",
    "MAX_IMPORT_ROWS",
    "MAX_XLSX_UNCOMPRESSED_BYTES",
    "detect_import_format",
    "export_entity_bytes",
    "fetch_export_rows",
    "get_entity_spec",
    "neutralize_formula_cell",
    "parse_import_bytes",
    "parse_upload_file",
    "persist_import_result",
    "read_upload_file_bounded",
    "sanitize_export_cell",
    "sanitize_export_row",
    "validate_file_size",
]
