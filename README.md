# CO3007 · System Performance Evaluation — Asynchronous Web Server Architectures

**Team YY-9B** · HCMC University of Technology (VNU-HCM)

**[New-User Setup & Execution Guide](GUIDE.md)** · **[Quick Demo & User Manual](docs/user_manual.md)** · **[Architecture, Verification & Full Analysis](docs/architecture.md)** · **[Generated Statistical Summary](results/figures/analysis_summary.md)**

---

## 1. Project Overview and Scope

This project applies systematic **System Performance Evaluation (SPE)**—combining **Discrete-Event Simulation (DES)** on the **BkitEvsim** framework with **exact queueing-theoretic analytical modeling**—to evaluate how CPU worker and queue organizations govern throughput, tail latency, resource utilization, and request rejection in non-blocking asynchronous web servers.

### Modeled System Boundary

Each arriving HTTP/API request traverses a **two-station tandem queueing network** on a unified virtual simulation clock:

$$\text{SourceLP} \xrightarrow{\text{REQ}} \text{CPU Station (Queue + } c \text{ Workers, capacity } K\text{)} \xrightarrow{\text{IO\_REQ}} \text{I/O Station} \xrightarrow{\text{DONE}} \text{SinkLP}$$

1. **Admission & CPU Processing:** An arriving request enters the CPU station if total CPU occupancy (in service plus waiting) is below capacity limit $K$ (or per-worker limit $k$ in partitioned mode); otherwise, it is immediately rejected (`REJECT`). Admitted requests wait in FIFO order for an idle worker, execute one CPU burst of mean baseline duration $s$, and **immediately release the CPU worker** (`IDLE`) upon completion.
2. **Non-Blocking Asynchronous I/O:** While CPU workers serve subsequent arrivals, completed CPU jobs proceed concurrently through the downstream I/O station—modeled as an infinite-server delay station ($M/M/\infty$ with mean delay $D$, bypassed when $D = 0$) in baseline workloads, or as an Erlang loss station ($M/M/B/B$ with `backend_limit` $= B$ concurrent slots and zero waiting room) in extended scenario **S8**.
3. **Open-Loop vs. Closed-Loop Workloads:**
   - **Open-loop (`closed_C = 0`):** External requests arrive according to a Poisson process at offered rate $\gamma$ ($\lambda$, req/s) independent of server congestion.
   - **Closed-loop (`closed_C = C > 0`):** A fixed population of $C$ concurrent clients circulates continuously, waiting think time $z$ (`think_time`, $0\text{ s}$ in baseline E2) after `DONE` or retry backoff $t_{\text{err}}$ ($10\text{ ms}$) after `REJECT` before issuing the next request.

### Three Modeled CPU Station Architectures

| Runtime Abstraction | CPU Queueing Topology | Workers | Baseline Capacity (E1) | Effective CPU Service Time $s_{\text{eff}}$ | Nominal CPU Ceiling $X_{\max}$ |
|---|---|---:|---:|---:|---:|
| **Event Loop** (*Node.js / `asyncio`*) | Single FIFO queue ($M/M/1/K$) | $c = 1$ | $K = 100$ | $s$ ($\kappa = 1.0$) | $1 / s$ |
| **Multi-Kernel-Thread** (*Bun*) | $c$ isolated FIFO queues ($c \times M/M/1/k$, $k = \max(1, \lfloor K/c \rfloor)$) | $c = 8$ | $K = 800$ ($100$/worker) | $\kappa \cdot s$ ($\kappa \in \{1.0, 1.25, 1.5\}$) | $c / (\kappa \cdot s)$ |
| **Virtual-Thread Pool** (*Spring Loom*) | Single shared work-conserving FIFO queue ($M/M/c/K$) | $c = 8$ | $K = 800$ | $s$ ($\kappa = 1.0$) | $c / s$ |

> **Modeling Abstraction vs. Production Validation:** These models isolate the queueing effects of **work-conserving pool sharing** versus **static queue partitioning** (under uniform random Poisson splitting $\gamma/c$, or optional round-robin Erlang-$c$ routing) and a parameterized **kernel-thread synchronization overhead factor $\kappa$**. Network/TLS stacks, OS syscalls, garbage collection, and JIT compilation are outside the system boundary. Agreement with queueing formulas establishes **model verification**; **validation** against production Node.js, Bun, or JVM servers requires independent empirical measurements under matched workloads and metric definitions.

