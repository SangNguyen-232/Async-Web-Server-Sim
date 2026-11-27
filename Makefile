.PHONY: install test run-exp plot all-pipeline pack clean

install:
	python -m pip install -r requirements.txt

test:
	python -X utf8 -m pytest -v tests

run-exp:
	python -X utf8 -u -m apps.benchmark_experiments_app

plot:
	python -X utf8 -m apps.plotting_app --input-dir results --output-dir results/figures --formats png,pdf

all-pipeline: test
	$(MAKE) run-exp
	$(MAKE) plot

GROUP ?= YY9B
override GROUP := $(value GROUP)
pack: export PACK_GROUP := $(value GROUP)
pack clean: export SPE_CORE_FILES := __init__.py event.py logical_coProcess.py logical_process.py simulation.py
pack clean: export SPE_QUEUE_FILES := __init__.py ladder_queue.py priority_queue.py
pack clean: export SPE_MAKEFILE := $(lastword $(MAKEFILE_LIST))

# Forward slashes below are the canonical member names on every platform.
define SUBMISSION_PACK
import os
import py_compile
import re
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from pypdf import PdfReader

group = os.environ["PACK_GROUP"]
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", group):
    raise SystemExit("Invalid group name.")
name = f"Spe-Ass-final-{group}"
source = Path(os.environ["SPE_MAKEFILE"]).resolve().parent
if source.name != "SPE-dev":
    raise SystemExit("Run make pack from the SPE-dev source directory.")
documents = source.parent if source.parent.name == name else source.parent / name
archive = documents.parent / (name + ".zip")

reports = (
    f"The Phase 1 submission/Spe-Ass-Spec-{group}.pdf",
    "Architecture and class diagrams/Architecture-and-class-diagrams.pdf",
    "A description of the workload/Workload.pdf",
    "A description of the experiments/Experiments.pdf",
    "Validation and evaluation/Validation-and-evaluation.pdf",
    "A user manual/User-manual.pdf",
)
layout = {
    "": (".gitignore GUIDE.md LICENSE Makefile README.md requirements.txt"),
    "apps": ("__init__.py benchmark_experiments_app.py distributed_sequential_app.py plotting_app.py "
             "simulator_app.py synchronous_sequential_app.py"),
    "bkitevsim": ".gitkeep",
    "bkitevsim/core": os.environ["SPE_CORE_FILES"],
    "bkitevsim/dispatchers": "__init__.py sequential_eventdispatcher.py",
    "bkitevsim/queues": os.environ["SPE_QUEUE_FILES"],
    "docs": "architecture.md user_manual.md",
    "docs/diagrams": ".gitkeep architecture.svg classes.svg",
    "exam": ".gitkeep",
    "scenarios": "__init__.py analytical.py async_runtime_lps.py config.py",
    "tests": "__init__.py test_invariants.py test_models.py",
    "results": (".gitkeep e1_throughput_curves.csv e2_capacity_delay.csv e3_loom_vs_bun_sensitivity.csv "
                "e4_closed_loop.csv e5_special_scenarios.csv raw_seed_runs.csv verification_summary.csv"),
    "results/figures": ".gitkeep analysis_summary.md fig8_verification.md",
}
figures = ("fig1_e1_throughput", "fig2_latency", "fig3_blocking", "fig4_utilization", "fig5_io_delay",
           "fig6_capacity", "fig7_closed_loop", "loom_vs_bun", "s8_backend", "s10_long_cpu",
           "sensitivity_c", "sensitivity_kappa", "sensitivity_s")
sources = [Path(folder) / filename for folder, filenames in layout.items() for filename in filenames.split()]
sources.extend(Path("results/figures") / f"{stem}.{fmt}" for stem in figures for fmt in ("pdf", "png"))
bytecode_sources = [p for p in sources if p.parent.as_posix() in ("bkitevsim/core", "bkitevsim/queues")]

