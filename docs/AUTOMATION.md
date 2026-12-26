# Vận hành chuỗi phát hành T3

## Kiểm tra nhanh

Từ checkout của packages, dùng Python 3.11 trở lên và gh đã đăng nhập. Lệnh sau chỉ đọc dữ liệu công khai.

```sh
python3 -B .github/scripts/fleet.py
```

Bảng đối chiếu phiên bản Balanced và Lightweight mới nhất với lockfile npm và Cargo trên main từng app, bản rolling và catalog trên Pages. Mã thoát 0 khi khớp hoặc chủ động dừng. Mã khác 0 yêu cầu xem trạng thái dưới đây. Công cụ này kiểm tra phiên bản. Việc xác minh chữ ký và nội dung gói thuộc workflow xuất bản.

| Trạng thái | Cách kiểm tra |
| --- | --- |
| sdk | Kiểm tra PR cập nhật SDK, phiên bản npm và Rust cùng Quality trên đúng SHA của PR. |
| main | Main đã tiến so với gói trên Pages. Xem lượt Release mới nhất trước khi gửi lại. |
| distribution | Rolling khác bản đã triển khai. Đợi Release thành công, kiểm tra Notify T3 Packages rồi chạy đồng bộ nếu cần. |
| installers | Một nền tảng trong registry chưa có tệp hợp lệ trên web. Đối chiếu release-manifest.json và digest của asset. |
| missing, unregistered | Kiểm tra registry và lần triển khai Pages gần nhất. |
| unverified | Kiểm tra khả năng truy cập, phản hồi API, hạn mức và cấu trúc lockfile. |
| paused | Dừng ở bản đã ký theo yêu cầu của chủ dự án. |

## Kiểm tra đường gửi sự kiện

Dùng tài khoản quản trị có quyền đọc danh sách cài đặt GitHub Apps của tổ chức và biến Actions cấp repo. Từ thư mục packages chạy lệnh chỉ đọc sau.

```sh
python3 -B .github/scripts/fleet.py --automation
```

Bảng đầu kiểm tra phiên bản. Bảng sau đối chiếu công tắc xuất bản, Client ID cấp repo, quyền được cấp cho từng App và bước gửi thông báo của bản Arch đang phục vụ. Kiểm tra cả hai bảng, kể cả khi gói hiện tại đã khớp nhờ cron. Lệnh trả mã khác 0 nếu phát hiện lỗi hoặc thiếu bằng chứng. Công cụ không in giá trị biến, không yêu cầu token mới và không phát sự kiện.

| Kết quả | Cách đọc |
| --- | --- |
| enabled, disabled | `T3_PUBLISH` trong packages phải bằng `true` để xuất bản. |
| missing, installation-not-found | Thiếu biến cấp repo hoặc Client ID không khớp một App đã cài vào tổ chức. |
| wrong-account-or-suspended, all-repositories, unexpected-permissions | Rà tài khoản, tình trạng cài đặt, phạm vi repo và quyền theo bảng bên dưới. |
| shared-roles, policy-limit | Hai vai trò dùng chung Client ID hoặc số workflow cần tin cậy đã vượt giới hạn của một App. |
| configured | Client ID, trạng thái cài đặt, chế độ chọn repo và quyền khớp. Vẫn phải xác nhận danh sách repo đích và thử chính sách OIDC bằng workflow thật. |
| sent, skipped | Đã gọi thành công hoặc đã bỏ qua bước gửi trong lần thử mới nhất của Notify ứng với commit đang phân phối. Sau khi sửa quyền, kết quả của lần cũ vẫn giữ nguyên tới khi chạy lại. Xem thêm lượt nhận bên packages. |
| unverified, no-matching-run, no-deployed-commit | Thiếu quyền đọc, API lỗi, không có bước gửi đúng tên, không tìm thấy run đúng commit hoặc chưa có bản trên Pages. Kiểm tra lịch sử Actions trước khi kết luận. |

## Cấp quyền cho hai luồng

Đăng ký hai GitHub Apps riêng thuộc T3-project. Hai liên kết trong bảng mở [biểu mẫu điền trước](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-using-url-parameters). Kiểm tra quyền, chọn **Only on this account**, tắt webhook rồi chọn **Install App** và **Only select repositories**. Để bắt đầu với Notes, chỉ chọn các repo trong bảng. Quyền Metadata chỉ đọc được GitHub cấp tự động.

