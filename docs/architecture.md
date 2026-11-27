# Architecture and performance of asynchronous server models

[The six PDFs in the submission package](../README.md) · [Running the simulator and reproducing the results](user_manual.md)

Each request enters the CPU station, waits if its workers are busy, uses the CPU once, then moves to the I/O station. As soon as the CPU service finishes, the worker can take the next job while earlier requests wait for I/O. The queue layout and the assumed CPU overhead per thread determine which queues fill first, how long requests wait for CPU service, and the system's throughput ceiling.

**Phase 2 results.** The five workload CSV files contain 124 summary rows and 1,240 per-seed rows. Overlapping sweeps account for the difference between the 124 rows and the 120 distinct parameter configurations. The single-station table has 18 rows, each based on 15 seeds. All 18 meet the runner's `Pass_5pct` criterion, which has a separate rule for rejection probability. The 95% confidence interval (CI) for `W` contains the analytical value in 15 of the 18 rows. At `γ=7,000 req/s`, `c=8`, `κ=1`, and `K=160`, the ten Loom seeds recorded zero rejections and a mean response time of `R=51.95 ms`. Bun recorded a rejection rate of 0.909% and `R=56.88 ms`. In closed-loop experiment E2, the combined successful and retry cycles accounted for the client population to within 0.646% across all 30 configurations. [Per-seed data](../results/raw_seed_runs.csv) · [Verification table](../results/verification_summary.csv)

## 1. Three CPU station architectures

Let `s` denote the mean baseline CPU service time per request in seconds, `D` the mean I/O delay, `c` the number of workers (`N` for Bun), and `K` the total CPU station capacity. The capacity includes both requests in service and requests waiting in a queue.

| Modeled system | Queue layout at the CPU station | Baseline capacity (E1) | Successful throughput ceiling `X_max` |
|---|---|---|---|
| Event loop (`asyncio` / Node.js) | One FIFO queue and `c = 1` worker (`M/M/1/K`) | `K = 100` | `1 / s` |
| Bun (multiple kernel threads) | `N = 8` independent kernel threads, each with its own FIFO queue and worker (`N × M/M/1/(K/N)`) | Total `K = 800` (`100` places per queue) | `N / (κ · s)` |
| Spring Loom (virtual threads) | One shared FIFO queue feeds `c = 8` carrier threads (`M/M/c/K`) | Total `K = 800` | `c / s` |

Each Bun queue has `k = max(1, K // c)` places. The simulator therefore has an effective capacity of `c·k`, including when `K` is not divisible by `c`. With open Poisson arrivals, random routing, and exponential CPU service, each worker sees a Poisson stream at rate `γ/c` and behaves as an M/M/1/k queue. With round-robin routing and aggregate Poisson arrivals, interarrival times at each worker follow an Erlang distribution. The CSV sweeps use random routing. Multiplying the baseline CPU time `s` by `κ` models the assumed overhead. Comparing `κ=1` and `κ=1.25` separates the effects of queue layout and added CPU demand. [Configuration](../scenarios/config.py) · [Analytical models](../scenarios/analytical.py)

## 2. Event flow and implementation classes

![Request flow from the source to the CPU, I/O, and sink, including rejection paths and the closed-loop feedback path](diagrams/architecture.svg)

1. **`SourceLP` (ID 0)** sends the CPU dispatcher a `REQ` event carrying the request ID `rid` and arrival timestamp `t_arr`. In an open system (`closed_C = 0`), it schedules the next `ARRIVAL` independently of responses, using an exponential interarrival time with rate `γ`. In a closed system (`closed_C = C > 0`), all `C` connections issue their first requests at `t = 0`.
2. **The CPU dispatcher (ID 1, `SharedDispatcherLP` or `PartitionedDispatcherLP`)** receives `REQ`. If the station has space (the selected queue for Bun), the dispatcher admits the request. It sends a `JOB` event with `t_start` to an available worker or puts the request in the FIFO queue if all eligible workers are busy. When the station or selected queue is full (`n = K` or `counts[w] = k_per_worker`), it immediately sends `REJECT` to `SinkLP`.
3. **`WorkerLP` (IDs `10` through `10 + c − 1`)** receives `JOB`, draws a CPU service time, and schedules its own `SERVED` event for `t + dur`. Service times are exponential (`exp`) or deterministic (`det`). In S10, the worker can scale CPU demand by `heavy_mult` with probability `heavy_prob`. On `SERVED`, the worker sends `IDLE` to the dispatcher so it can immediately receive another job. It also sends `IO_REQ` to `IoLP`, or `DONE` directly to `SinkLP` if `D = 0`.
4. **`IoLP` (ID 2, created when `D > 0`) and `SinkLP` (ID 3)** handle I/O and request outcomes. `IoLP` schedules a separate `IO_FIN` for each request to model a nonblocking `M/M/∞` station. Scenario S8 sets a finite `backend_limit`. When the number of active I/O sessions reaches that limit, `IoLP` immediately sends `REJECT` to `SinkLP`. The sink records completions (`DONE`) and rejections (`REJECT`). In a closed system, it schedules `NEXT` at `SourceLP` after the think time `think_time` (`z`) on success or the retry delay `t_err` on rejection. All delays use simulation time.

