from dataclasses import dataclass
from typing import Optional

# Logical process IDs shared by all scenarios
SRC_ID = 0
DISP_ID = 1
IO_ID = 2
SINK_ID = 3
WORKER_BASE_ID = 10


@dataclass
class SimConfig:
    """Input parameters for a discrete-event simulation scenario."""
    gamma: float                        # Total open-loop arrival rate (requests/s)
    c: int = 1                          # Number of cores, workers, or carrier threads
    K: int = 100                        # CPU station capacity, including requests in service and in the queue
    s: float = 1e-3                     # Mean CPU service time (seconds)
    D: float = 50e-3                    # Mean I/O delay (seconds), with 0 bypassing the I/O station
    arch: str = "shared"                # "shared" (Event loop / Loom) | "partitioned" (Bun)
    routing: str = "random"             # "random" (Poisson split) | "rr" (Round-Robin)
    kappa: float = 1.0                  # CPU service time multiplier for Bun kernel threads
    dist_cpu: str = "exp"               # "exp" (exponential) | "det" (deterministic)
    dist_io: str = "exp"                # "exp" (exponential) | "det" (deterministic)
    n_req: int = 30_000                 # Total number of requests to generate
    warm_ratio: float = 0.10            # Minimum fraction of requests used for warm-up
    closed_C: int = 0                   # Number of concurrent closed-loop connections, or 0 for open-loop arrivals
    t_err: float = 1e-2                 # Closed-loop retry delay after rejection (seconds)
    think_time: float = 0.0             # Closed-loop think time z (seconds)
    backend_limit: Optional[int] = None # Backend connection limit for S8, or None for M/M/inf
    heavy_prob: float = 0.0             # Probability of a CPU-intensive task (S10)
    heavy_mult: float = 20.0            # CPU service time multiplier for intensive tasks (S10)
    dispatcher_type: str = "sequential" # "sequential" | "distributed_sequential"
    seed: int = 1                       # Random seed


@dataclass
class SimMetrics:
    """Metrics collected during a single simulation run."""
    Pblock: float
    X: float
    R: float
    Wq: float
    W_cpu: float
    p95: float
    p99: float
    L_cpu: float
    L_io: float
    L_sys: float
    U: float
    events_processed: int
    wall_time: float
    n_done: int
    n_rejected: int
    n_arrived: int
    T_obs: float
    conservation_ok: bool
