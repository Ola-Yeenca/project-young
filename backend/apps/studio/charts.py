"""Server-rendered chart geometry for the Studio overview and Tickets.

Follows the dataviz guidance: one dot per enquiry in a unit chart, two validated
series colours, a legend plus a table view so colour is never the only channel.
"""


def bars(rows, value_key="value", max_width=100):
    """Horizontal single-series bars as percentages of the largest value."""
    top = max((r[value_key] for r in rows), default=0) or 1
    return [{**r, "pct": round(r[value_key] / top * max_width, 1)} for r in rows]


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def day_bars(days, step=10, height=100):
    """Two series per day on one shared scale: views as the wide bar, Buy clicks as a narrow bar in front.

    days: [{"date", "views", "buy_clicks"}]. The SVG stretches to the card's width, so x labels are
    HTML placed by percentage and stay readable at any size. A quiet month draws just the baseline.
    """
    top = max((max(d["views"], d["buy_clicks"]) for d in days), default=0)

    def bar(value):
        return max(value / top * height, 1.5) if value and top else 0

    cols = []
    for i, d in enumerate(days):
        x = i * step
        views, clicks = bar(d["views"]), bar(d["buy_clicks"])
        cols.append(
            {
                **d,
                "x": x,
                "vx": x + 1,
                "vw": step - 2,
                "vy": height - views,
                "vh": views,
                "kx": x + step * 0.3,
                "kw": step * 0.4,
                "ky": height - clicks,
                "kh": clicks,
                "label": d["date"].strftime("%d %b") if d["date"].weekday() == 0 and 1 <= i <= len(days) - 3 else "",
                "pct": round((x + step / 2) / (len(days) * step) * 100, 2),
                "tip": f"{d['date']:%a %d %b}: {_plural(d['views'], 'view')}, {_plural(d['buy_clicks'], 'Buy click')}",
            }
        )
    return {"width": len(days) * step, "height": height, "step": step, "cols": cols, "top": top}


def dot_matrix(days, min_rows=6, step=12, r=3.4, pad_bottom=22):
    """Unit chart: one dot per enquiry, stacked per day (bookings below messages).

    days: [{"date", "a", "b", "tip", "label"}]. Empty slots show as faint dots so the
    grid reads as a calendar even on quiet days.
    """
    rows = max(min_rows, max((d["a"] + d["b"] for d in days), default=0))
    width = len(days) * step
    height = rows * step + pad_bottom
    cols = []
    for i, d in enumerate(days):
        cx = i * step + step / 2
        dots = []
        for k in range(rows):
            cy = rows * step - k * step - step / 2
            kind = "a" if k < d["a"] else "b" if k < d["a"] + d["b"] else "bg"
            dots.append({"cx": cx, "cy": cy, "kind": kind})
        label = d["label"] if i <= len(days) - 4 else ""  # keep the last label inside the chart
        cols.append({**d, "label": label, "x": i * step, "cx": cx, "dots": dots})
    return {"width": width, "height": height, "cols": cols, "r": r, "step": step, "label_y": rows * step + 16}