![UML class diagram of the logical processes and their BkitEvsim base classes](diagrams/classes.svg)

The model's logical processes (LPs) inherit from `BaseSimLP` and, through it, from `BkSysCoLogicalProcess`. `SharedDispatcherLP` and `PartitionedDispatcherLP` select a worker. For coroutine LPs, `Simulation` selects `BkSysCoEventLoop`, so tests using the `sequential` and `distributed_sequential` options exercise the same scheduler. `LadderQueue` has 1,024 circular buckets. Setting `bucket_width = max(t_end / 900, 10⁻³)` keeps timestamps from 0 through `t_end` in bucket indices 0–900. [Logical processes](../scenarios/async_runtime_lps.py) · [Run configuration](../apps/simulator_app.py) · [Scheduler selection](../bkitevsim/core/simulation.py)

<a id="experiments"></a>

## 3. Phase 2 data coverage against Tables 9 and 10 of the design

E1–E6 refer to the experiments in sections 9.2–9.4 of the Phase 1 design. Table 10 specifies 107 configurations with 10 replications each, for a total of 1,070 runs. The runner executes its loops in a fixed order, although the original plan called for a randomized run order. The table uses the runner's CSV filenames. For open systems, `λ` (called `gamma` or `γ` in the code) is the offered load, and `ρ_ref = λ / X_max` is the normalized load. Closed systems use `C` connections, `z = 0`, and `t_err = 10 ms`. The `P_block` results distinguish the rejection fraction observed during a run from the theoretical steady-state probability.

| Design | CSV source in `results/` | Coverage |
|---|---|---|
| **E1** · Load sweep | `e1_throughput_curves.csv`, 44 rows | Three architectures, four configurations, and 11 runner load levels. The grid covers 200, 500, 800, 1,000, 1,200, 2,000, 4,000, 6,000, 7,000, 8,000, and 10,000 req/s. The 200 and 800 req/s levels also appear in the E1 design grid. Each seed uses 30,000 requests below 6,000 req/s and 45,000 requests at or above that rate. Figures 1–4 use this sweep. |
| **E2** · Closed system | `e4_closed_loop.csv`, 30 rows | Three systems, five values of C, and two capacity levels. Nine of the 12 planned combinations match on architecture, C, and K when `10⁹` represents ∞. The runner uses K=200 for the three finite-capacity event-loop combinations, while the design specifies K=100. The request count is `max(40000, 100·C)` for finite K and `max(40000, 40·C)` for very large K. Figure 7 uses the per-seed results. |
| **E3** · CPU and I/O times | `e3_loom_vs_bun_sensitivity.csv`, 16 rows | 14 distinct Loom and Bun configurations. The runner sweeps `κ` at 7,000 req/s and varies `D` and `s` separately at 6,000 req/s. The planned E3 grid covers three systems and nine `(s,D)` pairs with `s ∈ {0.2, 1, 5} ms` and `D ∈ {10, 50, 200} ms` at a common load of 160 req/s and K/c=100. Each completed sweep uses 30,000 requests per seed. Figure 5 shows the completed `D` sweep. |
| **E4** · Number of servers and capacity | `e2_capacity_delay.csv`, 30 rows | 28 distinct configurations at 7,500 req/s, each with 35,000 requests per seed. One sweep varies K at c=8, and the other varies c at K=200. The design combines three levels of c with three levels of K/c at `ρ_ref=0.95`. Figures 3 and 6 show the completed sweeps. |
| **E5** · Single-station verification | `verification_summary.csv`, 18 rows | Six queueing models, three load levels per model, and 15 seeds numbered `1..15`. Figure 8 compares the results with the analytical solutions. |
| **S8, S10** · Extensions | `e5_special_scenarios.csv`, 4 rows | S8 limits the backend to 300 places for both Loom and Bun. In S10, 5% of event-loop and Loom jobs have 20 times the mean baseline CPU demand. |
| **E6** · `2³` factorial design | No CSV available | Simulation results for the eight planned combinations of load, capacity per core, and core count are still needed to estimate interactions. |

