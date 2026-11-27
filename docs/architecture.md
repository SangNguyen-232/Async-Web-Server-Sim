# Kiến trúc và đánh giá hiệu năng mô hình bất đồng bộ

[Danh mục sáu PDF trong hồ sơ nộp](../README.md) · [Hướng dẫn chạy và tái tạo kết quả](user_manual.md)

Một request đi vào trạm CPU, chờ đến lượt nếu các worker đang bận, sử dụng CPU đúng một lần rồi chuyển sang trạm chờ I/O. Worker nhả ngay sau khi hoàn tất phần CPU và nhận việc kế tiếp dù các request trước vẫn đang chờ I/O. Cách tổ chức hàng đợi giữa các worker và chi phí CPU giả định của luồng quyết định hàng nào đầy trước, thời gian chờ tại CPU và trần thông lượng của hệ thống.

**Tổng quan kết quả Phase 2.** Năm CSV workload có 124 dòng tổng hợp và 1.240 dòng theo seed. Sau khi gộp các điểm chung giữa hai nhánh quét, còn 120 cấu hình tham số khác nhau. Bảng trạm đơn có 18 dòng, mỗi dòng 15 seed. Cả 18 đạt cờ `Pass_5pct` của chương trình, với quy tắc riêng cho xác suất từ chối. CI95 của `W` chứa nghiệm ở 15/18 dòng. Trong phép so sánh ở `γ=7.000 req/s`, `c=8`, `κ=1`, `K=160`, mười seed Loom ghi nhận 0 lượt từ chối và `R=51,95 ms`. Bun ghi nhận 0,909% và `R=56,88 ms`. Hệ kín ở E2 của thiết kế có sai lệch tổng hai chu kỳ tối đa 0,646% trên 30 cấu hình đã chạy. [Dữ liệu từng seed](../results/raw_seed_runs.csv) · [Bảng kiểm chứng](../results/verification_summary.csv)

## 1. Ba kiến trúc trạm CPU

Gọi `s` là thời gian phục vụ CPU cơ sở trung bình của một request (tính bằng giây), `D` là thời gian chờ I/O trung bình, `c` là số worker (hoặc `N` đối với Bun) và `K` là tổng sức chứa của trạm CPU (tính cả các request đang chạy trên worker lẫn các request đang xếp hàng chờ).

| Hệ được mô hình hóa | Tổ chức hàng đợi tại trạm CPU | Sức chứa cơ sở (E1) | Trần thông lượng thành công `X_max` |
|---|---|---|---|
| Event loop (`asyncio` / Node.js) | Một hàng FIFO duy nhất, `c = 1` worker (`M/M/1/K`) | `K = 100` | `1 / s` |
| Bun (Multi-Kernel Thread) | `N = 8` kernel thread độc lập, mỗi thread một FIFO và một worker (`N × M/M/1/(K/N)`) | Tổng `K = 800` (`100` chỗ/hàng) | `N / (κ · s)` |
| Spring Loom (Virtual Thread) | Một hàng FIFO chung cấp việc cho `c = 8` carrier thread (`M/M/c/K`) | Tổng `K = 800` | `c / s` |

Mỗi hàng Bun có `k = max(1, K // c)` chỗ. Bộ mô phỏng vì thế có sức chứa hiệu dụng `c·k`, kể cả khi `K` không chia hết cho `c`. Với tải mở Poisson, định tuyến ngẫu nhiên và dịch vụ CPU mũ, mỗi worker nhận dòng Poisson tốc độ `γ/c` và có mô hình M/M/1/k. Ở chế độ round-robin, khoảng cách giữa hai lượt tới cùng worker có phân phối Erlang khi dòng đến tổng là Poisson. Các phép quét lưu trong CSV dùng định tuyến ngẫu nhiên. `κ` nhân thời gian CPU cơ sở `s` để mô tả giả thuyết chi phí bổ sung. Hai cấu hình `κ=1` và `κ=1,25` giúp tách tác động của kiểu hàng và của chi phí CPU. [Cấu hình](../scenarios/config.py) · [Giải tích](../scenarios/analytical.py)

## 2. Luồng sự kiện và sơ đồ lớp thực thi

![Luồng request từ nguồn qua trạm CPU và I/O đến Sink, gồm đường từ chối và phản hồi hệ kín](diagrams/architecture.svg)

