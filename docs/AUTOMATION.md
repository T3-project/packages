# Vận hành chuỗi phát hành T3

## Kiểm tra nhanh

Từ checkout của packages, dùng Python 3.11 trở lên và gh đã đăng nhập. Lệnh sau chỉ đọc dữ liệu công khai.

```sh
python3 -B .github/scripts/fleet.py
```

Bảng đối chiếu phiên bản Balanced mới nhất với lockfile npm và Cargo trên main từng app, bản rolling và catalog trên Pages. Mã thoát 0 khi khớp hoặc chủ động dừng. Mã khác 0 yêu cầu xem trạng thái dưới đây. Công cụ này kiểm tra phiên bản. Việc xác minh chữ ký và nội dung gói thuộc workflow xuất bản.

| Trạng thái | Cách kiểm tra |
| --- | --- |
| sdk | Kiểm tra PR cập nhật SDK, phiên bản npm và Rust cùng Quality trên đúng SHA của PR. |
| main | Main đã tiến so với gói trên Pages. Xem lượt Release mới nhất trước khi gửi lại. |
| distribution | Rolling khác bản đã triển khai. Đợi Release thành công, kiểm tra Notify T3 Packages rồi chạy đồng bộ nếu cần. |
| installers | Một nền tảng trong registry chưa có tệp hợp lệ trên web. Đối chiếu release-manifest.json và digest của asset. |
| missing, unregistered | Kiểm tra registry và lần triển khai Pages gần nhất. |
| unverified | Kiểm tra khả năng truy cập, phản hồi API, hạn mức và cấu trúc lockfile. |
| paused | Dừng ở bản đã ký theo yêu cầu của chủ dự án. |

## Cấp quyền cho hai luồng

Tạo hai [GitHub Apps riêng của tổ chức](https://github.com/organizations/T3-project/settings/apps/new). Chọn chỉ cài trên T3-project, tắt webhook không dùng. Chọn cài vào đúng repo đích và cấu hình [workload federation cho GitHub Actions](https://github.com/actions/create-github-app-token/tree/acaece7d8da19e4b5d04e168913c70a76932682e#create-a-token-using-github-actions-oidc). Dùng OIDC để đổi danh tính của đúng workflow lấy token cài đặt ngắn hạn. Các job tương ứng khai báo id-token write.

| App | Cài vào repo đích | Quyền cần ghi | Repo đặt biến Client ID |
| --- | --- | --- | --- |
| Điều phối | packages và các ứng dụng nhận SDK | Actions | T3_APP_CLIENT_ID trong pleiadesUIKit và từng app gửi thông báo |
| Cập nhật | Chỉ các ứng dụng tham gia cập nhật | Contents, Pull requests | T3_UPDATER_CLIENT_ID trong từng app |

Giới hạn chính sách tin cậy theo tổ chức, repo nguồn, ref refs/heads/main và workflow_ref đầy đủ. Tạo các quy tắc riêng, tránh ghép sai cặp nguồn và workflow.

| App | Workflow được tin cậy | Sự kiện |
| --- | --- | --- |
| Điều phối | T3-project/pleiadesUIKit/.github/workflows/notify-consumers.yml@refs/heads/main | workflow_run, workflow_dispatch |
| Điều phối | T3-project/rs_notes/.github/workflows/notify-packages.yml@refs/heads/main | workflow_run |
| Cập nhật | T3-project/rs_notes/.github/workflows/update-sdk.yml@refs/heads/main | workflow_dispatch, schedule |

Với app mới, bổ sung repo tương ứng và rà quyền trên từng workflow. Không cấp quyền sửa mã ở packages cho bot cập nhật. Bảo vệ main, workflow phát hành và registry. Không lưu PAT cá nhân, khóa App hay bản sao khóa GPG trong app. Khi mở rộng ra nhiều nhóm duy trì mã, tách App điều phối theo ranh giới tin cậy để từng nhóm chỉ có quyền ở đích cần thiết.

Sau khi cài và thiết lập chính sách, đặt hai Client ID công khai dưới dạng repository variables. Thay hai Client ID mẫu bằng thông tin thật.

```sh
gh variable set T3_APP_CLIENT_ID --repo T3-project/pleiadesUIKit --body CLIENT_ID_DIEU_PHOI
gh variable set T3_APP_CLIENT_ID --repo T3-project/rs_notes --body CLIENT_ID_DIEU_PHOI
gh variable set T3_UPDATER_CLIENT_ID --repo T3-project/rs_notes --body CLIENT_ID_CAP_NHAT
```

## Thử lại từng bước

Chạy lệnh cho đúng bước bị thiếu. Các lệnh dưới có thể kích hoạt cập nhật, ký và triển khai thật.

```sh
gh workflow run notify-consumers.yml -R T3-project/pleiadesUIKit --ref main
gh workflow run update-sdk.yml -R T3-project/rs_notes --ref main
gh workflow run publish.yml -R T3-project/packages --ref main -f source_id=1483866282
gh workflow run migration.yml -R T3-project/packages --ref main
```

1. SDK đã phát hành phải có tag, manifest, SHA256SUMS, changelog và sáu gói. Một thay đổi tài liệu không tạo bản mới. Xem [quy trình SDK](https://github.com/T3-project/pleiadesUIKit/blob/main/docs/RELEASE.md).
2. Kiểm tra job notify theo từng ứng dụng và run update-sdk.yml tại đích. Khi đã cùng phiên bản, chỉ job resolve chạy. Nếu cần nâng cấp, kiểm tra PR do bot tạo, thay đổi dependency, Quality, điều kiện merge và lượt Release kế tiếp. Xem [quy trình Notes](https://github.com/T3-project/rs_notes/blob/main/docs/CI_CD.md).
3. Kiểm tra bước cấp token và gọi publish.yml. Một job có cảnh báo thiếu biến vẫn có thể xanh dù đã bỏ qua dispatch. Đối chiếu source_id và sự xuất hiện của lượt chạy ở packages. T3 chỉ tin registry và bằng chứng trên GitHub.
4. Sau deploy, kiểm tra [catalog](https://t3-project.github.io/packages/catalog.json), t3.db, t3.files và gói có chữ ký. Đối chiếu các bộ cài ngoài Arch với SHA-256 trên trang. Dùng Pacman migration để thử cài sạch và nâng cấp. Không chạy script kiểm thử xóa cài đặt trên máy người dùng.

Khi mất sự kiện, Notes kiểm tra SDK lúc 03:23 và 15:23 UTC, packages kiểm tra vào phút 17 và 47 mỗi giờ. GitHub có thể trì hoãn lịch. Khi phát hành lỗi, giữ bản đã ký gần nhất, xử lý theo [CI/CD](CI_CD.md) rồi tăng version. Đặt paused trong registry để tạm dừng một app. Tắt T3_PUBLISH để dừng xuất bản chung và kiểm tra riêng lượt đang chạy. Chỉ quay lại mã trước qua PR, giữ nguyên lịch sử release và tag.
