#!/usr/bin/env python3
"""Chạy thử (pilot, single) hoặc đo Histogram (A, B) và tích vô hướng (C).

raw.csv lưu từng lượt đo và số luồng thực tế. summary.csv tổng hợp thời gian,
speedup và hiệu suất theo cấu hình. Mặc định, chương trình dừng nếu tệp kết quả
đã tồn tại. Dùng --if-exists append để thêm cấu hình mới vào một đợt tương thích.
"""

from __future__ import annotations

import argparse
import ctypes
import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent

RAW_COLUMNS = [
    "timestamp",
    "run_tag",
    "experiment_group",
    "config_id",
    "problem",
    "mode",
    "n",
    "bins",
    "dist",
    "seed",
    "threads_req",
    "threads_actual",
    "warmup",
    "reps",
    "run_idx",
    "result_checksum",
    "time_ms",
    "binary_path",
    "compiler",
    "cxx_flags",
    "openmp_ver",
    "cpu_model",
    "physical_cores",
    "logical_cpus",
    "ram_gb",
    "os_platform",
]

SUMMARY_COLUMNS = [
    "run_tag",
    "experiment_group",
    "config_id",
    "problem",
    "mode",
    "n",
    "bins",
    "dist",
    "seed",
    "threads_req",
    "threads_actual",
    "warmup",
    "reps",
    "runs_recorded",
    "result_checksum",
    "median_ms",
    "q1_ms",
    "q3_ms",
    "iqr_ms",
    "min_ms",
    "max_ms",
    "mean_ms",
    "std_ms",
    "serial_median_ms",
    "speedup",
    "efficiency",
    "throughput_melem_s",
    "compiler",
    "cxx_flags",
    "openmp_ver",
    "cpu_model",
    "logical_cpus",
    "ram_gb",
    "os_platform",
]


def percentile_linear(sorted_vals: Sequence[float], q: float) -> float:
    """Tinh phan vi q (0..100) theo phuong phap noi suy tuyen tinh."""
    if not sorted_vals:
        raise ValueError("Danh sach gia tri rong.")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (q / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def detect_cpu_name() -> str:
    if platform.system() == "Windows":
        try:
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(val, str) and val.strip():
                    return val.strip()
        except OSError:
            pass
    proc = platform.processor()
    return proc.strip() if proc else "Unknown CPU"


def detect_ram_gb() -> str:
    if platform.system() == "Windows":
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

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return f"{stat.ullTotalPhys / (1024 ** 3):.2f}"
        except Exception:
            pass
    try:
        meminfo = Path("/proc/meminfo")
        if meminfo.exists():
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return f"{kb / (1024 ** 2):.2f}"
    except Exception:
        pass
    return "Unknown"


def detect_physical_cores() -> str:
    if platform.system() == "Windows":
        try:
            class SYSTEM_LOGICAL_PROCESSOR_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("ProcessorMask", ctypes.c_size_t),
                    ("Relationship", ctypes.c_uint32),
                    ("Reserved", ctypes.c_ubyte * 16),
                ]

            k32 = ctypes.windll.kernel32
            buf_len = ctypes.c_uint32(0)
            k32.GetLogicalProcessorInformation(None, ctypes.byref(buf_len))
            if buf_len.value > 0:
                entry_size = ctypes.sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION)
                count = buf_len.value // entry_size
                buf = (SYSTEM_LOGICAL_PROCESSOR_INFORMATION * count)()
                if k32.GetLogicalProcessorInformation(buf, ctypes.byref(buf_len)):
                    cores = sum(1 for item in buf if item.Relationship == 0)
                    if cores > 0:
                        return str(cores)
        except Exception:
            pass
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            txt = res.stdout.strip()
            if txt.isdigit() and int(txt) > 0:
                return txt
        except Exception:
            pass
    return "Unknown"


def find_binary(explicit_path: Optional[str], names: Sequence[str]) -> Optional[Path]:
    if explicit_path:
        p = Path(explicit_path)
        return p if p.exists() else None
    candidates: List[Path] = []
    for name in names:
        candidates.extend(
            [
                ROOT_DIR / "build" / "Release" / name,
                ROOT_DIR / "build" / name,
                ROOT_DIR / name,
            ]
        )
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