1. **`SourceLP` (ID 0)** phát sự kiện `REQ` mang mã định danh `rid` và dấu thời gian đến `t_arr` tới bộ điều phối CPU. Ở chế độ hệ mở (`closed_C = 0`), sự kiện `ARRIVAL` kế tiếp được tự hẹn theo phân phối mũ tốc độ `γ` độc lập với phản hồi. Ở chế độ hệ kín (`closed_C = C > 0`), `C` kết nối đồng thời gửi loạt yêu cầu đầu tiên tại `t = 0`.
2. **Dispatcher CPU (ID 1 — `SharedDispatcherLP` hoặc `PartitionedDispatcherLP`)** nhận `REQ`. Nếu trạm (hoặc hàng con được chọn ở Bun) còn chỗ, request được nhận vào hệ thống và cấp ngay sự kiện `JOB` (kèm `t_start`) cho một worker rảnh, hoặc xếp vào hàng đợi FIFO nếu mọi worker tương ứng đang bận. Nếu đã đầy (`n = K` hoặc `counts[w] = k_per_worker`), bộ điều phối gửi ngay `REJECT` về `SinkLP`.
3. **`WorkerLP` (ID `10` đến `10 + c − 1`)** nhận `JOB`, lấy mẫu thời gian phục vụ CPU (phân phối mũ `exp` hoặc cố định `det`; có thể nhân hệ số `heavy_mult` với xác suất `heavy_prob` ở kịch bản S10) và tự hẹn sự kiện `SERVED` tại `t + dur`. Khi `SERVED` xảy ra, worker gửi `IDLE` trả lại cho Dispatcher để nhận việc mới ngay lập tức, đồng thời chuyển request sang `IoLP` bằng `IO_REQ` (hoặc gửi thẳng `DONE` tới `SinkLP` nếu `D = 0`).
4. **`IoLP` (ID 2, khởi tạo khi `D > 0`) và `SinkLP` (ID 3)**: `IoLP` tự hẹn `IO_FIN` riêng cho từng request để mô phỏng trạm `M/M/∞` không chặn; riêng ở kịch bản S8 (`backend_limit` hữu hạn), nếu số phiên I/O đang treo đạt ngưỡng `backend_limit`, `IoLP` gửi ngay `REJECT` về `SinkLP`. `SinkLP` ghi nhận các request hoàn tất (`DONE`) hoặc bị từ chối (`REJECT`); ở hệ kín, `SinkLP` lập lịch sự kiện `NEXT` quay về `SourceLP` sau thời gian nghĩ `think_time` (`z`) khi thành công hoặc sau độ trễ thử lại `t_err` khi bị từ chối. Các độ trễ sử dụng dấu thời gian mô phỏng. Hai kết quả được ghi tại Sink là `DONE` và `REJECT`.

![Sơ đồ lớp UML của các logical process và các lớp nền BkitEvsim](diagrams/classes.svg)

Các LP nghiệp vụ kế thừa `BaseSimLP` và `BkSysCoLogicalProcess`. `SharedDispatcherLP` và `PartitionedDispatcherLP` chọn worker. Ở tầng mô phỏng, `Simulation` chọn `BkSysCoEventLoop` cho các LP coroutine, nên kiểm thử với hai giá trị `sequential` và `distributed_sequential` chạy cùng bộ lập lịch. `LadderQueue` có 1.024 bucket vòng. `bucket_width = max(t_end / 900, 10⁻³)` giữ các thời điểm từ 0 đến `t_end` trong vùng chỉ số 0–900. [Các LP](../scenarios/async_runtime_lps.py) · [Cấu hình lượt chạy](../apps/simulator_app.py) · [Cơ chế chọn bộ lập lịch](../bkitevsim/core/simulation.py)

<a id="experiments"></a>

## 3. Ánh xạ Bảng 9–10 của thiết kế với dữ liệu Phase 2

Trong các mục bên dưới, E1–E6 là mã thí nghiệm ở mục 9.2–9.4 của bản thiết kế Phase 1. Bảng 10 dự kiến 107 cấu hình × 10 lần lặp, tổng cộng 1.070 lượt. Chương trình chạy các vòng lặp theo thứ tự cố định, còn kế hoạch ban đầu yêu cầu ngẫu nhiên hóa thứ tự. Tên tệp CSV giữ nguyên theo chương trình. Tải mở dùng `λ` (trong mã là `gamma` hay `γ`), tải chuẩn hóa là `ρ_ref = λ / X_max`. Tải kín dùng `C` kết nối, `z = 0`, `t_err = 10 ms`. Các ngưỡng và kết quả về `P_block` phân biệt tỷ lệ quan sát trên lượt chạy với xác suất lý thuyết ở trạng thái dừng.

| Thiết kế | Nguồn CSV trong `results/` | Phạm vi dữ liệu |
|---|---|---|
| **E1** · Quét tải | `e1_throughput_curves.csv`, 44 dòng | Ba kiến trúc, bốn cấu hình và 11 mức tải của runner. Lưới gồm 200, 500, 800, 1.000, 1.200, 2.000, 4.000, 6.000, 7.000, 8.000 và 10.000 req/s. Hai mức trùng lưới thiết kế E1 là 200 và 800 req/s. Mỗi seed chạy 30.000 lượt ở tải dưới 6.000 req/s và 45.000 từ mốc 6.000 req/s. H1–H4 dùng dữ liệu của phép quét. |
| **E2** · Hệ kín | `e4_closed_loop.csv`, 30 dòng | Ba hệ, năm giá trị C, hai mức sức chứa. Chín trong 12 tổ hợp của thiết kế trùng kiến trúc, C và K khi lấy `10⁹` đại diện cho ∞. Ba tổ hợp Event Loop hữu hạn dùng K=200 trong runner, K=100 trong thiết kế. Số request lần lượt là `max(40.000, 100·C)` ở K hữu hạn và `max(40.000, 40·C)` ở K rất lớn. H7 dùng số liệu từng seed. |
| **E3** · Thời gian CPU và I/O | `e3_loom_vs_bun_sensitivity.csv`, 16 dòng | 14 cấu hình riêng biệt của Loom và Bun. Quét `κ` tại 7.000 req/s, quét riêng `D` và `s` tại 6.000 req/s. Lưới E3 của thiết kế yêu cầu ba hệ, chín cặp `(s,D)` với `s ∈ {0,2; 1; 5} ms`, `D ∈ {10; 50; 200} ms`, tải chung 160 req/s và K/c=100. Mỗi seed ở các lát cắt đã chạy dùng 30.000 request. H5 minh họa lát cắt `D` đã chạy. |
| **E4** · Số server và sức chứa | `e2_capacity_delay.csv`, 30 dòng | 28 cấu hình riêng biệt tại 7.500 req/s, mỗi seed 35.000 request. Một nhánh thay K ở c=8, một nhánh thay c ở K=200. Thiết kế yêu cầu kết hợp ba mức c với ba mức K/c ở `ρ_ref=0,95`. H3 và H6 trình bày các lát cắt đã chạy. |
| **E5** · Kiểm chứng trạm đơn | `verification_summary.csv`, 18 dòng | Sáu mô hình hàng đợi, ba mức tải mỗi mô hình, 15 seed `1..15`. H8 đối chiếu kết quả với giải tích. |
| **S8, S10** · Mở rộng | `e5_special_scenarios.csv`, 4 dòng | S8 giới hạn backend ở 300 chỗ cho Loom và Bun. S10 đặt 5% tác vụ có nhu cầu CPU trung bình gấp 20 lần ở Event Loop và Loom. |
| **E6** · Giai thừa `2³` | Chưa có CSV | Tám tổ hợp tải, sức chứa trên mỗi core và số core trong thiết kế chưa có kết quả mô phỏng để ước lượng tương tác. |