| Biểu mẫu | Cài vào repo đích | Quyền cần ghi | Repo đặt biến Client ID |
| --- | --- | --- | --- |
| [T3 Project Dispatch](https://github.com/organizations/T3-project/settings/apps/new?name=T3%20Project%20Dispatch&url=https%3A%2F%2Fgithub.com%2FT3-project%2Fpackages&public=false&webhook_active=false&actions=write) | packages, rs_notes và rs_calculator | Actions | T3_APP_CLIENT_ID trong pleiadesUIKit, rs_notes và rs_calculator |
| [T3 Project SDK Updater](https://github.com/organizations/T3-project/settings/apps/new?name=T3%20Project%20SDK%20Updater&url=https%3A%2F%2Fgithub.com%2FT3-project%2FpleiadesUIKit&public=false&webhook_active=false&contents=write&pull_requests=write) | rs_notes và rs_calculator | Contents, Pull requests | T3_UPDATER_CLIENT_ID trong rs_notes và rs_calculator |

Trong Settings của tổ chức, vào **Developer settings → Registered GitHub Apps → Edit → Credentials → Workload federation → New policy**. Chọn GitHub Actions, giữ issuer mặc định, nhánh `main` và **Selected events**. Mỗi hàng dưới là một chính sách riêng. Chọn repo nguồn và nhập đường dẫn tệp vào hai trường tương ứng. Workflow khớp chính sách có thể [đổi danh tính OIDC lấy token ngắn hạn](https://github.com/actions/create-github-app-token/tree/acaece7d8da19e4b5d04e168913c70a76932682e#create-a-token-using-github-actions-oidc).

| App | Repo nguồn | Tệp workflow | Sự kiện |
| --- | --- | --- | --- |
| Dispatch | T3-project/pleiadesUIKit | `.github/workflows/notify-consumers.yml` | workflow_run, workflow_dispatch |
| Dispatch | T3-project/rs_notes | `.github/workflows/notify-packages.yml` | workflow_run |
| Dispatch | T3-project/rs_calculator | `.github/workflows/notify-packages.yml` | workflow_run |
| SDK Updater | T3-project/rs_calculator | `.github/workflows/update-sdk.yml` | workflow_dispatch, schedule |
| SDK Updater | T3-project/rs_notes | `.github/workflows/update-sdk.yml` | workflow_dispatch, schedule |

Bảo vệ main, workflow phát hành và registry. Không cấp quyền sửa mã ở packages cho bot cập nhật. Không lưu PAT cá nhân, khóa App hay bản sao khóa GPG trong app.

### Khi có thêm ứng dụng

[GitHub giới hạn mỗi App ở 10 chính sách](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/creating-a-workload-federation-policy-for-a-github-app). Mỗi chính sách khớp một workflow cấp cao nhất của một repo trên một nhánh. Workflow được tin cậy có thể yêu cầu mọi quyền của App đã cài. Hai App trên đủ cho SDK và tối đa 9 ứng dụng cùng nhóm tin cậy nếu không có thêm chính sách nào.

Khi vượt ngưỡng hoặc tách nhóm duy trì, dành một Dispatch cho SDK gửi tới các repo nhận SDK. Chia các repo gửi thông báo về packages thành nhóm tối đa 10, mỗi nhóm có một Dispatch chỉ cài trên packages. Tương tự, tạo SDK Updater riêng cho từng nhóm tối đa 10 ứng dụng và chỉ cài vào các repo của nhóm đó. Đặt Client ID theo từng repo nguồn. Các nhóm vẫn dùng chung một kho Pacman.

### Cấu hình biến

Sau khi cài và thiết lập chính sách, đặt hai Client ID công khai dưới dạng repository variables. Thay hai Client ID mẫu bằng thông tin thật.

```sh
gh variable set T3_APP_CLIENT_ID --repo T3-project/pleiadesUIKit --body CLIENT_ID_DIEU_PHOI
gh variable set T3_APP_CLIENT_ID --repo T3-project/rs_notes --body CLIENT_ID_DIEU_PHOI
gh variable set T3_APP_CLIENT_ID --repo T3-project/rs_calculator --body CLIENT_ID_DIEU_PHOI
gh variable set T3_UPDATER_CLIENT_ID --repo T3-project/rs_calculator --body CLIENT_ID_CAP_NHAT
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
