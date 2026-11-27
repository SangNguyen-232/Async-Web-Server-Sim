# Hướng dẫn sử dụng

Các lệnh dưới đây chạy từ thư mục mã nguồn `SPE-dev/`, nơi chứa [Makefile](../Makefile) và [requirements.txt](../requirements.txt). Các đường dẫn nội bộ cũng dùng được khi mở bản sao mã nguồn trong hồ sơ đã giải nén.

## Cài đặt và kiểm thử

Bản bàn giao đã được kiểm tra bằng Python 3.13. Trên Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -X utf8 -m pytest tests
```

Nếu PowerShell hạn chế kích hoạt môi trường, dùng trực tiếp `.\.venv\Scripts\python.exe` ở các lệnh Python. Trên Linux hoặc macOS:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -X utf8 -m pytest tests
```

## Demo hàng chung và hàng riêng

Từ terminal đã kích hoạt môi trường, gõ `python`, dán đoạn sau rồi nhấn Enter ở dòng trống cuối vòng lặp. Cả hai cấu hình dùng cùng tải 7.000 req/s, tám worker, tổng sức chứa 160 và cùng seed.

```python
from apps.simulator_app import run_simulation
from scenarios.config import SimConfig

for arch in ("shared", "partitioned"):
    cfg = SimConfig(
        gamma=7000, c=8, K=160, s=0.001, D=0.05,
        arch=arch, kappa=1, n_req=20_000, seed=100,
    )
    m = run_simulation(cfg)
    print(arch, round(m.X, 2), round(1000 * m.R, 2),
          round(100 * m.Pblock, 2), m.conservation_ok)
```

| Kiểu hàng | X (req/s) | R (ms) | Tỷ lệ từ chối (%) | Bảo toàn cả lượt |
|---|---:|---:|---:|---|
| `shared` | 6.988,93 | 51,73 | 0,00 | True |
| `partitioned` | 6.926,28 | 57,16 | 1,25 | True |

Đây là kết quả của seed 100. Trung bình và CI95 của các thí nghiệm chính được tính trên nhiều seed. Gõ `exit()` để trở về terminal. [Cách đo và giới hạn diễn giải](architecture.md)

## Vẽ hình và chạy lại mô phỏng

Vẽ từ bảy CSV bàn giao bằng lệnh sau:

```sh
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf
```

Đầu ra gồm 13 hình ở cả hai định dạng PNG/PDF, bảng kiểm chứng sáu trạm và phần phân tích theo seed. Hình thông lượng thể hiện quá trình bão hòa. Hình hệ kín tách số client đang chờ thành công và số đang chờ gửi lại sau lỗi. [Thông lượng theo tải](../results/figures/fig1_e1_throughput.png) · [Little trong hệ kín](../results/figures/fig7_closed_loop.png) · [CSV kiểm chứng](../results/verification_summary.csv)

Để tạo lại toàn bộ CSV, chạy `python -X utf8 -u -m apps.benchmark_experiments_app` trong một bản sao mã nguồn. Lệnh này ghi lại các tệp trong `results/` của thư mục hiện hành. Với GNU Make, các lệnh tương ứng là `make test`, `make plot` và `make run-exp`.

## Đóng gói để nộp

Chạy `make pack` hoặc `make pack GROUP=YY9B` từ thư mục mã nguồn trong workspace. Tệp `Spe-Ass-final-YY9B.zip` nằm cạnh thư mục hồ sơ `Spe-Ass-final-YY9B/`. Sáu PDF được xếp theo sáu thư mục nội dung trong hồ sơ, cùng bản sao `SPE-dev/`. Danh mục trong README cho biết chính xác đường dẫn của từng PDF sau khi giải nén. [Danh mục hồ sơ](../README.md)
