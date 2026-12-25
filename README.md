# T3 Packages

Kho Pacman dùng chung cho ứng dụng T3 Project trên **Arch Linux x86_64**. Thêm `[t3]` một lần, sau đó dùng Pacman để cài và cập nhật từng ứng dụng. Ứng dụng đầu tiên là [rs-notes](https://github.com/T3-project/rs_notes), kênh rolling.

[Trang tải ứng dụng](https://t3-project.github.io/packages/) tổng hợp gói Arch đã ký và liên kết tới bộ cài đã đối chiếu với manifest từ GitHub Releases. Người dùng kho [rs-notes] cũ hãy [chuyển sang kho chung](docs/MIGRATION.md).

- [Cài đặt và cập nhật](docs/ARCH_INSTALL.md) · [Chuyển kho và hoàn tác](docs/MIGRATION.md)
- [Thiết lập bot, trạng thái ứng dụng và cách gửi lại sự kiện](docs/AUTOMATION.md)
- [Kiến trúc](docs/ARCHITECTURE.md) · [CI/CD và khôi phục](docs/CI_CD.md)
- [Ký gói](docs/SIGNING.md) · [Thêm ứng dụng](docs/ADDING_APPLICATION.md)

Fingerprint khóa chính là `EB2A222EDC43DDBF276A0DAF99BBEA16A5241423`. Đối chiếu độc lập trước khi tin cậy [khóa công khai](keys/t3.asc).

## Vận hành

[Registry](config/applications.json) liệt kê nguồn được phép. Workflow đọc GitHub Releases công khai khi nhận thông báo hoặc theo lịch dự phòng, xác minh gói, ký và lưu từng phiên bản trong [Releases](https://github.com/T3-project/packages/releases). Pages phục vụ snapshot chung. Git chỉ lưu mã, cấu hình, tài liệu và khóa công khai. DEB, RPM và Windows tiếp tục được phân phối bởi ứng dụng.

Chạy kiểm thử cục bộ từ root repo với Docker.

```bash
docker build -t t3 .github/scripts
docker run --rm -v "$PWD:/src:ro" t3 bash -ec '
  pacman -S --needed --noconfirm actionlint shellcheck python-yaml
  actionlint .github/workflows/*.yml
  shellcheck install.sh .github/scripts/*.sh tests/*.sh
  python -B .github/scripts/snapshot.py config
  python -B -m unittest discover -s tests -v
'
```

## Thành phần Pleiades

Các màu trong balanced.css lấy từ Pleiades Balanced SDK của T3 Project. [Bản sao Apache-2.0](third_party/pleiades/LICENSE) đi kèm phần SDK đó. Việc sử dụng các thành phần SDK không thay đổi giấy phép của mã phân phối, ứng dụng hoặc các bộ cài.
