"""Draw the write-up's figures as sketch-style SVGs (black on white), plus PNGs if cairosvg is installed.

    python3 harness/diagrams.py charts/

Writes setups, results-table, what-the-guide-added and tables (.svg and .png). Every figure is laid out
for a 728 px wide column (Substack's width) with no text under 15 px, and the PNGs are drawn at 2x
(1456 px wide). The numbers are typed in from results/gemini-4-neon-low/score.md and
results/gemini-4-neon/ontology-export.json.
"""
import random
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "charts")
FONT = "Liberation Sans, Helvetica, Arial, sans-serif"
rnd = random.Random(7)


def j(v, a=1.6):
    return v + rnd.uniform(-a, a)


def rough_line(x1, y1, x2, y2, w=2.2):
    """A slightly wobbly line, drawn twice, like a pen sketch."""
    out = []
    for _ in range(2):
        mx, my = (x1 + x2) / 2 + rnd.uniform(-1.5, 1.5), (y1 + y2) / 2 + rnd.uniform(-1.5, 1.5)
        out.append(f'<path d="M{j(x1):.1f},{j(y1):.1f} Q{mx:.1f},{my:.1f} {j(x2):.1f},{j(y2):.1f}" '
                   f'fill="none" stroke="#111" stroke-width="{w}" stroke-linecap="round"/>')
    return "".join(out)


def box(x, y, w, h, lines, size=17, bold_first=False, fill="#fff", stroke_w=2.2):
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="none"/>']
    s += [rough_line(x, y, x + w, y, stroke_w), rough_line(x + w, y, x + w, y + h, stroke_w),
          rough_line(x + w, y + h, x, y + h, stroke_w), rough_line(x, y + h, x, y, stroke_w)]
    # a line is a string, or (string, size, bold)
    lines = [(t, size, bold_first and i == 0) if isinstance(t, str) else t for i, t in enumerate(lines)]
    hs = [sz * 1.3 for _, sz, _ in lines]
    yy = y + h / 2 - sum(hs) / 2
    for (t, sz, bold), lh in zip(lines, hs):
        yy += lh
        s.append(f'<text x="{x + w / 2}" y="{yy - lh * 0.27:.1f}" font-size="{sz}" font-weight="{"bold" if bold else "normal"}" '
                 f'text-anchor="middle" fill="#111">{escape(t)}</text>')
    return "".join(s)


def arrow(x1, y1, x2, y2):
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    hx1, hy1 = x2 - 10 * math.cos(a - 0.45), y2 - 10 * math.sin(a - 0.45)
    hx2, hy2 = x2 - 10 * math.cos(a + 0.45), y2 - 10 * math.sin(a + 0.45)
    return rough_line(x1, y1, x2, y2, 2) + rough_line(hx1, hy1, x2, y2, 2) + rough_line(hx2, hy2, x2, y2, 2)


def text(x, y, t, size=16, anchor="start", weight="normal", color="#111"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'fill="{color}">{escape(t)}</text>')


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}"><rect width="{w}" height="{h}" fill="#fff"/>{body}</svg>\n')


WIDTH = 728  # Substack's column width; PNGs are drawn at 2x


def setups():
    b = [text(24, 36, "How I set up the test", 22, weight="bold")]
    # input box on the left, two lanes on the right
    b.append(box(24, 120, 104, 130, [("8 tables", 17, True), ("+ 19", 17, True), ("questions", 17, True)]))
    lx = 164
    b.append(text(lx, 78, "Table and column names only", 17, weight="bold"))
    b.append(box(lx, 92, 278, 70, [("Table and column", 16, False), ("names", 16, False)]))
    b.append(box(476, 92, 110, 70, ["Agent"], 17))
    b.append(box(620, 92, 84, 70, ["Answer"], 17))
    b.append(arrow(128, 160, lx - 2, 127))
    b.append(arrow(442, 127, 474, 127))
    b.append(arrow(586, 127, 618, 127))
    b.append(text(lx, 228, "Table and column names + Auto Ontology", 17, weight="bold"))
    b.append(box(lx, 242, 116, 120, [("Auto", 16, False), ("Ontology", 16, False), ("reads the", 16, False), ("data", 16, False)]))
    b.append(box(306, 242, 136, 120, [("Names + guide:", 15, False), ("column meanings,", 15, False), ("links, date", 15, False), ("formats", 15, False)]))
    b.append(box(476, 267, 110, 70, [("Same", 17, False), ("agent", 17, False)]))
    b.append(box(620, 267, 84, 70, ["Answer"], 17))
    b.append(arrow(128, 215, lx - 2, 290))
    b.append(arrow(280, 302, 304, 302))
    b.append(arrow(442, 302, 474, 302))
    b.append(arrow(586, 302, 618, 302))
    return svg(WIDTH, 390, "".join(b))