Mỗi cấu hình workload dùng cùng các số seed 100–109. CI95 của trung bình dùng phân phối Student với 9 bậc tự do. So sánh ghép cặp giữa hai kiến trúc dùng hiệu của các kết quả chung seed. Bốn cấu hình tham số được gắn hai nhãn khi hai nhánh quét giao nhau. Các bảng phân tích đếm mỗi cấu hình đó một lần. [Bộ chạy thực nghiệm](../apps/benchmark_experiments_app.py) · [Phân tích số liệu](../apps/plotting_app.py)

## 4. Kiểm chứng mô hình và kiểm tra nhất quán

| Nhóm kiểm tra | Tiêu chí của thiết kế (mục 4.4, 7.6 và 9.4) | Kết quả trên dữ liệu |
|---|---|---|
| **Sáu trạm đơn** | Sai số mục tiêu dưới 5% và nghiệm trong CI95. Với xác suất nhỏ, thiết kế dùng thêm sai số tuyệt đối. | Cả 18 dòng đạt quy tắc sai số của runner: `δX, δW, δL < 5%` và sai lệch P_block dưới 1 điểm phần trăm hoặc sai số tương đối dưới 5%. CI95 chứa nghiệm ở 18/18 dòng với `X`, `L`, `P_block` và 15/18 với `W`. |
| **Tandem và Little hệ mở** | Mục tiêu sai số dưới 3% cho `R`, `L_IO` và `P_block`. Kiểm nội bộ các quan hệ Little và mức sử dụng CPU. | Ở E1, `R` đạt 41/44 dòng, `L_IO` đạt 44/44 và `P_block` đạt 11/15 khi xét xác suất lý thuyết từ 0,1% trở lên. Trên 86 cấu hình tham số khác nhau của ba phép quét mở, bốn quan hệ nội bộ ở bảng dưới lệch tối đa 1,51%. |
| **Hệ kín (E2)** | `X·(R+z) + X_err·t_err ≈ C` với `z=0`. | Cả 30 cấu hình có độ lệch dưới 3%, lớn nhất 0,646%. Ở Event Loop `C=5.000`, K rất lớn, trung bình X=1.000,47 req/s và CI95 [999,25; 1.001,69] bao trùm trần dài hạn 1.000 req/s. |
| **Bảo toàn, tài nguyên và tái lập** | Theo thiết kế cần đối chiếu số vào, số ra và tồn trong cửa sổ đo, đồng thời kiểm giới hạn trạm và thứ tự thời gian. | Runner kiểm bảo toàn trên toàn lượt. Các tệp xuất thiếu tồn đầu/cuối cửa sổ để kiểm lại phương trình tại biên. Ở S8, giá trị `L_IO` trung bình lớn nhất là 295,18 cho backend 300 chỗ. Bộ kiểm thử có ca tái lập theo seed và ca thực thi với hai tùy chọn bộ điều phối. |

**Cửa sổ đo.** `t_warm` là lúc phát lượt thứ `warm_reqs + 1`, `t_stop` là lúc phát lượt cuối. `L_CPU`, `L_IO` và `U` được tích phân theo thời gian trong cửa sổ. `X` đếm request rời hệ trong cửa sổ. Tử số từ chối lấy theo thời điểm đến, mẫu số là tổng số hoàn thành và số từ chối đã lọc. Thiết kế định nghĩa `P_block` theo số đến thực tế. Sai khác do các lượt qua biên ảnh hưởng cả việc ước lượng tỷ lệ hoàn thành `η`. Với tải mở gần trần và K hữu hạn, warm-up có thể tăng tới 50% số request. Trường hợp `ρ=1, K=800` cho thấy warm-up đó vẫn có thể chưa đủ. [Tính các chỉ số](../apps/simulator_app.py) · [Kiểm thử bất biến](../tests/test_invariants.py) · [Kiểm thử mô hình](../tests/test_models.py)

### Đọc các cột CSV

