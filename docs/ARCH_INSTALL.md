# Cài ứng dụng trên Arch Linux x86_64

Dùng sau khi kho T3 được công bố. Cần Bash, Pacman với keyring đã khởi tạo, pacman-key, pacman-conf, GnuPG, curl, libarchive, diffutils và các công cụ cơ bản của Arch. Dùng tài khoản thường có sudo. Không cần tài khoản GitHub hay công cụ build.

## Thiết lập một lần

Tải vào thư mục riêng để tránh trùng tên trong /tmp. Đọc script và đối chiếu fingerprint với thông báo độc lập của chủ khóa.

```bash
work=$(mktemp -d)
curl -fsSLo "$work/t3-install.sh" https://t3-project.github.io/packages/install.sh
less "$work/t3-install.sh"
bash "$work/t3-install.sh"
```

Fingerprint cần thấy là `EB2A222EDC43DDBF276A0DAF99BBEA16A5241423`. Dừng nếu khác. Script tải key, database và một gói để xác minh checksum và chữ ký nhúng. Nó hỏi trước khi chuyển kho hoặc tin cậy khóa mới. Local-sign cho phép Pacman tin các gói do chủ khóa ký trên hệ thống. Khóa đã được tin cậy sẽ được dùng lại.

Script chỉ cấu hình kho. Nếu cần sửa cấu hình, script in đường dẫn backup rồi thay file bằng thao tác rename. Kết quả trong /etc/pacman.conf giữ nguyên biến `$arch`.

```ini
[t3]
SigLevel = Required DatabaseOptional
Server = https://t3-project.github.io/packages/arch/$arch
```

## Cài và cập nhật

```bash
sudo pacman -Syu rs-notes
sudo pacman -Syu
```

Lệnh đầu cài cùng cập nhật hệ thống. Dùng lệnh sau cho lần cập nhật tiếp theo. Để gỡ riêng ứng dụng dùng `sudo pacman -R rs-notes`. Không xóa thư mục Markdown hay dữ liệu của `dev.moc.notes`.

Nếu gặp 404, kiểm tra thông báo triển khai, URL và [hướng dẫn migration](MIGRATION.md). Khi database cache quá cũ, chỉ sau khi xác nhận kho hoạt động, dùng `sudo pacman -Syyu` để làm mới toàn bộ. Nếu key hết hạn, bị thu hồi hoặc chữ ký lỗi, dừng, kiểm tra giờ hệ thống và báo chủ khóa. Giữ yêu cầu chữ ký [theo pacman.conf](https://man.archlinux.org/man/pacman.conf.5.en).
