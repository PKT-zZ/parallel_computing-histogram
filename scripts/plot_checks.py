"""Reject ambiguous chart inputs before creating any output files."""
from itertools import product


def require_same(rows, fields):
    for field in fields:
        if len({r[field] for r in rows}) > 1:
            raise ValueError(f"Mixed {field} values. Select one batch or use separate summaries.")


def validate_b(rows, thread_field):
    if not rows:
        raise ValueError("Empty B summary.")
    require_same(rows, ("n", "seed", "reps"))
    require_same([r for r in rows if r["mode"] != "serial"], ("threads_req", thread_field))
    dists = {r["dist"] for r in rows}
    modes = {r["mode"] for r in rows}
    bins = {int(r["bins"]) for r in rows}
    if not dists <= {"uniform", "skewed"} or min(bins) < 1 or max(bins) > 256:
        raise ValueError("Invalid distribution or bin count in B summary.")
    if "serial" not in modes or not modes <= {"serial", "atomic", "local", "padded"}:
        raise ValueError("Invalid mode or missing Serial in B summary.")
    cells = {(r["dist"], int(r["bins"]), r["mode"]) for r in rows}
    if len(cells) != len(rows):
        raise ValueError("Duplicate B measurements for the same distribution, bins and mode.")
    if cells != set(product(dists, bins, modes)):
        raise ValueError("Incomplete B matrix. Check distributions, bins and modes.")


def validate_summary(rows):
    if not rows:
        raise ValueError("No matching measurements.")
    # Each experiment produces a separate set of figures. All dot groups use
    # the same filenames, so they must be filtered to a single group.
    dot = [r for r in rows if r["problem"] == "dot_product"]
    require_same(dot, ("experiment_group",))
    for group in {r["experiment_group"] for r in rows}:
        batch = [r for r in rows if r["experiment_group"] == group]
        require_same(batch, ("problem", "run_tag", "seed", "warmup", "reps", "cpu_model",
                             "compiler", "cxx_flags", "openmp_ver", "logical_cpus", "os_platform"))
        if group in ("A", "B") and batch[0]["problem"] == "histogram":
            if group == "B":
                validate_b(batch, "threads_actual")
                continue
            if any(r["bins"] != "256" or r["dist"] not in ("uniform", "skewed") for r in batch):
                raise ValueError("Expected B=256 and a supported distribution for experiment A.")
            modes = {"serial", "atomic", "local", "padded"}
        elif group in ("C", "pilot", "single") and batch[0]["problem"] == "dot_product":
            modes = {"serial", "omp"}
        else:
            raise ValueError(f"Unsupported experiment group or problem: {group}")
        points = set()
        for r in batch:
            if r["mode"] not in modes or not r["speedup"] or not r["efficiency"]:
                raise ValueError(f"Invalid mode or missing metrics in {group}.")
            point = (int(r["n"]), r["dist"], r["mode"], int(r["threads_actual"]))
            if point in points:
                raise ValueError(f"Duplicate chart point for {point}. Check thread limits and batches.")
            points.add(point)
        for n, dist, _, _ in points:
            if (n, dist, "serial", 1) not in points:
                raise ValueError(f"Missing Serial for N={n}, dist={dist}.")
