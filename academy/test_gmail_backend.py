import base64
from email import policy
from email.parser import BytesParser
from io import BytesIO, StringIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs
import json

from django.core.management import call_command, CommandError
from django.core.mail import EmailMessage
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from .gmail_backend import GmailAPIEmailBackend, GmailAPIError
from .models import Account, OTP

MAIL_SETTINGS = {
    "EMAIL_BACKEND": "academy.gmail_backend.GmailAPIEmailBackend",
    "GMAIL_CLIENT_ID": "example-client-id",
    "GMAIL_CLIENT_SECRET": "fake-client-secret",
    "GMAIL_REFRESH_TOKEN": "fake-refresh-token",
    "GMAIL_SENDER_EMAIL": "sender@example.com",
}


def response(payload):
    result = MagicMock()
    result.__enter__.return_value.read.return_value = json.dumps(payload).encode()
    return result


@override_settings(**MAIL_SETTINGS)
class GmailBackendTests(SimpleTestCase):
    def message(self):
        return EmailMessage(
            "Mã xác thực",
            "Mã OTP minh họa: 123456",
            "old-sender@example.com",
            ["recipient@example.com"],
        )

    @patch("academy.gmail_backend.urlopen")
    def test_send_uses_https_refresh_token_and_real_mime(self, open_url):
        open_url.side_effect = [
            response({"access_token": "fake-access-token"}),
            response({"id": "message-1"}),
        ]
        original = self.message()
        self.assertEqual(GmailAPIEmailBackend().send_messages([original]), 1)
        token_request = open_url.call_args_list[0].args[0]
        self.assertEqual(token_request.full_url, GmailAPIEmailBackend.TOKEN_URL)
        params = parse_qs(token_request.data.decode())
        self.assertEqual(params["grant_type"], ["refresh_token"])
        self.assertEqual(
            params["refresh_token"], [MAIL_SETTINGS["GMAIL_REFRESH_TOKEN"]]
        )
        send_request = open_url.call_args_list[1].args[0]
        self.assertEqual(send_request.full_url, GmailAPIEmailBackend.SEND_URL)
        self.assertEqual(
            send_request.get_header("Authorization"), "Bearer fake-access-token"
        )
        mime = BytesParser(policy=policy.default).parsebytes(
            base64.urlsafe_b64decode(json.loads(send_request.data)["raw"])
        )
        self.assertEqual(mime["From"], MAIL_SETTINGS["GMAIL_SENDER_EMAIL"])
        self.assertEqual(mime["To"], "recipient@example.com")
        self.assertEqual(mime["Subject"], "Mã xác thực")
        self.assertIn("123456", mime.get_content())
        self.assertEqual(original.from_email, "old-sender@example.com")

    @patch("academy.gmail_backend.urlopen")
    def test_empty_messages_and_missing_recipients_do_not_connect(self, open_url):
        backend = GmailAPIEmailBackend()
        self.assertEqual(backend.send_messages([]), 0)
        self.assertEqual(
            backend.send_messages([EmailMessage("Test", "Body", to=[])]), 0
        )
        open_url.assert_not_called()

    @patch("academy.gmail_backend.urlopen")
    def test_missing_config_rejected_before_network(self, open_url):
        with self.settings(GMAIL_REFRESH_TOKEN=""):
            with self.assertRaisesRegex(GmailAPIError, "GMAIL_REFRESH_TOKEN"):
                GmailAPIEmailBackend().send_messages([self.message()])
        open_url.assert_not_called()

    @patch("academy.gmail_backend.urlopen")
    def test_non_ascii_placeholder_rejected_without_printing_it(self, open_url):
        with self.settings(GMAIL_CLIENT_SECRET="Mật khẩu giả"):
            with self.assertRaises(GmailAPIError) as error:
                GmailAPIEmailBackend().send_messages([self.message()])
            self.assertNotIn("Mật khẩu giả", str(error.exception))
        open_url.assert_not_called()

    @patch("academy.gmail_backend.urlopen")
    def test_token_http_error_is_sanitized(self, open_url):
        open_url.side_effect = HTTPError(
            GmailAPIEmailBackend.TOKEN_URL,
            400,
            "private response",
            {},
            BytesIO(b"fake-client-secret"),
        )
        with self.assertRaises(GmailAPIError) as error:
            GmailAPIEmailBackend().send_messages([self.message()])
        self.assertIn("HTTP 400", str(error.exception))
        self.assertNotIn("fake-client-secret", str(error.exception))
        self.assertNotIn("private response", str(error.exception))

    @patch("academy.gmail_backend.urlopen")
    def test_send_requires_google_message_id(self, open_url):
        open_url.side_effect = [response({"access_token": "token"}), response({})]
        with self.assertRaisesRegex(GmailAPIError, "mã thư"):
            GmailAPIEmailBackend().send_messages([self.message()])

    @patch("academy.gmail_backend.urlopen")
    def test_fail_silently_handles_network_error(self, open_url):
        open_url.side_effect = URLError("private network details")
        self.assertEqual(
            GmailAPIEmailBackend(fail_silently=True).send_messages([self.message()]), 0
        )

    @patch("academy.gmail_backend.urlopen")
    def test_batch_refreshes_once_and_preserves_bcc(self, open_url):
        open_url.side_effect = [
            response({"access_token": "token"}),
            response({"id": "1"}),
            response({"id": "2"}),
        ]
        msg = self.message()
        msg.bcc = ["hidden@example.com"]
        self.assertEqual(GmailAPIEmailBackend().send_messages([msg, self.message()]), 2)
        self.assertEqual(open_url.call_count, 3)
        mime = BytesParser(policy=policy.default).parsebytes(
            base64.urlsafe_b64decode(
                json.loads(open_url.call_args_list[1].args[0].data)["raw"]
            )
        )
        self.assertEqual(mime["Bcc"], "hidden@example.com")

    @patch("academy.gmail_backend.urlopen")
    def test_config_check_does_not_access_database_or_network(self, open_url):
        output = StringIO()
        call_command("check_gmail_api", stdout=output)
        self.assertIn("Chưa kết nối Google", output.getvalue())
        for value in MAIL_SETTINGS.values():
            self.assertNotIn(value, output.getvalue())
        open_url.assert_not_called()

    @patch("academy.gmail_backend.urlopen")
    def test_send_test_sends_only_to_sender_without_database_access(self, open_url):
        open_url.side_effect = [
            response({"access_token": "token"}),
            response({"id": "test-message"}),
        ]
        call_command("check_gmail_api", send_test=True, stdout=StringIO())
        mime = BytesParser(policy=policy.default).parsebytes(
            base64.urlsafe_b64decode(
                json.loads(open_url.call_args_list[1].args[0].data)["raw"]
            )
        )
        self.assertEqual(mime["To"], MAIL_SETTINGS["GMAIL_SENDER_EMAIL"])


