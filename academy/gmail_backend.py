"""Send Django email through Gmail's HTTPS API, without SMTP or database access."""

import base64
import copy
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail.backends.base import BaseEmailBackend
from django.core.mail.message import sanitize_address
from django.core.validators import validate_email


class GmailAPIError(Exception):
    """Actionable error that never includes credentials or Google response bodies."""


class GmailAPIEmailBackend(BaseEmailBackend):
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
    CONFIG_NAMES = (
        "GMAIL_CLIENT_ID",
        "GMAIL_CLIENT_SECRET",
        "GMAIL_REFRESH_TOKEN",
        "GMAIL_SENDER_EMAIL",
    )

    def configuration(self):
        values = {}
        for name in self.CONFIG_NAMES:
            value = getattr(settings, name, None)
            if value is None:
                value = os.environ.get(name, "")
            if not isinstance(value, str) or not value.strip():
                raise GmailAPIError(f"Chưa cấu hình {name} trong Codespaces Secrets.")
            value = value.strip()
            if not value.isascii():
                raise GmailAPIError(
                    f"{name} có ký tự không hợp lệ; chỉ nhập giá trị Google cấp."
                )
            values[name] = value
        try:
            validate_email(values["GMAIL_SENDER_EMAIL"])
        except ValidationError:
            raise GmailAPIError(
                "GMAIL_SENDER_EMAIL phải là địa chỉ Gmail gửi thư hợp lệ."
            ) from None
        return values

    def _post(self, url, payload, headers, stage):
        request = Request(url, data=payload, headers=headers, method="POST")
        try:
            # urllib uses the inherited HTTPS proxy and normal certificate verification.
            with urlopen(request, timeout=20) as response:
                result = json.loads(response.read(1024 * 1024).decode("utf-8"))
        except HTTPError as error:
            status = error.code
            error.close()
            if stage == "token" and status in (400, 401):
                message = "Google từ chối OAuth. Kiểm tra Client ID, Client Secret và Refresh Token; token Testing có thể đã hết hạn."
            elif status == 403:
                message = "Google từ chối quyền gửi. Kiểm tra Gmail API đã bật và đã cấp scope gmail.send."
            elif status == 429:
                message = "Đã chạm hạn mức gửi của Google. Vui lòng chờ rồi thử lại."
            else:
                message = "Không hoàn tất yêu cầu Gmail API."
            raise GmailAPIError(f"{message} HTTP {status}.") from None
        except (URLError, OSError, ValueError, UnicodeError):
            raise GmailAPIError(
                "Không nhận được phản hồi HTTPS hợp lệ từ Google. Kiểm tra kết nối và thử lại."
            ) from None
        if not isinstance(result, dict):
            raise GmailAPIError("Google trả về dữ liệu không hợp lệ.")
        return result

    def send_messages(self, email_messages):
        messages = [
            message for message in (email_messages or []) if message.recipients()
        ]
        if not messages:
            return 0
        count = 0
        try:
            config = self.configuration()
            token_result = self._post(
                self.TOKEN_URL,
                urlencode(
                    {
                        "client_id": config["GMAIL_CLIENT_ID"],
                        "client_secret": config["GMAIL_CLIENT_SECRET"],
                        "refresh_token": config["GMAIL_REFRESH_TOKEN"],
                        "grant_type": "refresh_token",
                    }
                ).encode("ascii"),
                {"Content-Type": "application/x-www-form-urlencoded"},
                "token",
            )
            token = token_result.get("access_token")
            if (
                not isinstance(token, str)
                or not token
                or any(char.isspace() for char in token)
            ):
                raise GmailAPIError(
                    "Google không cấp Access Token hợp lệ; kiểm tra cấu hình OAuth."
                )
            for original in messages:
                message = copy.copy(original)
                message.from_email = config["GMAIL_SENDER_EMAIL"]
                message.extra_headers = {
                    key: value
                    for key, value in original.extra_headers.items()
                    if key.lower() not in ("from", "sender")
                }
                mime = message.message()
                if message.bcc:
                    # Gmail's raw-message endpoint reads Bcc recipients from the MIME.
                    mime["Bcc"] = ", ".join(
                        sanitize_address(
                            address, message.encoding or settings.DEFAULT_CHARSET
                        )
                        for address in message.bcc
                    )
                raw = base64.urlsafe_b64encode(mime.as_bytes()).decode("ascii")
                result = self._post(
                    self.SEND_URL,
                    json.dumps({"raw": raw}).encode("utf-8"),
                    {
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + token,
                    },
                    "send",
                )
                if not isinstance(result.get("id"), str) or not result["id"]:
                    raise GmailAPIError(
                        "Google chưa xác nhận gửi thư; không nhận được mã thư."
                    )
                count += 1
        except GmailAPIError:
            if not self.fail_silently:
                raise
        return count
