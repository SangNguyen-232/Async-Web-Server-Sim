# User & Developer Guide (`GUIDE.md`)

Comprehensive onboarding, environment setup, execution, testing, and troubleshooting guide for the **CO3007 System Performance Evaluation (Team YY-9B)** discrete-event simulation project.

Related documents: **[Project Overview (`README.md`)](README.md)** · **[Quick Demo Manual (`docs/user_manual.md`)](docs/user_manual.md)** · **[Architecture & Full Results (`docs/architecture.md`)](docs/architecture.md)**

---

## 1. Prerequisites, Technology Stack, and Constraints

### 1.1 Supported Environments and Runtime Requirements

| Requirement | Specification | Practical Constraint / Notes |
|---|---|---|
| **Operating System** | Windows 10/11, Linux, or macOS | Tested natively on Windows PowerShell and POSIX shells (`bash`/`zsh`/WSL2). |
| **Python Runtime** | **CPython 3.13** (reference) · Python **3.10+** supported | Simulation, testing, benchmark sweeps, and plotting run on Python $\ge$ 3.10. **`make pack` bytecode constraint:** `Makefile` compiles or verifies CPython 3.13 checked-hash `.cpython-313.pyc` files in `bkitevsim/`. Running `make pack` under Python $\ne$ 3.13 succeeds only if those 8 tracked `.pyc` files and `bkitevsim/` sources remain unmodified; if `bkitevsim/` is edited, repack with **CPython 3.13**. |
| **UTF-8 Mode** | Always pass `-X utf8` to `python` | Required on Windows so Greek metric symbols ($\gamma, \kappa, \rho, \lambda, \mu, \Delta$) and generated Markdown reports (`analysis_summary.md`, `fig8_verification.md`) use UTF-8 instead of legacy console code pages. |
| **Git** | Git $\ge$ 2.30 | Needed only when cloning from GitHub (not needed when extracting the submission `.zip`). |
| **GNU Make** *(optional)* | GNU Make $\ge$ 3.81 | Convenience wrapper for `Makefile` targets. Every target has an exact direct `python -X utf8 ...` command listed in Section 4 if `make` is not installed. |
| **Hardware & Network** | Standard multi-core CPU, $\ge$ 2 GB free RAM, $\ge$ 200 MB disk | Runs 100% locally in a single Python process (`matplotlib` headless `Agg` backend). No GPU, Docker, external web server, database, or runtime internet connection is required after installing `requirements.txt`. |

### 1.2 Python Package Dependencies (`requirements.txt`)

| Package | Minimum Version | Role in the SPE Pipeline |
|---|---|---|
| `numpy` | `>=1.26.0` | Piecewise-constant time-integral occupancy (`L_cpu`, `L_io`, `U`), percentiles (`p95`, `p99`), and array math |
| `scipy` | `>=1.11.0` | Student's $t$ critical values (`t.ppf`), paired two-sided $t$-tests (`ttest_1samp`), and $F$-distribution p-values |
| `pandas` | `>=2.1.0` | CSV serialization, sweep deduplication, per-seed joining, and summary table generation |
| `matplotlib` | `>=3.8.0` | Deterministic headless (`Agg`) rendering of all 13 figures to PNG (240 DPI) and timestamp-free PDF |
| `seaborn` | `>=0.13.0` | Plotting ecosystem dependency included in the standard course environment |
| `pytest` | `>=8.0.0` | Automated execution of the 18 invariant, reproducibility, and analytical verification tests |
| `pypdf` | `>=5.0.0` | Strict PDF header/EOF, encryption, and page-stream validation during `make pack` |

---

## 2. Getting the Project and Choosing the Working Directory

You can obtain the project either by **cloning the Git repository** or by **extracting the course submission archive**.

### Option A — Clone from GitHub

Clone the repository into a folder named **`SPE-dev`** (recommended so directory-name checks in `make pack` also work seamlessly):

```sh
git clone https://github.com/SangNguyen-232/Async-Web-Server-Sim.git SPE-dev
cd SPE-dev
```

