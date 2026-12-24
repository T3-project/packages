# Chuyển từ [rs-notes] sang [t3]

## Người dùng

Giữ kho đang hoạt động đến khi T3 công bố cutover. Nếu URL trước transfer trả 404, đổi riêng Server trong khối [rs-notes] thành `https://t3-project.github.io/rs_notes/$arch`. Giữ yêu cầu chữ ký.

Sau thông báo, chạy [installer](ARCH_INSTALL.md). Nó nhận diện cả URL trước và sau transfer, kiểm tra gói mới rồi hỏi trước khi vô hiệu hóa khối cũ. Từ chối để giữ nguyên. Trường hợp server tùy chỉnh hoặc khối nằm trong file Include, kiểm tra thủ công. Không gỡ rs-notes. Tên gói và identifier dev.moc.notes giữ nguyên.

Để quay lại khi kho trước vẫn hoạt động, đối chiếu backup được in khi cài với /etc/pacman.conf hiện tại. Dùng sudoedit để phục hồi riêng khối cũ, sửa URL sau transfer nếu cần và vô hiệu hóa [t3] nếu muốn ngừng mọi ứng dụng T3. Không ghi đè thay đổi khác. Kiểm tra bằng `pacman-conf --repo-list`. Không xóa khóa dùng chung.

Để quay về phiên bản phần mềm cũ, sao lưu ghi chú, đóng ứng dụng, kiểm tra tương thích và tải đúng cặp gói cùng chữ ký từ [Releases](https://github.com/T3-project/packages/releases). Xác minh bằng `sudo pacman-key --verify "$pkg.sig" "$pkg"` rồi mới chạy `sudo pacman -U "./$pkg"` với pkg là tên tệp. Pacman có thể nâng cấp lại vào lần tiếp theo. Khắc phục lâu dài bằng bản có version cao hơn.

## Chủ dự án

1. Review và merge PR packages trước. Xác nhận Source GitHub Actions, policy main, signing secrets và quyền theo [CI/CD](CI_CD.md). Giữ nguyên hệ thống cũ.
2. Sau phê duyệt publication, kích hoạt T3_PUBLISH và chạy thủ công. Xác nhận tag Arch với SHA, chữ ký và một snapshot Pages đầy đủ.
3. Trên Arch x86_64 sạch, tải qua HTTPS và đối chiếu fingerprint, database, package và chữ ký. Kiểm tra installer trước khi chạy.

```bash
base=https://t3-project.github.io/packages
work=$(mktemp -d)
cd "$work" || exit
curl -fsSLo t3.asc "$base/keys/t3.asc"
gpg --show-keys --fingerprint t3.asc
curl -fsSLo t3.db "$base/arch/x86_64/t3.db"
bsdtar -tf t3.db
curl -fsSLo install.sh "$base/install.sh"
less install.sh
bash install.sh
sudo pacman -Syu rs-notes
pacman -Qk rs-notes
```

4. Trên máy thử thứ hai đang dùng kho trước, kiểm tra cả từ chối và đồng ý migration, chạy lại installer, xác nhận không hỏi lại khóa đã trust. Kiểm tra nâng cấp khi có version mới và xác nhận dữ liệu sau khi gỡ trong môi trường thử.
5. Tích hợp PR rs_notes, kiểm tra Release mới, lần đồng bộ theo lịch và nâng cấp. Cập nhật thông báo, hướng dẫn và quan sát người dùng chuyển đổi.
6. Chỉ sau xác nhận riêng của chủ dự án mới dừng signing và deploy cũ, gỡ signing secrets khỏi rs_notes. Giữ lịch sử, khóa công khai và kênh thông báo. Nếu có lỗi trước đó, tắt T3_PUBLISH và giữ kho trước hoạt động.
