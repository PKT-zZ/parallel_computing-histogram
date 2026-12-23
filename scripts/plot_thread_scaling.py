"""Vẽ các kết quả D/E đã kiểm tra. Không chạy benchmark.

python scripts/plot_thread_scaling.py --root results
Phụ thuộc reportlab, pypdfium2, Pillow. Có thể đặt FONT_DIR trỏ tới
thư mục chứa arial.ttf và arialbd.ttf hoặc DejaVuSans.ttf và DejaVuSans-Bold.ttf.
"""
import argparse
import csv
import io
import math
import os
from pathlib import Path

import pypdfium2 as pdfium
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


P = (1, 2, 4, 6, 8, 10, 12, 16)
SIZES = {10**6: "10⁶", 10**7: "10⁷", 10**8: "10⁸"}
DISTS = {"uniform": "Đều", "skewed": "Lệch", "NA": "Tích vô hướng"}
MODES = {"atomic": "Atomic", "local": "Local", "omp": "OpenMP"}
NAVY, TEAL, RUST, BLUE = "#173651", "#006861", "#B14E20", "#285B9D"
AXIS, GRID, INK, PAPER = "#728899", "#D8E2E6", "#435D70", "#FFFFFF"
COLORS = (RUST, BLUE, TEAL)
WIDTH = 840