| Cột | Đơn vị | Phép đo trên cửa sổ quan sát |
|---|---|---|
| `X`, `X_err` | req/s | Số hoàn thành và số bị từ chối qua hai bộ lọc thời điểm mô tả ở trên, chia cho `T_obs`. |
| `R`, `W_cpu`, `Wq` | giây | Thời gian toàn hành trình thành công, thời gian lưu ở CPU và thời gian chờ worker. |
| `p95`, `p99` | giây | Phân vị 95 và 99 của R trong từng seed. `p99_mean` là trung bình các phân vị này. |
| `L_cpu`, `L_io`, `L_sys` | request | Số request trung bình theo thời gian, với `L_sys = L_cpu + L_io`. |
| `Pblock`, `U` | tỉ phần | Tỷ lệ từ chối theo mẫu số của runner và phần thời gian bận trung bình trên mỗi worker. |

Các hậu tố `_mean`, `_std`, `_ci_low`, `_ci_high`, `_half_width` lần lượt là trung bình, độ lệch chuẩn mẫu, hai cận và nửa độ rộng CI95. Các cột `ana_*` chứa nghiệm giải tích của cấu hình phù hợp. Trong bộ CSV, `gamma=0` trên các dòng hệ kín, `D=0` ở các ca tách CPU, và `backend_limit=-1` biểu diễn I/O vô hạn chỗ.

**Độ lệch lớn nhất trong các phép kiểm nội bộ trên các cấu hình hệ mở**

| Tệp CSV | Số cấu hình khác nhau | `L_CPU` vs `X·W_CPU` (max) | `L_IO` vs `X·D` (max) | `L_sys` vs `X·R` (max) | `U` vs `X/X_max` (max) | Tỷ lệ đạt `≤ 3%` |
|---|---:|---:|---:|---:|---:|---:|
| `e1_throughput_curves.csv` | 44 | 1,510% | 0,893% | 0,643% | 0,999% | 44/44 (100%) |
| `e2_capacity_delay.csv` | 28 | 0,491% | 0,647% | 0,181% | 1,006% | 28/28 (100%) |
| `e3_loom_vs_bun_sensitivity.csv` | 14 | 0,578% | 0,627% | 1,176% | 0,750% | 14/14 (100%) |

## 5. Bảy câu hỏi nghiên cứu ở mục 2.2 của thiết kế

CI95 của các bảng workload tính từ mười seed 100–109, CI95 trạm đơn từ 15 seed 1–15. Các tỷ lệ 0% trong bảng workload là số đo làm tròn hoặc có 0 lượt từ chối trong cửa sổ quan sát. Với xác suất lý thuyết dương rất nhỏ, một mẫu hữu hạn vẫn có thể ghi nhận 0 lượt.

### Câu 1. Khi tải tăng, thông lượng và độ trễ của ba kiến trúc thay đổi ra sao?

Trong lưới E1 đã chạy, `knee` chỉ điểm ngay trước lần đầu X tăng dưới 2% giữa hai mức tải liên tiếp. Thiết kế mục 2.3 đặt các ngưỡng khác cho chất lượng phục vụ ở `D≤50 ms`, gồm `P_block<1%`, `R<100 ms`, `p99<300 ms` và `X≥0,95λ`. Trong bảng, tải đạt chuẩn được đối chiếu thêm với nghiệm dừng tại điểm tới hạn. Chênh lệch R giữa Loom và Bun được định lượng ở câu 2.

| Hệ / cấu hình | `γ` tại knee → `γ` xác nhận (req/s) | `X` tại knee / `X_max` (req/s) | `γ` đầu tiên có `P_block ≥ 1%` | `γ` cao nhất đạt đủ 4 ngưỡng (D=50 ms) |
|---|---:|---:|---:|---:|
| Event loop (`c = 1, K = 100`) | 1.000 → 1.200 | 987,9 / 1.000 | 1.000 (`1,31%`) | **800** |
| Bun (`c = 8, K = 800, κ = 1,25`) | **7.000 → 8.000** | 6.364,8 / 6.400 | **7.000** (`9,23%`) | **6.000** |
| Bun (`c = 8, K = 800, κ = 1,0`) | 8.000 → 10.000 | 7.883,5 / 8.000 | **8.000** (`1,28%`) | **7.000** |
| Spring Loom (`c = 8, K = 800`) | 8.000 → 10.000 | 7.955,3 / 8.000 | **10.000** (`20,37%`) | **7.000** *(đối chiếu cả với nghiệm dừng)* |

- **Event loop đơn luồng (`c = 1`)** bão hòa sớm nhất do giới hạn một nhân: từ `γ = 1.000` lên `1.200 req/s`, `X` chỉ nhích từ `987,9` lên `995,8 req/s` (`+0,80%`), nên `knee` xuất hiện ngay tại **1.000 req/s** và mức tải tối đa đạt chuẩn vận hành là **800 req/s**.
- Với cùng 8 core, cấu hình Bun `κ=1,25` có điểm gãy sớm hơn hai cấu hình `κ=1`.
  1. **Bun `κ = 1,25` bão hòa đầu tiên:** giả định tăng nhu cầu CPU 25% hạ trần phục vụ xuống `6.400 req/s`, khiến hệ chạm `knee` ngay tại **7.000 req/s** (xác nhận ở `8.000 req/s` khi `X` chỉ tăng `6.364,8 → 6.373,8 req/s`, tức `+0,14%`), bị từ chối `9,23%` và `R = 163,04 ms` tại `7.000 req/s`; tải tối đa đạt bốn ngưỡng ở D=50 ms là **6.000 req/s**.
  2. **Ở cùng `κ=1`**, Bun và Loom có cùng trần CPU 8.000 req/s. Ở đúng tải này, Bun ghi nhận 1,280% từ chối và R=103,57 ms. Cả hai chỉ số vượt ngưỡng ở mục 2.3 của thiết kế.
  3. **Spring Loom ở tải tới hạn.** Tại `γ = 8.000 req/s`, Loom dùng một hàng chung cho 8 worker với sức chứa tổng `K = 800`. Trung bình đo được là `X = 7.955,3 req/s`, `R = 82,52 ms`, `p99 = 263,09 ms`; mười seed ghi 0 lượt từ chối trong cửa sổ. Nghiệm dừng M/M/8/800 cho `P_block = 0,126%` và `R = 100,36 ms`, vượt ngưỡng `R < 100 ms`. Trong lưới E1 hiện có, 7.000 req/s là mức tải cao nhất có căn cứ cho cả bốn ngưỡng khi đối chiếu với nghiệm dừng. [H1 · Đường cong thông lượng và knee](../results/figures/fig1_e1_throughput.png) · [H2 · Độ trễ R, p95, p99](../results/figures/fig2_latency.png)

