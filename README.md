# BAMBOO Voice

Phần mềm tạo giọng nói tiếng Việt chạy hoàn toàn trên máy tính (Windows có card NVIDIA, Mac chip Apple):
nhân bản giọng, đọc văn bản có cảm xúc, tạo hàng loạt, sửa âm thanh, lọc ồn, xuất phụ đề.

## Cài đặt

- **Windows:** tải bộ cài `BambooVoice-Setup-<phiên bản>.exe` ở mục [Releases](../../releases) rồi chạy.
- **Mac (chip Apple):** tải `BambooVoice-<phiên bản>-mac.zip` ở mục [Releases](../../releases), giải nén, kéo `BAMBOO Voice.app` vào Applications.

Lần mở đầu tiên phần mềm tự cài thư viện và tải model (cần Internet, khoảng 15–25 GB).

## Cập nhật

Phần mềm tự kiểm tra repo này (khi mở và mỗi 6 giờ). Khi có bản mới, đầu cửa sổ hiện thông báo
**"Có bản BAMBOO Voice x.y.z"** → bấm **Xem & cập nhật** → **Cập nhật ngay**. Phần mềm tự tải, chạy thử,
sao lưu bản cũ rồi khởi động lại. Giọng, file đã tạo, model và cài đặt giữ nguyên.
Bản mới lỗi thì phần mềm tự quay về bản cũ; cũng có nút **Quay về bản trước** trong Cài đặt → Cập nhật phần mềm.

## Phát hành bản mới (cho người phát triển)

1. Sửa mã trong `src/studio/`.
2. Tăng số phiên bản ở **cả 2 chỗ** (phải giống nhau, nếu không máy người dùng sẽ từ chối cập nhật):
   - `src/studio/server.py` → `APP_VERSION = "x.y.z"`
   - `version.json` → `"version": "x.y.z"`, ghi các thay đổi vào `"notes"`
3. Đẩy lên nhánh `main`. Mọi máy đang chạy BAMBOO Voice sẽ nhận thông báo trong vòng 6 giờ (hoặc ngay khi bấm Kiểm tra).

Tùy chọn trong `version.json`:
- `"pip": ["goi==phiên bản"]` – thư viện Python cần cài thêm trước khi chạy bản mới.
- `"min_launcher": "x.y.z"` – khi trình khởi động (Launcher.cs / mac/launcher.sh) đổi, máy có trình khởi động cũ hơn sẽ được báo tải bộ cài mới thay vì tự cập nhật.

Thay đổi ở `Launcher.cs`, `Setup.cs`, `mac/launcher.sh` không tự cập nhật được: cần đóng gói bộ cài mới
(`Dong-goi-bo-cai.bat` cho Windows, `Dong-goi-ban-Mac.bat` cho Mac) và đưa lên Releases.

## Cấu trúc

| Thư mục / file | Nội dung |
| --- | --- |
| `src/studio/` | Mã phần mềm (máy chủ Python + giao diện web) – phần được cập nhật tự động |
| `src/*.ps1`, `src/download_models.py` | Script cài đặt Windows, tải model |
| `Setup.cs`, `Launcher.cs`, `build.ps1` | Bộ cài và trình khởi động Windows |
| `mac/`, `build_mac.py` | Trình khởi động và cài đặt cho Mac |
| `version.json` | Số phiên bản mới nhất + ghi chú thay đổi (phần mềm đọc file này để biết có bản mới) |

## Model và giấy phép

Repo không chứa model. Phần mềm tải model khi cài:

| Thành phần | Dùng cho | Giấy phép |
| --- | --- | --- |
| [Fish Audio Drama-3](https://huggingface.co/OrbiqProject/drama-3-OMOE) qua [Orbiq Engine](https://github.com/OrbiqLabs/orbiq-engine) | Đọc giọng | Fish Audio Research License (phi thương mại) |
| [OmniVoice](https://github.com/k2-fsa/OmniVoice) (k2-fsa) | Nhân bản, phân tích giọng | Apache-2.0 |
| Whisper large-v3-turbo | Nhận dạng lời | MIT |
| MossFormer2, Demucs, DNSMOS | Lọc ồn, tách nhạc, chấm chất lượng | xem LICENSE trong từng thư mục |

Chỉ nhân bản giọng của người đã đồng ý.