Each workload configuration uses seeds 100–109. The 95% CI for each mean uses Student's t distribution with 9 degrees of freedom. Paired comparisons use the difference between the two architectures for each common seed. Four configurations appear under two sweep labels where the sweeps intersect. The analysis tables count each of those configurations once. [Experiment runner](../apps/benchmark_experiments_app.py) · [Data analysis](../apps/plotting_app.py)

## 4. Model verification and consistency checks

| Check | Design criteria (sections 4.4, 7.6, and 9.4) | Results |
|---|---|---|
| **Six single-station models** | Target error below 5%, with the analytical solution inside the 95% CI. The design also uses absolute error for small probabilities. | All 18 rows meet the runner's error rule. It requires `δX, δW, δL < 5%` and either an absolute P_block error below 1 percentage point or a relative error below 5%. The 95% CI contains the analytical solution in 18/18 rows for `X`, `L`, and `P_block` and 15/18 rows for `W`. |
| **Tandem stations and Little's law in an open system** | Target error below 3% for `R`, `L_IO`, and `P_block`. Check the internal Little's law and CPU utilization relationships. | In E1, `R` meets the target in 41/44 rows, `L_IO` in 44/44, and `P_block` in 11/15 rows with theoretical probabilities of at least 0.1%. Across the 86 distinct configurations in the three open-system sweeps, the maximum deviation in the four internal checks below is 1.51%. |
| **Closed system (E2)** | `X·(R+z) + X_err·t_err ≈ C` with `z=0`. | All 30 configurations deviate by less than 3%, with a maximum of 0.646%. For the event loop with `C=5,000` and very large K, mean X is 1,000.47 req/s. Its 95% CI [999.25, 1,001.69] includes the long-run ceiling of 1,000 req/s. |
| **Conservation, resources, and reproducibility** | Reconcile arrivals, departures, and occupancy within the measurement window. Check station capacity limits and chronological order. | The runner checks conservation over the full run. The exported files omit occupancy at the start and end of the window, which is needed to check conservation at the boundaries. In S8, the largest mean `L_IO` is 295.18 for a backend with 300 places. The test suite checks reproducibility by seed and execution with both dispatcher options. |

**Measurement window.** `t_warm` is the time when the source issues request `warm_reqs + 1`, and `t_stop` is when it issues the final request. `L_CPU`, `L_IO`, and `U` use time integrals over this window. `X` counts requests that complete in the window. For the rejection fraction, the numerator filters rejections by arrival time, and the denominator adds the filtered completion and rejection counts. The design defines `P_block` using the actual number of arrivals. Requests crossing a window boundary also affect the estimated completion ratio `η`. For open workloads near the throughput ceiling with finite K, warm-up can reach 50% of all requests. The `ρ=1, K=800` case shows that even this warm-up can be too short. [Metric calculations](../apps/simulator_app.py) · [Invariant tests](../tests/test_invariants.py) · [Model tests](../tests/test_models.py)

### Reading the CSV columns

| Column | Unit | Measurement over the observation window |
|---|---|---|
| `X`, `X_err` | req/s | Completion and rejection counts, respectively, using the two time filters described above, divided by `T_obs`. |
| `R`, `W_cpu`, `Wq` | seconds | End-to-end response time for a successful request, time at the CPU station, and time waiting for a worker, respectively. |
| `p95`, `p99` | seconds | The 95th and 99th percentiles of R within each seed. `p99_mean` averages the per-seed 99th percentiles. |
| `L_cpu`, `L_io`, `L_sys` | requests | Time-averaged request counts, with `L_sys = L_cpu + L_io`. |
| `Pblock`, `U` | fraction | The rejection fraction using the runner's denominator and the mean fraction of time each worker is busy, respectively. |

The suffixes `_mean` and `_std` indicate the mean and sample standard deviation. The suffixes `_ci_low`, `_ci_high`, and `_half_width` indicate the lower bound, upper bound, and half-width of the 95% CI. The `ana_*` columns contain analytical solutions where applicable. In the CSV files, `gamma=0` denotes a closed system, `D=0` denotes a CPU-only case, and `backend_limit=-1` denotes unlimited I/O capacity.

