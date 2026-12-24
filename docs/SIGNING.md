# Khóa ký

Giữ khóa chính `EB2A222EDC43DDBF276A0DAF99BBEA16A5241423`. [Bản công khai](../keys/t3.asc) lấy từ Release rolling hiện hành và đối chiếu với Pages của ứng dụng. Kiểm tra bằng `gpg --show-keys --fingerprint keys/t3.asc` và nguồn độc lập. Không thay khóa khi chuyển kho.

Chỉ chủ khóa cấu hình [Actions secrets của packages](https://github.com/T3-project/packages/settings/secrets/actions) từ bản sao bảo mật. Bảo vệ main và quyền ghi repo trước khi cấu hình. Không đưa nội dung bí mật vào Git, artifact, log, chat hoặc tham số dòng lệnh.

| Secret | Nội dung |
| --- | --- |
| ARCH_GPG_PRIVATE_KEY | Một khóa chính ASCII-armored hiện có, gồm vật liệu ký |
| ARCH_GPG_PASSPHRASE | Passphrase một dòng của khóa |

Chỉ bước sign.sh nhận secrets. Script tắt trace, bỏ biến môi trường trước khi chạy tiến trình con, dùng GNUPGHOME tạm và stdin, kiểm tra fingerprint, ký detached và xác minh. Bước tạo snapshot xác minh lại bằng public key đã review. Thiếu một secret, sai fingerprint hoặc xác minh thất bại sẽ chặn publication. Database nhúng chữ ký từng gói. Database không có chữ ký riêng, nên HTTPS và bảo vệ quyền deploy vẫn cần thiết để chống thay đổi metadata.

Duy trì bản sao lưu, chứng chỉ thu hồi và lịch kiểm tra hạn dùng ngoại tuyến. Khi nghi ngờ lộ khóa, tắt T3_PUBLISH, kiểm tra run đang chạy, dừng phát hành, thông báo người dùng qua kênh độc lập và xử lý thu hồi cùng chủ khóa. Không tự đổi fingerprint hoặc hạ SigLevel. Chỉ gỡ secrets cũ ở rs_notes sau [cutover](MIGRATION.md) được xác nhận.