### Câu 2. Ở cùng tổng năng lực, hàng chung (Loom) và hàng riêng (Bun) khác nhau bao nhiêu?

Các bảng ghép cặp theo seed. Với `κ=1`, so sánh `M/M/8/K` với tám hàng riêng cùng tổng sức chứa và công suất CPU. Với `κ=1,25`, chênh lệch gồm cả tác động của nhu cầu CPU lớn hơn của Bun theo giả định. `p` là p-value của kiểm định t hai phía theo cặp. Kích thước hiệu ứng `d_z` bằng hiệu trung bình (Loom trừ Bun) chia cho độ lệch chuẩn mẫu của hiệu trên mười seed.

| Điều kiện đối chiếu | Hệ | `X` trung bình [CI95] (req/s) | `P_block` [CI95] (%) | `R` trung bình [CI95] (ms) | Kiểm định ghép cặp (`Loom − Bun`) |
|---|---|---:|---:|---:|---|
| **Cùng năng lực (`κ = 1,0`)** · E3 (`γ = 7.000, c = 8, K = 160`) | Loom | 6.991,6 [6.968,4–7.014,9] | 0,000 [0,000–0,000] | 51,95 [51,72–52,19] | `ΔP_b = −0,91 đ.%` (`p = 2,35·10⁻⁸`) |
| | Bun `κ=1` | 6.930,2 [6.903,2–6.957,2] | 0,909 [0,795–1,024] | 56,88 [56,58–57,18] | `ΔR = −4,93 ms` (`p = 2,69·10⁻¹⁴, d_z = −26,3`) |
| **Cùng năng lực (`κ = 1,0`)** · E1 (`γ = 8.000, c = 8, K = 800`) | Loom | 7.955,3 [7.929,2–7.981,4] | 0,000 [0,000–0,000] | 82,52 [71,50–93,55] | `ΔP_b = −1,28 đ.%` (`p = 2,03·10⁻⁵`) |
| | Bun `κ=1` | 7.883,5 [7.853,9–7.913,1] | 1,280 [0,922–1,639] | 103,57 [98,59–108,56] | `ΔR = −21,05 ms` (`p = 1,06·10⁻⁴, d_z = −2,07`) |
| **Gồm chi phí luồng (`κ = 1,25`)** · E4 (`γ = 7.500, c = 8, K = 80`) | Loom | 7.500,7 [7.476,1–7.525,4] | 0,075 [0,023–0,128] | 52,83 [52,58–53,08] | `ΔP_b = −17,98 đ.%` (`p = 1,40·10⁻¹⁶`) |
| | Bun `κ=1,25` | 6.148,6 [6.134,7–6.162,5] | 18,059 [17,793–18,325] | 58,77 [58,49–59,04] | `ΔR = −5,94 ms` (`p = 1,02·10⁻¹³, d_z = −22,6`) |

- **Khi `κ=1`.** Tại 7.000 req/s, K=160, hàng chung có X cao hơn 61,45 req/s và R thấp hơn 4,93 ms (CI95 của mức giảm 4,80–5,06 ms). Chênh lệch tỷ lệ từ chối là 0,909 điểm phần trăm. Một lượt đến hàng riêng đang đầy có thể bị từ chối trong lúc worker khác còn chỗ.
- **Khi tính cả `κ = 1,25` (trần Bun còn `6.400 req/s`):** dưới tải `γ = 7.500 req/s, K = 80`, Bun đã rơi vào vùng quá tải (`ρ_eff = 1,172`) nên từ chối tới `18,059%` (kể cả khi dùng thời gian CPU tất định `det` vẫn từ chối `15,360%`), trong khi Loom (`ρ = 0,9375`) chỉ từ chối `0,075%` ở `exp` và ghi nhận 0 lượt từ chối ở `det`. [So sánh trực tiếp Loom và Bun](../results/figures/loom_vs_bun.png) · [H3 · Xác suất từ chối](../results/figures/fig3_blocking.png)

### Câu 3. Sức chứa K và số worker c ảnh hưởng đến từ chối và độ trễ ra sao?

Thí nghiệm `e2_capacity_delay.csv` tách bạch hai chiều tài nguyên tại cùng tải đến `γ = 7.500 req/s`:

**a) Tác động của mở rộng bộ đệm `K` (`c = 8` cố định, `K` tăng từ `16` lên `800`, CPU phân phối mũ `exp`):**