**Maximum deviations in the internal checks for open-system configurations**

| CSV file | Distinct configurations | `L_CPU` vs. `X·W_CPU` (max) | `L_IO` vs. `X·D` (max) | `L_sys` vs. `X·R` (max) | `U` vs. `X/X_max` (max) | Configurations meeting `≤ 3%` |
|---|---:|---:|---:|---:|---:|---:|
| `e1_throughput_curves.csv` | 44 | 1.510% | 0.893% | 0.643% | 0.999% | 44/44 (100%) |
| `e2_capacity_delay.csv` | 28 | 0.491% | 0.647% | 0.181% | 1.006% | 28/28 (100%) |
| `e3_loom_vs_bun_sensitivity.csv` | 14 | 0.578% | 0.627% | 1.176% | 0.750% | 14/14 (100%) |

## 5. Seven research questions from section 2.2 of the design

The workload tables use ten seeds, 100–109, for their 95% CIs. The single-station CIs use 15 seeds, 1–15. A reported rejection rate of 0% in the workload tables can reflect rounding or zero observed rejections during the measurement window. A finite sample can have zero rejections even when the theoretical probability is positive and very small.

### Question 1. How do throughput and latency change as load increases?

On the E1 grid, the `knee` is the point immediately before the first increase in X of less than 2% between consecutive loads. Section 2.3 of the design specifies four service targets for `D≤50 ms`. They are `P_block<1%`, `R<100 ms`, `p99<300 ms`, and `X≥0.95λ`. The highest qualifying load in the table also takes the steady-state solution at critical load into account. Question 2 quantifies the difference in R between Loom and Bun.

| System / configuration | `γ` at knee → next load confirming knee (req/s) | `X` at knee / `X_max` (req/s) | First `γ` with `P_block ≥ 1%` | Highest `γ` meeting all four targets (D=50 ms) |
|---|---:|---:|---:|---:|
| Event loop (`c = 1, K = 100`) | 1,000 → 1,200 | 987.9 / 1,000 | 1,000 (`1.31%`) | **800** |
| Bun (`c = 8, K = 800, κ = 1.25`) | **7,000 → 8,000** | 6,364.8 / 6,400 | **7,000** (`9.23%`) | **6,000** |
| Bun (`c = 8, K = 800, κ = 1.0`) | 8,000 → 10,000 | 7,883.5 / 8,000 | **8,000** (`1.28%`) | **7,000** |
| Spring Loom (`c = 8, K = 800`) | 8,000 → 10,000 | 7,955.3 / 8,000 | **10,000** (`20.37%`) | **7,000** *(including the steady-state check)* |

- **The single-threaded event loop (`c = 1`)** saturates first because it has one core. As `γ` rises from 1,000 to 1,200 req/s, `X` increases from 987.9 to 995.8 req/s (+0.80%). Its knee is therefore **1,000 req/s**, and the highest load meeting the service targets is **800 req/s**.
- Among the eight-core systems, Bun with `κ=1.25` reaches its knee before either system with `κ=1`.
  1. **Bun with `κ = 1.25` saturates first.** The assumed 25% increase in CPU demand lowers the service ceiling to `6,400 req/s`. The knee is **7,000 req/s**, confirmed when X rises from 6,364.8 to 6,373.8 req/s (+0.14%) at 8,000 req/s. At 7,000 req/s, Bun rejects 9.23% of requests and `R = 163.04 ms`. At D=50 ms, the highest load meeting all four targets is **6,000 req/s**.
  2. **At `κ=1`**, Bun and Loom have the same CPU ceiling of 8,000 req/s. At this load, Bun records 1.280% rejections and R=103.57 ms. Both exceed the section 2.3 limits.
  3. **Spring Loom at critical load.** At `γ = 8,000 req/s`, Loom has one shared queue for eight workers, with a total CPU station capacity of `K = 800`. The measured means are `X = 7,955.3 req/s`, `R = 82.52 ms`, and `p99 = 263.09 ms`. The ten seeds recorded zero rejections in the window. The M/M/8/800 steady-state solution gives `P_block = 0.126%` and `R = 100.36 ms`, which exceeds the `R < 100 ms` target. On the E1 grid, 7,000 req/s is the highest load supported by all four criteria when the steady-state solution is included. [Figure 1 · Throughput curves and knees](../results/figures/fig1_e1_throughput.png) · [Figure 2 · R, p95, and p99 latency](../results/figures/fig2_latency.png)

