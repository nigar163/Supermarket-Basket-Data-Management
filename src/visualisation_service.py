"""Makes SVG charts and a simple HTML dashboard."""
# math is used for rounding and line-chart calculations.
import math
# escape protects chart text before adding it to HTML or SVG.
from html import escape
# Path represents the folder where charts are written.
from pathlib import Path

from .activity_logger import NullLogger

BAR, LINE, GRID, TEXT, MUTED = "#2f6f9f", "#c0562b", "#dddddd", "#222222", "#666666"
WIDTH = 780


def _open(width, height, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{escape(title)}" '
        f'font-family="Segoe UI, Arial, sans-serif">'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>'
        f'<text x="{width / 2:.0f}" y="28" text-anchor="middle" font-size="17" '
        f'font-weight="bold" fill="{TEXT}">{escape(title)}</text>'
    )


def _no_data(title):
    return (_open(WIDTH, 120, title)
            + f'<text x="{WIDTH / 2:.0f}" y="75" text-anchor="middle" font-size="14" '
              f'fill="{MUTED}">No data to show</text></svg>')


def _nice_max(peak):
    """Round a maximum up to a tidy axis limit (for example 1234 -> 2000)."""
    if peak <= 0:
        return 1
    magnitude = 10 ** (len(str(int(peak))) - 1)
    for step in (1, 2, 2.5, 5, 10):
        if peak <= step * magnitude:
            return step * magnitude
    return 10 * magnitude


def horizontal_bar_chart(title, labels, values, footer=""):
    if not values:
        return _no_data(title)
    row_h, top, bottom, right = 30, 50, 44, 80
    left = max(150, min(340, 7 * max(len(str(label)) for label in labels) + 24))
    height = top + row_h * len(values) + bottom
    plot_w = WIDTH - left - right
    peak = max(max(values), 1)
    parts = [_open(WIDTH, height, title)]
    for i, (label, value) in enumerate(zip(labels, values)):
        y = top + i * row_h
        bar_w = plot_w * value / peak
        parts.append(f'<text x="{left - 10}" y="{y + 19}" text-anchor="end" font-size="13" '
                     f'fill="{TEXT}">{escape(str(label))}</text>')
        parts.append(f'<rect x="{left}" y="{y + 4}" width="{bar_w:.1f}" height="{row_h - 10}" '
                     f'rx="3" fill="{BAR}"/>')
        parts.append(f'<text x="{left + bar_w + 6:.1f}" y="{y + 19}" font-size="12" '
                     f'fill="{MUTED}">{value:,}</text>')
    if footer:
        parts.append(f'<text x="{left}" y="{height - 14}" font-size="12" '
                     f'fill="{MUTED}">{escape(footer)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _grid(parts, left, top, plot_w, plot_h, peak):
    for step in range(6):
        y = top + plot_h - plot_h * step / 5
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" '
                     f'stroke="{GRID}"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" '
                     f'fill="{MUTED}">{peak * step / 5:g}</text>')


def _axis_titles(parts, height, left, plot_w, top, plot_h, x_label, y_label):
    if x_label:
        parts.append(f'<text x="{left + plot_w / 2:.0f}" y="{height - 10}" text-anchor="middle" '
                     f'font-size="12" fill="{MUTED}">{escape(x_label)}</text>')
    if y_label:
        cy = top + plot_h / 2
        parts.append(f'<text x="16" y="{cy:.0f}" text-anchor="middle" font-size="12" '
                     f'fill="{MUTED}" transform="rotate(-90 16 {cy:.0f})">{escape(y_label)}</text>')


def column_chart(title, labels, values, x_label="", y_label=""):
    if not values:
        return _no_data(title)
    left, right, top, bottom, height = 64, 20, 50, 74, 340
    plot_w, plot_h = WIDTH - left - right, height - top - bottom
    peak = _nice_max(max(values))
    slot = plot_w / len(values)
    bar_w = slot * 0.7
    parts = [_open(WIDTH, height, title)]
    _grid(parts, left, top, plot_w, plot_h, peak)
    for i, (label, value) in enumerate(zip(labels, values)):
        x = left + i * slot + (slot - bar_w) / 2
        h = plot_h * value / peak
        y = top + plot_h - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" '
                     f'rx="3" fill="{BAR}"/>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" '
                     f'font-size="11" fill="{TEXT}">{value:,}</text>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{top + plot_h + 18}" text-anchor="middle" '
                     f'font-size="12" fill="{TEXT}">{escape(str(label))}</text>')
    _axis_titles(parts, height, left, plot_w, top, plot_h, x_label, y_label)
    parts.append("</svg>")
    return "".join(parts)


