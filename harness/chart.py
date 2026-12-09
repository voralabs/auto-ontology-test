"""Draw the headline chart as a plain SVG (no plotting library needed).
Usage: python3 chart.py OUT.svg 'Title' 'label=value' ... (value out of TOTAL, default 28)
"""
import sys
from xml.sax.saxutils import escape

import os
TOTAL = float(os.environ.get("TOTAL", "28"))
out, title, *pairs = sys.argv[1:]
rows = [(p.rsplit("=", 1)[0], float(p.rsplit("=", 1)[1])) for p in pairs]
W, left, bar_h, gap, top = 760, 300, 26, 12, 56
H = top + len(rows) * (bar_h + gap) + 40
scale = (W - left - 70) / TOTAL
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">',
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
       f'<text x="20" y="32" font-size="18" font-weight="bold" fill="#111">{escape(title)}</text>']
for i, (label, v) in enumerate(rows):
    y = top + i * (bar_h + gap)
    hi = label.startswith("*")
    label = label.lstrip("*")
    svg.append(f'<text x="{left - 10}" y="{y + bar_h * 0.7}" font-size="14" text-anchor="end" fill="#222">{escape(label)}</text>')
    svg.append(f'<rect x="{left}" y="{y}" width="{v * scale:.1f}" height="{bar_h}" fill="{"#2f6fdf" if hi else "#9aa5b1"}" rx="3"/>')
    svg.append(f'<text x="{left + v * scale + 8:.1f}" y="{y + bar_h * 0.7}" font-size="14" fill="#111">{v:g} / {TOTAL:g}</text>')
svg.append(f'<text x="20" y="{H - 14}" font-size="12" fill="#555">{escape(os.environ.get("FOOTER", "Questions answered right, mean of repeats. Mock post-merger company, 28 questions with checked answers."))}</text>')
svg.append("</svg>")
open(out, "w").write("\n".join(svg))