*(If you run `git clone https://github.com/SangNguyen-232/Async-Web-Server-Sim.git` without specifying `SPE-dev`, Git creates `Async-Web-Server-Sim/`. All simulation, `pytest`, benchmark, and plotting commands work identically inside `Async-Web-Server-Sim/`; only `make pack` requires the source directory to be named `SPE-dev`.)*

### Option B — Extract the Submission Archive (`Spe-Ass-final-YY9B.zip`)

After extracting `Spe-Ass-final-YY9B.zip`, you will see two directory levels:

```text
Spe-Ass-final-YY9B/                      <-- Submission root (contains 6 PDF report folders + SPE-dev/)
├── The Phase 1 submission/
├── Architecture and class diagrams/
├── A description of the workload/
├── A description of the experiments/
├── Validation and evaluation/
├── A user manual/
└── SPE-dev/                             <-- SOURCE & EXECUTION ROOT (run ALL commands here!)
    ├── Makefile
    ├── requirements.txt
    ├── README.md
    ├── GUIDE.md
    ├── apps/
    ├── bkitevsim/
    ├── scenarios/
    ├── tests/
    ├── results/
    └── docs/
```

> **CRITICAL RULE — Where to Run Commands:**
> Always open your terminal and execute commands **inside `SPE-dev/`** (the directory containing `Makefile` and `requirements.txt`), **never** from the parent `Spe-Ass-final-YY9B/` folder and **never** from inside `apps/` or `tests/`. All entry points use Python module execution (`python -X utf8 -m apps.<module>`) so top-level packages (`apps`, `bkitevsim`, `scenarios`, `tests`) resolve cleanly from `SPE-dev/`.

---

## 3. Environment Setup and Dependency Installation

### Windows (PowerShell)

```powershell
cd path\to\SPE-dev
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

- If `py -3.13` is not installed, use `py -3 -m venv .venv` or `python -m venv .venv` (with Python $\ge$ 3.10).
- If PowerShell blocks `Activate.ps1` due to execution policy, either run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or invoke the virtual-environment interpreter directly in every command without activating:
  ```powershell
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```
- Always prefer `python -m pip ...` over bare `pip ...` in case the Scripts folder is not on your global `PATH`.

### Linux / macOS / WSL / Git Bash

```sh
cd /path/to/SPE-dev
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

*(Equivalent GNU Make shortcut once the virtual environment is active: `make install`.)*

---

## 4. Running and Testing the Project (All Execution Modes)

### 4.1 Command Overview Cheat Sheet

All commands below assume your current working directory is **`SPE-dev/`**:

| Task | GNU Make Command | Direct Cross-Platform Python Command | Modifies `results/`? | Typical Runtime |
|---|---|---|---|---|
| Install dependencies | `make install` | `python -m pip install -r requirements.txt` | No | ~10–30 s |
| Run fast invariant tests (9 tests) | — | `python -X utf8 -m pytest -v tests/test_invariants.py` | No | ~30–50 s |
| Run full verification suite (18 tests) | `make test` | `python -X utf8 -m pytest -v tests` | No | ~5–9 min |
| Regenerate all plots & reports | `make plot` | `python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf` | Updates `results/figures/` | ~5–10 s |
| Plot to a separate scratch folder | — | `python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures_demo --formats png,pdf` | No (writes new folder) | ~5–10 s |
| Re-run all 1,510 DES benchmark runs | `make run-exp` | `python -X utf8 -u -m apps.benchmark_experiments_app` | **Yes (overwrites 7 CSVs)** | ~20–40 min |
| Full pipeline (`test` $\to$ `run-exp` $\to$ `plot`) | `make all-pipeline` | Run the three commands sequentially | **Yes (overwrites CSVs & figures)** | ~25–50 min |
| Build submission `.zip` archive | `make pack` | *(See Section 4.6 for direct invocation)* | Writes `../Spe-Ass-final-YY9B.zip` | ~2–5 s |
| Clean `__pycache__` & `.pytest_cache` | `make clean` | *(Preserves 8 tracked `.cpython-313.pyc` files)* | No | < 1 s |