def line_chart(title, labels, values, x_label="", y_label=""):
    if not values:
        return _no_data(title)
    left, right, top, bottom, height = 64, 24, 50, 74, 340
    plot_w, plot_h = WIDTH - left - right, height - top - bottom
    peak = _nice_max(max(values))
    n = len(values)
    step = max(1, math.ceil(n / 12))
    parts = [_open(WIDTH, height, title)]
    _grid(parts, left, top, plot_w, plot_h, peak)
    points = []
    for i, (label, value) in enumerate(zip(labels, values)):
        x = left + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)
        y = top + plot_h - plot_h * value / peak
        points.append((x, y))
        if i % step == 0:
            parts.append(f'<text x="{x:.1f}" y="{top + plot_h + 18}" text-anchor="middle" '
                         f'font-size="11" fill="{TEXT}">{escape(str(label))}</text>')
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    parts.append(f'<polyline points="{path}" fill="none" stroke="{LINE}" stroke-width="2.5"/>')
    for x, y in points:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{LINE}"/>')
    _axis_titles(parts, height, left, plot_w, top, plot_h, x_label, y_label)
    parts.append("</svg>")
    return "".join(parts)


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Supermarket basket dashboard</title>
<style>
  body {{ font-family: "Segoe UI", Arial, sans-serif; background: #f2f2f2; color: #222;
         margin: 0; padding: 24px; }}
  h1 {{ margin-top: 0; }}
  .stats {{ background: #fff; border-radius: 8px; padding: 12px 24px; margin-bottom: 20px;
           columns: 2; list-style: none; }}
  .stats li {{ padding: 3px 0; }}
  .card {{ background: #fff; border-radius: 8px; padding: 12px; margin-bottom: 20px;
          overflow-x: auto; }}
  svg {{ max-width: 100%; height: auto; }}
</style>
</head>
<body>
<h1>Supermarket basket dashboard</h1>
<ul class="stats">{stats}</ul>
{cards}
</body>
</html>
"""


class VisualisationService:
    def __init__(self, output_dir, logger=None):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log = logger or NullLogger()

    def build_dashboard(self, analytics, graph):
        """Create five SVG charts plus dashboard.html. Returns {name: path}."""
        top = analytics.top_items(10)
        monthly = analytics.baskets_per_month()
        sizes = analytics.basket_size_distribution()
        days = analytics.busiest_weekdays()
        pairs = graph.top_pairs(10)

        charts = {
            "top_items": horizontal_bar_chart(
                "Top 10 most purchased items",
                [r["item_name"] for r in top], [r["units"] for r in top],
                "Units purchased"),
            "baskets_per_month": line_chart(
                "Baskets per month",
                [r["month"] for r in monthly], [r["baskets"] for r in monthly],
                y_label="Baskets"),
            "basket_sizes": column_chart(
                "Basket size distribution",
                [str(r["basket_size"]) for r in sizes], [r["baskets"] for r in sizes],
                "Different items in the basket", "Number of baskets"),
            "weekdays": column_chart(
                "Baskets by day of the week",
                [r["weekday"] for r in days], [r["baskets"] for r in days],
                y_label="Baskets"),
            "item_pairs": horizontal_bar_chart(
                "Top 10 items bought together",
                [f"{p['item_a']} + {p['item_b']}" for p in pairs],
                [p["together"] for p in pairs], "Baskets containing both items"),
        }

        paths = {}
        for name, svg in charts.items():
            path = self.output_dir / f"chart_{name}.svg"
            path.write_text(svg, encoding="utf-8")
            paths[name] = path

        stats = "".join(
            f"<li><strong>{escape(key.replace('_', ' ').capitalize())}:</strong> "
            f"{escape(str(value))}</li>" for key, value in analytics.summary().items())
        cards = "".join(f'<section class="card">{svg}</section>' for svg in charts.values())
        dashboard = self.output_dir / "dashboard.html"
        dashboard.write_text(PAGE.format(stats=stats, cards=cards), encoding="utf-8")
        paths["dashboard"] = dashboard

        self.log.info(f"CHARTS built {len(charts)} charts + dashboard in {self.output_dir}")
        return paths