| Hệ (`γ = 7.500, c = 8`) | Chế độ tải so với trần | `P_block` (`K = 16 → 80 → 800`) | `R` trung bình (`K = 16 → 80 → 800`) |
|---|---|---|---|
| Spring Loom (`X_max = 8.000`) | Dưới trần (`ρ = 0,9375 < 1`) | **5,617% → 0,075% → 0,000%** | **51,54 → 52,83 → 52,87 ms** (`+1,33 ms`) |
| Bun `κ = 1,25` (`X_max = 6.400`) | Vượt trần (`ρ = 1,1719 > 1`) | **38,721% → 18,059% → 15,269%** | **52,19 → 58,77 → 169,26 ms** (`+117,07 ms`) |

Ở cùng tải đến, kết quả tùy thuộc vào công suất CPU.
- **Loom ở dưới trần CPU.** `P_block` quan sát được bằng 5,617% ở K=16 và 0,075% ở K=80. Các lượt chạy ở K=200 và 800 ghi 0 lượt từ chối. Với M/M/c/K hữu hạn và λ>0, xác suất đầy theo nghiệm dừng vẫn dương.
- **Bun ở trên trần CPU.** Cận dưới dài hạn của tỷ lệ từ chối là `1 − 6.400/7.500 = 14,67%`. Mở rộng K từ 200 tới 800 làm tỷ lệ quan sát giảm từ 15,28% xuống 15,27%, còn R tăng từ 75,13 lên 169,26 ms. Với CPU xác định ở K=800, tỷ lệ đo là 14,76% và R=171,56 ms.

**b) Tác động của tăng số nhân `c` (`K = 200` cố định, `c ∈ {1, 2, 4, 8, 16}`, CPU `exp`):**

| Số worker `c` | `X` Hàng chung / Bun `κ=1,25` (req/s) | `P_block` Hàng chung / Bun (%) | `R` Hàng chung / Bun (ms) | `U` Hàng chung / Bun (%) |
|---:|---:|---:|---:|---:|
| `c = 1` | 991,7 / 792,0 | 86,79 / 89,45 | 252,03 / 302,82 | 100,00 / 100,00 |
| `c = 2` | 1.995,1 / 1.592,7 | 73,41 / 78,77 | 150,11 / 175,26 | 100,00 / 100,00 |
| `c = 4` | 3.990,6 / 3.190,2 | 46,83 / 57,48 | 100,10 / 112,03 | 100,00 / 100,00 |
| `c = 8` | **7.495,5** / 6.359,4 | **0,00** / 15,28 | **52,92** / 75,13 | 94,09 / 99,73 |
| `c = 16` | 7.504,9 / **7.500,6** | 0,00 / **0,06** | 51,23 / **53,23** | 46,98 / 58,72 |

Tăng c nâng trần CPU tuyến tính khi giữ nguyên s và κ. Với c=1, 2, 4, thông lượng đo được xấp xỉ gấp đôi sau mỗi lần gấp đôi c. Hàng chung ở c=8 ghi 0 lượt từ chối và R=52,92 ms. Với Bun `κ=1,25`, ở c=16, K hiệu dụng là 192 chỗ, tỷ lệ từ chối là 0,064% và R=53,23 ms. [H6 · Từ chối theo sức chứa và số worker](../results/figures/fig6_capacity.png) · [Độ nhạy theo c](../results/figures/sensitivity_c.png)

### Câu 4. Độ trễ I/O ảnh hưởng đến thời gian phản hồi và thông lượng thế nào?

Ở 6.000 req/s, c=8 và K=160, dữ liệu E3 của chương trình gồm các lát cắt thay đổi từng yếu tố.

1. **Quét độ trễ I/O `D ∈ {10, 50, 200} ms` (giữ `s = 1 ms`):**
   - Ở Loom, R tăng từ 11,23 lên 51,41 rồi 199,73 ms. `W_CPU` đo trực tiếp xấp xỉ 1,19 ms ở cả ba mức. X tương ứng là 6.002,4, 6.001,3 và 5.982,3 req/s. U bằng 75,34% ở cả ba mức.
   - Ở Bun `κ=1,25`, R tăng từ 20,73 lên 60,97 rồi 212,26 ms. `W_CPU` đo được khoảng 10,7 ms. X lần lượt bằng 5.848,1, 5.848,7 và 5.851,0 req/s, U bằng 91,76%.
   - Theo mô hình dừng với I/O vô hạn, tăng D làm R tăng theo `R=W_CPU+D` và giữ nguyên trần CPU. Phép quét hiện tại đo X ở một tải. Khi `D=200 ms`, Bảng 1 của thiết kế chuyển ngưỡng độ trễ sang `W_CPU<50 ms`, `p99(W_CPU)<250 ms`. Các CSV của phiên bản này chỉ có p99 toàn hành trình. [H5 · Độ trễ theo D](../results/figures/fig5_io_delay.png)

2. **Quét thời gian phục vụ CPU `s ∈ {0,5; 1,0; 2,0} ms` (giữ `D = 50 ms, γ = 6.000 req/s`):**
   - Khi `s` tăng từ `0,5 ms` (miền I/O-bound: `U_CPU = 37,65%` ở Loom, `47,07%` ở Bun; `X ≈ 6.001 req/s`, ghi 0 lượt từ chối) lên `2,0 ms` (miền CPU-bound quá tải: trần CPU sụt còn `4.000 req/s` ở Loom và `3.200 req/s` ở Bun), thông lượng sụt mạnh xuống **3.991,9 req/s** ở Loom (`P_block = 33,49%`, `W_q = 37,57 ms`) và **3.191,5 req/s** ở Bun (`P_block = 46,83%`, `W_q = 44,80 ms`). [Độ nhạy theo thời gian phục vụ CPU s](../results/figures/sensitivity_s.png)

