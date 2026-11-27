# User manual

Run the commands below from the `SPE-dev/` source directory. The relative links also work in the source tree inside the extracted submission package. [New-user guide](../GUIDE.md) · [Makefile](../Makefile) · [Python requirements](../requirements.txt)

## Installation and testing

This release was tested with Python 3.13. In Windows PowerShell, run the following commands.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -X utf8 -m pytest tests
```

If PowerShell restricts environment activation, use `.\.venv\Scripts\python.exe` directly in the Python commands. On Linux or macOS, use the following commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -X utf8 -m pytest tests
```

## Shared and partitioned queue demo

With the virtual environment active, type `python`, paste the example, and press Enter on a blank line after the loop. Both configurations use the same arrival rate of 7,000 req/s, eight workers, a total capacity of 160 requests, and the same seed.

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

| Queue layout | X (req/s) | R (ms) | Rejected (%) | Request conservation over the full run |
|---|---:|---:|---:|---|
| `shared` | 6,988.93 | 51.73 | 0.00 | True |
| `partitioned` | 6,926.28 | 57.16 | 1.25 | True |

The table shows results for seed 100. The main experiments use multiple seeds to calculate means and 95% confidence intervals. Type `exit()` to return to the terminal. [Measurement methods and limitations](architecture.md)

## Plotting results and rerunning the simulations

To plot results from the seven supplied CSV files, run the following command.

```sh
python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf
```

The command produces 13 figures in both PNG and PDF format, a verification table for six single-station models, and a per-seed analysis. The throughput plot shows how each system approaches saturation. The closed-loop plot shows how many clients are in the server during a successful cycle and how many are waiting to retry after rejection. [Throughput by load](../results/figures/fig1_e1_throughput.png) · [Little's law in the closed system](../results/figures/fig7_closed_loop.png) · [Verification CSV](../results/verification_summary.csv)

To regenerate all CSV files, run `python -X utf8 -u -m apps.benchmark_experiments_app` in a copy of the source tree. This command overwrites files in `results/` under the current directory. The equivalent GNU Make targets are `make test`, `make plot`, and `make run-exp`.

## Packaging the submission

Run `make pack` or `make pack GROUP=YY9B` from the source directory in the workspace. The resulting `Spe-Ass-final-YY9B.zip` sits alongside the `Spe-Ass-final-YY9B/` submission directory. The package contains a copy of `SPE-dev/` and six PDFs, each in its own subject directory. The README lists the exact path of each PDF after extraction. [Submission contents](../README.md)
