from __future__ import annotations

import argparse
import csv
import ctypes
import json
import os
import platform
import re
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def find_histogram_bench(explicit_path: Optional[str]) -> Path:
    if explicit_path:
        p = Path(explicit_path)
        if not p.is_file():
            raise FileNotFoundError(f"Không tìm thấy executable: {p}")
        return p

    candidates = [
        PROJECT_ROOT / "build" / "Release" / "histogram_bench.exe",
        PROJECT_ROOT / "build" / "histogram_bench.exe",
        PROJECT_ROOT / "build-ninja" / "histogram_bench.exe",
        PROJECT_ROOT / "build" / "histogram_bench",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "Không tìm thấy histogram_bench. Hãy build dự án trước (xem README.md) "
        "hoặc truyền --bin <duong_dan>."
    )


def get_system_metadata(bench_bin: Path) -> Dict[str, object]:
    meta: Dict[str, object] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "os": platform.platform(),
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "binary": str(bench_bin),
    }

    if sys.platform == "win32":
        try:
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                meta["cpu_name"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except Exception:
            meta["cpu_name"] = platform.processor()

        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            ms = MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                meta["ram_total_gb"] = round(ms.ullTotalPhys / (1024**3), 2)
                meta["ram_avail_gb"] = round(ms.ullAvailPhys / (1024**3), 2)
        except Exception:
            pass
    else:
        meta["cpu_name"] = platform.processor()

    proc = subprocess.run(
        [str(bench_bin), "--info"],
        capture_output=True,
        text=True,
        check=True,
    )
    meta["bench_info"] = proc.stdout.strip()
    return meta


def parse_kv_line(line: str) -> Dict[str, str]:
    tokens = line.strip().split()
    out: Dict[str, str] = {}
    for tok in tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def percentile_linear(sorted_vals: List[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = q * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def aux_memory_bytes(mode: str, actual_threads: int, bins: int) -> int:
    if mode in ("serial", "atomic"):
        return 0
    if mode == "local":
        return actual_threads * bins * 8
    if mode == "padded":
        stride = ((bins + 7) // 8) * 8
        return actual_threads * stride * 8
    return 0


def run_single_config(
    bench_bin: Path,
    mode: str,
    dist: str,
    bins: int,
    n: int,
    threads_req: int,
    seed: int,
    warmup: int,
    reps: int,
) -> List[Dict[str, object]]:
    cmd = [
        str(bench_bin),
        "--mode",
        mode,
        "--dist",
        dist,
        "--bins",
        str(bins),
        "--n",
        str(n),
        "--seed",
        str(seed),
        "--warmup",
        str(warmup),
        "--reps",
        str(reps),
    ]
    if mode != "serial":
        cmd.extend(["--threads", str(threads_req)])

    env = os.environ.copy()
    env["OMP_DYNAMIC"] = "FALSE"

    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=True)
    rows: List[Dict[str, object]] = []
    for line in proc.stdout.splitlines():
        if line.startswith("run="):
            kv = parse_kv_line(line)
            rows.append(
                {
                    "experiment": "B",
                    "mode": kv["mode"],
                    "dist": kv["dist"],
                    "n": int(kv["n"]),
                    "bins": int(kv["bins"]),
                    "seed": int(kv["seed"]),
                    "threads_req": int(kv.get("threads_req", 1)),
                    "actual_threads": int(kv["threads"]),
                    "run": int(kv["run"]),
                    "warmup": warmup,
                    "bin0": int(kv["bin0"]),
                    "total": int(kv["total"]),
                    "time_ms": float(kv["time_ms"]),
                }
            )
    if len(rows) != reps:
        raise RuntimeError(
            f"Kỳ vọng {reps} dòng run= cho ({mode}, {dist}, B={bins}), nhưng nhận {len(rows)}"
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chạy thực nghiệm Nhóm B (ảnh hưởng số bin) cho Thành viên 2."
    )
    parser.add_argument("--bin", dest="bench_bin", default=None, help="Đường dẫn histogram_bench")
    parser.add_argument("--n", type=int, default=100_000_000, help="Kích thước N lớn (mặc định: 10^8)")
    parser.add_argument("--threads", type=int, default=6, help="Số luồng P (mặc định: 6 lõi vật lý)")
    parser.add_argument("--bins", type=int, nargs="+", default=[16, 64, 256], help="Danh sách số bin B")
    parser.add_argument("--dists", nargs="+", default=["uniform", "skewed"], help="Danh sách phân phối")
    parser.add_argument(
        "--modes",
        nargs="+",
        default=["serial", "atomic", "local", "padded"],
        help="Các phương án đo",
    )
    parser.add_argument("--seed", type=int, default=42, help="Seed cố định")
    parser.add_argument("--warmup", type=int, default=1, help="Số lượt warm-up")
    parser.add_argument("--reps", type=int, default=5, help="Số lần đo chính thức (>= 5)")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "results"), help="Thư mục lưu CSV")
    parser.add_argument("--overwrite", action="store_true", help="Cho phép ghi đè file CSV cũ")
    args = parser.parse_args()
    if "serial" not in args.modes:
        parser.error("--modes must include serial for speedup and efficiency")
    if not set(args.dists) <= {"uniform", "skewed"}:
        parser.error("--dists must use uniform or skewed")
    if not set(args.modes) <= {"serial", "atomic", "local", "padded"}:
        parser.error("Invalid --modes")
    if any(len(values) != len(set(values)) for values in (args.modes, args.dists, args.bins)):
        parser.error("Duplicate modes, distributions or bin counts")
    if not all(1 <= b <= 256 for b in args.bins):
        parser.error("--bins must contain values in 1..256")
    if min(args.n, args.threads, args.reps) < 1 or args.warmup < 0 or not 0 <= args.seed < 2**64:
        parser.error("Invalid n, threads, reps, warmup or seed")

    if args.reps < 5:
        print("[CANH BAO] Kế hoạch yêu cầu >= 5 lần đo/cấu hình.", file=sys.stderr)

    bench_bin = find_histogram_bench(args.bench_bin)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_path = out_dir / "exp_b_raw.csv"
    summary_path = out_dir / "exp_b_summary.csv"
    meta_path = out_dir / "exp_b_env.json"

    if not args.overwrite and (raw_path.exists() or summary_path.exists() or meta_path.exists()):
        print(
            f"[LOI] File kết quả đã tồn tại trong {out_dir}. "
            "Dùng --overwrite hoặc chọn --out-dir khác để tránh ghi đè nhầm.",
            file=sys.stderr,
        )
        return 1

    meta = get_system_metadata(bench_bin)
    meta["config"] = {
        "n": args.n,
        "threads_P": args.threads,
        "bins": args.bins,
        "dists": args.dists,
        "modes": args.modes,
        "seed": args.seed,
        "warmup": args.warmup,
        "reps": args.reps,
        "timer_scope": "T_total thuat toan (gom khoi tao bo dem, dem, gop; khong gom sinh du lieu)",
    }

    print("=== THỰC NGHIỆM NHÓM B: ẢNH HƯỞNG SỐ BIN ===")
    print(f"CPU: {meta.get('cpu_name')} | Logical CPUs: {meta.get('logical_cpus')} | RAM: {meta.get('ram_total_gb')} GB")
    print(f"Binary info: {meta.get('bench_info')}")
    print(f"Cấu hình: N={args.n:,}, P={args.threads}, B={args.bins}, dists={args.dists}, reps={args.reps}, warmup={args.warmup}, seed={args.seed}")

    all_raw: List[Dict[str, object]] = []
    # Lưu mốc median serial cho từng (dist, bins)
    serial_median_map: Dict[tuple, float] = {}
    serial_bin0_map: Dict[tuple, int] = {}

    # Đảm bảo đo serial trước để có mốc đối chiếu đúng đắn & speedup
    ordered_modes = ["serial"] + [m for m in args.modes if m != "serial"]

    for dist in args.dists:
        for b in args.bins:
            for mode in ordered_modes:
                req_p = 1 if mode == "serial" else args.threads
                print(f"  -> Đang đo: dist={dist:<7} B={b:<3} mode={mode:<6} p={req_p} ...", flush=True)
                rows = run_single_config(
                    bench_bin=bench_bin,
                    mode=mode,
                    dist=dist,
                    bins=b,
                    n=args.n,
                    threads_req=req_p,
                    seed=args.seed,
                    warmup=args.warmup,
                    reps=args.reps,
                )
                # Kiểm tra khớp bin0 & total giữa các phương án cùng (dist, B)
                bin0_val = int(rows[0]["bin0"])
                if any(r["total"] != args.n or r["bin0"] != bin0_val for r in rows):
                    raise RuntimeError(f"Inconsistent histogram for {mode}, {dist}, B={b}")
                if mode == "serial":
                    serial_bin0_map[(dist, b)] = bin0_val
                elif (dist, b) in serial_bin0_map and bin0_val != serial_bin0_map[(dist, b)]:
                    raise RuntimeError(
                        f"Sai lệch bin0 giữa serial ({serial_bin0_map[(dist, b)]}) và {mode} ({bin0_val}) tại dist={dist}, B={b}"
                    )
                all_raw.extend(rows)

    # Ghi raw CSV
    raw_fields = [
        "experiment", "mode", "dist", "n", "bins", "seed",
        "threads_req", "actual_threads", "run", "warmup",
        "bin0", "total", "time_ms",
    ]
    with raw_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=raw_fields)
        writer.writeheader()
        writer.writerows(all_raw)

    # Tổng hợp summary CSV
    grouped: Dict[tuple, List[Dict[str, object]]] = {}
    for row in all_raw:
        key = (row["dist"], int(row["bins"]), row["mode"], int(row["threads_req"]), int(row["actual_threads"]))
        grouped.setdefault(key, []).append(row)

    # Tính median serial trước
    for (dist, b, mode, req_p, act_p), rows in grouped.items():
        if mode == "serial":
            times = sorted(float(r["time_ms"]) for r in rows)
            serial_median_map[(dist, b)] = percentile_linear(times, 0.50)

    summary_rows: List[Dict[str, object]] = []
    for dist in args.dists:
        for b in args.bins:
            for mode in ordered_modes:
                matching = [
                    (k, v) for k, v in grouped.items()
                    if k[0] == dist and k[1] == b and k[2] == mode
                ]
                for (_, _, _, req_p, act_p), rows in matching:
                    times = sorted(float(r["time_ms"]) for r in rows)
                    med = percentile_linear(times, 0.50)
                    q1 = percentile_linear(times, 0.25)
                    q3 = percentile_linear(times, 0.75)
                    iqr = q3 - q1
                    t_min = times[0]
                    t_max = times[-1]
                    t_serial = serial_median_map[(dist, b)]
                    speedup = (t_serial / med) if med > 0.0 else 0.0
                    efficiency = (speedup / act_p) if act_p > 0 else 0.0
                    throughput = (args.n / (med / 1000.0)) / 1e6 if med > 0.0 else 0.0
                    mem_bytes = aux_memory_bytes(mode, act_p, b)

                    summary_rows.append(
                        {
                            "experiment": "B",
                            "dist": dist,
                            "n": args.n,
                            "bins": b,
                            "mode": mode,
                            "seed": args.seed,
                            "threads_req": req_p,
                            "actual_threads": act_p,
                            "reps": len(times),
                            "median_ms": round(med, 4),
                            "iqr_ms": round(iqr, 4),
                            "min_ms": round(t_min, 4),
                            "max_ms": round(t_max, 4),
                            "speedup": round(speedup, 4),
                            "efficiency": round(efficiency, 4),
                            "throughput_melem_s": round(throughput, 2),
                            "aux_memory_bytes": mem_bytes,
                        }
                    )

    summary_fields = [
        "experiment", "dist", "n", "bins", "mode", "seed",
        "threads_req", "actual_threads", "reps",
        "median_ms", "iqr_ms", "min_ms", "max_ms",
        "speedup", "efficiency", "throughput_melem_s", "aux_memory_bytes",
    ]
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)

    print(f"\nĐã lưu:\n  - {raw_path}\n  - {summary_path}\n  - {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
