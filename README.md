# CO3007 · Đánh giá hiệu năng hệ thống

Nhóm YY-9B dùng mô phỏng sự kiện rời rạc trên BkitEvsim để so sánh ba cách tổ chức CPU của một web server bất đồng bộ. Event Loop có một worker, mô hình Bun có nhiều hàng riêng và mô hình Loom dùng chung một hàng. Các chỉ số trong báo cáo là số đo trên mô hình.

## Chạy và demo

Mở terminal tại thư mục mã nguồn `SPE-dev/` có `Makefile` và `requirements.txt`. Dùng một môi trường Python riêng và chạy:

```sh
python -m pip install -r requirements.txt
python -X utf8 -m pytest tests
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf
```

Hướng dẫn sử dụng có ví dụ chạy hai kiến trúc trên cùng một seed và các lệnh GNU Make tương ứng. [Hướng dẫn sử dụng](docs/user_manual.md) · [Kiến trúc và phân tích kết quả](docs/architecture.md)

## Dữ liệu và phạm vi kết quả

Năm CSV workload có **124 dòng tổng hợp**, gồm **120 bộ tham số khác nhau** sau khi gộp các điểm giao của hai nhánh quét. Mỗi dòng tổng hợp dùng 10 seed từ 100 đến 109. Dữ liệu thô có 1.240 dòng theo seed. Bảng kiểm chứng trạm đơn có 18 dòng, mỗi dòng dùng 15 seed từ 1 đến 15. Cả 18 dòng đạt quy tắc sai số của chương trình, trong đó xác suất từ chối có thể được xét bằng sai số tuyệt đối. Ở 15/18 dòng, CI95 của cả bốn đại lượng chứa nghiệm tương ứng. [Dữ liệu từng seed](results/raw_seed_runs.csv) · [Bảng kiểm chứng](results/verification_summary.csv)

Lưới triển khai phủ một phần E1, E2 và E4 trong thiết kế. Dữ liệu E3 gồm các lát cắt độ nhạy ở 6.000 và 7.000 req/s. Ma trận E3 của ba hệ ở cùng 160 req/s và tám tổ hợp E6 vẫn cần lượt chạy riêng. CSV lưu p99 toàn hành trình, còn tiêu chí khi I/O bằng 200 ms cần p99 riêng tại CPU. [Đối chiếu từng thí nghiệm với CSV](docs/architecture.md#experiments)

## Hồ sơ nộp bài

Thư mục `Spe-Ass-final-YY9B/` chứa bản sao mã nguồn tại `SPE-dev/` và sáu tài liệu dưới đây. Các đường dẫn trong bảng được tính từ **gốc hồ sơ nộp**, cũng là thư mục cấp đầu sau khi giải nén.

| Nội dung | Đường dẫn trong hồ sơ |
|---|---|
| Thiết kế Phase 1 | `The Phase 1 submission/Spe-Ass-Spec-YY9B.pdf` |
| Kiến trúc và sơ đồ lớp | `Architecture and class diagrams/Architecture-and-class-diagrams.pdf` |
| Mô tả workload | `A description of the workload/Workload.pdf` |
| Thiết kế và phạm vi thí nghiệm | `A description of the experiments/Experiments.pdf` |
| Kiểm chứng và đánh giá | `Validation and evaluation/Validation-and-evaluation.pdf` |
| Hướng dẫn sử dụng | `A user manual/User-manual.pdf` |

Từ thư mục mã nguồn trong workspace, chạy `make pack` hoặc `make pack GROUP=YY9B`. Tệp nộp `Spe-Ass-final-YY9B.zip` nằm cạnh thư mục `Spe-Ass-final-YY9B/`.

## Cấu trúc mã nguồn

| Thành phần | Nội dung |
|---|---|
| [apps/](apps/) | Chạy mô phỏng, sinh số liệu thí nghiệm và vẽ hình |
| [bkitevsim/](bkitevsim/) | Lõi DES, bộ lập lịch sự kiện và hàng đợi |
| [scenarios/](scenarios/) | Tham số tải, các lớp mô hình và nghiệm giải tích |
| [tests/](tests/) | Kiểm thử mô hình, bất biến và khả năng tái lập |
| [results/](results/) | Bảy CSV đã bàn giao |
| [results/figures/](results/figures/) | Biểu đồ PNG/PDF và bảng tổng hợp từ CSV |
| [docs/](docs/) | Tài liệu kiến trúc, hướng dẫn sử dụng và hai sơ đồ tại `diagrams/` |
