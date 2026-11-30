from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.mail import EmailMessage

from academy.gmail_backend import GmailAPIEmailBackend, GmailAPIError


class Command(BaseCommand):
    help = (
        "Kiểm tra Gmail API, không truy cập CSDL. Chỉ gửi thư thử khi có --send-test."
    )
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "--send-test",
            action="store_true",
            help="Gửi một thư kiểm tra về chính Gmail gửi.",
        )

    def handle(self, *args, **options):
        backend_name = "academy.gmail_backend.GmailAPIEmailBackend"
        if settings.EMAIL_BACKEND != backend_name:
            raise CommandError(
                f"Website chưa chọn Gmail API. Đặt Codespaces Secret EMAIL_BACKEND={backend_name}, rồi khởi động lại Codespace."
            )
        backend = GmailAPIEmailBackend()
        try:
            config = backend.configuration()
            self.stdout.write(
                "Đã nhận đủ 4 cấu hình Gmail API; không hiển thị giá trị bí mật."
            )
            if not options["send_test"]:
                self.stdout.write(
                    "Chưa kết nối Google hoặc gửi thư. Thêm --send-test để kiểm tra thực tế."
                )
                return
            message = EmailMessage(
                "The Toeic Lab – Kiểm tra Gmail API",
                "Đây là thư kiểm tra gửi bằng Gmail API qua HTTPS, không phải mã OTP. Không có dữ liệu tài khoản hay điểm trong thư này.",
                from_email=config["GMAIL_SENDER_EMAIL"],
                to=[config["GMAIL_SENDER_EMAIL"]],
            )
            count = backend.send_messages([message])
            if count != 1:
                raise GmailAPIError("Google chưa xác nhận gửi thư thử.")
        except GmailAPIError as error:
            raise CommandError(str(error)) from None
        self.stdout.write(
            self.style.SUCCESS(
                "Google đã chấp nhận gửi 1 thư thử. Kiểm tra hộp thư đến và thư rác. CSDL không được truy cập hoặc sửa đổi."
            )
        )
