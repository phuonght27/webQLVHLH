# Super Admin — phạm vi đã được duyệt

Super Admin quản trị toàn hệ thống, mọi chi nhánh, được sửa điểm/nhận xét/trạng thái với lý do và lịch sử; không nộp/hủy bài thay học viên, không xem bản nháp riêng tư và không xóa vĩnh viễn dữ liệu có lịch sử.

## Tài khoản ban đầu

Email đã thống nhất: `admin@gmail.com`. Tên hiển thị: **Nguyễn Minh Quân**.

Không tạo tài khoản có mật khẩu cố định bằng migration. Sau khi kéo mã và migrate trên máy đang chạy website, người vận hành chạy:

```bash
.venv/bin/python manage.py create_super_admin --email admin@gmail.com --name "Nguyễn Minh Quân"
```

Terminal hỏi mật khẩu và xác nhận; ký tự không hiện khi gõ. Lệnh chỉ tạo tài khoản mới và từ chối email đã tồn tại. Không tự động nâng quyền tài khoản cũ. Không gửi mật khẩu vào chat, không đưa database hay file thông tin đăng nhập vào GitHub. Lệnh `createsuperuser` mặc định của Django không thay thế lệnh này vì vai trò nghiệp vụ phải là SA.

Tài khoản Super Admin vào thẳng trang chủ sau khi đăng nhập. Các vai trò khác vẫn đổi mật khẩu lần đầu khi tạo hoặc đặt lại mật khẩu. Mật khẩu được băm và không xuất hiện trong nhật ký hoặc phản hồi danh sách.

## Chức năng

- Trang chủ: banner và số liệu theo giao diện chung, tổng hợp trên toàn hệ thống.
- Lịch sử thay đổi: nút ở danh sách từng chức năng mở nhật ký tương ứng. Khi Super Admin cập nhật dữ liệu, hệ thống yêu cầu lý do; tạo tài khoản mới vẫn được ghi nhật ký và không yêu cầu lý do.
- Tài khoản/chi nhánh: tạo, sửa, khóa/mở, phân vai trò; bảo vệ Super Admin hoạt động cuối cùng. Không đổi vai trò/chi nhánh của tài khoản đã có quan hệ nghiệp vụ gây sai lịch sử.
- Danh mục: khóa, ca, phòng, loại kiểm tra, tiêu chí học lại.
- Lớp: tạo/sửa, phân công, thành viên, lịch, buổi; thêm lịch sinh các buổi và kiểm tra trùng phòng/giáo viên/lớp. Mã lớp được cấp theo bộ đếm hiện có, kiểm tra cả mã nhập cũ.
- Bài tập: chọn giáo viên phụ trách, soạn đề, tải tài liệu, giao nhiều lớp trong một giao dịch. Mỗi lớp có buổi và hạn nộp riêng. Lớp phải do giáo viên đó phụ trách. Chỉnh lượt giao giữ lớp/buổi gốc.
- Bài nộp: chỉ bài đã xác nhận nộp; xem nội dung/tệp, sửa trạng thái Công nhận/Không hợp lệ/Nộp muộn. Giữ nguyên thời điểm nộp. Không có nút tạo/hủy hoặc tải bài làm thay học viên.
- Nhận xét: tạo/sửa/lưu trữ; khi sửa nhận xét giáo viên, giữ tác giả cũ, ghi Super Admin là người thực hiện thay đổi.
- Điểm: tạo/sửa và lưu GradeHistory; điểm giữ thang 0–10, bước 0.5. Lịch sử cho biết người sửa và trước/sau.
- Học lại: tạo/quản lý và xét duyệt theo quy trình, ghi người duyệt, lý do và kết quả đánh giá tiêu chí.
- Dữ liệu học tập: dùng lại màn điểm/bài nộp/nhận xét và API tổng hợp.
- Nhật ký: chỉ đọc; tìm theo người/thao tác, xem đối tượng, thời gian, lý do và trước/sau khi có.
- Xuất CSV: danh sách theo bộ lọc, xử lý nội dung có thể bị bảng tính hiểu thành công thức.
- Cấu hình: tên trung tâm, email/điện thoại hỗ trợ và thông báo chung. Footer và thông báo của các vai trò dùng API cấu hình chung; trang khác lấy thay đổi khi tải lại/truy cập.
- Sao lưu thủ công: tải ZIP của database nghiệp vụ, tệp đề/bài làm, avatar và minh chứng. Không có chức năng tự động nhập/khôi phục database đang chạy từ giao diện.

