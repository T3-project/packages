# Vận hành CI/CD

## Thiết lập

1. Cho phép GitHub Actions, bảo vệ main và review thay đổi workflow, scripts, khóa và registry. Chọn **Settings → Pages → Source → GitHub Actions**. Giới hạn environment github-pages ở nhánh main theo [hướng dẫn Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
2. Cấu hình [hai signing secrets](SIGNING.md) tại packages. Kiểm tra workflow **Validate**. Không đặt token ghi chéo repository.
3. Chỉ sau khi được phép phát hành, đặt repository variable `T3_PUBLISH=true`. Việc này cho phép cả lịch tự động. Chạy **Actions → T3 Arch repository → Run workflow** trên main. Tránh bật biến nếu chưa muốn phát hành. Tắt biến để ngăn các lượt mới, kiểm tra riêng lượt đang chạy.
4. Kiểm tra Releases, job Pages và các bước [xác nhận HTTPS](MIGRATION.md). Sau khi cập nhật installer, tài liệu trên Pages hoặc registry mà version giữ nguyên, chạy thủ công để dựng lại snapshot.

| Job | Quyền | Mục đích |
| --- | --- | --- |
| Validate / test | contents read | PR và main, actionlint, ShellCheck, registry, fingerprint, unittest. Không nhận signing secrets. |
| synchronize | contents read | Chạy phút 17 và 47 UTC mỗi giờ hoặc thủ công. Đọc release, kiểm tra gói ngoại tuyến, ký và đóng gói snapshot. |
| publish | contents write | Tạo Release mới, xác nhận digest. |
| pages | contents read, pages write, id-token write | Kiểm tra trạng thái rồi deploy một artifact hoàn chỉnh. |

Các action ghim theo commit. Image Arch ghim theo digest, cập nhật package bằng pacman -Syu trong image. Dockerfile dùng pacman -Qo kiểm tra nguồn công cụ, gồm repo-add và vercmp từ pacman, cmp từ diffutils, bsdtar từ libarchive, gpg từ gnupg và sha256sum từ coreutils. Lịch có thể trễ. [Concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) cho phép một lượt chạy và một lượt chờ, thay lượt chờ cũ bằng lượt mới. Lượt mới tự đọc lại nguồn. Không đổi concurrency group khi còn lượt cũ.

## Thông báo bản phát hành ứng dụng

Sau khi Release trên main thành công, workflow của ứng dụng dùng GitHub App với quyền Actions write trên packages để gọi workflow_dispatch cho publish.yml trên main. Truyền source_id dưới dạng chuỗi thập phân đúng với repository_id đang bật trong registry. Không truyền URL tải, token, checksum hay phiên bản. Không dùng quyền ghi Contents để kích hoạt kho.

Workflow kiểm tra lại tất cả nguồn và chỉ ký khi có gói mới. Một lượt đang chạy và một lượt chờ có thể gom nhiều thông báo. Nếu hai lần gọi cùng chỉ đến bản đã phân phối đúng, lần thứ hai không deploy. Lịch định kỳ xử lý mất sự kiện. Để trống source_id khi chạy thủ công để buộc dựng lại snapshot, kể cả khi chỉ thay đổi website.

## Kiểm tra trước khi ký

Chạy [validation](../README.md) và các lệnh sau ở checkout sạch có gh đã đăng nhập và Python 3.11 trở lên. Dùng thư mục tạm để tách dữ liệu tải về. Lệnh prepare chỉ đọc GitHub.

```bash
src=$PWD
scratch=$(mktemp -d)
(
  cd "$scratch" || exit
  python3 -B "$src/.github/scripts/sync.py" prepare
  docker run --rm --network none -v "$src:/src:ro" -v "$scratch/work:/src/work:ro" t3 python -B .github/scripts/snapshot.py check
)
```

Trước lần phát hành đầu tiên, khi chỉ có rs-notes và rolling vẫn chứa chữ ký cũ, có thể dựng snapshot thử từ đúng chữ ký đó. Không gắn thư mục hệ thống host vào container. Bước pacman-key --init khởi tạo keyring Pacman nội bộ của container.

```bash
gh release download rolling -R T3-project/rs_notes -p "$(basename "$scratch"/work/*.zst).sig" -D "$scratch/work"
docker run --rm -v "$src:/src:ro" -v "$scratch/work:/fixture:ro" t3 bash -ec '
  cd /root
  cp -r /fixture work
  python -B /src/.github/scripts/snapshot.py build
  pacman-key --init
  pacman-key --populate archlinux
  T3_DISPOSABLE=yes bash /src/tests/arch.sh
'
```

Test dùng bản sao file để mô phỏng curl, HTTP loopback cho Pacman và gói local thấp hơn cho nâng cấp. Không thay thế kiểm thử production. Chỉ chạy tests/arch.sh trong container dùng một lần vì nó sửa pacman.conf và cài, gỡ ứng dụng ở đó.

## Khi chỉ một ứng dụng lỗi

Workflow ghi cảnh báo và tên gói vào phần tóm tắt nếu nguồn không xác minh được, phiên bản lùi, digest thay đổi hoặc metadata gói mới sai. Nếu đã có bản ký hợp lệ, kho giữ bản đó. Ứng dụng mới lỗi chưa được đưa vào chỉ mục. Các ứng dụng còn lại tiếp tục cập nhật. Kiểm tra nguồn rồi chạy thủ công hoặc chờ lượt tiếp theo.

Sai lệch lịch sử trung tâm, chữ ký cũ, thay đổi nguồn đang phát hành sau khi chốt snapshot hoặc lỗi toàn vẹn staging sẽ dừng lần công bố. Không deploy kho rỗng hay làm mất gói đã lưu vì nguồn tạm thời gián đoạn.

## Xử lý lỗi

- **Source mismatch, stale hoặc run chưa thành công**. Kiểm tra tag, SHA, tên release, [workflow runs](https://docs.github.com/en/rest/actions/workflow-runs) và quyền đọc repo. Chờ run hoàn tất. Nếu nhánh đã tiến, phát hành từ HEAD mới.
- **Checksum, key hoặc metadata sai**. Dừng và kiểm tra nguồn, [digest của asset](https://docs.github.com/en/rest/releases/assets), file và fingerprint. Nếu đã phát hành, sửa lỗi dưới version cao hơn.
- **Gián đoạn upload**. Kiểm tra draft và các asset đã ghi. Không tự xóa hoặc ghi đè. Chủ dự án cần kiểm tra, khôi phục đúng cặp asset và JSON trước khi chạy lại. Release hoàn chỉnh được dùng lại.
- **Pages lỗi sau khi lưu Release**. Kiểm tra Source, quyền và environment. Khi phiên bản không đổi, lượt theo lịch kiểm tra t3.db, t3.files, SHA-256, chữ ký nhúng và tách rời cùng dữ liệu gói qua HTTPS. Nếu sau hai lần kiểm tra vẫn lệch, workflow dựng lại Pages từ Releases đã ký. Có thể chạy thủ công trên HEAD để phục hồi ngay, kể cả khi artifact hết hạn. Sau deploy, job Pages thử xác minh tối đa sáu lần để chờ cache cập nhật. Nếu vẫn lỗi, job báo thất bại.
- **Database lỗi hoặc thiếu lịch sử**. Giữ Pages cũ. Kiểm tra từng tag, metadata, cặp gói và chữ ký. Khôi phục đúng byte từ backup đã xác minh. Không reset lịch sử hoặc bỏ qua lỗi. Nếu thay đổi mã gây lỗi, revert qua PR rồi chạy thủ công.

## Trang tải ứng dụng

Trang HTML và catalog.json được sinh ngoại tuyến từ registry và plan.json. Màu của balanced.css lấy từ packages/design/tokens.json của Pleiades, phiên bản nguồn được ghi ở đầu tệp. Không có Tauri hoặc mã JavaScript của ứng dụng trên trang. Bộ lọc là tùy chọn, liên kết tải và hướng dẫn vẫn dùng được khi tắt JavaScript.

Khi cập nhật thông tin ứng dụng, gửi PR sửa config/applications.json. Có thể thêm artwork với hai đường dẫn PNG icon và preview tương đối trong repo ứng dụng. Trang dùng đúng commit của gói Arch. Để đổi mẫu HTML hoặc CSS, sau khi merge chạy publish.yml trên main và để trống source_id. Kiểm tra trang chính, trang ứng dụng, catalog.json, khóa, database và chữ ký sau khi triển khai.

Với Windows, DEB và RPM, chỉ đưa liên kết trực tiếp tới tài sản GitHub khi manifest khớp commit, phiên bản, kênh, tên file, dung lượng và SHA-256 của bản do bot phát hành. Stable cần lượt phát hành thành công từ tag. Kho Pacman chỉ chạy rolling. Khi nguồn lỗi hoặc bị tạm dừng, trang vẫn có gói Arch đã ký cuối và liên kết lịch sử. Theo dõi dung lượng site trước khi thêm ứng dụng lớn, mỗi app có thể giữ bốn phiên bản Arch. Bộ cài khác nằm ở repo ứng dụng.