### Question 2. At equal total capacity, how much do shared (Loom) and partitioned (Bun) queues differ?

The tables pair observations by seed. At `κ=1`, the comparison is between `M/M/8/K` and eight independent queues with the same total capacity and CPU service rate. At `κ=1.25`, the difference also includes Bun's assumed additional CPU demand. Here, `p` is the p-value from a two-sided paired t-test. The effect size `d_z` is the mean difference (Loom minus Bun) divided by the sample standard deviation of the ten per-seed differences.

| Comparison | System | Mean `X` [95% CI] (req/s) | `P_block` [95% CI] (%) | Mean `R` [95% CI] (ms) | Paired test (`Loom − Bun`) |
|---|---|---:|---:|---:|---|
| **Equal capacity (`κ = 1.0`)** · E3 (`γ = 7,000, c = 8, K = 160`) | Loom | 6,991.6 [6,968.4–7,014.9] | 0.000 [0.000–0.000] | 51.95 [51.72–52.19] | `ΔP_b = −0.91 percentage points` (`p = 2.35·10⁻⁸`) |
| | Bun `κ=1` | 6,930.2 [6,903.2–6,957.2] | 0.909 [0.795–1.024] | 56.88 [56.58–57.18] | `ΔR = −4.93 ms` (`p = 2.69·10⁻¹⁴, d_z = −26.3`) |
| **Equal capacity (`κ = 1.0`)** · E1 (`γ = 8,000, c = 8, K = 800`) | Loom | 7,955.3 [7,929.2–7,981.4] | 0.000 [0.000–0.000] | 82.52 [71.50–93.55] | `ΔP_b = −1.28 percentage points` (`p = 2.03·10⁻⁵`) |
| | Bun `κ=1` | 7,883.5 [7,853.9–7,913.1] | 1.280 [0.922–1.639] | 103.57 [98.59–108.56] | `ΔR = −21.05 ms` (`p = 1.06·10⁻⁴, d_z = −2.07`) |
| **Including thread overhead (`κ = 1.25`)** · E4 (`γ = 7,500, c = 8, K = 80`) | Loom | 7,500.7 [7,476.1–7,525.4] | 0.075 [0.023–0.128] | 52.83 [52.58–53.08] | `ΔP_b = −17.98 percentage points` (`p = 1.40·10⁻¹⁶`) |
| | Bun `κ=1.25` | 6,148.6 [6,134.7–6,162.5] | 18.059 [17.793–18.325] | 58.77 [58.49–59.04] | `ΔR = −5.94 ms` (`p = 1.02·10⁻¹³, d_z = −22.6`) |

- **At `κ=1`**, with 7,000 req/s and K=160, the shared queue delivers 61.45 more req/s and lowers R by 4.93 ms (95% CI for the reduction, 4.80–5.06 ms). Its rejection rate is lower by 0.909 percentage points. With partitioned queues, a request can reach a full queue even when another worker has space.
- **At `κ = 1.25`**, Bun's ceiling is `6,400 req/s`. With `γ = 7,500 req/s` and `K = 80`, Bun is overloaded (`ρ_eff = 1.172`) and rejects 18.059% of requests under exponential CPU service. With deterministic service (`det`) it still rejects 15.360%. Loom (`ρ = 0.9375`) rejects 0.075% under exponential service (`exp`) and records zero rejections under `det`. [Direct comparison of Loom and Bun](../results/figures/loom_vs_bun.png) · [Figure 3 · Rejection probability](../results/figures/fig3_blocking.png)

### Question 3. How do capacity K and worker count c affect rejection and latency?

The experiment in `e2_capacity_delay.csv` varies two resources independently at the same arrival rate, `γ = 7,500 req/s`.

**a) Increasing buffer capacity `K` from `16` to `800` with `c = 8` and exponential CPU service (`exp`)**

| System (`γ = 7,500, c = 8`) | Load relative to ceiling | `P_block` (`K = 16 → 80 → 800`) | Mean `R` (`K = 16 → 80 → 800`) |
|---|---|---|---|
| Spring Loom (`X_max = 8,000`) | Below ceiling (`ρ = 0.9375 < 1`) | **5.617% → 0.075% → 0.000%** | **51.54 → 52.83 → 52.87 ms** (`+1.33 ms`) |
| Bun `κ = 1.25` (`X_max = 6,400`) | Above ceiling (`ρ = 1.1719 > 1`) | **38.721% → 18.059% → 15.269%** | **52.19 → 58.77 → 169.26 ms** (`+117.07 ms`) |