**Biên độ độ nhạy trên các lát cắt thay từng yếu tố (OFAT)**
- Với thông lượng `X`: `γ (7.767 req/s) > c (6.709) > C (6.037) > s (2.810) > K (1.770) > κ (1.613) ≫ D (20,0)`.
- Với thời gian phản hồi `R` ở hệ mở: `c (249,6 ms) > D (191,5 ms) > γ (122,1 ms) > K (119,6 ms) > s (46,2 ms) > κ (18,8 ms)` (riêng hệ kín khi `K = ∞`, tăng `C` tới `5.000` tạo biên độ `4.897 ms`).

### Câu 5. Kết quả mô phỏng phù hợp với dự đoán hàng đợi ở mức nào?

Trong 18 trường hợp H8, sai số tương đối lớn nhất của X là 0,193% (M/M/c/K tải cao). Sai số lớn nhất của W và L lần lượt là 1,307% và 1,438% (M/M/1 ở ρ=0,85). Cả ba CI95 của W ở M/M/∞ nằm phía trên giá trị lý thuyết 50 ms. Mạng hai trạm có sai lệch lớn hơn tại tải tới hạn, như trường hợp Loom, K=800 ở trên. [Bảng kiểm chứng 18 dòng](../results/verification_summary.csv) · [H8 theo từng mô hình](../results/figures/fig8_verification.md)

### Câu 6. Thông lượng đo được gần trần CPU danh nghĩa đến mức nào?

Tại mức tải cao nhất `γ=10.000 req/s` của E1, thông lượng trung bình của cả bốn cấu hình lệch dưới 0,99% so với trần danh nghĩa.

| Hệ / cấu hình | `X` đo tại `γ = 10.000` [CI95] (req/s) | Trần lý thuyết `X_max` (req/s) | Độ lệch so với `X_max` |
|---|---:|---:|---:|
| Event loop (`c = 1, s = 1 ms`) | 990,2 [979,1–1.001,2] | `1 / s = 1.000` | −0,98% |
| Spring Loom (`c = 8, s = 1 ms`) | 7.965,7 [7.947,7–7.983,8] | `c / s = 8.000` | −0,43% |
| Bun (`N = 8, κ = 1,0, s = 1 ms`) | 7.966,6 [7.949,0–7.984,2] | `N / s = 8.000` | −0,42% |
| Bun (`N = 8, κ = 1,25, s = 1 ms`) | 6.377,4 [6.362,9–6.392,0] | `N / (κ·s) = 6.400` | −0,35% |

Trong phép quét `κ` riêng của E3 tại `γ = 7.000 req/s, c = 8, K = 160`, khi `κ` tăng qua `1,0 → 1,25 → 1,5`, thông lượng Bun giảm từ **6.930,2** xuống **6.279,9** rồi **5.317,5 req/s** (bám sát trần `N/(κ·s) = 5.333,3 req/s` ở `κ = 1,5`, lệch `0,30%`), đồng thời `P_block` tăng mạnh từ `0,91%` lên `10,32%` rồi `24,06%`. [Độ nhạy theo κ](../results/figures/sensitivity_kappa.png)

**Quá độ tại `ρ=1`.** Ở Loom, `λ=8.000 req/s`, `K=800`, bỏ 22.500 trong 45.000 lượt để khởi động. X đo được 7.955,3 req/s so với 7.989,95 theo nghiệm dừng. R đo được 82,52 ms, thấp hơn nghiệm 100,36 ms khoảng 17,77%. `L_CPU=261,99` so với nghiệm 402,38. Hàng lớn ở đúng tải tới hạn cần quan sát dài hơn để đánh giá hội tụ. Bộ dữ liệu hiện có chưa đủ xác nhận ngưỡng R ở tải này.

### Câu 7. Với C lớn hơn K, thành phần chu kỳ lỗi ảnh hưởng đến quan hệ Little thế nào?

Ở hệ kín E2 với `z=0`, các client lần lượt trải qua chu kỳ thành công hoặc chờ gửi lại sau lỗi, `t_err=10 ms`. Mỗi seed cho một ước lượng `Ĉ = X_ok·R_ok + X_err·t_err`. Bảng ghi CI95 của trung bình mười ước lượng và tỷ lệ từ chối theo mẫu số của runner.

| Cấu hình hệ kín | `P_block` ở `C = 1.500` | `P_block` ở `C = 5.000` | `X · R` (trong server) ở `C = 5.000` [CI95] | `X · R + X_err · t_err` ở `C = 5.000` [CI95] | Lệch so với `5.000` |
|---|---:|---:|---:|---:|---:|
| Event loop · `K = 200` | 99,22% | 99,80% | 234,09 [233,18–235,01] | 5.032,30 [5.031,37–5.033,22] | **+0,65%** |
| Event loop · `K = ∞` | 0,00% | 0,00% | **5.000,03 [4.998,68–5.001,38]** | 5.000,03 [4.998,68–5.001,38] | **+0,00%** |
| Bun `κ=1,25` · `K = 800` | 85,62% | 98,39% | 1.096,05 [1.091,59–1.100,51] | 4.992,29 [4.985,14–4.999,44] | **−0,15%** |
| Bun `κ=1,25` · `K = ∞` | 0,00% | 0,00% | **4.991,82 [4.988,44–4.995,19]** | 4.991,82 [4.988,44–4.995,19] | **−0,16%** |
| Spring Loom · `K = 800` | 79,07% | 97,95% | 1.180,59 [1.177,19–1.184,00] | 4.996,38 [4.987,16–5.005,60] | **−0,07%** |
| Spring Loom · `K = ∞` | 0,00% | 0,00% | **5.000,72 [4.998,78–5.002,65]** | 5.000,72 [4.998,78–5.002,65] | **+0,01%** |

