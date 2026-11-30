# Gửi OTP thật bằng Gmail API (HTTPS)

Cấu hình này dùng lại chức năng Quên mật khẩu đang có, thay cách vận chuyển thư từ SMTP sang Gmail API trên cổng HTTPS 443. Không yêu cầu mua tên miền. Gmail API sử dụng hạn mức của Google/Gmail; không phải dịch vụ gửi thư không giới hạn. Không bật dịch vụ trả phí hoặc khai thông tin thanh toán chỉ để làm luồng này.

## Phần đã có trong mã nguồn

- Backend: `academy.gmail_backend.GmailAPIEmailBackend`.
- Đổi Refresh Token lấy Access Token trong bộ nhớ, sau đó gửi thư qua Gmail API. Không ghi token ra file hay CSDL.
- Không dùng cổng SMTP 587/465. Giữ xác minh chứng chỉ TLS bình thường.
- Tất cả thư của backend này dùng Gmail được cấu hình làm người gửi; không dựa vào email SMTP cũ.
- Lệnh kiểm tra cấu hình và thư thử không truy cập CSDL. Không có migration, sửa tài khoản hoặc đổi mật khẩu trong bước cài đặt này.
- Luồng OTP vẫn chỉ gửi đến email của tài khoản đang hoạt động, có sẵn trong website. Khi người dùng yêu cầu OTP, hệ thống vẫn tạo bản ghi OTP theo chức năng hiện tại; mật khẩu chỉ đổi khi người dùng xác thực và đặt lại thành công.

## A. Tạo project và bật Gmail API — bạn thực hiện trên Google

1. Đăng nhập Gmail sẽ dùng để gửi thư tại <https://console.cloud.google.com/>.
2. Mở danh sách project phía trên → **New project** → đặt tên, ví dụ `Toeic Lab Mail` → **Create**. Chọn project vừa tạo.
3. Vào **APIs & Services → Library**. Tìm **Gmail API** → chọn đúng dịch vụ Google → **Enable**.
4. Nếu Google thông báo tài khoản không đủ điều kiện hoặc tổ chức không cho phép, nhờ chủ tài khoản/người quản trị phù hợp hỗ trợ; không dùng thông tin không đúng để vượt điều kiện tài khoản.

## B. Cấu hình Google Auth Platform và ứng dụng OAuth — bạn thực hiện

Tên menu có thể là **Google Auth Platform** hoặc **APIs & Services → OAuth consent screen**, tùy giao diện Google.

1. Vào **Google Auth Platform → Get started** nếu project chưa cấu hình.
2. Điền tên ứng dụng, ví dụ `The Toeic Lab`, email hỗ trợ và email liên hệ của bạn.
3. Trong **Audience**, chọn **External** khi dùng Gmail cá nhân. Giữ trạng thái **Testing** cho lần thử đầu.
4. Trong **Audience → Test users**, thêm **chính Gmail sẽ gửi thư**. Không cần thêm tất cả học viên: chỉ Gmail gửi cần cấp quyền OAuth; học viên nhận thư không phải đăng nhập Google để cấp quyền gửi.
5. Trong **Data Access → Add or remove scopes**, thêm đúng quyền:

   ```text
   https://www.googleapis.com/auth/gmail.send
   ```

   Không yêu cầu quyền đọc hoặc xóa hộp thư cho chức năng gửi OTP.
6. Vào **Clients → Create client** (hoặc **Credentials → Create credentials → OAuth client ID**).
7. Chọn **Application type = Web application**. Đặt tên `Toeic Lab Gmail Sender`.
8. Trong **Authorized redirect URIs**, thêm chính xác:

   ```text
   https://developers.google.com/oauthplayground
   ```

9. Chọn **Create**. Giữ Client ID và Client Secret ở nơi riêng tư để dùng ở bước C/D. Không chụp Client Secret vào ảnh gửi chat, không tải file JSON chứa khóa vào repository.

## C. Lấy Refresh Token — bạn thực hiện trên trang chính thức của Google

