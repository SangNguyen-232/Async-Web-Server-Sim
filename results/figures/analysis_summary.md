# DES results analysis

## Run outputs

- [fig1_e1_throughput.png](fig1_e1_throughput.png)
- [fig1_e1_throughput.pdf](fig1_e1_throughput.pdf)
- [fig2_latency.png](fig2_latency.png)
- [fig2_latency.pdf](fig2_latency.pdf)
- [fig3_blocking.png](fig3_blocking.png)
- [fig3_blocking.pdf](fig3_blocking.pdf)
- [fig4_utilization.png](fig4_utilization.png)
- [fig4_utilization.pdf](fig4_utilization.pdf)
- [fig5_io_delay.png](fig5_io_delay.png)
- [fig5_io_delay.pdf](fig5_io_delay.pdf)
- [fig6_capacity.png](fig6_capacity.png)
- [fig6_capacity.pdf](fig6_capacity.pdf)
- [fig7_closed_loop.png](fig7_closed_loop.png)
- [fig7_closed_loop.pdf](fig7_closed_loop.pdf)
- [loom_vs_bun.png](loom_vs_bun.png)
- [loom_vs_bun.pdf](loom_vs_bun.pdf)
- [sensitivity_kappa.png](sensitivity_kappa.png)
- [sensitivity_kappa.pdf](sensitivity_kappa.pdf)
- [sensitivity_s.png](sensitivity_s.png)
- [sensitivity_s.pdf](sensitivity_s.pdf)
- [sensitivity_c.png](sensitivity_c.png)
- [sensitivity_c.pdf](sensitivity_c.pdf)
- [s8_backend.png](s8_backend.png)
- [s8_backend.pdf](s8_backend.pdf)
- [s10_long_cpu.png](s10_long_cpu.png)
- [s10_long_cpu.pdf](s10_long_cpu.pdf)
- [fig8_verification.md](fig8_verification.md)

## Data coverage and processing notes

- e2_capacity_delay.csv contains 2 duplicate baseline rows shared by parameter sweeps. Merging matching rows leaves 28 distinct configurations from 30 CSV rows.
- e3_loom_vs_bun_sensitivity.csv contains 2 duplicate baseline rows shared by parameter sweeps. Merging matching rows leaves 14 distinct configurations from 16 CSV rows.
- Figure 3 uses the K sweep at γ=7500 req/s. The γ and K sweeps are independent.
- Figure 7 uses t_err = 10 ms and z = 0 from the benchmark's closed-loop configuration (design E2).

## Saturation and bottlenecks

The knee is the load level immediately before the first increase in γ for which Xᵢ < 1.02·Xᵢ₋₁. Its location depends on the spacing of the tested loads. The final column applies all four open-loop thresholds from Table 1 of Design.pdf. Two are P_block < 1% and X ≥ 0.95·γ. The other two depend on latency. For D ≤ 50 ms, mean R must be below 100 ms and p99(R) below 300 ms. For D = 200 ms, mean W_CPU must be below 50 ms and p99(W_CPU) below 250 ms.

| System and configuration | Knee γ → confirming γ (req/s) | X at knee / X_max (req/s) | Peak U_CPU | First γ where P_block rises | First γ with P_block ≥ 1% | Highest γ meeting all four thresholds |
|---|---|---:|---:|---:|---:|---:|
| Event loop · c=1 · K=100 | 1000 → 1200 | 987.9 (98.8%) / 1000 | 100.00% at γ=1200 | 1000 | 1000 | 800 |
| Loom · c=8 · K=800 | 8000 → 10000 | 7955 (99.4%) / 8000 | 100.00% at γ=10000 | 10000 | 10000 | 8000 |
| Bun · c=8 · K=800 · κ=1 | 8000 → 10000 | 7883 (98.5%) / 8000 | 100.00% at γ=10000 | 8000 | 8000 | 7000 |
| Bun · c=8 · K=800 · κ=1.25 | 7000 → 8000 | 6365 (99.4%) / 6400 | 100.00% at γ=7000 | 6000 | 7000 | 6000 |

Peak CPU utilization was 100.00% for Event loop · c=1 · K=100, Loom · c=8 · K=800, Bun · c=8 · K=800 · κ=1, Bun · c=8 · K=800 · κ=1.25.

The earliest increase in P_block occurred at γ=1000 req/s for Event loop · c=1 · K=100.

### CPU residence time at D = 200 ms (Table 1 of Design.pdf)

| Configuration | γ (req/s) | Mean CPU time (ms, target < 50) | p99 CPU time (ms, target < 250) |
|---|---:|---:|---:|
| shared_D_200ms | 6000 | 1.190 | unmeasured |
| partitioned_D_200ms | 6000 | 10.720 | unmeasured |