def results_table():
    rows = [("Right answers", "1 of 19", "18 of 19"),
            ("SQL that ran", "1 of 19", "19 of 19"),
            ("Cost of 19 answers", "$0.46", "$0.62"),
            ("Building the guide", "none", "$0.88 once")]
    x0, y0, cw, hh, rh = 24, 64, [196, 232, 252], 70, 54
    W = sum(cw)
    xs = [x0, x0 + cw[0], x0 + cw[0] + cw[1], x0 + W]
    b = [text(24, 36, "Results: Gemini 4 Neon, 19 questions", 22, weight="bold")]
    bottom = y0 + hh + len(rows) * rh
    for i, yy in enumerate([y0, y0 + hh] + [y0 + hh + k * rh for k in range(1, len(rows) + 1)]):
        b.append(rough_line(x0, yy, x0 + W, yy, 2.4 if i in (0, 1, len(rows) + 1) else 1.4))
    for x in xs:
        b.append(rough_line(x, y0, x, bottom, 1.8))
    for c, (l1, l2) in [(1, ("Table and column", "names only")), (2, ("Table and column", "names + Auto Ontology"))]:
        cx = (xs[c] + xs[c + 1]) / 2
        b.append(text(cx, y0 + 30, l1, 16, anchor="middle", weight="bold"))
        b.append(text(cx, y0 + 52, l2, 16, anchor="middle", weight="bold"))
    for r, row in enumerate(rows):
        yy = y0 + hh + r * rh + rh / 2
        b.append(text(xs[0] + 12, yy + 6, row[0], 16))
        for c in (1, 2):
            big = r == 0
            b.append(text((xs[c] + xs[c + 1]) / 2, yy + (9 if big else 6), row[c], 26 if big else 17,
                          anchor="middle", weight="bold" if big else "normal"))
    b.append(text(24, bottom + 30, "Same model and prompt in both. One run each.", 16))
    return svg(WIDTH, bottom + 48, "".join(b))


def guide_stack():
    # what the Auto Ontology draft put in the agent's context, by element type,
    # counted from results/gemini-4-neon/ontology-export.json and ontology-as-text.txt
    layers = [  # bottom to top: (title, example, side note)
        ("Table and column names only", "8 tables, 56 columns (both setups)", ""),
        ("Column data types", "all 56, e.g. opn_dt is an integer", ""),
        ("Sample values", "5 per column, e.g. typ: IN, CM, DM", "codes the code|table leaves out"),
        ("Table definitions", "8, e.g. ar = Accounts Receivable", ""),
        ("Column definitions", "46 of 56, e.g. opn_dt is YYYYMMDD", "the date rule:|biggest gain"),
        ("Join relationships", "10, e.g. ol.doc links to oh.doc", ""),
    ]
    x, w, h, gap = 56, 420, 66, 8
    top = 62
    b = [text(24, 36, "What Auto Ontology adds for the agent", 22, weight="bold")]
    ys = {}
    for i, (title, ex, note) in enumerate(reversed(layers)):
        y = top + i * (h + gap)
        ys[title] = y
        b.append(box(x, y, w, h, [(title, 17, True), (ex, 16, False)], stroke_w=3.6 if "date" in note else 2.2))
        if note:
            b.append(arrow(x + w + 52, y + h / 2, x + w + 8, y + h / 2))
            l1, l2 = note.split("|")
            b.append(text(x + w + 60, y + h / 2 - 3, l1, 16, weight="bold"))
            b.append(text(x + w + 60, y + h / 2 + 17, l2, 16, weight="bold"))
    bottom = top + len(layers) * (h + gap) - gap

    def brace(y_top, y_bot, label):
        bx = x - 10
        out = rough_line(bx, y_top + 4, bx, y_bot - 4, 2)
        out += rough_line(bx, y_top + 4, bx + 6, y_top + 4, 2) + rough_line(bx, y_bot - 4, bx + 6, y_bot - 4, 2)
        cy = (y_top + y_bot) / 2
        return out + (f'<text x="{bx - 12}" y="{cy}" font-size="15" text-anchor="middle" fill="#111" '
                      f'transform="rotate(-90 {bx - 12} {cy})">{escape(label)}</text>')
    b.append(brace(ys["Sample values"], ys["Column data types"] + h, "read from data"))
    b.append(brace(ys["Join relationships"], ys["Table definitions"] + h, "written by the model"))
    b.append(text(24, bottom + 34, "Not generated: metric or calculation rules, like", 16))
    b.append(text(24, bottom + 56, "\"subtract credit memos\". The agent worked that out itself.", 16))
    return svg(WIDTH, bottom + 74, "".join(b))