@override_settings(**MAIL_SETTINGS)
class GmailPasswordResetTests(TestCase):
    @patch("academy.gmail_backend.urlopen")
    def test_forgot_sends_otp_using_backend_without_changing_password(self, open_url):
        user = Account.objects.create_user(
            username="mailtest",
            email="student@example.com",
            password="ExistingPassword!123",
            role="HV",
            full_name="Nguyễn Minh Anh",
        )
        before = user.password
        open_url.side_effect = [
            response({"access_token": "token"}),
            response({"id": "otp-message"}),
        ]
        result = self.client.post(
            "/api/auth/forgot/",
            json.dumps({"email": user.email}),
            content_type="application/json",
        )
        self.assertEqual(result.status_code, 200, result.content)
        otp = OTP.objects.get(user=user)
        self.assertFalse(otp.used)
        self.assertGreater(otp.expires, timezone.now())
        user.refresh_from_db()
        self.assertEqual(user.password, before)
        self.assertEqual(Account.objects.count(), 1)
        mime = BytesParser(policy=policy.default).parsebytes(
            base64.urlsafe_b64decode(
                json.loads(open_url.call_args_list[1].args[0].data)["raw"]
            )
        )
        self.assertEqual(mime["To"], user.email)
        self.assertRegex(mime.get_content(), r"\b\d{6}\b")

    @patch("academy.gmail_backend.urlopen")
    def test_unknown_recipient_does_not_connect(self, open_url):
        result = self.client.post(
            "/api/auth/forgot/",
            json.dumps({"email": "missing@example.com"}),
            content_type="application/json",
        )
        self.assertEqual(result.status_code, 200)
        open_url.assert_not_called()
