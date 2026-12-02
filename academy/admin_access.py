from django.core.exceptions import ValidationError


def is_system_admin(user):
    return user.role == "SA" and user.is_superuser


def admin_change_reason(payload):
    reason = payload.get("reason")
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000:
        raise ValidationError("Lý do thay đổi bắt buộc, tối đa 1000 ký tự.")
    return reason.strip()