U is the fraction of time CPU workers are busy. With an open workload and unlimited I/O capacity, the CPU sets the throughput ceiling. At steady state, R = W_CPU + D and L_IO = X·D relate mean values. Departures from a finite-capacity CPU station can deviate from a Poisson process. S8 limits backend capacity, so applying the Erlang-B formula there requires checking its assumption of independent Poisson arrivals. The S8 blocking probability in this dataset includes rejections at both the CPU and the backend.

## Little's law, CPU utilization and the throughput ceiling

Each CSV is checked once per distinct configuration. Open-loop checks compare `L_CPU ≈ X·W_CPU`, `L_IO ≈ X·D`, `L_sys ≈ X·R` and `U ≈ X·s_eff/c` with a 3% tolerance, excluding finite backends and heavy-request mixtures. Closed-loop checks compare `X·R + X_err·t_err ≈ C` and test the physical limit `X ≤ X_max`, using 95% confidence intervals across seeds when available.

| Open-loop dataset | Check | Distinct configurations | Max deviation (%) | Within 3% |
|---|---|---:|---:|---:|
| e1 | Little's law for the CPU | 44 | 1.51% | 44/44 |
| e1 | Little's law for I/O | 44 | 0.893% | 44/44 |
| e1 | Little's law for the system | 44 | 0.643% | 44/44 |
| e1 | U vs X/X_max | 44 | 0.999% | 44/44 |
| e2 | Little's law for the CPU | 28 | 0.491% | 28/28 |
| e2 | Little's law for I/O | 28 | 0.647% | 28/28 |
| e2 | Little's law for the system | 28 | 0.181% | 28/28 |
| e2 | U vs X/X_max | 28 | 1.01% | 28/28 |
| e3 | Little's law for the CPU | 14 | 0.578% | 14/14 |
| e3 | Little's law for I/O | 14 | 0.627% | 14/14 |
| e3 | Little's law for the system | 14 | 1.18% | 14/14 |
| e3 | U vs X/X_max | 14 | 0.75% | 14/14 |

- Independent runs meeting the system-wide Little's law check (`L_sys ≈ X·R`) by dataset — `e1` (440/440 runs within tolerance, max deviation `2.04%`), `e2` (280/280 runs within tolerance, max deviation `0.735%`), `e3` (140/140 runs within tolerance, max deviation `1.53%`).
- In S8, the maximum `L_io_mean` is 295.18 against a backend limit of 300 (pass).
- In the closed-loop experiment (design E2, e4_closed_loop.csv), `30/30` configurations satisfy both Little's law within 3% (maximum absolute deviation `0.646%`) and the throughput criteria (mean ≤ 1.03·X_max and lower 95% confidence bound ≤ X_max when available).
- These nonnegative metrics have symmetric 95% confidence intervals extending below zero because their means are close to zero — e1.Pblock (row count 1, min=-3.92e-05), e1.X_err (row count 1, min=-0.235), e1.Wq (row count 2, min=-2.96e-10).

## Deviation between simulation and analytical results

Relative error is δ = 100·|simulation − theory| / |theory|. The report uses absolute error when ana_Pblock ≤ 0.001 (0.1%) or ana_Wq ≤ 10⁻⁶ s (0.001 ms). The report generator defines these cutoffs. Table 1 of Design.pdf calls for absolute error when P_block is small.