At the same arrival rate, the results depend on the available CPU service rate.

- **Loom below its CPU ceiling.** The observed `P_block` is 5.617% at K=16 and 0.075% at K=80. Runs at K=200 and 800 record zero rejections. For finite M/M/c/K and λ>0, the steady-state probability of a full station is positive.
- **Bun above its CPU ceiling.** The long-run rejection fraction has a lower bound of `1 − 6,400/7,500 = 14.67%`. Increasing K from 200 to 800 reduces the observed fraction from 15.28% to 15.27%, while R increases from 75.13 to 169.26 ms. With deterministic CPU service at K=800, the measured rejection rate is 14.76% and R=171.56 ms.

**b) Increasing the core count `c ∈ {1, 2, 4, 8, 16}` with `K = 200` and exponential CPU service (`exp`)**

| Worker count `c` | `X` shared / Bun `κ=1.25` (req/s) | `P_block` shared / Bun (%) | `R` shared / Bun (ms) | `U` shared / Bun (%) |
|---:|---:|---:|---:|---:|
| `c = 1` | 991.7 / 792.0 | 86.79 / 89.45 | 252.03 / 302.82 | 100.00 / 100.00 |
| `c = 2` | 1,995.1 / 1,592.7 | 73.41 / 78.77 | 150.11 / 175.26 | 100.00 / 100.00 |
| `c = 4` | 3,990.6 / 3,190.2 | 46.83 / 57.48 | 100.10 / 112.03 | 100.00 / 100.00 |
| `c = 8` | **7,495.5** / 6,359.4 | **0.00** / 15.28 | **52.92** / 75.13 | 94.09 / 99.73 |
| `c = 16` | 7,504.9 / **7,500.6** | 0.00 / **0.06** | 51.23 / **53.23** | 46.98 / 58.72 |

Increasing c raises the CPU ceiling linearly when s and κ stay fixed. At c=1, 2, and 4, measured throughput approximately doubles each time c doubles. The shared queue records zero rejections at c=8 and R=52.92 ms. For Bun with `κ=1.25` and c=16, the effective K is 192 places, the rejection rate is 0.064%, and R=53.23 ms. [Figure 6 · Rejection by capacity and worker count](../results/figures/fig6_capacity.png) · [Sensitivity to c](../results/figures/sensitivity_c.png)

### Question 4. How does I/O delay affect response time and throughput?

At 6,000 req/s, c=8, and K=160, the runner's E3 data shows the effect of varying one factor at a time.

1. **I/O delay sweep, `D ∈ {10, 50, 200} ms`, with `s = 1 ms`.**
   - For Loom, R increases from 11.23 to 51.41 to 199.73 ms. The directly measured `W_CPU` stays near 1.19 ms at all three levels. The corresponding X values are 6,002.4, 6,001.3, and 5,982.3 req/s. U is 75.34% at all three levels.
   - For Bun with `κ=1.25`, R increases from 20.73 to 60.97 to 212.26 ms. Measured `W_CPU` is about 10.7 ms. The corresponding X values are 5,848.1, 5,848.7, and 5,851.0 req/s, and U is 91.76%.
   - In the steady-state model with unlimited I/O capacity, increasing D raises R according to `R=W_CPU+D` and leaves the CPU ceiling unchanged. This sweep measures X at one offered load. At `D=200 ms`, Table 1 of the design uses CPU latency targets of `W_CPU<50 ms` and `p99(W_CPU)<250 ms`. The CSV files in this release provide only end-to-end p99 latency. [Figure 5 · Latency by D](../results/figures/fig5_io_delay.png)

2. **CPU service time sweep, `s ∈ {0.5, 1.0, 2.0} ms`, with `D = 50 ms` and `γ = 6,000 req/s`.**
   - At `s = 0.5 ms`, the system is I/O-bound. CPU utilization is 37.65% for Loom and 47.07% for Bun, throughput is about 6,001 req/s, and the runs record zero rejections. At `s = 2.0 ms`, both systems become CPU-bound and overloaded. Their CPU ceilings fall to 4,000 req/s for Loom and 3,200 req/s for Bun. Measured throughput falls to **3,991.9 req/s** for Loom (`P_block = 33.49%`, `W_q = 37.57 ms`) and **3,191.5 req/s** for Bun (`P_block = 46.83%`, `W_q = 44.80 ms`). [Sensitivity to CPU service time s](../results/figures/sensitivity_s.png)

**Ranges across the one-factor-at-a-time (OFAT) sweeps**

