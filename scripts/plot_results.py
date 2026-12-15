#!/usr/bin/env python3
"""Vẽ biểu đồ từ summary.csv.

A: Speedup của Histogram theo kích thước dữ liệu và số luồng.
B: Thời gian tính Histogram theo số bin và phân phối.
C: Thời gian trung vị và khoảng min–max, speedup và hiệu suất của tích vô hướng.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import sys
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

if __package__:
    from .plot_checks import validate_summary
else:
    from plot_checks import validate_summary


ROOT_DIR = Path(__file__).resolve().parent.parent


def load_summary(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Khong tim thay file summary CSV: {path}")
    with path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"File summary CSV rong: {path}")
    return rows


def format_n_label(n: int) -> str:
    if n >= 1_000_000 and n % 1_000_000 == 0:
        return f"{n // 1_000_000}M"
    if n >= 1_000 and n % 1_000 == 0:
        return f"{n // 1_000}K"
    return f"{n:,}"


def build_scope_footer(rows: List[Dict[str, Any]]) -> str:
    r0 = rows[0]
    return (
        f"Dùng median thời gian thuật toán, gồm gộp nếu có, loại thời gian sinh dữ liệu | "
        f"Seed={r0['seed']}, Warm-up={r0['warmup']}, Reps={r0['reps']}\n"
        f"CPU: {r0['cpu_model']} ({r0['logical_cpus']} logical) | "
        f"Compiler: {r0['compiler']} [{r0['cxx_flags']}]"
    )


def plot_dot_product(rows: List[Dict[str, Any]], out_dir: Path, prefix: str) -> List[Path]:
    generated: List[Path] = []
    sizes = sorted({int(r["n"]) for r in rows})
    footer = build_scope_footer(rows)

    # 1. Runtime vs threads (subplot cho tat ca N)
    cols = 2 if len(sizes) == 4 else min(len(sizes), 3)
    nrows = int(math.ceil(len(sizes) / cols))
    fig_w = max(8.8, 5.4 * cols)
    fig_h = max(4.9, 4.3 * nrows)
    fig, axes = plt.subplots(nrows, cols, figsize=(fig_w, fig_h), squeeze=False)
    for idx, n in enumerate(sizes):
        r_idx, c_idx = divmod(idx, cols)
        ax = axes[r_idx][c_idx]
        sub = [r for r in rows if int(r["n"]) == n]
        serial_rows = [r for r in sub if r["mode"] == "serial"]
        omp_rows = sorted([r for r in sub if r["mode"] == "omp"], key=lambda r: int(r["threads_actual"]))

        if serial_rows:
            s_med = float(serial_rows[0]["median_ms"])
            ax.axhline(
                s_med,
                color="#d62728",
                linestyle="--",
                linewidth=1.6,
                label=f"Tuần tự (median = {s_med:.3f} ms)",
            )

        if omp_rows:
            px = [int(r["threads_actual"]) for r in omp_rows]
            ymed = [float(r["median_ms"]) for r in omp_rows]
            err_lo = [float(r["median_ms"]) - float(r["min_ms"]) for r in omp_rows]
            err_hi = [float(r["max_ms"]) - float(r["median_ms"]) for r in omp_rows]
            ax.errorbar(
                px,
                ymed,
                yerr=[err_lo, err_hi],
                fmt="-o",
                color="#1f77b4",
                capsize=4,
                linewidth=2.0,
                markersize=6,
                label="OpenMP reduction (median, min–max)",
            )
            ax.set_xticks(px)

        ax.set_title(f"N = {format_n_label(n)} ({n:,} phần tử)")
        ax.set_xlabel("Số thread thực tế (p)")
        ax.set_ylabel("Thời gian thuật toán trung vị (ms)")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(fontsize=8)

    for extra_idx in range(len(sizes), nrows * cols):
        r_idx, c_idx = divmod(extra_idx, cols)
        axes[r_idx][c_idx].set_visible(False)

    fig.suptitle("Tích vô hướng (uint8 -> uint64): Thời gian thực thi theo số thread p", fontsize=12, fontweight="bold")
    fig.text(0.5, 0.015, footer, ha="center", va="bottom", fontsize=7.8, color="#444444")
    fig.tight_layout(rect=[0, 0.07, 1, 0.94])
    p1 = out_dir / f"{prefix}dot_time_vs_threads.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    generated.append(p1)

    # 2. Speedup & Efficiency (hien thi tat ca N)
    omp_all = [r for r in rows if r["mode"] == "omp" and r["speedup"]]
    if omp_all:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 5.2))
        all_p = sorted({int(r["threads_actual"]) for r in omp_all})
        if len(all_p) > 1:
            ax1.plot(all_p, all_p, "k--", linewidth=1.2, alpha=0.7, label="Tuyến tính lý tưởng (S_p = p)")

        markers = ["o", "s", "^", "D", "v", "P"]
        for i, n in enumerate(sizes):
            omp_n = sorted([r for r in omp_all if int(r["n"]) == n], key=lambda r: int(r["threads_actual"]))
            if not omp_n:
                continue
            px = [int(r["threads_actual"]) for r in omp_n]
            sp = [float(r["speedup"]) for r in omp_n]
            ef = [float(r["efficiency"]) for r in omp_n]
            mk = markers[i % len(markers)]
            lbl = f"N = {format_n_label(n)}"
            ax1.plot(px, sp, marker=mk, linewidth=1.9, markersize=6, label=lbl)
            ax2.plot(px, ef, marker=mk, linewidth=1.9, markersize=6, label=lbl)

        ax1.set_title("Speedup S_p = median(T_serial) / median(T_omp, p)")
        ax1.set_xlabel("Số thread thực tế (p)")
        ax1.set_ylabel("Speedup S_p (lần)")
        ax1.set_xticks(all_p)
        ax1.grid(True, linestyle=":", alpha=0.6)
        ax1.legend(fontsize=8.5)

        ax2.axhline(1.0, color="k", linestyle="--", linewidth=1.2, alpha=0.7, label="Lý tưởng (E_p = 1.0)")
        ax2.set_title("Efficiency E_p = S_p / p")
        ax2.set_xlabel("Số thread thực tế (p)")
        ax2.set_ylabel("Hiệu quả song song E_p")
        ax2.set_xticks(all_p)
        ax2.set_ylim(bottom=0.0)
        ax2.grid(True, linestyle=":", alpha=0.6)
        ax2.legend(fontsize=8.5)

        fig.suptitle(
            "Tích vô hướng OpenMP reduction: Speedup và Efficiency theo N và p",
            fontsize=12,
            fontweight="bold",
        )
        fig.text(0.5, 0.015, footer, ha="center", va="bottom", fontsize=7.8, color="#444444")
        fig.tight_layout(rect=[0, 0.08, 1, 0.93])
        p2 = out_dir / f"{prefix}dot_speedup_efficiency.png"
        fig.savefig(p2, dpi=150)
        plt.close(fig)
        generated.append(p2)

    return generated


def plot_histogram(rows: List[Dict[str, Any]], out_dir: Path, prefix: str) -> List[Path]:
    generated: List[Path] = []

    exp_a = [r for r in rows if r["experiment_group"] == "A"]
    if exp_a:
        first = exp_a[0]
        footer_a = (
            "Speedup tính từ median thời gian thuật toán (khởi tạo bộ đếm, đếm và gộp nếu có) | "
            f"Seed={first['seed']}, Warm-up={first['warmup']}, Reps={first['reps']}\n"
            f"CPU: {first['cpu_model']} | Compiler: {first['compiler']}"
        )
        dists = sorted({r["dist"] for r in exp_a})
        sizes = sorted({int(r["n"]) for r in exp_a})
        nrows = len(sizes)
        ncols = len(dists)
        fig, axes = plt.subplots(
            nrows,
            ncols,
            figsize=(max(9.2, 5.4 * ncols), max(4.8, 3.8 * nrows)),
            squeeze=False,
        )
        for r_idx, n_val in enumerate(sizes):
            for c_idx, dist in enumerate(dists):
                ax = axes[r_idx][c_idx]
                sub = [r for r in exp_a if r["dist"] == dist and int(r["n"]) == n_val]
                all_p = sorted({int(r["threads_actual"]) for r in sub if r["mode"] in ("atomic", "local", "padded")})
                ax.axhline(1.0, color="#7f7f7f", linestyle="--", linewidth=1.2, label="Mốc tuần tự (S_p = 1.0)")
                for mode, color, mk in (("atomic", "#ff7f0e", "o"), ("local", "#2ca02c", "s"), ("padded", "#9467bd", "^")):
                    mrows = sorted([r for r in sub if r["mode"] == mode], key=lambda r: int(r["threads_actual"]))
                    valid = [r for r in mrows if r.get("speedup")]
                    if valid:
                        ax.plot(
                            [int(r["threads_actual"]) for r in valid],
                            [float(r["speedup"]) for r in valid],
                            marker=mk,
                            linewidth=1.9,
                            color=color,
                            label=f"Histogram {mode}",
                        )
                if all_p:
                    ax.set_xticks(all_p)
                ax.set_title(f"N = {format_n_label(n_val)}, B = 256, dist = {dist}")
                ax.set_xlabel("Số thread thực tế (p)")
                ax.set_ylabel("Speedup S_p (lần)")
                ax.grid(True, linestyle=":", alpha=0.6)
                ax.legend(fontsize=8)
        fig.suptitle("Histogram (Nhóm A): Speedup atomic vs local theo N, p và phân phối", fontsize=12, fontweight="bold")
        fig.text(0.5, 0.015, footer_a, ha="center", va="bottom", fontsize=7.8, color="#444444")
        fig.tight_layout(rect=[0, 0.08, 1, 0.93])
        pa = out_dir / f"{prefix}hist_group_A_speedup.png"
        fig.savefig(pa, dpi=150)
        plt.close(fig)
        generated.append(pa)

    exp_b = [r for r in rows if r["experiment_group"] == "B"]
    if exp_b:
        footer_b = build_scope_footer(exp_b)
        dists = sorted({r["dist"] for r in exp_b})
        bins_all = sorted({int(r["bins"]) for r in exp_b})
        fig, axes = plt.subplots(
            1,
            len(dists),
            figsize=(max(9.2, 5.6 * len(dists)), 5.2),
            squeeze=False,
        )
        for idx, dist in enumerate(dists):
            ax = axes[0][idx]
            sub = [r for r in exp_b if r["dist"] == dist]
            x_idx = list(range(len(bins_all)))
            values = {(int(r["bins"]), r["mode"]): float(r["median_ms"]) for r in sub}
            modes = {r["mode"] for r in sub}
            colors = {"serial": "#7f7f7f", "atomic": "#ff7f0e", "local": "#2ca02c", "padded": "#9467bd"}
            mode_specs = [(mode, color) for mode, color in colors.items() if mode in modes]
            w = 0.20 if "padded" in modes else 0.25
            offset_center = (len(mode_specs) - 1) / 2.0
            all_vals: List[float] = []
            for m_i, (mode, color) in enumerate(mode_specs):
                vals = [values[b, mode] for b in bins_all]
                all_vals.extend(vals)
                bars = ax.bar([x + (m_i - offset_center) * w for x in x_idx], vals, width=w, color=color, label=mode)
                for rect in bars:
                    h = rect.get_height()
                    if h > 0:
                        ax.text(
                            rect.get_x() + rect.get_width() / 2,
                            h,
                            f"{h:.1f}",
                            ha="center",
                            va="bottom",
                            fontsize=7.5,
                        )
            max_v = max(all_vals + [1.0])
            ax.set_ylim(0.0, max_v * 1.18)
            ax.set_xticks(x_idx)
            ax.set_xticklabels([f"B={b}" for b in bins_all])
            ax.set_xlabel("Số bin B")
            ax.set_ylabel("Thời gian thuật toán trung vị (ms)")
            n_b = int(sub[0]["n"]) if sub else 0
            p_rows = [int(r["threads_actual"]) for r in sub if r["mode"] != "serial"]
            p_label = str(max(p_rows)) if p_rows else "?"
            ax.set_title(f"N = {format_n_label(n_b)}, p = {p_label}, dist = {dist}")
            ax.grid(True, axis="y", linestyle=":", alpha=0.6)
            ax.legend(fontsize=8)
        fig.suptitle("Histogram (Nhóm B): Ảnh hưởng số bin B lên thời gian thực thi", fontsize=12, fontweight="bold")
        fig.text(0.5, 0.015, footer_b, ha="center", va="bottom", fontsize=7.8, color="#444444")
        fig.tight_layout(rect=[0, 0.08, 1, 0.93])
        pb = out_dir / f"{prefix}hist_group_B_bins.png"
        fig.savefig(pb, dpi=150)
        plt.close(fig)
        generated.append(pb)

    return generated


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tao bieu do PNG tu file summary.csv thuc nghiem TTSS Chu de 4."
    )
    parser.add_argument(
        "--summary",
        default=str(ROOT_DIR / "results" / "summary.csv"),
        help="Duong dan toi summary.csv (mac dinh: results/summary.csv).",
    )
    parser.add_argument(
        "--out-dir",
        default=str(ROOT_DIR / "results" / "figures"),
        help="Thu muc luu bieu do PNG (mac dinh: results/figures/).",
    )
    parser.add_argument(
        "--group",
        default="",
        help="Loc theo experiment_group (vi du: pilot, single, C, A, B). De trong se ve tat ca.",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="Tien to ten file bieu do dau ra (vi du: pilot_).",
    )
    parser.add_argument("--tag", help="Filter by run_tag before plotting.")
    parser.add_argument("--n", type=int, help="Filter by input size before plotting.")
    args = parser.parse_args()

    try:
        rows = load_summary(Path(args.summary))
        if args.group:
            rows = [r for r in rows if r["experiment_group"] == args.group]
        if args.tag:
            rows = [r for r in rows if r["run_tag"] == args.tag]
        if args.n is not None:
            rows = [r for r in rows if int(r["n"]) == args.n]
        validate_summary(rows)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(f"{exc} Use --group, --tag or --n to select data.")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    generated: List[Path] = []
    dot_rows = [r for r in rows if r["problem"] == "dot_product"]
    hist_rows = [r for r in rows if r["problem"] == "histogram"]

    if dot_rows:
        generated.extend(plot_dot_product(dot_rows, out_dir, args.prefix))
    if hist_rows:
        generated.extend(plot_histogram(hist_rows, out_dir, args.prefix))

    if not generated:
        print("Khong co du lieu phu hop de ve bieu do.", file=sys.stderr)
        return 1

    print("Da tao thanh cong cac bieu do:")
    for p in generated:
        print(f"  - {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