| Dataset and load | Metric | Configurations | Mean δ (%) | Max δ (%) | Count with δ < 3% (tandem, Design §9.4) | 95% CIs containing theory |
|---|---|---:|---:|---:|---:|---:|
| e1 (all loads) | X | 44 | 0.2227 | 0.9988 | — | 33/44 |
| e1 (all loads) | R | 44 | 1.042 | 17.77 | 41 | 36/44 |
| e1 (all loads) | Pblock | 15 | 11.94 | 100 | 11 | 7/15 |
| e1 (all loads) | U | 44 | 0.27 | 0.5599 | — | 13/44 |
| e1 (all loads) | W_cpu | 44 | 1.946 | 35.59 | — | 18/44 |
| e1 (all loads) | Wq | 38 | 2.911 | 36.33 | — | 27/38 |
| e1 (all loads) | L_cpu | 44 | 1.806 | 34.89 | — | 27/44 |
| e1 (all loads) | L_io | 44 | 0.3397 | 0.6334 | 44 | 42/44 |
| e1 (all loads) | L_sys | 44 | 0.9077 | 17.6 | — | 39/44 |
| e1 (low load) | X | 4 | 0.03948 | 0.03976 | — | 4/4 |
| e1 (low load) | R | 4 | 0.3947 | 0.3973 | 4 | 4/4 |
| e1 (low load) | U | 4 | 0.3253 | 0.4079 | — | 2/4 |
| e1 (low load) | W_cpu | 4 | 0.2795 | 0.3898 | — | 2/4 |
| e1 (low load) | Wq | 3 | 0.609 | 0.9688 | — | 3/3 |
| e1 (low load) | L_cpu | 4 | 0.3205 | 0.4273 | — | 2/4 |
| e1 (low load) | L_io | 4 | 0.4225 | 0.4225 | 4 | 4/4 |
| e1 (low load) | L_sys | 4 | 0.4203 | 0.4226 | — | 4/4 |
| e1 (near capacity) | X | 4 | 0.2899 | 0.4709 | — | 2/4 |
| e1 (near capacity) | R | 4 | 6.74 | 17.77 | 1 | 3/4 |
| e1 (near capacity) | Pblock | 3 | 53.88 | 100 | 0 | 2/3 |
| e1 (near capacity) | U | 4 | 0.2043 | 0.5312 | — | 3/4 |
| e1 (near capacity) | W_cpu | 4 | 14.14 | 35.59 | — | 3/4 |
| e1 (near capacity) | Wq | 4 | 14.51 | 36.33 | — | 3/4 |
| e1 (near capacity) | L_cpu | 4 | 13.95 | 34.89 | — | 3/4 |
| e1 (near capacity) | L_io | 4 | 0.1764 | 0.2475 | 4 | 4/4 |
| e1 (near capacity) | L_sys | 4 | 6.595 | 17.6 | — | 3/4 |
| e2 (all loads) | X | 18 | 0.2795 | 1.006 | — | 15/18 |
| e2 (all loads) | R | 18 | 0.5519 | 0.9902 | 18 | 7/18 |
| e2 (all loads) | Pblock | 13 | 1.621 | 8.699 | 11 | 11/13 |
| e2 (all loads) | U | 18 | 0.1664 | 0.5793 | — | 7/18 |
| e2 (all loads) | W_cpu | 18 | 0.965 | 3.393 | — | 13/18 |
| e2 (all loads) | Wq | 17 | 1.381 | 5.282 | — | 14/17 |
| e2 (all loads) | L_cpu | 18 | 0.7527 | 4.125 | — | 16/18 |
| e2 (all loads) | L_io | 18 | 0.3202 | 0.5782 | 18 | 17/18 |
| e2 (all loads) | L_sys | 18 | 0.316 | 0.6818 | — | 16/18 |
| e3 (all loads) | X | 14 | 0.1467 | 0.2943 | — | 13/14 |
| e3 (all loads) | R | 14 | 0.6159 | 1.03 | 14 | 5/14 |
| e3 (all loads) | Pblock | 8 | 1.522 | 2.442 | 8 | 8/8 |
| e3 (all loads) | U | 14 | 0.2486 | 0.4591 | — | 6/14 |
| e3 (all loads) | W_cpu | 14 | 1.229 | 2.988 | — | 7/14 |
| e3 (all loads) | Wq | 14 | 2.731 | 6.982 | — | 12/14 |
| e3 (all loads) | L_cpu | 14 | 1.006 | 2.353 | — | 12/14 |
| e3 (all loads) | L_io | 14 | 0.3611 | 0.4612 | 14 | 14/14 |
| e3 (all loads) | L_sys | 14 | 0.4331 | 0.7505 | — | 13/14 |

Rows at or below the denominator cutoff for relative error — e1.Pblock (row count 29, max |sim−ana| = 0.006751 percentage points), e1.Wq (row count 6, max |sim−ana| = 4.817e-05 ms), e2.Pblock (row count 5, max |sim−ana| = 0.02665 percentage points), e2.Wq (row count 1, max |sim−ana| = 1.541e-05 ms), e3.Pblock (row count 6, max |sim−ana| = 1.394e-05 percentage points).

Figure 8 compares 18 single-station configurations. The file fig8_verification.md reports the error flag and 95% confidence interval coverage separately.

## Sensitivity rankings across the measured sweeps

For each metric, factors are ranked by the largest range (`max − min`) observed in a controlled sweep. Sweeps of s or D hold the arrival rate fixed and use the E3 grid at 160 req/s when available. Sweeps of c use ρ_ref = 0.95 and equal K per core when possible, then fall back to fixed γ and K. Rankings depend on the parameter levels tested.
- X (req/s) — γ 7767, c 6709, C 6037, s 2810, K 1770, κ 1613, D 20.02
- R (ms) — C 4897, c 249.6, D 191.5, γ 122.1, K 119.6, s 46.18, κ 18.8
- Pblock (percentage points) — C 99.8, γ 90.11, c 89.38, s 46.83, K 23.45, κ 23.15, D 0.0007861
- Wq (ms) — C 4898, c 249.5, γ 122, K 119.5, s 44.25, κ 18.31, D 0.04433
- U (percentage points) — γ 97.5, C 75.47, s 62.35, c 53.02, K 28.05, κ 12.97, D 0

## Spring Loom and Bun

Each comparison matches the arrival rate, worker count, capacity, CPU and I/O times, and service-time distribution. At κ = 1, the two architectures have the same nominal CPU capacity. At κ > 1, the comparison also includes the assumed increase in Bun's CPU service time by a factor of κ.