def parse_kv_line(line: str) -> Dict[str, str]:
    tokens = line.strip().split()
    out: Dict[str, str] = {}
    for tok in tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def probe_binary_info(binary: Path) -> Dict[str, str]:
    info = {
        "compiler": "Unknown",
        "openmp_ver": "Unknown",
        "cxx_flags": "Release (-O3 / /O2 + OpenMP)",
    }
    try:
        res = subprocess.run(
            [str(binary), "--info"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            kv = parse_kv_line(res.stdout)
            # parse compiler=... which may have spaces inside compiler=...
            m_comp = re.search(r"compiler=(.+?)\s+openmp=", res.stdout)
            if m_comp:
                info["compiler"] = m_comp.group(1).strip()
            elif "compiler" in kv:
                info["compiler"] = kv["compiler"]
            if "openmp" in kv:
                info["openmp_ver"] = kv["openmp"]
            if "MSVC" in info["compiler"]:
                info["cxx_flags"] = "/O2 /openmp /std:c++17"
            elif "GCC" in info["compiler"] or "Clang" in info["compiler"]:
                info["cxx_flags"] = "-O3 -fopenmp -std=c++17"
    except Exception:
        pass
    return info


def parse_int_list(raw: str) -> List[int]:
    vals: List[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            raise ValueError("Danh sach so nguyen co muc rong.")
        v = int(part)
        if v <= 0:
            raise ValueError(f"Gia tri phai > 0: {v}")
        vals.append(v)
    if len(set(vals)) != len(vals):
        raise ValueError("Danh sach so nguyen co muc trung lap.")
    return vals


def resolve_output_targets(
    output_dir: Path,
    if_exists: str,
    run_tag: str,
) -> Tuple[Path, Path, Path, str]:
    """
    Xac dinh duong dan raw.csv, summary.csv, config_dir va chong ghi de nham.
    Tra ve (raw_csv, summary_csv, configs_dir, effective_mode).
    """
    raw_csv = output_dir / "raw.csv"
    summary_csv = output_dir / "summary.csv"
    configs_dir = output_dir / "configs"

    if not any(p.exists() for p in (raw_csv, summary_csv, output_dir / "environment.json")):
        return raw_csv, summary_csv, configs_dir, "fresh"

    if if_exists == "error":
        raise FileExistsError(
            f"Tep ket qua da ton tai tai '{output_dir}'. "
            "De tranh ghi de nham du lieu da do, hay chon mot trong cac cach sau:\n"
            "  1) Dung --output-dir <thu_muc_moi>\n"
            "  2) Dung --if-exists append (neu muon noi them nhom/cau hinh moi)\n"
            "  3) Dung --if-exists new-tag (tu tao thu muc kem timestamp)\n"
            "  4) Dung --if-exists overwrite (neu chu dong muon ghi de)"
        )
    if if_exists == "new-tag":
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        tagged_dir = output_dir / f"{run_tag}_{stamp}"
        return (
            tagged_dir / "raw.csv",
            tagged_dir / "summary.csv",
            tagged_dir / "configs",
            "fresh",
        )
    if if_exists == "append":
        if not all(p.is_file() for p in (raw_csv, summary_csv, output_dir / "environment.json")):
            raise FileExistsError("Append requires raw.csv, summary.csv and environment.json.")
        if any((output_dir / f).exists() for f in ("wall.csv", "provenance.json", "bin-checks.log")):
            raise FileExistsError("Cannot append to a measured dataset with separate logs. Use a new directory.")
        return raw_csv, summary_csv, configs_dir, "append"
    if if_exists == "overwrite":
        return raw_csv, summary_csv, configs_dir, "overwrite"
    raise ValueError(f"Che do --if-exists khong hop le: {if_exists}")


def run_dot_config(
    binary: Path,
    mode: str,
    n: int,
    threads_req: int,
    seed: int,
    warmup: int,
    reps: int,
    dry_run: bool,
) -> List[Dict[str, str]]:
    cmd = [
        str(binary),
        "--mode",
        mode,
        "--n",
        str(n),
        "--seed",
        str(seed),
        "--warmup",
        str(warmup),
        "--reps",
        str(reps),
    ]
    if mode == "omp":
        cmd.extend(["--threads", str(threads_req)])

    if dry_run:
        print("[DRY-RUN]", " ".join(cmd))
        return []

    env = os.environ.copy()
    env.setdefault("OMP_DYNAMIC", "FALSE")

    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise RuntimeError(
            f"Lenh chay that bai (exit={res.returncode}): {' '.join(cmd)}\n{res.stderr}"
        )

    runs: List[Dict[str, str]] = []
    for line in res.stdout.splitlines():
        if line.startswith("run="):
            runs.append(parse_kv_line(line))
    if len(runs) != reps:
        raise RuntimeError(
            f"So dong 'run=' khong khop reps={reps} cho lenh {' '.join(cmd)}\n"
            f"Stdout:\n{res.stdout}"
        )
    return runs


def run_histogram_config(
    binary: Path,
    mode: str,
    n: int,
    bins: int,
    dist: str,
    threads_req: int,
    seed: int,
    warmup: int,
    reps: int,
    dry_run: bool,
) -> List[Dict[str, str]]:
    cmd = [
        str(binary),
        "--mode",
        mode,
        "--n",
        str(n),
        "--bins",
        str(bins),
        "--dist",
        dist,
        "--seed",
        str(seed),
        "--warmup",
        str(warmup),
        "--reps",
        str(reps),
    ]
    if mode != "serial":
        cmd.extend(["--threads", str(threads_req)])

    if dry_run:
        print("[DRY-RUN]", " ".join(cmd))
        return []

    env = os.environ.copy()
    env.setdefault("OMP_DYNAMIC", "FALSE")

    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise RuntimeError(
            f"Lenh histogram that bai (exit={res.returncode}): {' '.join(cmd)}\n{res.stderr}"
        )

    runs: List[Dict[str, str]] = []
    for line in res.stdout.splitlines():
        if line.startswith("run="):
            runs.append(parse_kv_line(line))
    if len(runs) != reps:
        raise RuntimeError(
            f"So dong 'run=' khong khop reps={reps} cho lenh {' '.join(cmd)}\n"
            f"Stdout:\n{res.stdout}"
        )
    return runs


def compute_summary_rows(raw_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    group_order: List[Tuple[Any, ...]] = []

    for row in raw_rows:
        key = (
            row["run_tag"],
            row["experiment_group"],
            row["problem"],
            row["mode"],
            int(row["n"]),
            str(row["bins"]),
            str(row["dist"]),
            int(row["seed"]),
            int(row["threads_req"]),
            int(row["threads_actual"]),
        )
        if key not in grouped:
            grouped[key] = []
            group_order.append(key)
        grouped[key].append(row)

    # Luu moc serial median theo (run_tag, experiment_group, problem, n, bins, dist, seed)
    serial_baselines: Dict[Tuple[Any, ...], Tuple[float, str]] = {}
    temp_summaries: List[Dict[str, Any]] = []

    for key in group_order:
        rows = grouped[key]
        times = sorted(float(r["time_ms"]) for r in rows)
        med = percentile_linear(times, 50.0)
        q1 = percentile_linear(times, 25.0)
        q3 = percentile_linear(times, 75.0)
        iqr = q3 - q1
        mean_val = statistics.mean(times)
        std_val = statistics.stdev(times) if len(times) > 1 else 0.0

        first = rows[0]
        checksums = {str(r["result_checksum"]) for r in rows}
        if len(checksums) != 1:
            raise RuntimeError(
                f"Ket qua khong nhat quan giua cac lan do tai config {first['config_id']}: {checksums}"
            )
        checksum = next(iter(checksums))

        if first["mode"] == "serial":
            bkey = (
                first["run_tag"],
                first["experiment_group"],
                first["problem"],
                int(first["n"]),
                str(first["bins"]),
                str(first["dist"]),
                int(first["seed"]),
            )
            serial_baselines[bkey] = (med, checksum)

        n_val = int(first["n"])
        throughput = (n_val / 1000.0) / med if med > 0.0 else 0.0

        temp_summaries.append(
            {
                "run_tag": first["run_tag"],
                "experiment_group": first["experiment_group"],
                "config_id": first["config_id"],
                "problem": first["problem"],
                "mode": first["mode"],
                "n": n_val,
                "bins": first["bins"],
                "dist": first["dist"],
                "seed": int(first["seed"]),
                "threads_req": int(first["threads_req"]),
                "threads_actual": int(first["threads_actual"]),
                "warmup": int(first["warmup"]),
                "reps": int(first["reps"]),
                "runs_recorded": len(rows),
                "result_checksum": checksum,
                "median_ms": f"{med:.6f}",
                "q1_ms": f"{q1:.6f}",
                "q3_ms": f"{q3:.6f}",
                "iqr_ms": f"{iqr:.6f}",
                "min_ms": f"{times[0]:.6f}",
                "max_ms": f"{times[-1]:.6f}",
                "mean_ms": f"{mean_val:.6f}",
                "std_ms": f"{std_val:.6f}",
                "serial_median_ms": "",
                "speedup": "",
                "efficiency": "",
                "throughput_melem_s": f"{throughput:.4f}",
                "compiler": first["compiler"],
                "cxx_flags": first["cxx_flags"],
                "openmp_ver": first["openmp_ver"],
                "cpu_model": first["cpu_model"],
                "logical_cpus": first["logical_cpus"],
                "ram_gb": first["ram_gb"],
                "os_platform": first["os_platform"],
                "_med_num": med,
            }
        )

    for srow in temp_summaries:
        bkey = (
            srow["run_tag"],
            srow["experiment_group"],
            srow["problem"],
            int(srow["n"]),
            str(srow["bins"]),
            str(srow["dist"]),
            int(srow["seed"]),
        )
        med = float(srow.pop("_med_num"))
        if bkey in serial_baselines:
            t_serial, serial_chk = serial_baselines[bkey]
            if srow["result_checksum"] != serial_chk:
                raise RuntimeError(
                    f"SAI LECH KET QUA SO VOI TUAN TU tai {srow['config_id']}: "
                    f"{srow['result_checksum']} != {serial_chk}"
                )
            speedup = (t_serial / med) if med > 0.0 else 0.0
            eff = speedup / float(srow["threads_actual"])
            srow["serial_median_ms"] = f"{t_serial:.6f}"
            srow["speedup"] = f"{speedup:.4f}"
            srow["efficiency"] = f"{eff:.4f}"
        elif srow["mode"] == "serial":
            srow["serial_median_ms"] = f"{med:.6f}"
            srow["speedup"] = "1.0000"
            srow["efficiency"] = "1.0000"

    return temp_summaries


def write_csv(path: Path, columns: Sequence[str], rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(columns))
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in columns})


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_tasks(args: argparse.Namespace) -> List[Dict[str, Any]]:
    sizes = parse_int_list(args.sizes)
    threads_list = parse_int_list(args.threads_list)
    bins_list = parse_int_list(args.bins_list)
    dists = [d.strip() for d in args.dists.split(",")]
    if args.group in ("A", "B"):
        if not set(dists) <= {"uniform", "skewed"} or len(set(dists)) != len(dists):
            raise ValueError("--dists requires uniform and/or skewed, without duplicates or empty entries.")
        if any(b > 256 for b in bins_list):
            raise ValueError("--bins-list must contain values in 1..256.")

    tasks: List[Dict[str, Any]] = []
    hist_par_modes = ("atomic", "local", "padded") if getattr(args, "include_padded", False) else ("atomic", "local")
    if args.group in ("C", "pilot", "single"):
        target_sizes = sizes[:1] if args.group == "single" else sizes
        target_threads = [threads_list[-1]] if args.group == "single" else threads_list
        for n in target_sizes:
            tasks.append(
                {
                    "problem": "dot_product",
                    "mode": "serial",
                    "n": n,
                    "bins": "NA",
                    "dist": "NA",
                    "threads_req": 1,
                }
            )
            for p in target_threads:
                tasks.append(
                    {
                        "problem": "dot_product",
                        "mode": "omp",
                        "n": n,
                        "bins": "NA",
                        "dist": "NA",
                        "threads_req": p,
                    }
                )
    elif args.group == "A":
        # Thi nghiem A (Muc 3.3): B=256; uniform/skewed; 3 N; serial/atomic/local; p=1,2,P
        for dist in dists:
            for n in sizes:
                tasks.append(
                    {
                        "problem": "histogram",
                        "mode": "serial",
                        "n": n,
                        "bins": 256,
                        "dist": dist,
                        "threads_req": 1,
                    }
                )
                for mode in hist_par_modes:
                    for p in threads_list:
                        tasks.append(
                            {
                                "problem": "histogram",
                                "mode": mode,
                                "n": n,
                                "bins": 256,
                                "dist": dist,
                                "threads_req": p,
                            }
                        )
    elif args.group == "B":
        # Thi nghiem B (Muc 3.3): giu N lon va p=P; B=16,64,256; uniform/skewed
        n_large = max(sizes)
        p_max = max(threads_list)
        for dist in dists:
            for b in bins_list:
                tasks.append(
                    {
                        "problem": "histogram",
                        "mode": "serial",
                        "n": n_large,
                        "bins": b,
                        "dist": dist,
                        "threads_req": 1,
                    }
                )
                for mode in hist_par_modes:
                    tasks.append(
                        {
                            "problem": "histogram",
                            "mode": mode,
                            "n": n_large,
                            "bins": b,
                            "dist": dist,
                            "threads_req": p_max,
                        }
                    )
    else:
        raise ValueError(f"Nhom thi nghiem khong ho tro: {args.group}")
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Script chay thuc nghiem TTSS Chu de 4 (sinh raw.csv va summary.csv)."
    )
    parser.add_argument(
        "--group",
        required=True,
        choices=["pilot", "single", "C", "A", "B"],
        help="Nhom thi nghiem can chay (pilot, single, C cho Tich vo huong; A, B cho Histogram).",
    )
    parser.add_argument(
        "--sizes",
        default="1000000,10000000,100000000",
        help="Danh sach N cach nhau boi dau phay (mac dinh: 1000000,10000000,100000000).",
    )
    parser.add_argument(
        "--threads-list",
        default="1,2,10",
        help="Danh sach so thread cho ban song song (mac dinh theo pilot: 1,2,10 voi P=10 loi vat ly).",
    )
    parser.add_argument(
        "--bins-list",
        default="16,64,256",
        help="Danh sach so bin cho Histogram nhom B (mac dinh: 16,64,256).",
    )
    parser.add_argument(
        "--dists",
        default="uniform,skewed",
        help="Phan phoi du lieu cho Histogram nhom A/B (mac dinh: uniform,skewed).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Seed co dinh (mac dinh: 42).")
    parser.add_argument("--warmup", type=int, default=2, help="So lan warm-up (mac dinh theo pilot: 2).")
    parser.add_argument("--reps", type=int, default=5, help="So lan do chinh thuc (toi thieu 5).")
    parser.add_argument(
        "--allow-few-reps",
        action="store_true",
        help="Cho phep reps < 5 (chi dung khi debug nhanh).",
    )
    parser.add_argument(
        "--output-dir",
        default=str(ROOT_DIR / "results"),
        help="Thu muc luu CSV ket qua (mac dinh: results/).",
    )
    parser.add_argument(
        "--tag",
        default="",
        help="Nhan phien do (mac dinh theo ten nhom thi nghiem).",
    )
    parser.add_argument(
        "--if-exists",
        default="error",
        choices=["error", "append", "new-tag", "overwrite"],
        help="Hanh vi khi file ket qua da ton tai (mac dinh: error de chong ghi de nham).",
    )
    parser.add_argument(
        "--include-padded",
        action="store_true",
        help="Them phien ban mo rong 'padded' (chong false sharing) khi chay nhom A/B.",
    )
    parser.add_argument("--dot-bin", default="", help="Duong dan toi file thuc thi dot_product.")
    parser.add_argument("--hist-bin", default="", help="Duong dan toi file thuc thi histogram_bench.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chi in cac lenh se chay ma khong thuc thi hay ghi CSV.",
    )
    args = parser.parse_args()

    if args.reps < 1:
        print("Loi: --reps phai >= 1.", file=sys.stderr)
        return 1
    if args.reps < 5 and not args.allow_few_reps:
        print(
            "Loi: Theo ke hoach (Muc 3.2), moi cau hinh phai do it nhat 5 lan (--reps >= 5). "
            "Them --allow-few-reps neu ban chi debug nhanh.",
            file=sys.stderr,
        )
        return 1

    run_tag = args.tag.strip() or f"group_{args.group}"
    try:
        tasks = build_tasks(args)
    except ValueError as exc:
        parser.error(str(exc))
    if not tasks:
        parser.error("No configurations to run.")
    if args.warmup < 0:
        parser.error("--warmup must be non-negative.")
    seed_bits = 64 if args.group in ("A", "B") else 32
    if not 0 <= args.seed < (1 << seed_bits):
        parser.error(f"--seed must fit an unsigned {seed_bits}-bit integer.")

    needs_dot = any(t["problem"] == "dot_product" for t in tasks)
    needs_hist = any(t["problem"] == "histogram" for t in tasks)

    dot_bin = find_binary(args.dot_bin, ["dot_product.exe", "dot_product"])
    hist_bin = find_binary(
        args.hist_bin,
        ["histogram_bench.exe", "histogram_bench", "histogram.exe", "histogram"],
    )

    if not args.dry_run:
        if needs_dot and dot_bin is None:
            print(
                "Loi: Khong tim thay file thuc thi dot_product. "
                "Hay build bang CMake truoc hoac truyen --dot-bin.",
                file=sys.stderr,
            )
            return 1
        if needs_hist and hist_bin is None:
            print(
                "Loi: Khong tim thay file thuc thi histogram_bench cho nhom A/B. "
                "Hay build target 'histogram_bench' bang CMake truoc hoac truyen --hist-bin. "
                "Ban co the them --dry-run de xem truoc ma tran lenh A/B.",
                file=sys.stderr,
            )
            return 1

    output_dir = Path(args.output_dir)
    if args.dry_run:
        for t in tasks:
            if t["problem"] == "dot_product":
                run_dot_config(
                    dot_bin or Path("build/Release/dot_product.exe"),
                    t["mode"],
                    t["n"],
                    t["threads_req"],
                    args.seed,
                    args.warmup,
                    args.reps,
                    dry_run=True,
                )
            else:
                run_histogram_config(
                    hist_bin or Path("build/Release/histogram_bench.exe"),
                    t["mode"],
                    t["n"],
                    t["bins"],
                    t["dist"],
                    t["threads_req"],
                    args.seed,
                    args.warmup,
                    args.reps,
                    dry_run=True,
                )
        print(f"Tong cong {len(tasks)} cau hinh trong nhom '{args.group}' (dry-run).")
        return 0

    try:
        raw_csv, summary_csv, configs_dir, write_mode = resolve_output_targets(
            output_dir, args.if_exists, run_tag
        )
    except FileExistsError as ex:
        print(f"Loi chong ghi de: {ex}", file=sys.stderr)
        return 1

    env_json_path = raw_csv.parent / "environment.json"
    all_raw_rows = []
    batches = []
    if write_mode == "append":
        previous = json.loads(env_json_path.read_text(encoding="utf-8"))
        batches = previous.get("batches", [previous])
        all_raw_rows = read_csv_rows(raw_csv)
        if not batches or not all_raw_rows or list(all_raw_rows[0]) != RAW_COLUMNS:
            parser.error("Incomplete or incompatible results. Use a new output directory.")
        expected_summary = [{k: str(row[k]) for k in SUMMARY_COLUMNS}
                            for row in compute_summary_rows(all_raw_rows)]
        if expected_summary != read_csv_rows(summary_csv):
            parser.error("Existing summary.csv does not match raw.csv. Refusing to append.")

    cpu_model = detect_cpu_name()
    physical_cores = detect_physical_cores()
    logical_cpus = str(os.cpu_count() or "Unknown")
    ram_gb = detect_ram_gb()
    os_plat = platform.platform()

    bin_info_cache: Dict[Path, Dict[str, str]] = {}
    new_raw_rows: List[Dict[str, Any]] = []

    print(
        f"=== Bat dau nhom thi nghiem '{args.group}' ({len(tasks)} cau hinh, "
        f"warmup={args.warmup}, reps={args.reps}, seed={args.seed}) ==="
    )
    print(f"Phan cung: {cpu_model} | physical={physical_cores} | logical={logical_cpus} | RAM={ram_gb} GB | OS={os_plat}")

    # Check the entire batch before creating any per-configuration files.
    existing_ids = {row["config_id"] for row in all_raw_rows}
    for t in tasks:
        suffix = f"_dist{t['dist']}_b{t['bins']}" if t["problem"] == "histogram" else ""
        config_id = (f"{args.group}_{t['problem']}_{t['mode']}{suffix}"
                     f"_n{t['n']}_p{t['threads_req']}_seed{args.seed}")
        path = configs_dir / args.group / f"{config_id}.csv"
        if config_id in existing_ids or (path.exists() and write_mode != "overwrite"):
            parser.error(f"Configuration already exists: {config_id}. Use --if-exists new-tag.")
        t["config_id"] = config_id

    for idx, t in enumerate(tasks, start=1):
        problem = t["problem"]
        mode = t["mode"]
        n = t["n"]
        bins = t["bins"]
        dist = t["dist"]
        threads_req = t["threads_req"]

        config_id = t["config_id"]
        active_bin = dot_bin if problem == "dot_product" else hist_bin
        cfg_csv = configs_dir / args.group / f"{config_id}.csv"

        if active_bin not in bin_info_cache:
            bin_info_cache[active_bin] = probe_binary_info(active_bin)
        binfo = bin_info_cache[active_bin]

        print(f"[{idx}/{len(tasks)}] Dang chay {config_id} ...", flush=True)
        if problem == "dot_product":
            parsed_runs = run_dot_config(
                active_bin, mode, n, threads_req, args.seed, args.warmup, args.reps, dry_run=False
            )
        else:
            parsed_runs = run_histogram_config(
                active_bin,
                mode,
                n,
                int(bins),
                str(dist),
                threads_req,
                args.seed,
                args.warmup,
                args.reps,
                dry_run=False,
            )

        now_iso = datetime.now().isoformat(timespec="seconds")
        cfg_rows: List[Dict[str, Any]] = []
        for r in parsed_runs:
            result_checksum = (
                r["result"]
                if "result" in r
                else f"bin0={r.get('bin0', 'NA')};total={r.get('total', 'NA')}"
            )
            row = {
                "timestamp": now_iso,
                "run_tag": run_tag,
                "experiment_group": args.group,
                "config_id": config_id,
                "problem": problem,
                "mode": mode,
                "n": n,
                "bins": bins,
                "dist": dist,
                "seed": args.seed,
                "threads_req": threads_req,
                "threads_actual": int(r.get("threads", threads_req)),
                "warmup": args.warmup,
                "reps": args.reps,
                "run_idx": int(r["run"]),
                "result_checksum": result_checksum,
                "time_ms": f"{float(r['time_ms']):.6f}",
                "binary_path": str(active_bin),
                "compiler": binfo["compiler"],
                "cxx_flags": binfo["cxx_flags"],
                "openmp_ver": binfo["openmp_ver"],
                "cpu_model": cpu_model,
                "physical_cores": physical_cores,
                "logical_cpus": logical_cpus,
                "ram_gb": ram_gb,
                "os_platform": os_plat,
            }
            cfg_rows.append(row)
            new_raw_rows.append(row)

        write_csv(cfg_csv, RAW_COLUMNS, cfg_rows)

    all_raw_rows.extend(new_raw_rows)

    summary_rows = compute_summary_rows(all_raw_rows)
    write_csv(raw_csv, RAW_COLUMNS, all_raw_rows)
    write_csv(summary_csv, SUMMARY_COLUMNS, summary_rows)

    for srow in summary_rows:
        med_v = float(srow["median_ms"])
        iqr_v = float(srow["iqr_ms"])
        if med_v > 0.0 and (iqr_v / med_v) > 0.15:
            print(
                f"[CANH BAO DO PHAN TAN] {srow['config_id']}: IQR/median = {iqr_v / med_v:.2%} (> 15%), "
                "nen kiem tra tai nen va do lai khi may ranh.",
                file=sys.stderr,
            )
        if srow.get("efficiency") and float(srow["efficiency"]) > 1.05:
            print(
                f"[CANH BAO MOC SERIAL] {srow['config_id']}: Efficiency = {srow['efficiency']} (> 1.05), "
                "kiem tra xem T_serial co bi nhieu hay hieu ung cache.",
                file=sys.stderr,
            )

    env_meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "experiment_group": args.group,
        "run_tag": run_tag,
        "cpu_model": cpu_model,
        "physical_cores": physical_cores,
        "logical_cpus": logical_cpus,
        "ram_gb": ram_gb,
        "os_platform": os_plat,
        "seed": args.seed,
        "warmup": args.warmup,
        "reps": args.reps,
        "sizes": sorted({t["n"] for t in tasks}),
        "threads_list": sorted({t["threads_req"] for t in tasks if t["mode"] != "serial"}),
        "config_ids": [t["config_id"] for t in tasks],
        "raw_csv": str(raw_csv),
        "summary_csv": str(summary_csv),
    }
    if batches:
        env_meta = {"batches": [*batches, env_meta],
                    "raw_csv": str(raw_csv), "summary_csv": str(summary_csv)}
    env_json_path.write_text(json.dumps(env_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nHoan tat! Da ghi:\n  - Raw CSV    : {raw_csv}\n  - Summary CSV: {summary_csv}\n  - Per-config : {configs_dir / args.group}\n  - Env JSON   : {env_json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