---

### 4.2 Mode 1 — Running Automated Verification & Invariant Tests (`pytest`)

The test suite in `tests/` verifies both simulation mechanics and queueing-theoretic accuracy without modifying any files in `results/`:

1. **`tests/test_invariants.py` (9 tests — fast check, ~30–50 s):**
   - Open-loop Little's Law ($L_{\text{sys}} \approx X R$, $L_{\text{CPU}} \approx X W_{\text{CPU}}$ within 3%) and exact request conservation.
   - Closed-loop Little's Law ($X(R + z) + X_{\text{err}} t_{\text{err}} \approx C$) at moderate ($C = 1\,500, z = 5\text{ ms}$) and heavy ($C = 5\,000, z = 0$) concurrency, plus throughput ceiling $X \le 1.02 \cdot c/s$.
   - Non-blocking I/O overlap ($c = 1, s = 1\text{ ms}, D = 200\text{ ms}$ sustaining $X \approx 500\text{ req/s}$ with $L_{\text{IO}} > 50$).
   - Zero-I/O station bypass ($D = 0 \implies L_{\text{IO}} = 0$ and $R = W_{\text{CPU}}$).
   - Exact deterministic seed reproducibility and equivalence between `"sequential"` and `"distributed_sequential"` dispatcher options.
   - Extended scenarios **S8** ($L_{\text{IO}} \le \text{backend\_limit} = 300$), **S10** (Loom isolating long CPU tasks vs. Event Loop head-of-line blocking), and adaptive warm-up at critical load ($\rho = 1$).
2. **`tests/test_models.py` (9 tests — multi-seed statistical check, ~4–8 min):**
   - Multi-seed replications (10–15 seeds, 30,000–40,000 requests/seed) comparing DES against exact analytical solutions in `scenarios/analytical.py` for all **six canonical single-station models** (`M/M/1`, `M/M/1/K`, `M/M/∞`, `M/M/c/c` Erlang-B, `M/M/c` Erlang-C, `M/M/c/K`) plus **three CPU–I/O tandem configurations** (Loom $\kappa = 1.0$, Bun $\kappa = 1.25$, Bun $\kappa = 1.5$).

```sh
# Run all 18 tests
python -X utf8 -m pytest -v tests

# Run only fast invariant tests
python -X utf8 -m pytest -v tests/test_invariants.py

# Run a single targeted test by keyword
python -X utf8 -m pytest -q tests/test_invariants.py -k open_loop
python -X utf8 -m pytest -q tests/test_models.py -k mmck
```

Expected result for the full suite: **`18 passed`**.

---

### 4.3 Mode 2 — Generating Plots and Statistical Reports (`apps.plotting_app`)

The repository ships with all 7 benchmark CSV files in `results/`. You can immediately regenerate all figures and Markdown analysis reports without re-running the long simulations:

```sh
# Regenerate all 13 PNGs, 13 PDFs, fig8_verification.md, and analysis_summary.md in results/figures/
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf

# Non-destructive run into a separate output directory (leaves results/figures/ untouched)
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures_check --formats png,pdf
```

**CLI Options (`apps.plotting_app`):**
- `--input-dir PATH` — Directory containing the CSV files (default: `results/`). Automatically joins `raw_seed_runs.csv` for per-seed paired tests and closed-loop product CIs, and automatically detects a single `e6*.csv` file if added for $2^3$ factorial ANOVA.
- `--output-dir PATH` — Destination directory for generated plots and Markdown tables (default: `<input-dir>/figures`).
- `--formats png,pdf` — Output image formats (`png`, `pdf`, or both). PDFs omit creation/modification timestamps so identical CSV inputs produce **byte-identical** files across runs.