---

## 2. Performance Metrics, Reference Targets, and Statistical Methodology

All time parameters and latency metrics in the simulator and CSV files are recorded in **simulation seconds** (reported in **ms** in tables and plots), rates in **requests/s**, and occupancies in **requests**.

| Symbol (CSV Prefix) | Metric Definition | Steady-State / Operational Relationship |
|---|---|---|
| $X$ (`X`) | Successful completion throughput over observation window $[t_{\text{warm}}, t_{\text{stop}}]$ ($N_{\text{done}} / T_{\text{obs}}$) | Open-loop (no I/O loss): $X = \lambda_{\text{eff}} = \gamma(1 - P_{\text{block}}) \le X_{\max}$ |
| $X_{\text{err}}$ (`X_err`) | Rejection throughput over observation window ($N_{\text{rejected}} / T_{\text{obs}}$) | Closed-loop population conservation: $\hat{C} = X(R + z) + X_{\text{err}} t_{\text{err}} \approx C$ |
| $P_{\text{block}}$ (`Pblock`) | Observed rejection fraction $N_{\text{rejected}} / (N_{\text{done}} + N_{\text{rejected}})$ | Steady-state PASTA blocking probability $P_K$ at finite station |
| $W_q, W_{\text{CPU}}$ (`Wq`, `W_cpu`) | Mean CPU queue waiting time and CPU station residence time | $W_{\text{CPU}} = W_q + s_{\text{eff}}$ |
| $R$, `p95`, `p99` | Mean, 95th, and 99th percentile end-to-end latency of completed requests | $R = W_{\text{CPU}} + D$ (for $D > 0$ without downstream queueing) |
| $L_{\text{CPU}}, L_{\text{IO}}, L_{\text{sys}}$ | Time-averaged occupancies at CPU, I/O, and system-wide | Little's Law: $L_{\text{CPU}} = X W_{\text{CPU}}$, $L_{\text{IO}} = X D$, $L_{\text{sys}} = L_{\text{CPU}} + L_{\text{IO}} = X R$ |
| $U$ (`U`) | Per-worker CPU utilization $\frac{1}{c T_{\text{obs}}} \int_{t_{\text{warm}}}^{t_{\text{stop}}} B(t)\, dt$ | Utilization law: $U = X \cdot s_{\text{eff}} / c = X / X_{\max} \in [0, 1]$ |

- **Reference Service Targets (Phase 1 Design, Table 1):** $P_{\text{block}} < 1\%$; open-loop $X \ge 0.95\gamma$; $R < 100\text{ ms}$ and $p99(R) < 300\text{ ms}$ when $D \le 50\text{ ms}$; $W_{\text{CPU}} < 50\text{ ms}$ and $p99(W_{\text{CPU}}) < 250\text{ ms}$ when $D = 200\text{ ms}$ (since $R = W_{\text{CPU}} + D > 100\text{ ms}$ even at zero load).
- **Replication & Confidence Intervals:** Workload sweeps run $m = 10$ independent replications (`seed = 100..109`); single-station verification runs $m = 15$ replications (`seed = 1..15`). Summary columns report sample mean, sample standard deviation (`ddof=1`), and two-sided **95% Student's $t$ confidence intervals** ($\bar{x} \pm t_{0.975, m-1} s / \sqrt{m}$).
- **Common Random Numbers (CRN) & Paired Testing:** Each Logical Process initializes a dedicated RNG stream (`seed * 1009 + lp_id`), ensuring identical arrival streams across architectures for the same seed and enabling two-sided paired $t$-tests (`p_pair`) and standardized paired effect sizes ($d_z$) between Spring Loom and Bun.

---

## 3. Experimental Matrix, Dataset Coverage, and Verification Summary

Note that CSV file prefixes follow the benchmark runner's execution order (`e1`–`e5`), which maps to Phase 1 Design experiment codes (**E1–E6**, **S8**, **S10**) as follows:

| Design ID | CSV File in `results/` | Rows (Distinct) | Seeds ($m$) | Scope, Parameter Sweeps, and Generated Visuals |
|---|---|---:|---:|---|
| **E5** · Single-station verification | [verification_summary.csv](results/verification_summary.csv) | 18 (18) | 15 (`1..15`) | Six canonical queueing models (`M/M/1`, `M/M/1/K`, `M/M/∞`, `M/M/c/c`, `M/M/c`, `M/M/c/K`) $\times$ 3 load levels (270 runs). Rendered in [fig8_verification.md](results/figures/fig8_verification.md). |
| **E1** · Open-loop load sweep | [e1_throughput_curves.csv](results/e1_throughput_curves.csv) | 44 (44) | 10 (`100..109`) | 4 system configs (Event Loop, Loom, Bun $\kappa=1.0$, Bun $\kappa=1.25$) $\times$ 11 arrival rates $\gamma \in [200, 10\,000]\text{ req/s}$ at $s=1\text{ ms}, D=50\text{ ms}$. Rendered in Figures 1–4. |
| **E4** · Capacity & core scaling | [e2_capacity_delay.csv](results/e2_capacity_delay.csv) | 30 (28) | 10 (`100..109`) | At $\gamma = 7\,500\text{ req/s}$: sweeps $K \in \{16, 40, 80, 200, 800\}$ under `exp` and `det` CPU service ($c=8$), and $c \in \{1, 2, 4, 8, 16\}$ ($K=200$, `exp`). Rendered in Figures 3, 6, `loom_vs_bun`, `sensitivity_c`. |
| **E3** · Service & overhead sensitivity | [e3_loom_vs_bun_sensitivity.csv](results/e3_loom_vs_bun_sensitivity.csv) | 16 (14) | 10 (`100..109`) | Sweeps Bun $\kappa \in \{1.0, 1.25, 1.5\}$ vs. Loom at $\gamma = 7\,000\text{ req/s}$, plus $D \in \{10, 50, 200\}\text{ ms}$ and $s \in \{0.5, 1.0, 2.0\}\text{ ms}$ at $\gamma = 6\,000\text{ req/s}$ ($c=8, K=160$). Rendered in Figures 4–5, `sensitivity_kappa`, `sensitivity_s`. |
| **E2** · Closed-loop concurrency | [e4_closed_loop.csv](results/e4_closed_loop.csv) | 30 (30) | 10 (`100..109`) | Event Loop, Bun ($\kappa=1.25$), and Loom across $C \in \{100, 500, 1\,500, 3\,000, 5\,000\}$ with finite $K$ ($200$ or $800$) and $K = 10^9 \approx \infty$ ($z = 0, t_{\text{err}} = 10\text{ ms}$). Rendered in Figure 7. |
| **S8, S10** · Bottleneck extensions | [e5_special_scenarios.csv](results/e5_special_scenarios.csv) | 4 (4) | 10 (`100..109`) | **S8:** Finite backend pool (`backend_limit = 300`, $\gamma = 7\,000\text{ req/s}$). **S10:** Bimodal CPU jobs ($5\%$ requests at $20\times$ CPU time, $\gamma = 900\text{ req/s}$). Rendered in `s8_backend`, `s10_long_cpu`. |
| **All E1–E5 per-seed runs** | [raw_seed_runs.csv](results/raw_seed_runs.csv) | 1,240 | `100..109` | Per-seed observations backing all 124 workload summary rows (**120 distinct configurations** after merging 4 shared baseline pivot rows in `e2` and `e3`). |
| **E6** · $2^3$ factorial design | *Not yet generated* | — | — | Planned 8-cell grid ($\rho_{\text{ref}} \in \{0.7, 1.1\} \times K/c \in \{10, 100\} \times c \in \{1, 8\}$); `apps.plotting_app` automatically computes contrasts/ANOVA if an `e6*.csv` file is supplied. |

### Verification & Consistency Highlights