def fonts():
    for directory in [os.getenv("FONT_DIR"), "C:/Windows/Fonts", "/usr/share/fonts/truetype/dejavu"]:
        if not directory:
            continue
        for names in [("arial.ttf", "arialbd.ttf"), ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")]:
            files = [Path(directory) / name for name in names]
            if all(f.is_file() for f in files):
                for key, path in zip(("Regular", "Bold"), files):
                    pdfmetrics.registerFont(TTFont(key, str(path)))
                return
    raise FileNotFoundError("Cần phông chữ tiếng Việt. Xem FONT_DIR ở đầu tệp.")


def read_data(root):
    data, choices = {}, {}
    for exp, modes, dists, rounds in [
        ("exp_d", ("atomic", "local"), ("uniform", "skewed"), 17),
        ("exp_e", ("omp",), ("NA",), 9),
    ]:
        for name, dest in [("summary", data), ("recommendations", choices)]:
            path = root / exp / f"{name}.csv"
            expected = {
                (mode, dist, n, p)
                for mode in (*modes, "serial") for dist in dists for n in SIZES
                for p in ((1,) if mode == "serial" else P)
            }
            if name == "recommendations":
                expected = {k[:3] for k in expected if k[0] != "serial"}
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    key = row["mode"], row["dist"], int(row["n"])
                    if int(row["rounds"]) != rounds or row["bins"] != ("256" if exp == "exp_d" else "NA"):
                        raise ValueError(f"{path} thiếu vòng hoặc sai số bin, {key}")
                    if name == "summary":
                        p = int(row["threads_actual"])
                        key += (p,)
                        if p != int(row["threads_req"]):
                            raise ValueError(f"{path} sai số luồng thực tế, {key}")
                        for prefix in ("", "wall_"):
                            a, b, c = (float(row[prefix + f]) for f in ("q1_ms", "median_ms", "q3_ms"))
                            if not 0 < a <= b <= c < math.inf:
                                raise ValueError(f"{path} có tứ phân vị không hợp lệ, {key}")
                    if key not in expected:
                        raise ValueError(f"{path} có cấu hình lạ hoặc trùng, {key}")
                    expected.remove(key)
                    dest[key] = row
            if expected:
                raise ValueError(f"{path} thiếu {len(expected)} cấu hình")
    return data, choices


def fmt(value, places=2):
    return f"{value:,.{places}f}".replace(",", " ").replace(".", ",")


def label(c, x, y, text, size=11, color=NAVY, bold=False, align="center"):
    c.setFont("Bold" if bold else "Regular", size)
    c.setFillColor(HexColor(color))
    draw = {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}
    draw[align](x, y, str(text))


def line(c, x, y, x1, y1, color=GRID, width=0.7, dash=False):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(width)
    c.setDash([5, 3] if dash else [])
    c.line(x, y, x1, y1)


def point(c, x, y, color, shape=0, best=False):
    if best:
        c.setStrokeColor(HexColor(NAVY))
        c.setLineWidth(1.2)
        c.setDash([])
        c.circle(x, y, 5.3, stroke=1, fill=0)
    c.setFillColor(HexColor(color))
    if shape == 0:
        c.circle(x, y, 2.9, stroke=0, fill=1)
    elif shape == 1:
        c.rect(x - 2.7, y - 2.7, 5.4, 5.4, stroke=0, fill=1)
    else:
        t = c.beginPath()
        t.moveTo(x, y + 3.9)
        t.lineTo(x - 3.8, y - 2.7)
        t.lineTo(x + 3.8, y - 2.7)
        t.close()
        c.drawPath(t, stroke=0, fill=1)


def page(title, tag, height):
    buffer = io.BytesIO()
    c = Canvas(buffer, pagesize=(WIDTH, height), invariant=1, initialFontName="Regular")
    c.setTitle(title)
    c.setCreator(Path(__file__).name)
    c.setFillColor(HexColor(PAPER))
    c.rect(0, 0, WIDTH, height, stroke=0, fill=1)
    label(c, 22, height - 29, title, 20, bold=True, align="left")
    label(c, WIDTH - 22, height - 28, tag, 12, TEAL, True, "right")
    line(c, 22, height - 41, WIDTH - 22, height - 41, AXIS)
    return c, buffer


def save(c, buffer, folder, stem):
    c.save()
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / f"{stem}.pdf"
    pdf.write_bytes(buffer.getvalue())
    with pdfium.PdfDocument(buffer.getvalue()) as doc:
        bitmap = doc[0].render(scale=3)
        bitmap.to_pil().convert("RGB").save(folder / f"{stem}.png", dpi=(216, 216))
    print(pdf)


def axes(c, left, top, width, upper, reference=None):
    """Chia trục ngang theo đúng khoảng cách giữa các mức luồng."""
    x0, x1, bottom = left + 39, left + width - 7, top - 141
    size = 10 ** math.floor(math.log10(upper / 5))
    step = next(k * size for k in (1, 2, 2.5, 4, 5, 8, 10) if k * size >= upper / 5)
    ticks = math.ceil(upper / step)
    decimals = next(i for i in range(12) if math.isclose(round(step, i), step))

    def x(p):
        return x0 + 7 + (x1 - x0 - 14) * (p - 1) / 15

    def y(val):
        return bottom + 134 * val / (ticks * step)

    for i in range(ticks + 1):
        h = y(i * step)
        line(c, x0, h, x1, h, GRID if i else AXIS)
        label(c, x0 - 5, h - 3.4, fmt(i * step, decimals), 10.5, INK, align="right")
    for p in P:
        line(c, x(p), bottom, x(p), bottom - 3, AXIS)
        label(c, x(p), bottom - 15, p, 11, INK)
    if reference is not None and reference <= ticks * step:
        line(c, x0, y(reference), x1, y(reference), NAVY, 1.3, dash=True)
    return x, y


def times(data, mode, folder):
    dot = mode == "omp"
    color = RUST if mode == "atomic" else TEAL
    title = "Tích vô hướng · Thời gian theo số luồng" if dot else f"Histogram {MODES[mode]} · Thời gian theo số luồng"
    c, buf = page(title, "E   /   9 vòng" if dot else "D   /   256 bin   /   17 vòng", 576)
    for j, (dist, prefix) in enumerate([("NA", ""), ("NA", "wall_")] if dot else
                                       [("uniform", ""), ("skewed", "")]):
        for i, (n, name) in enumerate(SIZES.items()):
            left, top = 17 + 270 * i, 447 - 216 * j
            keys = [prefix + k for k in ("q1_ms", "median_ms", "q3_ms")]
            values = {p: [float(data[mode, dist, n, p][k]) for k in keys] for p in P}
            serial = float(data["serial", dist, n, 1][keys[1]])
            best = min(v[1] for v in values.values())
            heading = ("Toàn tiến trình" if prefix else "Thuật toán") if dot else DISTS[dist]
            units = "cặp" if dot else "byte"
            label(c, left + 139, top + 36, f"{heading} · {name} {units}", 13, bold=True)
            label(c, left + 139, top + 17, f"Serial  {fmt(serial, 4)} ms", 11, INK)
            x, y = axes(c, left, top, 258, max(serial, *(v[2] for v in values.values())), serial)
            for p, q in zip(P, P[1:]):
                line(c, x(p), y(values[p][1]), x(q), y(values[q][1]), color, 1.7)
            for p, (low, mid, high) in values.items():
                line(c, x(p), y(low), x(p), y(high), color, 1.1)
                for v in (low, high):
                    line(c, x(p) - 3, y(v), x(p) + 3, y(v), color, 1.1)
                point(c, x(p), y(mid), color, best=(mid == best))
    point(c, 93, 514, color)
    label(c, 104, 510, "Trung vị và khoảng từ Q1 đến Q3 (ms)", 11.5, align="left")
    line(c, 372, 514, 402, 514, NAVY, 1.3, True)
    label(c, 410, 510, "Serial", 11.5, align="left")
    point(c, 510, 514, color, best=True)
    label(c, 522, 510, "Trung vị nhỏ nhất trong tám mức luồng", 11.5, align="left")
    label(c, WIDTH / 2, 47, "Số luồng thực tế", 12, bold=True)
    note = ("Mỗi vòng lấy trung vị 5 lượt cho thuật toán và đo riêng một lần toàn tiến trình."
            if dot else "Mỗi vòng lấy trung vị 5 lượt đo thuật toán, gồm các bước chuẩn bị và gộp bộ đếm nếu có.")
    label(c, WIDTH / 2, 21, note + "  Các ô dùng thang dọc riêng.", 11, INK)
    save(c, buf, folder, f"{mode}_time")


def scaling(data, mode, folder):
    dot = mode == "omp"
    height = 342 if dot else 544
    title = ("Tích vô hướng" if dot else f"Histogram {MODES[mode]}") + " · Mức tăng tốc và hiệu suất"
    c, buf = page(title, "E   /   9 vòng" if dot else "D   /   256 bin   /   17 vòng", height)
    for i, (name, color) in enumerate(zip(SIZES.values(), COLORS)):
        x0 = 255 + 127 * i
        point(c, x0, height - 59, color, i)
        label(c, x0 + 10, height - 63, name + (" cặp" if dot else " byte"), 12, color, True, "left")
    for j, dist in enumerate(("NA",) if dot else ("uniform", "skewed")):
        for k, (key, title, unit) in enumerate([("speedup", "Mức tăng tốc (lần)", 1),
                                                 ("efficiency", "Hiệu suất song song (%)", 100)]):
            left, top = 22 + 408 * k, height - 107 - 206 * j
            text = title if dot else f"{DISTS[dist]} · {title}"
            label(c, left + 203, top + 15, text, 13, bold=True)
            vals = {(n, p): float(data[mode, dist, n, p][key]) * unit for n in SIZES for p in P}
            x, y = axes(c, left, top, 386, max(vals.values()))
            for i, (n, color) in enumerate(zip(SIZES, COLORS)):
                for p, q in zip(P, P[1:]):
                    line(c, x(p), y(vals[n, p]), x(q), y(vals[n, q]), color, 1.7)
                for p in P:
                    point(c, x(p), y(vals[n, p]), color, i)
    label(c, WIDTH / 2, 46, "Số luồng thực tế", 12, bold=True)
    label(c, WIDTH / 2, 20, "Tính mức tăng tốc so với Serial cùng vòng rồi chia cho số luồng để tính hiệu suất. "
          "Mỗi điểm là trung vị qua các vòng.", 11, INK)
    save(c, buf, folder, f"{mode}_scaling")


def heatmap(data, choices, folder, wall=False):
    """Chuẩn hóa riêng theo từng hàng, so sánh 8 mức song song, không gộp Serial."""
    prefix = "wall_" if wall else ""
    what = "toàn tiến trình" if wall else "thuật toán"
    c, buf = page(f"Thời gian {what} so với mức nhanh nhất", "D + E   /   15 trường hợp", 596)
    label(c, WIDTH / 2, 534, "Tỷ số R bằng thời gian trung vị ở từng mức luồng chia cho trung vị nhỏ nhất "
          "trong hàng. Màu biểu thị R trước khi làm tròn.", 11.5, INK)
    x0, dx = 192, 60
    label(c, 22, 498, "Phương án", 12, bold=True, align="left")
    label(c, 162, 498, "N", 12, bold=True)
    label(c, x0 + dx * 4, 513, "Số luồng thực tế", 11.5, INK)
    for i, p in enumerate(P):
        label(c, x0 + dx * (i + 0.5), 497, p, 12, bold=True)
    label(c, 710, 498, "p nhanh", 11, bold=True)
    label(c, 784, 498, "p gợi ý", 11, bold=True)
    line(c, 22, 490, WIDTH - 22, 490, AXIS)
    bins = [(1.05, "#006861", "R ≤ 1,05"), (1.25, "#A2D8CA", "1,05 < R ≤ 1,25"),
            (1.5, "#E5E9E4", "1,25 < R ≤ 1,50"), (2, "#F9CF99", "1,50 < R ≤ 2"),
            (math.inf, "#A44420", "R > 2")]
    groups = [(mode, dist) for mode in ("atomic", "local") for dist in ("uniform", "skewed")]
    for j, (mode, dist) in enumerate([*groups, ("omp", "NA")]):
        top = 485 - 78 * j
        title = "Tích vô hướng" if mode == "omp" else f"{MODES[mode]} · {DISTS[dist]}"
        label(c, 22, top - 40, title, 12, bold=True, align="left")
        for k, (n, name) in enumerate(SIZES.items()):
            y = top - 24 * k - 12
            label(c, 162, y - 4, name, 12, INK)
            times_ms = [float(data[mode, dist, n, p][prefix + "median_ms"]) for p in P]
            best = min(times_ms)
            rec = choices[mode, dist, n]
            fast, candidate = int(rec[prefix + "p_fast"]), int(rec[prefix + "p_rec"])
            if times_ms[P.index(fast)] != best or candidate not in P:
                raise ValueError(f"Kiểm tra lại khuyến nghị {mode}, {dist}, {n}")
            for i, t in enumerate(times_ms):
                ratio = t / best
                index, color = next((m, b[1]) for m, b in enumerate(bins) if ratio <= b[0])
                c.setFillColor(HexColor(color))
                c.rect(x0 + i * dx, y - 11.5, dx - 1, 23, fill=1, stroke=0)
                label(c, x0 + (i + 0.5) * dx, y - 4, fmt(ratio, 3), 11.5,
                      PAPER if index in (0, 4) else NAVY, t == best)
            label(c, 710, y - 4, fast, 12, bold=True)
            label(c, 784, y - 4, candidate, 12, TEAL, bold=True)
        line(c, 22, top - 75, WIDTH - 22, top - 75, GRID)
    for i, (_, color, text) in enumerate(bins):
        x = 116 + i * 133
        c.setFillColor(HexColor(color))
        c.rect(x, 71, 23, 11, fill=1, stroke=0)
        label(c, x + 29, 72, text, 11, INK, align="left")
    label(c, WIDTH / 2, 47, "p nhanh cho trung vị thấp nhất. p gợi ý là mức ít luồng nhất chậm hơn tối đa 5% "
          "về trung vị và đạt giới hạn này trong ít nhất 2/3 số vòng.", 11)
    label(c, WIDTH / 2, 24, "N tính bằng byte với Histogram (256 bin, 17 vòng) và cặp phần tử với tích vô hướng "
          "(9 vòng). Bảng chỉ xét các bản OpenMP.", 11, INK)
    save(c, buf, folder, f"de_{prefix}heatmap")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "results")
    args = parser.parse_args()
    fonts()
    data, choices = read_data(args.root)
    d, e = (args.root / name / "figures" for name in ("exp_d", "exp_e"))
    for mode in MODES:
        folder = e if mode == "omp" else d
        times(data, mode, folder)
        scaling(data, mode, folder)
    for wall in (False, True):
        heatmap(data, choices, d, wall)


if __name__ == "__main__":
    main()