## Liên kết và phạm vi chi nhánh

Không tạo database riêng cho Super Admin. Các màn đọc/ghi cùng các bản ghi và ID hiện có:

Khóa học → Lớp → Buổi học; Học viên ↔ Lớp qua Enrollment; Bài tập → Allocation → Submission → Attachment/Comment/SubmissionUpdate; Enrollment → Grade/GradeHistory/RetakeRequest.

- Tài khoản, lớp, phòng có chi nhánh. Super Admin nhìn toàn bộ và có bộ lọc chi nhánh.
- QLCN nhìn tài khoản/lớp/bài của chi nhánh mình; QLLH/GV/HV tiếp tục bị giới hạn theo phân công/thành viên trong chi nhánh.
- Khóa học, ca học, loại kiểm tra và tiêu chí là danh mục chung. Phòng trùng tên được phép ở hai chi nhánh nhưng không trong cùng chi nhánh.
- Lớp, giáo viên và QLLH phải cùng chi nhánh; học viên/phòng phải đúng chi nhánh của lớp.
- Dữ liệu cũ chuyển vào `CN001 · Chi nhánh ban đầu`, giữ khóa chính và quan hệ cũ.
- Tài khoản thường không có quyền tự chọn chi nhánh khác hay cấp SA. Các API quản trị yêu cầu cả role SA và is_superuser.
- Không đổi vai trò để giả lập tài khoản khác; mọi thao tác giữ người sở hữu và người thực hiện riêng.

Ví dụ: giao bài bằng Super Admin xuất hiện ở học viên đúng lớp; sửa điểm được phản ánh ở dữ liệu học tập/học viên; cập nhật trạng thái dùng cùng thuộc tính trạng thái của Submission ở các màn. Không cam kết đồng bộ tức thì qua WebSocket: dữ liệu mới có khi tải lại sau thao tác hoặc mở lại trang.

## Migration và cập nhật

Các migration 0007–0010 thêm chi nhánh, cấu hình và trạng thái hoạt động danh mục, chuyển dữ liệu cũ, đổi ràng buộc tên phòng theo chi nhánh. Sao lưu dữ liệu thật trước khi cập nhật. Không reset, flush, seed lại dữ liệu thật.

Chạy từng dòng tại thư mục gốc Codespaces:

```bash
git pull --ff-only origin main
pkill -f '[m]anage.py runserver.*8000'
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python manage.py create_super_admin --email admin@gmail.com --name "Nguyễn Minh Quân"
bash .devcontainer/start.sh
```

Lệnh tạo Super Admin chạy một lần; các lần cập nhật sau bỏ dòng này. Nếu email đã tồn tại, lệnh dừng để giữ tài khoản cũ. Đăng nhập bằng email Super Admin và mật khẩu vừa đặt. Có thể cập nhật số điện thoại/địa chỉ khởi tạo trong trang tài khoản.

Nếu git pull báo thay đổi cục bộ, giữ lại thay đổi và xử lý merge/stash trước; không dùng reset --hard để ép cập nhật. Môi trường Render cũng cần migrate và tạo tài khoản trên đúng máy/database đang phục vụ website, không chỉ trong Codespaces.

## Sao lưu và khôi phục

Bản ZIP chứa:

- `database.json`: Django fixture gồm dữ liệu nghiệp vụ, chi nhánh/cấu hình, tài khoản và nhóm quyền; mật khẩu là giá trị băm.
- `uploads/`: tệp tải lên và avatar.
- `submission-evidence/`: minh chứng riêng tư.
- `manifest.json`: thời điểm, định dạng và SHA-256 của tệp.
- `RESTORE.txt`: ghi chú khôi phục.

Phiên đăng nhập, OTP, khóa bí mật, biến môi trường không được xuất. Sao lưu thiếu tệp sẽ báo lỗi thay vì trả một ZIP không đầy đủ. Dùng FileResponse riêng tư, không đưa ZIP vào thư mục media công khai.

Middleware khóa ghi HTTP trong lúc đóng gói, dùng flock trên filesystem chung giữa các worker. Các yêu cầu ghi xung đột trả 409 để người dùng thử lại. Với nhiều máy chủ không dùng cùng filesystem hoặc các tiến trình ghi bên ngoài HTTP, người vận hành phải dừng các tiến trình ghi hoặc dùng snapshot hạ tầng; không coi khóa cục bộ là khóa phân tán.

Khôi phục có kiểm soát: chuẩn bị database trống đã migrate cùng phiên bản; nạp fixture bằng `loaddata`, đặt uploads vào MEDIA_ROOT và minh chứng vào kho riêng, kiểm tra checksum/quan hệ rồi thử đăng nhập. Với fixture có nhóm quyền, dùng natural foreign keys để khớp quyền được migrate. Không nạp vào database đang có dữ liệu để tránh ghi đè. Khóa bí mật/cấu hình môi trường được quản lý riêng.

Bài kiểm tra tự động đã xuất rồi nạp lại fixture trên database sạch, kiểm tra lớp/tài khoản, mật khẩu băm và nhóm quyền. Bài kiểm tra tệp xác minh file có trong ZIP. Trước khi dùng với dữ liệu thật vẫn cần thực hành khôi phục trên bản thử của chính hệ thống đó.

## API chính

- `GET /api/super-admin/overview/`
- `GET/POST/PATCH /api/super-admin/<kind>/<id>/` (ID bỏ trống khi tạo/danh sách)
- `GET ...?form=1`, `GET ...?format=csv`
- `POST /api/super-admin/assignments/<id>/allocate/`
- `POST /api/super-admin/assignments/<id>/files/`
- `GET /api/super-admin/logs/`
- `GET/POST /api/super-admin/configuration/`
- `POST /api/super-admin/backup/`
- `GET /api/site-configuration/` chỉ xuất các trường công khai

Không có DELETE trong API Super Admin. Thao tác archive/restore/password/status/review đi qua PATCH với lý do. Dữ liệu có lịch sử giữ nguyên bản ghi; tài nguyên hiển thị nhãn Khóa/Lưu trữ theo khả năng.


## Kết quả kiểm tra bản triển khai

- 137 kiểm thử Django: bộ kiểm thử hiện có và 27 kiểm thử Super Admin mới.
- `manage.py check` và `makemigrations --check --dry-run`: không lỗi/không thiếu migration.
- Vite build thành công.
- Chromium: tạo tài khoản/chi nhánh, giao bài nhiều lớp, mở dữ liệu liên quan, sửa điểm và xem lịch sử, cập nhật trạng thái, đổi cấu hình, tải ZIP, menu ở 1500/1024/390px; đăng nhập học viên xác minh bài được giao và thông báo dùng chung; không có lỗi JavaScript trong luồng kiểm tra.
- Backup: kiểm tra nội dung ZIP, thiếu tệp phải báo lỗi, xuất rồi nạp fixture vào database sạch, giữ mật khẩu băm và nhóm quyền.

Các tài khoản và dữ liệu dùng trong kiểm tra chỉ thuộc database cục bộ riêng, không được đưa vào repository hoặc tự động thêm vào database thật.