- For throughput `X`, the ranges in req/s are `γ (7,767) > c (6,709) > C (6,037) > s (2,810) > K (1,770) > κ (1,613) ≫ D (20.0)`.
- For open-system response time `R`, the ranges in ms are `c (249.6) > D (191.5) > γ (122.1) > K (119.6) > s (46.2) > κ (18.8)`. In the closed system with `K = ∞`, raising `C` to `5,000` gives a range of `4,897 ms`.

### Question 5. How closely does the simulation match queueing predictions?

Across the 18 cases in Figure 8, the largest relative error for X is 0.193% (M/M/c/K at high load). The largest errors for W and L are 1.307% and 1.438%, respectively (M/M/1 at ρ=0.85). All three 95% CIs for W in M/M/∞ lie above the theoretical value of 50 ms. The two-station network shows a larger deviation at critical load, as in the Loom case with K=800 above. [18-row verification table](../results/verification_summary.csv) · [Figure 8 · Verification by model](../results/figures/fig8_verification.md)

### Question 6. How close is measured throughput to the nominal CPU ceiling?

At the highest E1 load, `γ=10,000 req/s`, the mean throughput of each of the four configurations is within 0.99% of its nominal ceiling.

| System / configuration | Measured `X` at `γ = 10,000` [95% CI] (req/s) | Theoretical ceiling `X_max` (req/s) | Deviation from `X_max` |
|---|---:|---:|---:|
| Event loop (`c = 1, s = 1 ms`) | 990.2 [979.1–1,001.2] | `1 / s = 1,000` | −0.98% |
| Spring Loom (`c = 8, s = 1 ms`) | 7,965.7 [7,947.7–7,983.8] | `c / s = 8,000` | −0.43% |
| Bun (`N = 8, κ = 1.0, s = 1 ms`) | 7,966.6 [7,949.0–7,984.2] | `N / s = 8,000` | −0.42% |
| Bun (`N = 8, κ = 1.25, s = 1 ms`) | 6,377.4 [6,362.9–6,392.0] | `N / (κ·s) = 6,400` | −0.35% |

The separate E3 sweep varies `κ` at `γ = 7,000 req/s, c = 8, K = 160`. As `κ` increases from `1.0` to `1.25` to `1.5`, Bun throughput falls from **6,930.2** to **6,279.9** to **5,317.5 req/s**. The final value is within 0.30% of the `N/(κ·s) = 5,333.3 req/s` ceiling at `κ = 1.5`. The corresponding `P_block` values rise from 0.91% to 10.32% to 24.06%. [Sensitivity to κ](../results/figures/sensitivity_kappa.png)

**Transient behavior at `ρ=1`.** For Loom at `λ=8,000 req/s` and `K=800`, the runner discards 22,500 of the 45,000 requests as warm-up. Measured X is 7,955.3 req/s and the steady-state value is 7,989.95 req/s. Measured R is 82.52 ms, about 17.77% below the steady-state value of 100.36 ms. Measured `L_CPU` is 261.99 and the steady-state value is 402.38. A large queue at critical load requires a longer observation window to assess convergence. The available data are insufficient to confirm the R target at this load.

### Question 7. When C exceeds K, how does the retry cycle affect Little's law?

In the closed E2 system with `z=0`, each client either completes a successful cycle or waits `t_err=10 ms` before retrying after rejection. Each seed produces an estimate `Ĉ = X_ok·R_ok + X_err·t_err`. The table gives 95% CIs for the mean of the ten estimates and rejection fractions calculated with the runner's denominator.

| Closed configuration | `P_block` at `C = 1,500` | `P_block` at `C = 5,000` | `X · R` (in the server) at `C = 5,000` [95% CI] | `X · R + X_err · t_err` at `C = 5,000` [95% CI] | Deviation from `5,000` |
|---|---:|---:|---:|---:|---:|
| Event loop · `K = 200` | 99.22% | 99.80% | 234.09 [233.18–235.01] | 5,032.30 [5,031.37–5,033.22] | **+0.65%** |
| Event loop · `K = ∞` | 0.00% | 0.00% | **5,000.03 [4,998.68–5,001.38]** | 5,000.03 [4,998.68–5,001.38] | **+0.00%** |
| Bun `κ=1.25` · `K = 800` | 85.62% | 98.39% | 1,096.05 [1,091.59–1,100.51] | 4,992.29 [4,985.14–4,999.44] | **−0.15%** |
| Bun `κ=1.25` · `K = ∞` | 0.00% | 0.00% | **4,991.82 [4,988.44–4,995.19]** | 4,991.82 [4,988.44–4,995.19] | **−0.16%** |
| Spring Loom · `K = 800` | 79.07% | 97.95% | 1,180.59 [1,177.19–1,184.00] | 4,996.38 [4,987.16–5,005.60] | **−0.07%** |
| Spring Loom · `K = ∞` | 0.00% | 0.00% | **5,000.72 [4,998.78–5,002.65]** | 5,000.72 [4,998.78–5,002.65] | **+0.01%** |