- **Sức chứa rất lớn.** Với `K=10⁹` và tối đa 5.000 client, dung lượng CPU đủ cho toàn bộ client, nên hệ kín không có từ chối do đầy. Khi `z=0`, quan hệ dừng là `X·R=C`. Ở C=5.000, Loom cho trung bình của tích theo từng seed là 5.000,72.
- **Khi `C > K` hữu hạn.** Trong trạng thái dừng, `L_CPU ≤ K`, `L_IO = X·D` và `X ≤ X_max`. Do đó `K + X_max·D` là cận trên của số khách **trung bình** ở hai trạm. Giá trị cận lần lượt là 250 ở Event Loop, 1.120 ở Bun và 1.200 ở Loom. Số khách tức thời tại I/O có thể dao động vượt giá trị trung bình. Ở `C = 5.000`, tích `X·R` của ba hệ lần lượt bằng 234,1, 1.096,1 và 1.180,6 khách. Phần còn lại thuộc chu kỳ chờ gửi lại sau lỗi `X_err·t_err`. Trung bình theo seed của tổng hai tích lệch `C` tối đa 0,646% trên 30 cấu hình. [H7 · Định luật Little và tỷ lệ lỗi hệ kín](../results/figures/fig7_closed_loop.png)

### Nút thắt quan sát được và hai kịch bản mở rộng

1. **Nghẽn tại hàng đợi CPU cơ sở (`E1`):** với trạm I/O vô hạn `M/M/∞`, I/O chỉ đóng vai trò đường trễ trung bình `D` mà không bao giờ tạo hàng chờ. Toàn bộ thời gian xếp hàng `W_q` và từ chối hình thành tại **trạm CPU**. Ở Event loop (`c = 1, K = 100`), khi `γ` bước qua ngưỡng `1.000 → 1.200 req/s`, mức bận CPU chạm trần `99,07% → 100,00%`, độ dài trung bình ở trạm CPU nhảy từ `53,28` lên `94,93` chỗ (sát trần `K = 100`), kéo `R` từ `104,15` lên `145,56 ms`, `p99` từ `293,04` lên `328,96 ms` và `P_block` từ `1,31%` lên `17,05%`. Ở hệ 8 core, một hàng chung của Loom luôn cân bằng tải tức thời cho worker rảnh đầu tiên, trong khi 8 hàng riêng của Bun để xảy ra hiện tượng hàng cục bộ đầy sớm ngay cả khi tổng `U < 100%`. [H4 · Bản đồ nhiệt hiệu suất CPU U](../results/figures/fig4_utilization.png)
2. **Giới hạn kết nối backend (S8).** Với `γ = 7.000 req/s, c = 8, K = 400`, trạm I/O có 300 chỗ phục vụ, từ chối khi đầy và không có hàng chờ. Công thức Erlang-B cho trạm độc lập đòi hỏi dòng đến Poisson. Trong mạng nối tiếp, dòng đến backend là dòng ra của trạm CPU hữu hạn. Với `D = 50 ms`, trần thông lượng trung bình của backend là `300/D = 6.000 req/s`. Số kết nối I/O bận trung bình là 295,18 ở Loom và 291,64 ở Bun; tỷ lệ từ chối gộp của CPU và I/O lần lượt là 16,42% và 17,10%. Ở Bun với `κ = 1,25`, CPU bận 99,92% và `R = 101,52 ms`. Ở Loom, CPU bận 87,98% và `R = 52,10 ms`. Dữ liệu lưu tổng lượt từ chối của hai trạm. [S8 · Giới hạn kết nối backend](../results/figures/s8_backend.png)
3. **Nghẽn đầu hàng (Head-of-Line Blocking) do tác vụ CPU nặng (`S10`):** tại `γ = 900 req/s` khi có `5%` request mang thời gian CPU trung bình gấp `20` lần (`20 ms` thay vì `1 ms`, làm thời gian phục vụ trung bình mỗi request tăng lên `0,95 × 1 + 0,05 × 20 = 1,95 ms`), trần thông lượng của Event loop `c = 1` sụt từ `1.000` xuống còn `1 / 0,00195 ≈ 512,8 req/s`. Một tác vụ CPU dài chiếm giữ worker duy nhất làm toàn bộ các request ngắn phía sau dồn ứ: Event loop đạt `U = 100%`, `X = 513,98 req/s`, từ chối **42,77%**, `R = 432,44 ms` và `p99 = 736,30 ms`. Ngược lại, trên Spring Loom (`c = 8, K = 800`), khi một vài carrier thread bận xử lý tác vụ dài thì các carrier thread còn lại vẫn tiếp tục rút các request ngắn từ hàng chung (`U = 22,04%`), ghi nhận 0 lượt từ chối, `R = 52,15 ms` và `p99 = 233,84 ms` (lưu ý hai cấu hình S10 trong runner khác nhau cả về `c` và `K`; muốn tách riêng hiệu ứng cô lập luồng ở cùng một hệ cần so thêm với cấu hình `heavy_prob = 0` tương ứng). [S10 · Tác vụ CPU dài](../results/figures/s10_long_cpu.png)
