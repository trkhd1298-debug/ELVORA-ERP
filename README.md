# ELVORA ERP · Bản thử nghiệm v3

Phần mềm quản lý đơn hàng, sản xuất, vật tư và tài chính cho xưởng in 3D. Mã nguồn dựa trên bản nghiệm thu ngày 02/12/2026, có các thay đổi đã thử trong ChatGPT đến ngày 21/12/2026.

**Bản này chưa đồng bộ với máy Windows chính.** Chưa có tích hợp Bambu Studio của máy đó. Không ghi đè thư mục đang dùng. Không đưa dữ liệu khách thật vào bản thử.

## Chạy thử trên máy

Dùng Python 3.11 trở lên. Tại thư mục gốc, chạy `python app.py`. Ứng dụng mở trên máy cục bộ, dữ liệu thử lưu trong thư mục riêng `thu-nghiem-v3`. Dừng bằng Ctrl+C.

## Kiểm tra

Chạy `python -m unittest test_offline test_integrity test_history` để kiểm tra 19 tình huống không yêu cầu thư viện ngoài. Xem DOC-TRUOC.txt để chạy các kiểm tra mở rộng. Các tệp kiem-tra.txt và giao-dien.txt là kết quả đã ghi nhận ở bản v3.

## Các phần lưu kèm

- preview/ELVORA-Xem-thu.html hiển thị đơn hàng mẫu, không lưu thay đổi.
- preview/ELVORA-Tien-do.html đọc nhật ký do người dùng chọn. Dữ liệu ban đầu là bản ghi cũ.
- archive/v2 chứa mã thử nghiệm điều phối phiên bản cũ. Tách biệt với v3 và không tự khởi chạy.

Không kèm cơ sở dữ liệu, bản sao lưu khách hàng, thông tin đăng nhập hay lịch làm việc tự động.

## Khôi phục bộ công cụ theo yêu cầu

Cần Python 3.11 trở lên, Node.js 24 kèm npm và mạng khi cài. Windows mở KHOI-PHUC.cmd hoặc chạy `python khoi_phuc.py` ở thư mục gốc. Chương trình tạo môi trường Python riêng, cài các gói theo cấu hình, chuẩn bị trình duyệt rồi chạy kiểm thử trên dữ liệu tạm. Đã kiểm tra trên Linux, chưa chạy thực tế trên Windows. Không cài lịch nền và không đồng bộ tài khoản.

Để dùng Claude Code tại máy cá nhân, sau khi cài xong mở DANG-NHAP-CLAUDE.cmd và xác thực trong trình duyệt của máy đó. Đăng nhập chỉ áp dụng ở môi trường thực hiện. Không chia sẻ mã, không lưu khóa vào kho. Công cụ kiểm thử không gửi mã nguồn cho Claude. Git, Codex, kết nối GitHub và Desktop Commander được quản lý riêng.

Kết quả 22/12 ở KET-QUA-22-12.txt. Điểm hiệu năng chỉ phản ánh phiên đo thử.