1. Mở <https://developers.google.com/oauthplayground>.
2. Chọn biểu tượng **bánh răng** ở góc trên bên phải.
3. Bật **Use your own OAuth credentials**. Nhập Client ID và Client Secret của project vừa tạo vào hai ô tương ứng trên trang Google này.
4. Chọn **Access type = Offline** nếu hiển thị tùy chọn này. Khi cần cấp lại Refresh Token, dùng tùy chọn yêu cầu lại màn hình đồng ý quyền (**Consent**) nếu có.
5. Ở **Step 1**, nhập scope `https://www.googleapis.com/auth/gmail.send` vào ô nhập scope của bạn, rồi chọn **Authorize APIs**.
6. Đăng nhập bằng đúng Gmail gửi đã thêm vào Test users. Kiểm tra tên ứng dụng đúng project bạn tạo và chỉ cấp quyền gửi thư cần thiết. Ứng dụng Testing có thể được Google đánh dấu chưa xác minh; không tiếp tục nếu đó không phải ứng dụng của chính bạn.
7. Trở về Playground, tại **Step 2**, chọn **Exchange authorization code for tokens**.
8. Lấy giá trị **Refresh token**, không nhầm với **Access token**. Giữ riêng tư và chuyển trực tiếp vào Codespaces Secret ở bước D. Không dán token vào terminal có ghi lịch sử hoặc gửi vào chat.

**Quan trọng:** Phải dùng OAuth credentials của chính project, không dùng credentials mặc định của Playground. Ứng dụng External đang ở trạng thái Testing và dùng scope Gmail thường có Refresh Token hết hạn sau 7 ngày. Đây là giới hạn thử nghiệm của Google, không phải tài khoản website bị mất. Khi hết hạn, cấp quyền lại và cập nhật Refresh Token; để dùng lâu dài, xem yêu cầu Production/xác minh hiện hành của Google. Không cam kết token thử nghiệm hoạt động vĩnh viễn.

## D. Lưu cấu hình trong GitHub Codespaces — bạn nhập giá trị an toàn

Mở <https://github.com/phuonght27/webQLVHLH/settings/secrets/codespaces>.

Chọn **New repository secret** để thêm các biến chưa có. Với `EMAIL_BACKEND` đã tồn tại, chọn **Update**. Chỉ điền giá trị thực vào ô Secret, không điền lời mô tả trong bảng dưới.

| Name | Giá trị cần điền |
|---|---|
| `EMAIL_BACKEND` | `academy.gmail_backend.GmailAPIEmailBackend` |
| `GMAIL_CLIENT_ID` | Client ID Google cấp ở bước B |
| `GMAIL_CLIENT_SECRET` | Client Secret của cùng OAuth client |
| `GMAIL_REFRESH_TOKEN` | Refresh Token từ bước C |
| `GMAIL_SENDER_EMAIL` | Địa chỉ Gmail đã cấp quyền ở bước C |

Không dùng mật khẩu Gmail hoặc App Password làm Client Secret/Refresh Token. Không cần sửa/xóa các Secrets SMTP cũ; backend Gmail API không sử dụng chúng. Không cần sửa `DEFAULT_FROM_EMAIL`: backend gửi bằng `GMAIL_SENDER_EMAIL` đã cấu hình.

Chọn mục **Codespaces**, không chọn Actions. Nếu khai báo Secret cấp tài khoản/organization, bảo đảm repository `webQLVHLH` được phép sử dụng. Sau khi lưu, **Stop rồi mở lại chính Codespace đang dùng** để nhận biến mới; không tạo Codespace mới và không xóa thư mục `var/`.

## E. Cập nhật mã và kiểm tra — lệnh chạy trong Codespaces cũ

1. Mở terminal mới trong `/workspaces/webQLVHLH`, kiểm tra và cập nhật mã:

   ```bash
   git status --short
   git pull --ff-only origin main
   ```

   Nếu Git báo xung đột hoặc lỗi, dừng và gửi thông báo lỗi; không dùng `reset --hard`. Bản tích hợp này không sửa `config/settings.py`, `requirements.txt`, models hoặc migrations.
2. Kiểm tra website đã chọn đúng backend và nhận đủ biến:

   ```bash
   .venv/bin/python manage.py check_gmail_api
   ```

   Lệnh này chỉ kiểm tra cấu hình, chưa đăng nhập Google/gửi thư, không truy cập CSDL và không in giá trị bí mật.