| Dataset and conditions | Bun κ | Metric | Loom [95% CI] | Bun [95% CI] | Paired comparison |
|---|---:|---|---:|---:|---|
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 200.1 [199.5, 200.7] | 200.1 [199.5, 200.7] | Δ=+0.0007438 [-0.003894, +0.005382], n=10, p_pair=0.725, d_z=0.115 |
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.2 [50.97, 51.43] | 51.23 [51.01, 51.45] | Δ=-0.02762 [-0.03406, -0.02119], n=10, p_pair=4.56e-06, d_z=-3.07 |
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 200.1 [199.5, 200.7] | 200.1 [199.5, 200.7] | Δ=+4.351e-06 [-0.00353, +0.003539], n=10, p_pair=0.998, d_z=0.000881 |
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.2 [50.97, 51.43] | 51.49 [51.27, 51.72] | Δ=-0.2941 [-0.3004, -0.2877], n=10, p_pair=3.23e-15, d_z=-33.2 |
| e1, γ=200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 500.2 [498.7, 501.6] | 500.2 [498.7, 501.6] | Δ=+0.003691 [-0.004702, +0.01208], n=10, p_pair=0.346, d_z=0.315 |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.19 [50.98, 51.41] | 51.26 [51.05, 51.48] | Δ=-0.06898 [-0.07372, -0.06425], n=10, p_pair=1.08e-10, d_z=-10.4 |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 500.2 [498.7, 501.6] | 500.2 [498.7, 501.6] | Δ=+0.005541 [-0.005396, +0.01648], n=10, p_pair=0.281, d_z=0.362 |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.19 [50.98, 51.41] | 51.55 [51.34, 51.77] | Δ=-0.3598 [-0.3651, -0.3545], n=10, p_pair=1.08e-16, d_z=-48.5 |
| e1, γ=500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 800.3 [798, 802.7] | 800.3 [798, 802.6] | Δ=+0.02371 [+0.01477, +0.03264], n=10, p_pair=0.000203, d_z=1.9 |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.2 [50.98, 51.42] | 51.31 [51.1, 51.53] | Δ=-0.114 [-0.1187, -0.1092], n=10, p_pair=1.21e-12, d_z=-17.2 |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 800.3 [798, 802.7] | 800.3 [798, 802.6] | Δ=+0.02671 [+0.01102, +0.04239], n=10, p_pair=0.0039, d_z=1.22 |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.2 [50.98, 51.42] | 51.63 [51.42, 51.85] | Δ=-0.4331 [-0.4388, -0.4274], n=10, p_pair=3.89e-17, d_z=-54.3 |
| e1, γ=800, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 1000 [997.3, 1003] | 1000 [997.3, 1003] | Δ=-0.007352 [-0.03477, +0.02007], n=10, p_pair=0.559, d_z=-0.192 |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.19 [50.97, 51.42] | 51.34 [51.12, 51.56] | Δ=-0.1468 [-0.1507, -0.1428], n=10, p_pair=2.61e-14, d_z=-26.4 |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 1000 [997.3, 1003] | 1000 [997.3, 1003] | Δ=-0.01481 [-0.06672, +0.0371], n=10, p_pair=0.535, d_z=-0.204 |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.19 [50.97, 51.42] | 51.68 [51.46, 51.9] | Δ=-0.4872 [-0.4933, -0.4811], n=10, p_pair=2.36e-17, d_z=-57.4 |
| e1, γ=1000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 1200 [1197, 1204] | 1200 [1197, 1204] | Δ=+0.004416 [-0.03647, +0.04531], n=10, p_pair=0.812, d_z=0.0773 |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.2 [50.98, 51.42] | 51.38 [51.16, 51.6] | Δ=-0.1786 [-0.1826, -0.1746], n=10, p_pair=4.44e-15, d_z=-32.1 |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 1200 [1197, 1204] | 1200 [1197, 1204] | Δ=-0.004514 [-0.03957, +0.03054], n=10, p_pair=0.777, d_z=-0.0921 |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.2 [50.98, 51.42] | 51.75 [51.53, 51.96] | Δ=-0.5425 [-0.5478, -0.5372], n=10, p_pair=2.59e-18, d_z=-73.4 |
| e1, γ=1200, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 2001 [1995, 2007] | 2001 [1995, 2007] | Δ=-5.816e-05 [-0.04333, +0.04322], n=10, p_pair=0.998, d_z=-0.000961 |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.2 [50.98, 51.42] | 51.54 [51.32, 51.75] | Δ=-0.3375 [-0.344, -0.3309], n=10, p_pair=1.34e-15, d_z=-36.7 |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 2001 [1995, 2007] | 2001 [1995, 2007] | Δ=-0.02211 [-0.1052, +0.06095], n=10, p_pair=0.562, d_z=-0.19 |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.2 [50.98, 51.42] | 52.02 [51.81, 52.24] | Δ=-0.8256 [-0.8346, -0.8167], n=10, p_pair=6.94e-18, d_z=-65.8 |
| e1, γ=2000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 4002 [3990, 4014] | 4002 [3991, 4014] | Δ=-0.02869 [-0.2924, +0.2351], n=10, p_pair=0.811, d_z=-0.0778 |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.24 [51, 51.47] | 52.23 [52, 52.47] | Δ=-0.9974 [-1.015, -0.9795], n=10, p_pair=6.17e-16, d_z=-40 |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 4002 [3990, 4014] | 4002 [3991, 4014] | Δ=-0.1913 [-0.5688, +0.1862], n=10, p_pair=0.281, d_z=-0.363 |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.24 [51, 51.47] | 53.57 [53.33, 53.81] | Δ=-2.334 [-2.367, -2.301], n=10, p_pair=6.74e-17, d_z=-51.1 |
| e1, γ=4000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 6005 [5992, 6019] | 6005 [5991, 6018] | Δ=+0.8758 [+0.257, +1.495], n=10, p_pair=0.0108, d_z=1.01 |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.36 [51.2, 51.52] | 54.25 [54.05, 54.45] | Δ=-2.89 [-2.945, -2.834], n=10, p_pair=1.12e-15, d_z=-37.4 |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 6005 [5992, 6019] | 5998 [5971, 6024] | Δ=+7.798 [-11.52, +27.12], n=10, p_pair=0.385, d_z=0.289 |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.36 [51.2, 51.52] | 71.54 [69.56, 73.52] | Δ=-20.18 [-22.15, -18.22], n=10, p_pair=2.38e-09, d_z=-7.36 |
| e1, γ=6000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0.003103 [-0.003917, 0.01012] | Δ=-0.003103 [-0.01012, +0.003917], n=10, p_pair=0.343, d_z=-0.316 |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 7002 [6970, 7033] | 6998 [6968, 7028] | Δ=+3.224 [-2.546, +8.994], n=10, p_pair=0.238, d_z=0.4 |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.82 [51.61, 52.03] | 58.33 [57.78, 58.88] | Δ=-6.516 [-6.989, -6.044], n=10, p_pair=1.76e-10, d_z=-9.86 |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7002 [6970, 7033] | 6365 [6339, 6390] | Δ=+636.8 [+587.1, +686.4], n=10, p_pair=3.35e-10, d_z=9.17 |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.82 [51.61, 52.03] | 163 [161.4, 164.6] | Δ=-111.2 [-112.8, -109.7], n=10, p_pair=6.83e-17, d_z=-51 |
| e1, γ=7000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 9.232 [8.625, 9.839] | Δ=-9.232 [-9.839, -8.625], n=10, p_pair=7.34e-11, d_z=-10.9 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 7955 [7929, 7981] | 7883 [7854, 7913] | Δ=+71.82 [+47.51, +96.12], n=10, p_pair=9.02e-05, d_z=2.11 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 82.52 [71.5, 93.55] | 103.6 [98.59, 108.6] | Δ=-21.05 [-28.33, -13.77], n=10, p_pair=0.000106, d_z=-2.07 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 1.28 [0.9224, 1.639] | Δ=-1.28 [-1.639, -0.9224], n=10, p_pair=2.03e-05, d_z=-2.56 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7955 [7929, 7981] | 6374 [6360, 6387] | Δ=+1581 [+1564, +1599], n=10, p_pair=9.28e-18, d_z=63.7 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 82.52 [71.5, 93.55] | 170.9 [170.4, 171.3] | Δ=-88.36 [-99.24, -77.48], n=10, p_pair=1.92e-08, d_z=-5.81 |
| e1, γ=8000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 20.32 [20, 20.63] | Δ=-20.32 [-20.63, -20], n=10, p_pair=1.67e-16, d_z=-46.2 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 7966 [7948, 7984] | 7967 [7949, 7984] | Δ=-0.8496 [-2.268, +0.5683], n=10, p_pair=0.208, d_z=-0.429 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | R (ms) | 150.1 [149.8, 150.5] | 146.8 [146.4, 147.1] | Δ=+3.389 [+3.284, +3.495], n=10, p_pair=8.83e-14, d_z=23 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 20.37 [20.05, 20.68] | 20.32 [20, 20.64] | Δ=+0.0481 [+0.02505, +0.07115], n=10, p_pair=0.00109, d_z=1.49 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7966 [7948, 7984] | 6377 [6363, 6392] | Δ=+1588 [+1562, +1614], n=10, p_pair=2.7e-16, d_z=43.8 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 150.1 [149.8, 150.5] | 173.6 [173.2, 174] | Δ=-23.42 [-23.84, -23], n=10, p_pair=6.06e-16, d_z=-40 |
| e1, γ=10000, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 20.37 [20.05, 20.68] | 36.31 [36.09, 36.53] | Δ=-15.94 [-16.21, -15.68], n=10, p_pair=3.37e-16, d_z=-42.7 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7082 [7066, 7099] | 4600 [4586, 4614] | Δ=+2482 [+2459, +2505], n=10, p_pair=1.64e-18, d_z=77.3 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.54 [51.35, 51.74] | 52.19 [51.94, 52.45] | Δ=-0.6505 [-0.8086, -0.4925], n=10, p_pair=6.47e-06, d_z=-2.94 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 5.617 [5.359, 5.875] | 38.72 [38.55, 38.89] | Δ=-33.1 [-33.39, -32.81], n=10, p_pair=1e-18, d_z=-81.6 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, det | 1.25 | X (req/s) | 7289 [7277, 7302] | 5066 [5055, 5077] | Δ=+2223 [+2215, +2232], n=10, p_pair=7.17e-22, d_z=182 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, det | 1.25 | R (ms) | 51.53 [51.36, 51.7] | 51.99 [51.74, 52.24] | Δ=-0.458 [-0.5871, -0.3288], n=10, p_pair=2.17e-05, d_z=-2.54 |
| e2, γ=7500, c=8, K=16, s=1 ms, D=50 ms, det | 1.25 | Pblock (%) | 2.879 [2.747, 3.011] | 32.5 [32.39, 32.61] | Δ=-29.62 [-29.73, -29.52], n=10, p_pair=3.04e-22, d_z=-201 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7447 [7424, 7471] | 5700 [5685, 5714] | Δ=+1748 [+1724, +1771], n=10, p_pair=4.8e-17, d_z=53.1 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 52.37 [52.16, 52.58] | 54.47 [54.21, 54.74] | Δ=-2.106 [-2.239, -1.973], n=10, p_pair=5.08e-11, d_z=-11.3 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0.7691 [0.6449, 0.8934] | 24.05 [23.82, 24.28] | Δ=-23.28 [-23.54, -23.02], n=10, p_pair=7.57e-18, d_z=-65.2 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, det | 1.25 | X (req/s) | 7495 [7475, 7514] | 6111 [6103, 6120] | Δ=+1383 [+1364, +1402], n=10, p_pair=7.07e-17, d_z=50.9 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, det | 1.25 | R (ms) | 52.01 [51.8, 52.22] | 54.43 [54.19, 54.66] | Δ=-2.415 [-2.524, -2.306], n=10, p_pair=2.45e-12, d_z=-15.9 |
| e2, γ=7500, c=8, K=40, s=1 ms, D=50 ms, det | 1.25 | Pblock (%) | 0.1431 [0.09044, 0.1959] | 18.56 [18.37, 18.75] | Δ=-18.42 [-18.61, -18.22], n=10, p_pair=4.7e-18, d_z=-68.7 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7501 [7476, 7525] | 6149 [6135, 6163] | Δ=+1352 [+1323, +1382], n=10, p_pair=3.8e-15, d_z=32.7 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 52.83 [52.58, 53.08] | 58.77 [58.49, 59.04] | Δ=-5.936 [-6.124, -5.749], n=10, p_pair=1.02e-13, d_z=-22.6 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0.0754 [0.02257, 0.1282] | 18.06 [17.79, 18.32] | Δ=-17.98 [-18.26, -17.71], n=10, p_pair=1.4e-16, d_z=-47.1 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, det | 1.25 | X (req/s) | 7507 [7481, 7532] | 6352 [6347, 6357] | Δ=+1155 [+1133, +1177], n=10, p_pair=1.08e-15, d_z=37.5 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, det | 1.25 | R (ms) | 52.11 [51.87, 52.35] | 59.49 [59.27, 59.72] | Δ=-7.38 [-7.459, -7.302], n=10, p_pair=5.63e-18, d_z=-67.4 |
| e2, γ=7500, c=8, K=80, s=1 ms, D=50 ms, det | 1.25 | Pblock (%) | 0 [0, 0] | 15.36 [15.17, 15.55] | Δ=-15.36 [-15.55, -15.17], n=10, p_pair=1.83e-17, d_z=-59.1 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7495 [7466, 7525] | 6359 [6345, 6373] | Δ=+1136 [+1105, +1167], n=10, p_pair=3.1e-14, d_z=25.9 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 52.92 [52.55, 53.29] | 75.13 [74.8, 75.47] | Δ=-22.22 [-22.53, -21.91], n=10, p_pair=6.61e-17, d_z=-51.2 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 15.28 [14.97, 15.59] | Δ=-15.28 [-15.59, -14.97], n=10, p_pair=1.92e-15, d_z=-35.2 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, det | 1.25 | X (req/s) | 7496 [7465, 7526] | 6400 [6397, 6402] | Δ=+1096 [+1066, +1126], n=10, p_pair=2.75e-14, d_z=26.2 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, det | 1.25 | R (ms) | 52.15 [51.9, 52.4] | 77.68 [77.42, 77.95] | Δ=-25.53 [-25.71, -25.36], n=10, p_pair=1.2e-19, d_z=-103 |
| e2, γ=7500, c=8, K=200, s=1 ms, D=50 ms, det | 1.25 | Pblock (%) | 0 [0, 0] | 14.73 [14.48, 14.99] | Δ=-14.73 [-14.99, -14.48], n=10, p_pair=4.64e-16, d_z=-41.3 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7516 [7479, 7553] | 6370 [6343, 6397] | Δ=+1146 [+1089, +1202], n=10, p_pair=5.48e-12, d_z=14.5 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 52.87 [52.36, 53.37] | 169.3 [168.3, 170.3] | Δ=-116.4 [-117.2, -115.6], n=10, p_pair=8.29e-20, d_z=-108 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 15.27 [14.61, 15.93] | Δ=-15.27 [-15.93, -14.61], n=10, p_pair=1.62e-12, d_z=-16.6 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, det | 1.25 | X (req/s) | 7517 [7480, 7555] | 6406 [6401, 6411] | Δ=+1111 [+1075, +1148], n=10, p_pair=1.54e-13, d_z=21.6 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, det | 1.25 | R (ms) | 52.09 [51.79, 52.38] | 171.6 [171.3, 171.8] | Δ=-119.5 [-119.7, -119.3], n=10, p_pair=5.04e-25, d_z=-409 |
| e2, γ=7500, c=8, K=800, s=1 ms, D=50 ms, det | 1.25 | Pblock (%) | 0 [0, 0] | 14.76 [14.41, 15.11] | Δ=-14.76 [-15.11, -14.41], n=10, p_pair=7.81e-15, d_z=-30.1 |
| e2, γ=7500, c=2, K=200, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 1995 [1984, 2006] | 1593 [1583, 1602] | Δ=+402.4 [+393.7, +411.2], n=10, p_pair=3.54e-15, d_z=32.9 |
| e2, γ=7500, c=2, K=200, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 150.1 [149.3, 150.9] | 175.3 [174.4, 176.1] | Δ=-25.15 [-25.61, -24.69], n=10, p_pair=7.27e-16, d_z=-39.2 |
| e2, γ=7500, c=2, K=200, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 73.41 [73.25, 73.57] | 78.77 [78.64, 78.91] | Δ=-5.361 [-5.478, -5.244], n=10, p_pair=3.67e-15, d_z=-32.8 |
| e2, γ=7500, c=4, K=200, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 3991 [3976, 4005] | 3190 [3177, 3204] | Δ=+800.4 [+790.4, +810.3], n=10, p_pair=2.33e-17, d_z=57.5 |
| e2, γ=7500, c=4, K=200, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 100.1 [99.69, 100.5] | 112 [111.6, 112.5] | Δ=-11.92 [-12.17, -11.68], n=10, p_pair=2.14e-15, d_z=-34.8 |
| e2, γ=7500, c=4, K=200, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 46.83 [46.56, 47.09] | 57.48 [57.24, 57.72] | Δ=-10.66 [-10.8, -10.52], n=10, p_pair=3.63e-17, d_z=-54.8 |
| e2, γ=7500, c=16, K=200, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 7505 [7484, 7526] | 7501 [7479, 7522] | Δ=+4.308 [+2.112, +6.504], n=10, p_pair=0.00163, d_z=1.4 |
| e2, γ=7500, c=16, K=200, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.23 [51.05, 51.41] | 53.23 [53.03, 53.42] | Δ=-1.998 [-2.047, -1.949], n=10, p_pair=1.1e-14, d_z=-29 |
| e2, γ=7500, c=16, K=200, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0.0638 [0.04452, 0.08308] | Δ=-0.0638 [-0.08308, -0.04452], n=10, p_pair=3.75e-05, d_z=-2.37 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1 | X (req/s) | 6992 [6968, 7015] | 6930 [6903, 6957] | Δ=+61.45 [+50.17, +72.74], n=10, p_pair=6.13e-07, d_z=3.9 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1 | R (ms) | 51.95 [51.72, 52.19] | 56.88 [56.58, 57.18] | Δ=-4.93 [-5.064, -4.796], n=10, p_pair=2.69e-14, d_z=-26.3 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1 | Pblock (%) | 0 [0, 0] | 0.9091 [0.7945, 1.024] | Δ=-0.9091 [-1.024, -0.7945], n=10, p_pair=2.35e-08, d_z=-5.68 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 6992 [6968, 7015] | 6280 [6270, 6290] | Δ=+711.8 [+686.6, +737], n=10, p_pair=2.83e-13, d_z=20.2 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.95 [51.72, 52.19] | 67.28 [66.93, 67.62] | Δ=-15.33 [-15.56, -15.09], n=10, p_pair=1.48e-16, d_z=-46.9 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 10.32 [9.972, 10.67] | Δ=-10.32 [-10.67, -9.972], n=10, p_pair=1.83e-13, d_z=-21.2 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.5 | X (req/s) | 6992 [6968, 7015] | 5318 [5299, 5336] | Δ=+1674 [+1640, +1708], n=10, p_pair=1.87e-15, d_z=35.3 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.5 | R (ms) | 51.95 [51.72, 52.19] | 75.68 [75.33, 76.03] | Δ=-23.73 [-23.93, -23.52], n=10, p_pair=9.56e-19, d_z=-82 |
| e3, γ=7000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.5 | Pblock (%) | 0 [0, 0] | 24.06 [23.66, 24.47] | Δ=-24.06 [-24.47, -23.66], n=10, p_pair=3.52e-16, d_z=-42.5 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=10 ms, exp | 1.25 | X (req/s) | 6002 [5984, 6021] | 5848 [5829, 5867] | Δ=+154.3 [+143, +165.6], n=10, p_pair=1.9e-10, d_z=9.78 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=10 ms, exp | 1.25 | R (ms) | 11.23 [11.18, 11.28] | 20.73 [20.54, 20.91] | Δ=-9.494 [-9.643, -9.345], n=10, p_pair=1.88e-16, d_z=-45.6 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=10 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 2.373 [2.191, 2.555] | Δ=-2.373 [-2.555, -2.191], n=10, p_pair=2.92e-10, d_z=-9.32 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | X (req/s) | 6001 [5984, 6018] | 5849 [5827, 5871] | Δ=+152.6 [+136.7, +168.5], n=10, p_pair=4.44e-09, d_z=6.86 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | R (ms) | 51.41 [51.18, 51.64] | 60.97 [60.65, 61.29] | Δ=-9.56 [-9.684, -9.436], n=10, p_pair=3.41e-17, d_z=-55.1 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 2.373 [2.189, 2.557] | Δ=-2.373 [-2.557, -2.189], n=10, p_pair=3.25e-10, d_z=-9.21 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=200 ms, exp | 1.25 | X (req/s) | 5982 [5964, 6000] | 5851 [5828, 5874] | Δ=+131.4 [+120.4, +142.3], n=10, p_pair=5.93e-10, d_z=8.6 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=200 ms, exp | 1.25 | R (ms) | 199.7 [198.8, 200.6] | 212.3 [211.3, 213.2] | Δ=-12.53 [-12.92, -12.15], n=10, p_pair=7.84e-14, d_z=-23.3 |
| e3, γ=6000, c=8, K=160, s=1 ms, D=200 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 2.372 [2.187, 2.558] | Δ=-2.372 [-2.558, -2.187], n=10, p_pair=3.41e-10, d_z=-9.16 |
| e3, γ=6000, c=8, K=160, s=0.5 ms, D=50 ms, exp | 1.25 | X (req/s) | 6001 [5984, 6018] | 6002 [5984, 6019] | Δ=-0.4443 [-0.8624, -0.02617], n=10, p_pair=0.0397, d_z=-0.76 |
| e3, γ=6000, c=8, K=160, s=0.5 ms, D=50 ms, exp | 1.25 | R (ms) | 50.72 [50.49, 50.95] | 51.4 [51.18, 51.63] | Δ=-0.6826 [-0.6925, -0.6728], n=10, p_pair=8.67e-17, d_z=-49.7 |
| e3, γ=6000, c=8, K=160, s=0.5 ms, D=50 ms, exp | 1.25 | Pblock (%) | 0 [0, 0] | 0 [0, 0] | Δ=+0, n=10. Paired differences are constant to numerical precision, so p_pair and d_z are undefined. |
| e3, γ=6000, c=8, K=160, s=2 ms, D=50 ms, exp | 1.25 | X (req/s) | 3992 [3975, 4009] | 3192 [3171, 3212] | Δ=+800.4 [+790.6, +810.2], n=10, p_pair=1.97e-17, d_z=58.6 |
| e3, γ=6000, c=8, K=160, s=2 ms, D=50 ms, exp | 1.25 | R (ms) | 89.85 [89.44, 90.25] | 97.59 [97.08, 98.09] | Δ=-7.739 [-7.901, -7.576], n=10, p_pair=2.58e-15, d_z=-34.1 |
| e3, γ=6000, c=8, K=160, s=2 ms, D=50 ms, exp | 1.25 | Pblock (%) | 33.49 [33.11, 33.87] | 46.83 [46.47, 47.19] | Δ=-13.34 [-13.53, -13.15], n=10, p_pair=8.42e-17, d_z=-49.9 |

Δ is the mean paired difference (Loom − Bun) across seeds, with a 95% Student's t confidence interval. p_pair is the two-sided t-test p-value for a mean difference of zero. d_z is Δ divided by the sample standard deviation of the differences. Each p-value applies to one comparison.

## E6 — ANOVA for the 2³ factorial design

Tables 9 and 10 of Design.pdf specify eight combinations of ρ_ref ∈ {0.7, 1.1}, K/core ∈ {10, 100} and c ∈ {1, 8}. The E6 data needed to estimate main effects and interactions are missing.