- **Very large capacity.** With `K=10⁹` and at most 5,000 clients, the CPU station can hold the entire population. The closed system has zero rejections from a full station. At `z=0`, the steady-state relationship is `X·R=C`. At C=5,000, the mean of the per-seed products for Loom is 5,000.72.
- **When `C > K` and K is finite.** In steady state, `L_CPU ≤ K`, `L_IO = X·D`, and `X ≤ X_max`. Therefore `K + X_max·D` bounds the **mean** number of clients in the two stations. The bounds are 250 for the event loop, 1,120 for Bun, and 1,200 for Loom. Instantaneous I/O occupancy can exceed its mean. At `C = 5,000`, the products `X·R` for the three systems are 234.1, 1,096.1, and 1,180.6 clients, respectively. The remaining clients are waiting to retry, represented by `X_err·t_err`. The mean across seeds of the sum of the two products deviates from `C` by at most 0.646% across the 30 configurations. [Figure 7 · Little's law and closed-system rejection rates](../results/figures/fig7_closed_loop.png)

### Observed bottlenecks and two extended scenarios

1. **CPU queue congestion in the baseline (`E1`).** The infinite-server `M/M/∞` I/O station adds a mean delay `D` without queueing. All queueing time `W_q` and all rejections arise at the **CPU station**. For the event loop (`c = 1, K = 100`), increasing `γ` from 1,000 to 1,200 req/s raises CPU utilization from 99.07% to 100.00%. Mean CPU occupancy increases from 53.28 to 94.93 places, close to `K = 100`. R rises from 104.15 to 145.56 ms, p99 from 293.04 to 328.96 ms, and `P_block` from 1.31% to 17.05%. With eight cores, Loom's shared queue gives the next job to the first available worker. With Bun's eight separate queues, a local queue can fill even when total `U < 100%`. [Figure 4 · CPU utilization heatmap](../results/figures/fig4_utilization.png)
2. **Backend connection limit (S8).** At `γ = 7,000 req/s, c = 8, K = 400`, the I/O station has 300 service places and rejects arrivals when full, with no waiting queue. The Erlang-B formula for an isolated station assumes Poisson arrivals. In this tandem network, the backend receives departures from the finite CPU station. At `D = 50 ms`, the backend's mean throughput ceiling is `300/D = 6,000 req/s`. The mean number of busy I/O connections is 295.18 for Loom and 291.64 for Bun, and the combined CPU and I/O rejection rates are 16.42% and 17.10%, respectively. For Bun with `κ = 1.25`, CPU utilization is 99.92% and `R = 101.52 ms`. For Loom, CPU utilization is 87.98% and `R = 52.10 ms`. The CSV records the total rejections across both stations. [S8 · Backend connection limit](../results/figures/s8_backend.png)
3. **Head-of-line blocking from long CPU jobs (`S10`).** At `γ = 900 req/s`, 5% of requests have 20 times the baseline mean CPU demand (20 ms versus 1 ms). The mean service time per request increases to `0.95 × 1 + 0.05 × 20 = 1.95 ms`. The throughput ceiling for the single-worker event loop drops from 1,000 to `1 / 0.00195 ≈ 512.8 req/s`. A long CPU job occupies the sole worker, so short requests behind it accumulate. The event loop reaches `U = 100%` and `X = 513.98 req/s`, rejects **42.77%** of requests, and records `R = 432.44 ms` and `p99 = 736.30 ms`. On Spring Loom (`c = 8, K = 800`), when some carrier threads are busy with long jobs, the others keep taking short requests from the shared queue (`U = 22.04%`). Loom records zero rejections, `R = 52.15 ms`, and `p99 = 233.84 ms`. The two S10 configurations differ in both `c` and `K`. Isolating the effect of long jobs within the same system requires a comparison against the corresponding `heavy_prob = 0` configuration. [S10 · Long CPU jobs](../results/figures/s10_long_cpu.png)