- **Single-Station Queueing Verification (E5):** **18/18** configurations pass `Pass_5pct` ($\delta X \le 0.193\%$, $\delta W \le 1.307\%$, $\delta L \le 1.438\%$, $|\Delta P_{\text{block}}| \le 0.251$ percentage points). Analytical values fall inside the 95% CI in **18/18** rows for $X, L, P_{\text{block}}$ and **15/18** rows for $W$ (the three $M/M/\infty$ rows share seeds `1..15` with sample mean $50.15\text{ ms}$ vs. $50.00\text{ ms}$, a $+0.30\%$ finite-sample offset).
- **Open-Loop Operational Laws:** Across all **86 distinct baseline open-loop configurations** (860 runs in `e1`, `e2`, `e3`), system Little's Law ($L_{\text{sys}} \approx X R$), station Little's Laws ($L_{\text{CPU}} \approx X W_{\text{CPU}}$, $L_{\text{IO}} \approx X D$), and utilization ($U \approx X / X_{\max}$) hold within **1.51% max configuration-mean deviation** (100% within the 3% tolerance).
- **Closed-Loop Conservation & Little's Law (E2):** Full-cycle client conservation $\hat{C} = X R + X_{\text{err}} t_{\text{err}}$ matches $C$ within **0.646% max error** across all **30/30** configurations, and every simulation run satisfies exact full-run request conservation ($N_{\text{done}} + N_{\text{rejected}} + N_{\text{remaining}} = N_{\text{sent}}$).
- **Known Coverage & Measurement Boundaries:** Compared against Phase 1 Tables 9–10, the low-load 3-system E3 matrix at $\gamma = 160\text{ req/s}$, the constant-$\rho_{\text{ref}} = 0.95$ E4 matrix, finite Event Loop $K = 100$ in E2 ($K = 200$ was run), and the 8-cell E6 factorial runs remain future work. Exported CSVs record end-to-end `p99` rather than CPU-only `p99_cpu` (needed for the $D = 200\text{ ms}$ tail check), estimate $P_{\text{block}}$ using window completions plus rejections in the denominator, and exhibit residual transient warm-up bias at critical load $\rho = 1$ with large buffers ($K = 800$, where Loom simulated $R = 82.52\text{ ms}$ vs. steady-state $100.36\text{ ms}$). See [docs/architecture.md](docs/architecture.md#experiments) for full details.

---

## 4. Key Quantitative Findings

1. **Throughput Ceilings & Service Capacity:** At $\gamma = 10\,000\text{ req/s}$, simulated throughput converges within $0.35\%\text{–}0.98\%$ of theoretical $X_{\max} = c / (\kappa s)$: Event Loop $990.2 / 1\,000\text{ req/s}$, Loom $7\,965.7 / 8\,000\text{ req/s}$, Bun ($\kappa = 1.0$) $7\,966.6 / 8\,000\text{ req/s}$, and Bun ($\kappa = 1.25$) $6\,377.4 / 6\,400\text{ req/s}$. On the E1 grid (including the steady-state check at $\rho = 1$), the highest arrival rates meeting all four SLA targets are **800 req/s** (Event Loop), **7,000 req/s** (Loom and Bun $\kappa = 1.0$; Loom also passes at **7,500 req/s** in `e2`), and **6,000 req/s** (Bun $\kappa = 1.25$).
2. **Shared Pooling vs. Partitioned Queues:** At equal nominal CPU capacity ($\kappa = 1.0, \gamma = 7\,000\text{ req/s}, c = 8, K = 160$), Spring Loom's shared queue outperforms Bun's 8 partitioned queues by **+61.45 req/s** in throughput, **−4.93 ms** in mean response time ($51.95\text{ ms}$ vs. $56.88\text{ ms}$, $p = 2.69 \times 10^{-14}, d_z = -26.3$), and **−0.909 percentage points** in rejections ($0.000\%$ vs. $0.909\%$), because partitioned queues can reject or delay arrivals at one busy worker while sibling workers sit idle. Adding kernel-thread overhead ($\kappa = 1.25, 1.5$) compounds this gap by lowering Bun's ceiling to $6\,400$ and $5\,333.3\text{ req/s}$.
3. **Buffer Sizing Trade-off Under Overload:** Below capacity ($\rho = 0.9375$, Loom at $\gamma = 7\,500\text{ req/s}$), raising $K$ from $16$ to $800$ eliminates rejections ($5.62\% \to 0.00\%$) with minimal latency cost ($51.54 \to 52.87\text{ ms}$). Above capacity ($\rho = 1.172$, Bun $\kappa = 1.25$), rejection cannot drop below $1 - X_{\max}/\gamma = 14.67\%$, while enlarging $K$ inflates queueing latency from $52.19\text{ ms}$ to **169.26 ms**.
4. **I/O Decoupling, Backend Limits (S8), and Head-of-Line Blocking (S10):** Under unconstrained non-blocking I/O, increasing $D$ from $10\text{ ms}$ to $200\text{ ms}$ adds $D$ linearly to $R$ while CPU residence $W_{\text{CPU}}$ ($1.19\text{ ms}$ Loom, $10.7\text{ ms}$ Bun) and CPU utilization remain invariant. Capping downstream connections at $B = 300$ (`S8`, $D = 50\text{ ms}$) shifts the bottleneck to the backend ($300/D = 6\,000\text{ req/s}$ ceiling, $16.42\%\text{–}17.10\%$ total rejections). Introducing $5\%$ $20\times$-heavy CPU jobs (`S10`, $\gamma = 900\text{ req/s}$) causes severe head-of-line blocking on the single-threaded Event Loop ($X = 513.98\text{ req/s}$, $P_{\text{block}} = 42.77\%$, $p99 = 736.30\text{ ms}$), whereas 8-worker Loom absorbs long tasks on subset carriers while short requests bypass them ($X = 900.26\text{ req/s}$, $P_{\text{block}} = 0\%$, $p99 = 233.84\text{ ms}$).

---

## 5. Quick Start

Open a terminal inside the **`SPE-dev/`** directory (which contains `Makefile` and `requirements.txt`), activate a Python 3.10+ virtual environment (CPython 3.13 recommended), and run:

```sh
python -m pip install -r requirements.txt
python -X utf8 -m pytest -v tests
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf
```

For complete step-by-step instructions—including cloning from Git, OS-specific environment setup, running custom simulations, regenerating CSV benchmarks, environment constraints, and troubleshooting—see **[GUIDE.md](GUIDE.md)**.

---

## 6. Repository Structure and Submission Package

### Source Tree (`SPE-dev/`)

| Path | Description |
|---|---|
| [GUIDE.md](GUIDE.md) | End-to-end onboarding, environment requirements, execution modes, testing, and troubleshooting guide |
| [Makefile](Makefile) | Automation targets (`install`, `test`, `run-exp`, `plot`, `all-pipeline`, `pack`, `clean`) |
| [requirements.txt](requirements.txt) | Python package dependencies (`numpy`, `scipy`, `pandas`, `matplotlib`, `seaborn`, `pytest`, `pypdf`) |
| [bkitevsim/](bkitevsim/) | Course PDES/DES simulation kernel (`Event`, `BkSysLogicalProcess`, `BkSysCoLogicalProcess`, `BkSysCoEventLoop`, `LadderQueue`, sequential/partitioned dispatchers) |
| [scenarios/](scenarios/) | `SimConfig`/`SimMetrics` dataclasses (`config.py`), model Logical Processes (`async_runtime_lps.py`), and exact queueing formulas (`analytical.py`) |
| [apps/](apps/) | Simulation runner (`simulator_app.py`), full benchmark suite (`benchmark_experiments_app.py`), figure/report generator (`plotting_app.py`), and template stubs |
| [tests/](tests/) | 18 automated `pytest` checks covering invariants (`test_invariants.py`) and analytical queueing verification (`test_models.py`) |
| [results/](results/) | Pre-generated benchmark datasets (7 CSV files: 5 workload summaries, `raw_seed_runs.csv`, and `verification_summary.csv`) |
| [results/figures/](results/figures/) | 13 figures in both PNG and PDF formats plus `fig8_verification.md` and `analysis_summary.md` |
| [docs/](docs/) | Technical architecture & RQ analysis ([architecture.md](docs/architecture.md)), concise manual ([user_manual.md](docs/user_manual.md)), and SVG diagrams (`diagrams/`) |

### Course Submission Package (`Spe-Ass-final-YY9B/`)

When extracted from `Spe-Ass-final-YY9B.zip` (built via `make pack` or `make pack GROUP=YY9B` from `SPE-dev/`), the submission root `Spe-Ass-final-YY9B/` contains `SPE-dev/` alongside six report documents:

| Deliverable | Path Relative to `Spe-Ass-final-YY9B/` |
|---|---|
| Phase 1 system specification & experimental design | `The Phase 1 submission/Spe-Ass-Spec-YY9B.pdf` |
| Architecture and UML class diagrams | `Architecture and class diagrams/Architecture-and-class-diagrams.pdf` |
| Workload characterization and parameter mapping | `A description of the workload/Workload.pdf` |
| Experimental grid, execution protocol, and coverage | `A description of the experiments/Experiments.pdf` |
| Model verification, statistical evaluation, and RQ analysis | `Validation and evaluation/Validation-and-evaluation.pdf` |
| Concise user manual | `A user manual/User-manual.pdf` |