**Generated Outputs (28 files):**
- Core design figures: `fig1_e1_throughput`, `fig2_latency`, `fig3_blocking`, `fig4_utilization`, `fig5_io_delay`, `fig6_capacity`, `fig7_closed_loop` (`.png` + `.pdf`).
- Architecture & sensitivity figures: `loom_vs_bun`, `sensitivity_kappa`, `sensitivity_s`, `sensitivity_c`, `s8_backend`, `s10_long_cpu` (`.png` + `.pdf`).
- Markdown reports: `fig8_verification.md` (18-row single-station verification table) and `analysis_summary.md` (saturation knees, SLA thresholds, Little's Law checks, theory-vs-DES error tables, OFAT sensitivity rankings, and seed-paired Loom-vs-Bun $t$-tests).

---

### 4.4 Mode 3 — Running Custom Single-Run or Multi-Seed Simulations (`apps.simulator_app`)

To inspect individual scenarios or build new experiments, use `SimConfig`, `run_simulation`, and `run_replications` either in an interactive `python -X utf8` session or in a custom script run from `SPE-dev/`.

#### Example A: Single-Seed Comparison of Shared (Loom) vs. Partitioned (Bun) Queues

```sh
python -X utf8 -c "
from apps.simulator_app import run_simulation
from scenarios.config import SimConfig

for arch in ('shared', 'partitioned'):
    cfg = SimConfig(
        gamma=7000, c=8, K=160, s=0.001, D=0.05,
        arch=arch, kappa=1.0, n_req=20_000, seed=100,
    )
    m = run_simulation(cfg)
    print(arch, round(m.X, 2), round(1000 * m.R, 2), round(100 * m.Pblock, 2), m.conservation_ok)
"
```

Exact expected output:
```text
shared 6988.93 51.73 0.0 True
partitioned 6926.28 57.16 1.25 True
```

#### Example B: Multi-Seed Replications with 95% Student's $t$ Confidence Intervals

```sh
python -X utf8 -c "
from apps.simulator_app import run_replications
from scenarios.config import SimConfig

cfg = SimConfig(gamma=7000, c=8, K=160, s=0.001, D=0.05, arch='partitioned', kappa=1.0, n_req=20_000)
stats = run_replications(cfg, n_seeds=3, start_seed=100)
print(tuple(round(stats['X'][k], 1) for k in ('mean', 'ci_low', 'ci_high')))
"
```

Exact expected output (mean, 95% CI lower bound, 95% CI upper bound in req/s):
```text
(6956.0, 6889.2, 7022.8)
```

#### `SimConfig` Parameter Reference and Modeling Constraints (`scenarios/config.py`)

> **Unit Constraint:** All time parameters (`s`, `D`, `t_err`, `think_time`) MUST be passed in **seconds** (e.g., `1e-3` for $1\text{ ms}$, `50e-3` for $50\text{ ms}$), **not** milliseconds.

| Parameter | Type & Default | Unit / Values | Constraints & Behavior |
|---|---|---|---|
| `gamma` | `float` *(required)* | req/s ($\ge 0$) | Open-loop aggregate Poisson arrival rate $\lambda$. Ignored when `closed_C > 0` (conventionally set to `0.0` in closed-loop CSVs). Must be $> 0$ when `closed_C == 0`. |
| `c` | `int = 1` | workers ($\ge 1$) | Number of CPU workers/cores (`1` for Event Loop, `8` for baseline Loom/Bun). |
| `K` | `int = 100` | requests ($\ge 1$) | Total CPU station capacity (in service + queued). Use `10**9` to approximate $\infty$. For `"partitioned"`, each worker gets `max(1, K // c)` places, giving effective total capacity `c * max(1, K // c)`. |
| `s` | `float = 1e-3` | seconds ($> 0$) | Mean baseline CPU service time ($1\text{ ms}$ default). Effective service time is `s * kappa` for `"partitioned"` and `s` for `"shared"`. |
| `D` | `float = 50e-3` | seconds ($\ge 0$) | Mean I/O delay ($50\text{ ms}$ default). Setting `D = 0.0` bypasses `IoLP` completely (`DONE` sent directly from `WorkerLP` to `SinkLP`). |
| `arch` | `str = "shared"` | `"shared"` \| `"partitioned"` | `"shared"` selects `SharedDispatcherLP` (Event Loop when `c=1`, Loom when `c>1`); `"partitioned"` selects `PartitionedDispatcherLP` (Bun). |
| `routing` | `str = "random"` | `"random"` \| `"rr"` | Used only when `arch == "partitioned"`: uniform random selection (Poisson split $\gamma/c$) or deterministic round-robin (Erlang-$c$ per-worker interarrivals). |
| `kappa` | `float = 1.0` | dimensionless ($> 0$) | Kernel-thread CPU overhead multiplier applied when `arch == "partitioned"`. |
| `dist_cpu`, `dist_io` | `str = "exp"` | `"exp"` \| `"det"` | Exponential (`"exp"`) or deterministic/constant (`"det"`) service-time distribution at CPU and I/O stations. |
| `n_req` | `int = 30_000` | requests ($\ge 1$) | Total requests emitted by `SourceLP` across the entire simulation run (including warm-up and rejected attempts). |
| `warm_ratio` | `float = 0.10` | fraction $\in (0, 1)$ | Baseline warm-up fraction. For open-loop finite-$K$ runs with $K < 10^6$ and $\gamma \ge 0.85 \cdot c / s_{\text{eff}}$, `run_simulation` adaptively extends warm-up up to `0.5 * n_req`. |
| `closed_C` | `int = 0` | clients ($\ge 0$) | `0` selects open-loop Poisson arrivals; `> 0` activates closed-loop mode with `closed_C` concurrent clients launched at $t = 0$. |
| `t_err` | `float = 1e-2` | seconds ($\ge 0$) | Closed-loop client retry delay after `REJECT` ($10\text{ ms}$ default; prevents zero-delay infinite retry loops at the same timestamp). |
| `think_time` | `float = 0.0` | seconds ($\ge 0$) | Closed-loop client think time $z$ after `DONE` before issuing the next request. |
| `backend_limit` | `Optional[int] = None` | slots or `None` | `None` models `M/M/∞` I/O; positive integer $B$ caps concurrent I/O sessions (`M/M/B/B`, Scenario **S8**), rejecting excess requests at `IoLP`. |
| `heavy_prob`, `heavy_mult` | `0.0`, `20.0` | prob $\in [0,1)$, mult $> 0$ | Scenario **S10**: with probability `heavy_prob`, multiplies a job's mean CPU service time by `heavy_mult`. |
| `dispatcher_type` | `str = "sequential"` | `"sequential"` \| `"distributed_sequential"` | BkitEvsim dispatcher option. Note: because `BaseSimLP` subclasses `BkSysCoLogicalProcess`, `Simulation` automatically executes coroutine LPs on `BkSysCoEventLoop` (`LadderQueue`). |
| `seed` | `int = 1` | integer | Base seed; each LP initializes an isolated `random.Random(seed * 1009 + lp_id)` generator. |

*(Note: `apps/synchronous_sequential_app.py` and `apps/distributed_sequential_app.py` are reference documentation stubs retained from the original `BkitEvsim` course template; running them exits with code `0` and produces no output.)*

---

### 4.5 Mode 4 — Regenerating All Benchmark CSV Datasets (`apps.benchmark_experiments_app`)

To recompute all 7 CSV files from scratch (270 single-station verification runs + 1,240 workload runs = **1,510 discrete-event simulations**):

```sh
python -X utf8 -u -m apps.benchmark_experiments_app
```
*(or `make run-exp`; `-u` enables unbuffered output so progress prints after each completed CSV).*

> **Warning — Destructive Overwrite:** Running `benchmark_experiments_app` overwrites all 7 CSV files inside `results/` in the current directory. Because every run uses deterministic seeds (`1..15` for verification and `100..109` for workloads), results reproduce the baseline CSVs, but you should run in a separate Git branch or directory copy if you are modifying model code and want to compare against the original submission CSVs.

---

### 4.6 Mode 5 — Packaging and Cleaning the Submission Archive (`make pack`, `make clean`)

`Makefile` provides two release-hygiene targets executed from **`SPE-dev/`**:

1. **Clean cache artifacts (`make clean`):**
   Removes `.pytest_cache/` and temporary `__pycache__/` folders while **preserving** the 8 required CPython 3.13 `.pyc` files under `bkitevsim/core/__pycache__/` and `bkitevsim/queues/__pycache__/`.
2. **Build deterministic submission archive (`make pack` or `make pack GROUP=YY9B`):**
   - Verifies that the current directory is named `SPE-dev`.
   - Verifies that all 6 PDF reports exist under `../Spe-Ass-final-YY9B/` (when `SPE-dev/` sits inside `Spe-Ass-final-YY9B/SPE-dev/`) or `./Spe-Ass-final-YY9B/`, have valid `%PDF-` / `%%EOF` envelopes, are unencrypted, and have readable page streams via `pypdf`.
   - Verifies (or compiles, on CPython 3.13) checked-hash `.cpython-313.pyc` bytecode for `bkitevsim/core/` and `bkitevsim/queues/`.
   - Verifies that every expected source file, CSV, Markdown report, SVG, PNG, and PDF figure is present, non-empty, and not a symlink, then writes `Spe-Ass-final-YY9B.zip` alongside `Spe-Ass-final-YY9B/`.

---

## 5. Troubleshooting and Common Pitfalls

| Symptom / Message | Root Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'apps'` (or `'scenarios'`, `'bkitevsim'`) | Command was run outside `SPE-dev/`, or invoked as a file path (`python apps/plotting_app.py`) instead of a module (`-m`). | `cd` into `SPE-dev/` and use `-m`: `python -X utf8 -m apps.plotting_app ...` |
| `No events or timers left before end_time; stranded LPs: {}` printed during simulation | Benign log message in the course framework's `BkSysCoEventLoop` when all `n_req` requests finish before the safety ceiling `t_end` (`stranded LPs` is empty `{}`). | Safe to ignore. Always check `m.conservation_ok == True` to confirm all emitted requests were accounted for. |
| `'pip' is not recognized` (Windows) | Python's `Scripts/` directory is not on global `PATH`. | Run `python -m pip install -r requirements.txt` (or `.\.venv\Scripts\python.exe -m pip ...`). |
| `Activate.ps1 cannot be loaded because running scripts is disabled` (PowerShell) | Default Windows PowerShell execution policy blocks `.ps1` scripts. | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the current terminal, or call `.\.venv\Scripts\python.exe` directly. |
| `'make' is not recognized` (Windows) | GNU Make is not pre-installed on standard Windows installations. | Run the equivalent `python -X utf8 -m ...` commands from the table in Section 4.1 directly. |
| Unrealistic response times (e.g., $R \approx 51\text{ s}$ instead of $51\text{ ms}$) in custom scripts | Passed milliseconds (`s=1, D=50`) instead of seconds to `SimConfig`. | Pass seconds: `s=1e-3, D=50e-3, t_err=10e-3`. |
| `Missing or stale CPython 3.13 checked-hash cache` during `make pack` | `bkitevsim/` source files were modified or `.pyc` files deleted while running Python $\ne$ 3.13. | Restore `bkitevsim/` with `git checkout -- bkitevsim/` or run `make pack` using **CPython 3.13**. |
| `Run make pack from the SPE-dev source directory` or `Missing or linked submission file` | Repository was cloned under a different folder name (e.g., `Async-Web-Server-Sim`), or the 6 report PDFs are not placed in `Spe-Ass-final-YY9B/`. | Rename the source folder to `SPE-dev` inside `Spe-Ass-final-YY9B/SPE-dev/` with all 6 PDF folders present at `Spe-Ass-final-YY9B/`. |