3. Gửi đúng một thư thử về chính Gmail gửi:

   ```bash
   .venv/bin/python manage.py check_gmail_api --send-test
   ```

   Lệnh này không đọc tài khoản website, không tạo OTP và không đổi mật khẩu. Sau khi Google chấp nhận gửi, kiểm tra hộp thư đến và thư rác; phản hồi API thành công chưa bảo đảm thư nằm trong Inbox.
4. Nếu lệnh báo website vẫn đang dùng SMTP/filebased, kiểm tra `EMAIL_BACKEND` Secret và khởi động lại Codespace. Nếu vẫn sai, file settings cục bộ có thể đang ghi đè; chỉ chia sẻ trạng thái cấu hình, không chia sẻ file chứa bí mật.
5. Sau khi thư thử được nhận, dừng Django cũ bằng Ctrl+C trong terminal chạy máy chủ, rồi khởi động lại:

   ```bash
   .venv/bin/python manage.py runserver 0.0.0.0:8000 --noreload
   ```

6. Trên website, chọn **Quên mật khẩu?**, dùng email của **một tài khoản hiện có đang hoạt động và bạn mở được hộp thư**, rồi chọn **Gửi mã xác thực**. Gmail gửi và email người nhận có thể khác nhau.
7. Kiểm tra OTP, nhập đúng mã và mật khẩu mới khi bạn thực sự muốn đặt lại mật khẩu. Không cần hoàn tất đặt lại nếu chỉ muốn kiểm tra nhận thư.

**Không cần chạy:** `migrate`, `seed_demo`, `flush`, lệnh xóa CSDL, hoặc các script setup toàn bộ dự án cho thay đổi này. Không có thư viện mới cần cài, không có thay đổi giao diện nên không cần build React chỉ cho bản tích hợp mail này.

## F. Đọc lỗi kiểm tra

| Thông báo | Cách xử lý |
|---|---|
| Thiếu một biến `GMAIL_...` | Thêm đúng Secret, cấp quyền cho repository và mở lại Codespace cũ. |
| Giá trị có ký tự không hợp lệ | Chỉ nhập giá trị thật Google cấp, không nhập mô tả tiếng Việt hoặc dấu ngoặc ngoài. |
| Google từ chối OAuth, HTTP 400/401 | Kiểm tra cặp Client ID/Secret, Refresh Token có thuộc cùng project/client hay không, hoặc token Testing đã hết hạn/bị thu hồi. |
| Google từ chối quyền gửi, HTTP 403 | Kiểm tra đã Enable Gmail API và cấp đúng `gmail.send`; tài khoản tổ chức có thể cần quản trị viên cho phép. |
| HTTP 429 | Đợi theo hạn mức của Google, không gửi lặp liên tục. |
| Lỗi HTTPS | Kiểm tra kết nối đến `oauth2.googleapis.com` và `gmail.googleapis.com`; không tắt kiểm tra chứng chỉ. |
| Thư thử nhận được nhưng OTP không đến | Kiểm tra email tài khoản website có đúng, Active và mở được hộp thư; khởi động lại Django sau thay đổi môi trường. Thông báo quên mật khẩu chung không chứng minh tài khoản tồn tại. |

## G. Giới hạn kiểm chứng

Mã nguồn được kiểm thử bằng phản hồi Google giả lập và CSDL test riêng: MIME, địa chỉ nhận, Refresh Token, lỗi không lộ bí mật, lệnh kiểm tra không truy cập CSDL và luồng OTP không thay mật khẩu khi chỉ yêu cầu mã. Gửi thư thật chỉ được xác nhận sau khi Gmail của bạn được cấp quyền OAuth và chạy `--send-test` thành công trong Codespaces của bạn.

Tài liệu Google tham khảo:
- Gửi thư: <https://developers.google.com/workspace/gmail/api/guides/sending>
- OAuth Playground: <https://developers.google.com/oauthplayground>
- OAuth offline access: <https://developers.google.com/identity/protocols/oauth2/web-server#offline>