def tables():
    # the 8 tables and their 56 columns, as in dataset/schema.sql, two to a row
    T = {
        "itm": ("products", "900 rows", ["itm_no", "dsc", "cls", "uom", "pk_qty", "lst_prc", "act_fl"], ""),
        "ol": ("order lines", "132,056 rows", ["doc", "ln", "itm", "oq", "sq", "up", "dpct"], ""),
        "shp": ("shipments", "42,578 rows", ["shp_no", "doc", "whs", "sdt", "carr", "wt", "frt_c"], ""),
        "oh": ("order headers", "40,529 rows", ["doc", "bt", "st_loc", "odt", "chnl", "sts", "pro", "tot_c"], ""),
        "ar": ("invoices and memos", "44,418 rows", ["ar_no", "typ", "shp_no", "bt", "adt", "amt_c", "due", "pdt", "ref_ar"],
               "ref_ar to ar_no"),
        "acct": ("customer accounts", "1,771 rows", ["acct_no", "acct_nm", "prnt_no", "rgn", "seg", "crlim_c", "opn_dt", "sts"],
                 "prnt_no to acct_no"),
        "cd": ("code lookup", "25 rows", ["tbl", "fld", "cd", "dsc"], ""),
        "loc": ("bill-to and ship-to addresses", "4,794 rows", ["loc_id", "acct_no", "ltyp", "cty", "st", "zip5"], ""),
    }
    W, H = 268, 238
    xs = [24, 388]
    ys = [64, 382, 700, 1018]
    order = list(T)
    pos = {t: (i % 2, i // 2) for i, t in enumerate(order)}
    b = [text(24, 36, "The 8 tables and their columns", 22, weight="bold")]

    def xy(t):
        c, r = pos[t]
        return xs[c], ys[r]

    for t, (what, rows, cols, selfnote) in T.items():
        x, y = xy(t)
        b.append(box(x, y, W, H, [], 16))
        b.append(text(x + 14, y + 30, t, 22, weight="bold"))
        b.append(text(x + 14, y + 54, what, 16))
        b.append(text(x + 14, y + 75, rows, 15, color="#444"))
        b.append(rough_line(x + 8, y + 88, x + W - 8, y + 88, 1.2))
        half = (len(cols) + 1) // 2
        for i, c in enumerate(cols):
            col, row = divmod(i, half)
            b.append(text(x + 18 + col * 126, y + 114 + row * 22, c, 16))
        if selfnote:
            b.append(text(x + 18, y + H - 14, "Self link: " + selfnote, 15, weight="bold"))

    def label(x, y, t, anchor="middle"):
        wpx = len(t) * 8.2 + 8
        rx = x - wpx / 2 if anchor == "middle" else x - 4
        return (f'<rect x="{rx}" y="{y - 14}" width="{wpx}" height="19" fill="#fff"/>' + text(x, y, t, 15, anchor=anchor))

    def hlink(a, c, key):
        (ax, ay), (cx, cy) = xy(a), xy(c)
        y1 = ay + 150
        return rough_line(ax + W, y1, cx, y1, 2) + label((ax + W + cx) / 2, y1 - 10, key)

    def vlink(a, c, key, dx=0):
        (ax, ay), (cx, cy) = xy(a), xy(c)
        x1 = ax + W / 2 + dx
        return rough_line(x1, ay + H, x1, cy, 2) + label(x1 + 10, (ay + H + cy) / 2 + 6, key, anchor="start")

    b.append(hlink("itm", "ol", "itm_no = itm"))
    b.append(vlink("ol", "oh", "doc"))
    b.append(hlink("shp", "oh", "doc"))
    b.append(vlink("shp", "ar", "shp_no"))
    b.append(vlink("oh", "acct", "bt = acct_no"))
    b.append(hlink("ar", "acct", "bt = acct_no"))
    b.append(vlink("acct", "loc", "acct_no"))
    # oh to loc, routed down the right-hand side
    ox, oy = xy("oh")
    lx, ly = xy("loc")
    rx = ox + W + 22
    b.append(rough_line(ox + W, oy + 60, rx, oy + 60, 2) + rough_line(rx, oy + 60, rx, ly + 60, 2)
             + rough_line(rx, ly + 60, lx + W, ly + 60, 2))
    cy = (oy + ly) / 2 + 120
    b.append(f'<rect x="{rx - 10}" y="{cy - 70}" width="20" height="140" fill="#fff"/>'
             f'<text x="{rx + 5}" y="{cy}" font-size="15" text-anchor="middle" fill="#111" '
             f'transform="rotate(-90 {rx + 5} {cy})">st_loc = loc_id</text>')
    bottom = ys[-1] + H
    b.append(text(24, bottom + 32, "Lines show how tables link (10 links, 2 inside a table).", 16))
    b.append(text(24, bottom + 54, "None are declared as keys. cd explains some codes by", 16))
    b.append(text(24, bottom + 76, "table and field name, not by a key.", 16))
    return svg(WIDTH, bottom + 94, "".join(b))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    figs = {"setups": setups(), "results-table": results_table(), "what-the-guide-added": guide_stack(), "tables": tables()}
    try:
        import cairosvg
    except ImportError:
        cairosvg = None
    for name, s in figs.items():
        (OUT / f"{name}.svg").write_text(s)
        if cairosvg:
            cairosvg.svg2png(bytestring=s.encode(), write_to=str(OUT / f"{name}.png"), output_width=WIDTH * 2)
        print("wrote", name)


if __name__ == "__main__":
    main()