def read_member(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Missing or linked submission file: {path}")
    data = path.read_bytes()
    if not data and path.name not in (".gitkeep", "__init__.py"):
        raise ValueError(f"Empty submission file: {path}")
    if path.suffix == ".pdf":
        if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
            raise ValueError(f"Invalid PDF envelope: {path}")
        try:
            doc = PdfReader(BytesIO(data), strict=True)
            if doc.is_encrypted or not len(doc.pages):
                raise ValueError("encrypted or empty document")
            for page in doc.pages:
                content = page.get_contents()
                if content is not None:
                    content.get_data()
        except Exception as err:
            raise ValueError(f"Unreadable PDF: {path}: {err}") from err
    return data

def cached_code(source_rel, scratch):
    cache_rel = source_rel.parent / "__pycache__" / (source_rel.stem + ".cpython-313.pyc")
    path = source / cache_rel
    if path.resolve() != path:
        raise ValueError(f"Linked bytecode path: {path}")
    magic = bytes.fromhex("f30d0d0a")
    if sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 13):
        compiled = scratch / cache_rel
        compiled.parent.mkdir(parents=True, exist_ok=True)
        py_compile.compile(str(source / source_rel), cfile=str(compiled), dfile=source_rel.as_posix(),
                           doraise=True, optimize=0, invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
        data = compiled.read_bytes()
    else:
        import _imp
        data = read_member(path)
        current_hash = _imp.source_hash(int.from_bytes(magic, "little"), (source / source_rel).read_bytes())
        if len(data) <= 16 or data[:4] != magic or int.from_bytes(data[4:8], "little") != 3 or data[8:16] != current_hash:
            raise ValueError(f"Missing or stale CPython 3.13 checked-hash cache: {cache_rel}. Repack with CPython 3.13.")
    return cache_rel, data

def build(scratch):
    members = {r: read_member(documents / r) for r in reports}
    for rel in sources:
        members["SPE-dev/" + rel.as_posix()] = read_member(source / rel)
    for rel in bytecode_sources:
        cache, data = cached_code(rel, scratch)
        members["SPE-dev/" + cache.as_posix()] = data
    staged = scratch / archive.name
    ordered = [name + "/" + rel for rel in sorted(members)]
    with ZipFile(staged, "w") as bundle:
        for rel, member in zip(sorted(members), ordered):
            info = ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, members[rel], compress_type=ZIP_DEFLATED)
    with ZipFile(staged) as bundle:
        if bundle.namelist() != ordered or bundle.testzip() is not None:
            raise ValueError("Archive manifest or CRC verification failed.")
    staged.replace(archive)
    print(f"{archive} ({len(ordered)} files)")

try:
    with TemporaryDirectory(prefix=".submission-", dir=archive.parent) as work:
        build(Path(work))
except (OSError, ValueError, py_compile.PyCompileError) as err:
    raise SystemExit(str(err))
endef

pack: export SPE_PACK := $(value SUBMISSION_PACK)
pack:
	@python -X utf8 -B -c "import os; exec(os.environ['SPE_PACK'])"

define SUBMISSION_CLEAN
from pathlib import Path
import os
import shutil

source = Path(os.environ["SPE_MAKEFILE"]).resolve().parent
keep = {source / "bkitevsim" / folder / "__pycache__" / (stem + ".cpython-313.pyc")
        for folder, names in (("core", os.environ["SPE_CORE_FILES"]), ("queues", os.environ["SPE_QUEUE_FILES"]))
        for stem in (Path(filename).stem for filename in names.split())}
for directory in source.rglob("__pycache__"):
    if not directory.is_dir() or directory.resolve() != directory:
        continue
    if any(p.parent == directory for p in keep):
        for item in directory.iterdir():
            if item not in keep and (item.is_file() or item.is_symlink()):
                item.unlink()
    else:
        shutil.rmtree(directory)
pytest_cache = source / ".pytest_cache"
if pytest_cache.is_dir() and pytest_cache.resolve() == pytest_cache:
    shutil.rmtree(pytest_cache)
endef

clean: export SPE_CLEAN := $(value SUBMISSION_CLEAN)
clean:
	@python -X utf8 -B -c "import os; exec(os.environ['SPE_CLEAN'])"
