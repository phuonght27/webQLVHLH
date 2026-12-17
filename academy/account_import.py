import re
import unicodedata
from base64 import urlsafe_b64encode
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from cryptography.fernet import Fernet
from django.core.exceptions import ValidationError
from django.utils.crypto import salted_hmac
from python_calamine import CalamineError, CalamineWorkbook

from .models import Account


ACCOUNT_COLUMNS = {
    "full_name": ("họ tên", "họ và tên"),
    "gender": ("giới tính",),
    "phone": ("số điện thoại",),
    "email": (),
    "address": ("địa chỉ",),
}
ACCOUNT_HEADERS = {
    label: name
    for name, labels in ACCOUNT_COLUMNS.items()
    for label in (name, *labels)
}


def account_import_roles(user):
    allowed = {"QLCN": ("QLLH", "GV"), "QLLH": ("HV",)}
    return [
        {"value": code, "label": label}
        for code, label in Account.ROLE
        if code in allowed.get(user.role, ()) and user.branch_id
    ]


def imported_password_cipher(account):
    # Ties the encrypted password to its creator and the password hash issued at import.
    key = salted_hmac(
        "academy.imported-initial-password", f"{account.created_by_id}:{account.password}", algorithm="sha256"
    ).digest()
    return Fernet(urlsafe_b64encode(key))


def normalize_account_phone(value):
    phone = re.sub(r"[\s-]+", "", value.strip())
    # Excel numeric cells may be returned as a float and lose the leading zero.
    if re.fullmatch(r"[0-9]+\.0+", phone):
        phone = phone.split(".", 1)[0]
    if re.fullmatch(r"\+?84[0-9]{9}", phone):
        return "0" + phone[-9:]
    if re.fullmatch(r"[1-9][0-9]{8}", phone):
        return "0" + phone
    return phone


def read_account_workbook(upload):
    if not upload or not upload.size:
        raise ValidationError("Tệp Excel rỗng. Hãy chọn tệp có dữ liệu.")
    extension = Path(upload.name).suffix.lower()
    signatures = {".xls": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", ".xlsx": b"PK\x03\x04"}
    if extension not in signatures or not upload.read(8).startswith(signatures[extension]):
        raise ValidationError("Tệp không đúng định dạng Excel .xls hoặc .xlsx.")
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError("Tệp Excel không được vượt quá 5 MB.")
    upload.seek(0)
    try:
        if extension == ".xlsx":
            with ZipFile(upload) as archive:
                if "xl/workbook.xml" not in archive.namelist() or "xl/vbaProject.bin" in archive.namelist():
                    raise ValidationError("Tệp không đúng định dạng Excel .xlsx.")
                if sum(entry.file_size for entry in archive.infolist()) > 50 * 1024 * 1024:
                    raise ValidationError("Nội dung giải nén của tệp Excel quá lớn.")
            upload.seek(0)
        with CalamineWorkbook.from_filelike(upload) as workbook:
            if not workbook.sheet_names:
                raise ValidationError("Tệp Excel rỗng. Hãy bổ sung dữ liệu.")
            sheet = workbook.get_sheet_by_index(0)
            if sheet.width > 5:
                raise ValidationError("Tệp sai mẫu. Trang tính đầu tiên phải có đúng 5 cột.")
            if sheet.end and sheet.end[0] > 200:
                raise ValidationError("Mỗi lần nhập tối đa 200 dòng dữ liệu.")
            cells = sheet.to_python(skip_empty_area=False)
    except (BadZipFile, CalamineError, OSError, ValueError) as exc:
        raise ValidationError("Không đọc được tệp Excel. Hãy kiểm tra lại định dạng tệp.") from exc

    if not cells:
        raise ValidationError("Tệp Excel rỗng. Hãy bổ sung dữ liệu.")
    headers = [ACCOUNT_HEADERS.get(" ".join(str(cell).lower().split())) for cell in cells[0]]
    if len(headers) != len(ACCOUNT_COLUMNS) or set(headers) != ACCOUNT_COLUMNS.keys():
        raise ValidationError(
            "Tệp sai mẫu. Hàng đầu tiên phải có 5 cột: Họ tên, Giới tính, "
            "Số điện thoại, Email, Địa chỉ."
        )
    rows = []
    for number, values in enumerate(cells[1:], 2):
        if any(value != "" for value in values):
            row = dict(zip(headers, (str(value).strip() for value in values)))
            gender = unicodedata.normalize("NFC", row["gender"]).casefold()
            row["gender"] = {"nam": "Nam", "nữ": "Nữ"}.get(gender, row["gender"])
            row["phone"] = normalize_account_phone(row["phone"])
            rows.append((number, row))
    if not rows:
        raise ValidationError("Tệp Excel rỗng. Hãy bổ sung ít nhất một dòng dữ liệu.")
    return rows
