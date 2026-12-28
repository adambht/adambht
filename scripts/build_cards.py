"""Draws every image of the GitHub profile page into assets/profile.

Run it on your own PC:  python scripts/build_cards.py
Commits, pull requests and stars come from the GitHub CLI login already on this machine;
no token is read, printed or stored. Contributions and streak come from the public profile graph.
Only totals end up in the images: no repository, company or commit names.
Needs: Python 3.12+, Pillow (text measuring), the gh CLI.
"""
import json
import math
import random
import re
import subprocess
import time
import urllib.request
from datetime import date, timedelta
from html import escape
from pathlib import Path

from PIL import ImageFont

USER = "adambht"
OUT = Path(__file__).resolve().parent.parent / "assets" / "profile"
FONT = "'Segoe UI Variable Display','SF Pro Display',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
# Colours taken from the profile photo: navy and charcoal suit, white shirt, blue stand, warm grey hall.
# One look for each GitHub theme. HOT sits behind normal text, SHADE is the shadow under an open card.
THEMES = {
    "dark": dict(BG="#090b13", SURFACE="#161b2b", LINE="#2b3246", INK="#f5f4f1", SOFT="#aeb1b8", ACCENT="#4a94ff", STEEL="#a9a59d", VIVID="#0d69e6", CHIP="#1e2539", CHIPLINE="#39435e", HOT="#0d69e6", SHADE=.5),
    "light": dict(BG="#e4edfb", SURFACE="#f6f9ff", LINE="#cfdbee", INK="#111a2e", SOFT="#48546a", ACCENT="#0a5fd1", STEEL="#7d8699", VIVID="#0d69e6", CHIP="#ffffff", CHIPLINE="#b4c6e2", HOT="#bcd4fa", SHADE=.13),
}


def use(theme):
    globals().update(theme)


use(THEMES["dark"])

# The only text sizes of the page, in card units (shown at about 0.7 on GitHub).
# TINY is only for what is inside an opened card, so it always stays below the card itself.
TINY, SMALL, BODY, TITLE, SECTION, NUMBER, NAME = 18, 20, 23, 28, 40, 56, 80


# ---------- data ----------
def gh(*args):
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8")
    if out.returncode:
        raise SystemExit(f"GitHub request failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def public_graph(year):
    """Days as shown on the profile page (the API shifts some days by time zone)."""
    url = f"https://github.com/users/{USER}/contributions?from={year}-01-01&to={year}-12-31"
    html = urllib.request.urlopen(url, timeout=30).read().decode("utf-8")
    ids = {}
    for td in re.findall(r"<td[^>]*data-date[^>]*>", html):
        ids[re.search(r'id="([^"]+)"', td)[1]] = re.search(r'data-date="([^"]+)"', td)[1]
    days = {}
    for ref, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)<', html):
        if ref in ids:
            n = re.match(r"\s*([\d,]+) contribution", text)
            days[ids[ref]] = int(n[1].replace(",", "")) if n else 0
    if len(days) < 365:
        raise SystemExit(f"Could not read the {year} graph. Nothing was changed.")
    return days


def profile_views():
    """The number of the public views counter (komarev.com) at this moment."""
    with urllib.request.urlopen(urllib.request.Request(f"https://komarev.com/ghpvc/?username={USER}", headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as answer:
        return int(re.findall(r">([\d,]+)</text>", answer.read().decode())[-1].replace(",", ""))


def fetch():
    today = date.today()
    me = gh("graphql", "-f", "query={viewer{login createdAt pullRequests{totalCount} "
            "repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){nodes{stargazerCount}}}}")["data"]["viewer"]
    if me["login"] != USER:
        raise SystemExit(f"gh is logged in as {me['login']}, expected {USER}. Nothing was changed.")
    days = {}
    for year in range(int(me["createdAt"][:4]), today.year + 1):
        days |= {d: n for d, n in public_graph(year).items() if d <= today.isoformat()}
    for _ in range(4):  # the search sometimes answers before it has finished counting
        commits = gh("-X", "GET", "search/commits", "-f", f"q=author:{USER} author-date:>={today - timedelta(days=365)}", "-f", "per_page=1")
        if not commits["incomplete_results"]:
            break
        time.sleep(15)
    if commits["incomplete_results"]:
        raise SystemExit("GitHub returned a partial commit count. Nothing was changed, try again later.")
    longest = run = 0
    for day in sorted(days):
        run = run + 1 if days[day] else 0
        longest = max(longest, run)
    week = [sum(n for d, n in days.items() if date.fromisoformat(d).weekday() == k) for k in range(7)]
    months, running = {}, 0
    for day in sorted(days):
        running += days[day]
        if running:
            months[day[:7]] = running
    return dict(commits=commits["total_count"], prs=me["pullRequests"]["totalCount"], total=sum(days.values()), longest=longest,
                stars=sum(r["stargazerCount"] for r in me["repositories"]["nodes"]), months=list(months.items()), week=week, active=sum(1 for n in days.values() if n), views=profile_views(), today=today)


# ---------- drawing helpers ----------
def wrap(text, size, width, bold=False):
    font = ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and font.getlength(trial) > width * 0.94:  # margin for wider fonts on other systems
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


def text(x, y, s, size, fill=None, weight=400, extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill or INK}" {extra}>{escape(s)}</text>'


def para(x, y, s, size, width, fill=None, lead=1.42):
    fill = fill or SOFT
    lines = wrap(s, size, width)
    return "".join(text(x, round(y + i * size * lead), l, size, fill) for i, l in enumerate(lines)), round(y + len(lines) * size * lead)


def panel(w, h, label, body, defs="", css="", fill="url(#bg)"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">'
            f'<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{SURFACE}"/><stop offset="1" stop-color="{BG}"/></linearGradient>'
            f'<clipPath id="frame"><rect width="{w}" height="{h}" rx="22"/></clipPath>{defs}</defs>'
            f'<style>text{{font-family:{FONT}}}{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
            f'<g clip-path="url(#frame)"><rect width="{w}" height="{h}" fill="{fill}"/>{body}</g><rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="21.5" fill="none" stroke="{LINE}" stroke-width="1.5"/></svg>')


# ---------- hero: the same 150 points become each field of work ----------
FIELDS = [  # most worked on first
    ("Agents", "A supervisor directing specialists"),
    ("RAG", "Answers grounded in real documents"),
    ("Fine-tuning", "Adapting a model to its domain"),
    ("Evaluation", "Measuring how well a model works"),
    ("Explainable AI", "Showing why a model decides"),
    ("MLOps", "From training to production, in a loop"),
    ("Generative AI", "Creating text, audio, images and video"),
    ("NLP / NLU", "Understanding what people write and mean"),
    ("Deep learning", "Neural networks that learn in layers"),
    ("Machine learning", "Learning patterns from data"),
    ("Data science", "Finding the story in the numbers"),
    ("Computer vision", "Spotting what matters in an image"),
]


STILL = 0  # shape shown when the visitor has turned animations off


def ring(n, x, y, r, ry=None):
    return [(x + math.cos(i / n * math.tau) * r, y + math.sin(i / n * math.tau) * (ry or r)) for i in range(n)]


def field_shapes(rnd):
    """For each field: where the 150 points go, and the lines drawn around them."""
    def line(d, color=ACCENT, width=2, extra=""):
        return f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="none" {extra}/>'

    # data science: a distribution under its curve
    heights = [1, 3, 5, 8, 12, 16, 19, 22, 19, 16, 12, 8, 5, 3, 1]
    ds = [((c - 7) * 33, 140 - k * 12) for c, h in enumerate(heights) for k in range(h)]
    curve = "M" + "L".join(f"{x} {128 - 264 * math.exp(-(x / 111) ** 2 / 2):.0f}" for x in range(-250, 251, 10))
    ds_l = line("M-252 154H252", STEEL, 1.5) + line(curve, ACCENT, 2.5) + line(curve, INK, 5, 'class="g" pathLength="100" stroke-linecap="round"')
    # machine learning: three groups and their borders
    ml = [(a + rnd.gauss(0, 36), c + rnd.gauss(0, 30)) for i in range(150) for a, c in [[(-165, 55), (20, -85), (170, 60)][i % 3]]]
    ml_l = line("M-85 -150C-70 -40 -60 40 -70 150M95 -150C110 -50 95 50 105 150", STEEL, 2, 'stroke-dasharray="5 8"')
    # deep learning: neurons firing layer after layer
    layers = [[((c - 1.5) * 150, (k - (n - 1) / 2) * 64) for k in range(n)] for c, n in enumerate((3, 5, 4, 3))]
    dl = [q for layer in layers for x, y in layer for q in ring(10, x, y, 20)]
    dl_l = "".join(line(f"M{p[0]:.0f} {p[1]:.0f}L{q[0]:.0f} {q[1]:.0f}", ACCENT, 1.3, 'opacity=".45"') for a, b in zip(layers, layers[1:]) for p in a for q in b)
    for c, (a, b) in enumerate(zip(layers, layers[1:])):
        for p in a:
            q = rnd.choice(b)
            dl_l += line(f"M{p[0]:.0f} {p[1]:.0f}L{q[0]:.0f} {q[1]:.0f}", INK, 3.5, f'class="g" style="animation-delay:{c * .53 - 1.6:.2f}s" pathLength="100" stroke-linecap="round"')
    dl_l += "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="20" fill="{SURFACE}"/><circle class="fire" style="animation-delay:{c * .4 - 1.6:.2f}s" cx="{x:.0f}" cy="{y:.0f}" r="15" fill="{ACCENT}"/>' for c, layer in enumerate(layers) for x, y in layer)
    # computer vision: an eye, scanned
    lid = [(x, s * 118 * (1 - (x / 235) ** 2)) for s in (-1, 1) for x in (-235 + 470 * (i + .5) / 42 for i in range(42))]
    cv = lid + ring(42, 0, 0, 78) + ring(24, 0, 0, 34)
    cv_l = line("M-120 -92V-128H-84M84 -128H120V-92M120 92V128H84M-84 128H-120V92", INK, 3, 'stroke-linecap="round" stroke-linejoin="round"')
    cv_l += f'<g class="scan"><rect x="-250" y="-30" width="500" height="30" fill="{ACCENT}" opacity=".13"/><path d="M-250 0H250" stroke="{ACCENT}" stroke-width="2.5"/></g>'
    def along(pts, n):  # n points evenly spread on a broken line
        legs = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
        out = []
        for i in range(n):
            left = sum(legs) * i / (n - 1)
            for a, b, leg in zip(pts, pts[1:], legs):
                if left <= leg + 1e-6:
                    break
                left -= leg
            out.append((a[0] + (b[0] - a[0]) * left / leg, a[1] + (b[1] - a[1]) * left / leg))
        return out
    # generative AI: sparks lighting up
    def star(x, y, r, n):
        q = [(0, -r), (r, 0), (0, r), (-r, 0), (0, -r)]
        curve = []
        for (ax, ay), (bx, by) in zip(q, q[1:]):
            cx, cy = (ax + bx) * .13, (ay + by) * .13
            curve += [(x + (1 - t) ** 2 * ax + 2 * t * (1 - t) * cx + t * t * bx, y + (1 - t) ** 2 * ay + 2 * t * (1 - t) * cy + t * t * by) for t in (k / 24 for k in range(24))]
        curve.append(curve[0])
        return along(curve, n + 1)[:-1], "M" + "L".join(f"{a:.0f} {b:.0f}" for a, b in curve) + "Z"
    ga, ga_l = [], ""
    for x, y, r, n, w in [(-48, 4, 150, 86, 0), (142, -78, 74, 40, -.6), (146, 88, 44, 24, -1.2)]:
        pts, d = star(x, y, r, n)
        ga += pts
        ga_l += f'<path d="{d}" fill="url(#spark)"/><path class="t" style="animation-delay:{w}s" d="{d}" fill="{ACCENT}" opacity=".55"/>'
    # NLP / NLU: links between the words above the sentence, their meaning below it
    spots = [("She", -218), ("signed", -128), ("the", -36), ("contract", 66), ("today", 196)]
    nl, nl_l = [], "".join(text(x, 74, w, TITLE, INK, 600, 'text-anchor="middle"') for w, x in spots)
    for x0, x1, h, n in [(-218, -140, 42, 18), (-112, 80, 102, 42), (-36, 56, 46, 24), (-126, 196, 184, 66)]:
        arc = [((x0 + x1) / 2 - math.cos(t) * (x1 - x0) / 2, 38 - math.sin(t) * h) for t in (k * math.pi / 60 for k in range(61))]
        nl += along(arc, n)
        d = "M" + "L".join(f"{a:.0f} {b:.0f}" for a, b in arc)
        nl_l += line(d, ACCENT, 12, 'opacity=".14" stroke-linecap="round"') + line(d, ACCENT, 11, 'class="g" pathLength="100" stroke-linecap="round"')
    for k, (tag, x, half) in enumerate([("who", -218, 24), ("action", -128, 40), ("what", 30, 88), ("when", 196, 34)]):
        w = 26 + len(tag) * 11
        nl_l += line(f"M{x - half} 88V94H{x + half}V88M{x} 94V108", ACCENT, 2, 'stroke-linejoin="round"')
        nl_l += (f'<rect x="{x - w / 2}" y="108" width="{w}" height="34" rx="10" fill="{ACCENT}" opacity=".22"/><rect class="fire" style="animation-delay:{k * .4 - 1.6:.1f}s" x="{x - w / 2}" y="108" width="{w}" height="34" rx="10" fill="{HOT}"/>'
                 + text(x, 131, tag, SMALL, INK, 600, 'text-anchor="middle"'))
    # evaluation: a verdict, checked again and again
    ev = ring(100, 0, 0, 138) + along([(-62, 4), (-18, 50), (68, -48)], 50)
    ev_l = f'<circle r="138" fill="{ACCENT}" opacity=".1"/>' + line("M0 -112A112 112 0 1 1 -.1 -112", STEEL, 1.5, 'stroke-dasharray="2 9"')
    ev_l += line("M0 -138A138 138 0 1 1 -.1 -138", ACCENT, 8, 'class="g2" pathLength="100" stroke-linecap="round"')
    # explainable AI: a decision, and how much each reason pushed for it (blue) or against it (grey)
    def box(x, y, w, h):
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    xa = along(box(-128, -152, 256, 50), 45)[:-1]
    xa_l = f'<rect x="-128" y="-152" width="256" height="50" fill="{ACCENT}" opacity=".2"/>' + text(0, -119, "Risky contract", BODY, INK, 700, 'text-anchor="middle"')
    xa_l += line("M12 -86V144", STEEL, 2, 'stroke-dasharray="4 7"')
    for k, (reason, w, n) in enumerate([("No end date", 214, 41), ("High penalty", 150, 30), ("Late payment", 92, 21), ("Known client", -58, 14)]):
        y = -76 + k * 56
        xa += along(box(12, y, w, 36), n + 1)[:-1]
        xa_l += (f'<rect class="why" style="transform-origin:12px 0;animation-delay:{k * .22 - .3:.2f}s" x="{min(12, 12 + w)}" y="{y}" width="{abs(w)}" height="36" fill="{ACCENT if w > 0 else STEEL}" opacity=".5"/>'
                 + text(-64, y + 25, reason, SMALL, INK if w > 0 else SOFT, 600, 'text-anchor="end"'))
    # fine-tuning: sliders being set to the right values
    ft = [((c - 2.5) * 86, -138 + k * 11.5) for c in range(6) for k in range(25)]
    ft_l, ft_top = "", ""
    for c, (a, b, z) in enumerate([(60, -70, -20), (-90, 40, 10), (20, 100, 70), (90, -20, -80), (-40, 60, 30), (50, -110, -50)]):
        ft_top += (f'<g class="set" style="--a:{a}px;--b:{b}px;--z:{z}px;transform:translate({(c - 2.5) * 86:.0f}px,{z}px)"><rect x="-27" y="-15" width="54" height="30" rx="9" fill="{ACCENT}"/>'
                   f'<path d="M-11 -4H11M-11 4H11" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/></g>').replace("--a", f"--x:{(c - 2.5) * 86:.0f}px;--a", 1)
    # RAG: the useful line of each document feeds the answer
    rag, rag_l = [], ""
    for k, y in enumerate((-100, 0, 100)):
        rag += along([(-240, y - 41), (-128, y - 41), (-128, y + 41), (-240, y + 41), (-240, y - 41)], 31)[:-1]
        for r in range(4):
            hot = r == (1, 2, 1)[k]
            rag_l += line(f"M-222 {y - 24 + r * 16}H{-146 if r != 3 else -176}", ACCENT if hot else STEEL, 6 if hot else 3, 'stroke-linecap="round"' + ("" if hot else ' opacity=".55"'))
        d = f"M-122 {y - 24 + (1, 2, 1)[k] * 16}C-40 {y - 24 + (1, 2, 1)[k] * 16} -40 {(k - 1) * 26} 46 {(k - 1) * 26}"
        rag_l += line(d, ACCENT, 2) + line(d, INK, 5, 'class="g" pathLength="100" stroke-linecap="round"')
    rag += along([(56, -78), (240, -78), (240, 70), (124, 70), (92, 104), (92, 70), (56, 70), (56, -78)], 61)[:-1]
    rag_l += f'<path d="M56 -78H240V70H124L92 104V70H56Z" fill="{ACCENT}" opacity=".14"/>'
    rag_l += "".join(line(f"M82 {y}H{x}", INK if y < 30 else ACCENT, 7, 'stroke-linecap="round"') for y, x in ((-42, 212), (-14, 190), (14, 206), (42, 150)))
    # agents: a supervisor and five specialists
    sat = ring(5, 0, 0, 1)
    sat = [(y * 200, -x * 122 + 6) for x, y in sat]
    ag, ag_l = ring(40, 0, 6, 46), ""
    for x, y in sat:
        ag += ring(22, x, y, 27)
        d = f"M{x * .25:.0f} {(y - 6) * .4 + 6:.0f}L{x * .86:.0f} {(y - 6) * .77 + 6:.0f}"
        ag_l += line(d, ACCENT, 2.4) + line(d, INK, 5, 'class="g" pathLength="100" stroke-linecap="round"')
    # MLOps: the endless loop
    op = []
    for i in range(150):
        t = i / 150 * math.tau
        k = 245 / (1 + math.sin(t) ** 2)
        op.append((k * math.cos(t), k * math.sin(t) * math.cos(t) * 1.45))
    d = "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in op) + "Z"
    op_l = line(d, ACCENT, 16, 'stroke-opacity=".16"') + line(d, ACCENT, 7, 'class="g2" pathLength="100" stroke-linecap="round"')
    return ([ag, rag, ft, ev, xa, op, ga, nl, dl, ml, ds, cv], [ag_l, rag_l, ft_l, ev_l, xa_l, op_l, ga_l, nl_l, dl_l, ml_l, ds_l, cv_l], {2: ft_top})


def hero(views):
    rnd, n, step = random.Random(7), 150, 4.2
    shapes, lines, tops = field_shapes(rnd)
    assert all(len(s) == n for s in shapes), [len(s) for s in shapes]
    f, total = len(FIELDS), step * len(FIELDS)
    part = 100 / f

    def order(pts):  # points travel a short way: left stays left, top stays top
        return sorted(range(n), key=lambda i: (round(pts[i][0] / 40), pts[i][1]))
    path = [shapes[0]]
    for s in shapes[1:]:
        nxt = [None] * n
        for a, b in zip(order(path[-1]), order(s)):
            nxt[a] = s[b]
        path.append(nxt)

    move = "transform:translate({:.0f}px,{:.0f}px)".format
    css = (f".d{{animation:{total}s cubic-bezier(.65,0,.25,1) infinite}}.l{{opacity:0;animation:{total}s linear infinite}}"
           ".t{animation:t 1.8s ease-in-out infinite alternate}@keyframes t{to{opacity:0}}"
           ".g{stroke-dasharray:8 200;animation:g 1.6s linear infinite}@keyframes g{from{stroke-dashoffset:8}to{stroke-dashoffset:-100}}"
           ".g2{stroke-dasharray:14 86;animation:g2 2.6s linear infinite}@keyframes g2{to{stroke-dashoffset:-100}}"
           ".scan{animation:scan 1.6s ease-in-out infinite alternate}@keyframes scan{from{transform:translateY(-120px)}to{transform:translateY(128px)}}"
           ".fire{animation:fire 1.6s ease-out infinite}@keyframes fire{0%,60%,100%{opacity:.12}15%{opacity:1}}"
           ".why{animation:why 2.1s cubic-bezier(.3,0,.2,1) infinite alternate}@keyframes why{0%{transform:scaleX(0)}55%,100%{transform:none}}"
           ".set{animation:set 2.1s cubic-bezier(.5,0,.2,1) infinite alternate}@keyframes set{0%{transform:translate(var(--x),var(--a))}45%{transform:translate(var(--x),var(--b))}80%,100%{transform:translate(var(--x),var(--z))}}")
    dots, grouped = "", [name for name, _ in FIELDS].index("Machine learning")
    for i in range(n):
        gx = path[grouped][i][0]  # one colour per group in the machine learning shape
        tone = 0 if gx < -75 else 1 if gx < 100 else 2
        keys = "".join(f"{p * part:.2f}%,{(p + .76) * part:.2f}%{{{move(*path[p][i])}}}" for p in range(f))
        css += f"@keyframes d{i}{{{keys}100%{{{move(*path[0][i])}}}}}"
        dots += f'<circle class="d" style="{move(*path[STILL][i])};animation-name:d{i};animation-delay:{rnd.uniform(-.28, 0):.2f}s" r="{(5, 4.2, 4)[tone]}" fill="{(ACCENT, INK, STEEL)[tone]}"/>'

    # names roll past: the current one is first, the next ones follow, the rest fade out
    size, gap = BODY, 54
    font = ImageFont.truetype("segoeuib.ttf", 100)
    widths = [font.getlength(name) * size / 100 for name, _ in FIELDS]
    at = [56]
    for k in range(f + 8):
        at.append(at[-1] + widths[k % f] + gap)
    css += f".roll{{animation:roll {total}s cubic-bezier(.65,0,.25,1) infinite}}@keyframes roll{{"
    css += "".join(f"{p * part:.2f}%,{(p + .76) * part:.2f}%{{transform:translateX({56 - at[p]:.1f}px)}}" for p in range(f)) + f"100%{{transform:translateX({56 - at[f]:.1f}px)}}}}"
    drawings = names = above = ""
    for p, (name, meaning) in enumerate(FIELDS):
        a = p * part
        css += f"@keyframes l{p}{{0%,{a + .05:.2f}%{{opacity:0}}{a + part * .13:.2f}%,{a + part * .72:.2f}%{{opacity:1}}{a + part * .8:.2f}%,100%{{opacity:0}}}}"
        on = f"0%,{part * .78:.2f}%{{opacity:1}}" if p == 0 else f"0%,{a - part * .22:.2f}%{{opacity:0}}{a:.2f}%,{a + part * .78:.2f}%{{opacity:1}}"
        css += f"@keyframes s{p}{{{on}{min(a + part, 99.99):.2f}%,100%{{opacity:0}}}}"
        title = text(0, 214, name, TITLE, INK, 700, 'text-anchor="middle"') + text(0, 246, meaning, SMALL, SOFT, 400, 'text-anchor="middle"')
        drawings += f'<g class="l" style="animation-name:l{p}{";opacity:1" if p == STILL else ""}">{lines[p]}{title}</g>'
        if p in tops:  # drawn over the points
            above += f'<g class="l" style="animation-name:l{p}">{tops[p]}</g>'
    css += f"@keyframes s{f}{{0%,{100 - part * .22:.2f}%{{opacity:0}}100%{{opacity:1}}}}"
    for k in range(f + 8):
        name = FIELDS[k % f][0]
        names += text(round(at[k], 1), 543, name, size, SOFT, 600)
        if k <= f:
            names += f'<g class="l" style="animation-name:s{k}{";opacity:1" if k == STILL else ""}">{text(round(at[k], 1), 543, name, size, INK, 600)}<rect x="{at[k]:.1f}" y="492" width="{widths[k % f]:.1f}" height="4" rx="2" fill="{ACCENT}"/></g>'
    strip = f'<path d="M0 494H1200" stroke="{LINE}" stroke-width="1.5"/><g mask="url(#edges)"><g class="roll">{names}</g></g>'
    defs = (f'<linearGradient id="spark" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{ACCENT}" stop-opacity=".5"/><stop offset="1" stop-color="{VIVID}" stop-opacity=".12"/></linearGradient>'
            '<linearGradient id="fade"><stop stop-color="#fff" stop-opacity="0"/><stop offset=".04" stop-color="#fff"/><stop offset=".45" stop-color="#fff" stop-opacity=".9"/><stop offset=".94" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            '<mask id="edges" maskUnits="userSpaceOnUse" x="0" y="480" width="1200" height="96"><rect y="480" width="1200" height="96" fill="url(#fade)"/></mask>')
    who = text(52, 148, "Adam", NAME, INK, 700, 'letter-spacing="-2.5"') + text(52, 230, "Ben Hadj Tahar", NAME, INK, 700, 'letter-spacing="-2.5"')
    who += text(56, 286, "AI and Data Science Engineer", TITLE, ACCENT, 600) + para(56, 332, "I build AI systems that run in production and create real impact for companies.", BODY, 500)[0]
    count = f"{views:,}"
    split = 104 + ImageFont.truetype("segoeuib.ttf", BODY).getlength(count) + 9
    wide = split + ImageFont.truetype("segoeui.ttf", SMALL).getlength("profile views") - 32
    who += f'<rect x="54" y="396" width="{wide:.0f}" height="46" rx="23" fill="{CHIP}" stroke="{CHIPLINE}" stroke-width="1.5"/>' + glyph("eye", 70, 407, 24, ACCENT) + text(104, 427, count, BODY, INK, 700) + text(round(split), 427, "profile views", SMALL, SOFT)
    label = "Adam Ben Hadj Tahar, AI and Data Science Engineer. I build AI systems that run in production and create real impact for companies. " + ", ".join(name for name, _ in FIELDS) + "."
    return panel(1200, 576, label, f'<g transform="translate(884 206)">{drawings}{dots}{above}</g>{who}{strip}', defs, css)


# ---------- experience: small animated drawings, 230 x 140 ----------
def art_builder():  # a process being assembled step by step
    css, out = "", ""
    boxes = [(0, 50), (92, 6), (92, 94), (184, 50)]
    links = ["M46 70H66Q74 70 74 62V34Q74 26 82 26H92", "M46 70H66Q74 70 74 78V106Q74 114 82 114H92", "M138 26H156Q164 26 164 34V62Q164 70 172 70H184", "M138 114H156Q164 114 164 106V78Q164 70 172 70H184"]
    for i, d in enumerate(links):
        out += f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="2.5"/><path class="w" style="animation-delay:{.5 + (i // 2) * 1.2:.1f}s" d="{d}" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="2.5"/>'
    for i, (x, y) in enumerate(boxes):
        out += f'<rect x="{x}" y="{y}" width="46" height="40" rx="9" fill="{SURFACE}" stroke="{STEEL}" stroke-width="2"/><rect class="b" style="animation-delay:{(0, 1, 1, 2.2)[i]}s" x="{x}" y="{y}" width="46" height="40" rx="9" fill="{ACCENT}"/>'
    return out, ".w{stroke-dasharray:100 100;animation:w 7s infinite both}@keyframes w{0%{stroke-dashoffset:100}12%,86%{stroke-dashoffset:0;opacity:1}94%,100%{stroke-dashoffset:0;opacity:0}}.b{animation:b 7s infinite both}@keyframes b{0%{opacity:0}7%,80%{opacity:1}90%,100%{opacity:0}}"


def art_hub():  # a supervisor sends work to five agents and gets it back
    out = ""
    for i in range(5):
        t = math.radians(-90 + i * 72)
        x, y = 115 + math.cos(t) * 92, 72 + math.sin(t) * 56
        mx, my = 115 + math.cos(t + .45) * 48, 72 + math.sin(t + .45) * 30
        d = f"M115 72Q{mx:.0f} {my:.0f} {x:.0f} {y:.0f}"
        out += (f'<path d="{d}" fill="none" stroke="{STEEL}" stroke-width="1.6" opacity=".6"/><path class="q" style="animation-delay:{i * 1.2:.1f}s" d="{d}" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="4" stroke-linecap="round"/>'
                f'<circle cx="{x:.0f}" cy="{y:.0f}" r="10" fill="{STEEL}"/><circle class="n" style="animation-delay:{i * 1.2:.1f}s" cx="{x:.0f}" cy="{y:.0f}" r="12" fill="{ACCENT}"/>')
    return out + f'<circle cx="115" cy="72" r="17" fill="{INK}"/>', ".q{stroke-dasharray:22 200;stroke-dashoffset:23;animation:q 6s linear infinite backwards}@keyframes q{0%{stroke-dashoffset:23}8%,14%{stroke-dashoffset:-110}14.1%{stroke-dashoffset:-110}22%,100%{stroke-dashoffset:23}}.n{opacity:0;animation:n 6s infinite backwards}@keyframes n{0%,5%{opacity:0}8%,18%{opacity:1}28%,100%{opacity:0}}"


def art_kgraph():  # a question lights a path through linked laws
    rnd, edges, nodes = random.Random(21), "", ""
    for a in range(6):
        t, on = math.radians(a * 60 - 75), a == 2
        rx, ry = 115 + math.cos(t) * 46, 70 + math.sin(t) * 32
        edges += f'<path d="M115 70L{rx:.0f} {ry:.0f}" stroke="{ACCENT if on else STEEL}" stroke-width="{2.5 if on else 1.2}" opacity="{1 if on else .55}"/>'
        for b in range(4):
            u, r = t + math.radians((b - 1.5) * 17 + rnd.uniform(-3, 3)), rnd.uniform(1.85, 2.2)
            x, y, hit = 115 + math.cos(u) * 49 * r, 70 + math.sin(u) * 30 * r, on and b in (0, 2)
            edges += f'<path d="M{rx:.0f} {ry:.0f}L{x:.0f} {y:.0f}" stroke="{ACCENT if hit else STEEL}" stroke-width="{2.5 if hit else 1}" opacity="{1 if hit else .45}"/>'
            nodes += f'<circle class="{"h" if hit else ""}" cx="{x:.0f}" cy="{y:.0f}" r="{5 if hit else 3.2}" fill="{ACCENT if hit else STEEL}"/>'
        nodes += f'<circle cx="{rx:.0f}" cy="{ry:.0f}" r="5" fill="{ACCENT if on else STEEL}"/>'
    return edges + nodes + f'<circle cx="115" cy="70" r="9" fill="{INK}"/>', ".h{animation:h 2.6s ease-in-out infinite;transform-box:fill-box;transform-origin:center}@keyframes h{50%{transform:scale(1.7)}}"


def art_weights():  # model weights changing during training
    rnd = random.Random(3)
    return "".join(f'<rect x="{(i % 8) * 29}" y="{12 + (i // 8) * 29}" width="23" height="23" rx="5" fill="{LINE}"/><rect class="c" style="animation-delay:{-rnd.uniform(0, 5):.2f}s" x="{(i % 8) * 29}" y="{12 + (i // 8) * 29}" width="23" height="23" rx="5" fill="{ACCENT}"/>' for i in range(32)), ".c{animation:c 5s ease-in-out infinite}@keyframes c{0%,100%{opacity:1}50%{opacity:.18}}"


def art_track():  # running track with athletes in their lanes
    out = "".join(f'<path d="M0 {136 - r}H112A{r} {r} 0 0 1 {112 + r} 136" fill="none" stroke="{STEEL}" stroke-width="1.6" opacity=".6"/>' for r in range(24, 121, 16))
    for i in range(6):
        out += f'<g class="r" style="animation-delay:{-i * .35:.2f}s;animation-duration:{4.6 + (i * 7 % 5) * .3:.1f}s"><circle cx="112" cy="{136 - 32 - i * 16}" r="6" fill="{ACCENT if i == 3 else INK}"/></g>'
    return out, ".r{transform-origin:112px 136px;animation:r 5s ease-in-out infinite alternate}@keyframes r{from{transform:rotate(4deg)}to{transform:rotate(82deg)}}"


# small line icons on a 24 x 24 grid
GLYPHS = {
    "agent": "M12 3V6M6 6H18A2 2 0 0 1 20 8V17A2 2 0 0 1 18 19H6A2 2 0 0 1 4 17V8A2 2 0 0 1 6 6ZM9 11V13M15 11V13M1.5 11V14M22.5 11V14",
    "flow": "M3 4H9V10H3ZM15 14H21V20H15ZM9 7H16A2 2 0 0 1 18 9V14",
    "people": "M9 11A3.5 3.5 0 1 0 9 4A3.5 3.5 0 0 0 9 11ZM2.5 20V18.5A4.5 4.5 0 0 1 7 14H11A4.5 4.5 0 0 1 15.500 18.500V20M16 4.300A3.500 3.500 0 0 1 16 10.700M18 14.300A4.500 4.500 0 0 1 21.500 18.500V20",
    "tools": "M4 4H10V10H4ZM14 4H20V10H14ZM4 14H10V20H4ZM17 14V20M14 17H20",
    "shield": "M12 3L20 6V11.500C20 16.500 16.500 19.700 12 21C7.500 19.700 4 16.500 4 11.500V6ZM8.500 12L11 14.500L15.500 9.500",
    "check": "M4 6L6 8L9.500 4M4 13L6 15L9.500 11M4 20L6 22L9.500 18M13 6H21M13 13H21M13 20H21",
    "graph": "M12 14.500A2.500 2.500 0 1 0 12 9.500A2.500 2.500 0 0 0 12 14.500ZM5 7A2 2 0 1 0 5 3A2 2 0 0 0 5 7ZM19 7A2 2 0 1 0 19 3A2 2 0 0 0 19 7ZM12 22A2 2 0 1 0 12 18A2 2 0 0 0 12 22ZM6.500 6.500L10 10.200M17.500 6.500L14 10.200M12 14.500V18",
    "search": "M10.500 17.500A7 7 0 1 0 10.500 3.500A7 7 0 0 0 10.500 17.500ZM15.500 15.500L21 21M7.500 9H13.500M7.500 12H11.500",
    "sliders": "M6 3V10M6 14V21M3 12H9M12 3V6M12 10V21M9 8H15M18 3V14M18 18V21M15 16H21",
    "cloud": "M7 19A5 5 0 0 1 6.500 9A6 6 0 0 1 18 10.500A4.300 4.300 0 0 1 17.500 19H7ZM12 17V11.500M9.500 13.500L12 11L14.500 13.500",
    "chart": "M4 3V20H21M8.500 16V12M13 16V7M17.500 16V10",
    "chat": "M4 5H20V16H11L6.500 20V16H4ZM8 9H16M8 12H13",
    "globe": "M12 21A9 9 0 1 0 12 3A9 9 0 0 0 12 21ZM3 12H21M12 3C15 6 15 18 12 21M12 3C9 6 9 18 12 21",
}

EXPERIENCE = [
    ("fde", "AI Engineer / Forward Deployed Engineer", "Contractzlab, Jul 2026 to now", "Leading a client project and building new AI agents for the product.", art_builder,
     [("agent", "New agents", "Two new specialised agents, and a memory for shared files."),
      ("flow", "Process builder", "Turns a business process into a working app flow."),
      ("people", "Client delivery", "Requirements, planning, team coordination and live demos.")],
     [("LangGraph", "langgraph"), ("LangChain", "langchain"), ("Azure OpenAI", "azure"), ("FastAPI", "fastapi"), ("MongoDB", "mongodb"), ("Redis", "redis")],
     ["Multi-agent systems", "Tool calling", "Conversation file memory"]),
    ("copilot", "AI Engineer, multi-agent copilot", "Contractzlab, Jan to Jul 2026", "Designed and shipped a copilot where a supervisor directs five AI agents.", art_hub,
     [("tools", "5 agents, 30+ tools", "Contracts, projects, forms, compliance and analytics."),
      ("shield", "Safe by design", "It asks a person before signing or deleting anything."),
      ("check", "Tested and traced", "60 full scenarios, and every run is traced step by step.")],
     [("LangGraph", "langgraph"), ("LangChain", "langchain"), ("FastAPI", "fastapi"), ("Azure OpenAI", "azure"), ("Azure AI Search", "azure"), ("Azure Document Intelligence", "azure"), ("MongoDB", "mongodb"), ("Redis", "redis"), ("Langfuse", ""), ("Docker", "docker")],
     ["ReAct supervisor", "RAG", "Hybrid retrieval", "Human-in-the-loop", "Cross-agent memory", "Prompt engineering", "LLM evaluation"]),
    ("graphrag", "AI Engineer, GraphRAG and fine-tuning", "Contractzlab, Sep to Dec 2025", "Connected laws, countries and clauses in a graph that an AI agent can search.", art_kgraph,
     [("graph", "Knowledge graph", "Laws, countries and clauses linked together in Neo4j."),
      ("search", "Grounded answers", "An agent finds the right clauses and gives them to the model."),
      ("sliders", "Fine-tuned models", "Small language models trained for the product's features.")],
     [("Neo4j", "neo4j"), ("LangGraph", "langgraph"), ("Azure vector store", "azure"), ("Databricks", "databricks"), ("Phi-4-mini", ""), ("Ministral-8B", "mistral")],
     ["GraphRAG", "Graph schema design", "Data ingestion", "LLM fine-tuning", "LLM-as-a-judge"]),
    ("finetuning", "AI Engineer intern, LLM fine-tuning", "Contractzlab, Jun to Aug 2025", "Trained small language models for legal work, from data to deployment.", art_weights,
     [("sliders", "Training", "Compared several methods, including reinforcement learning."),
      ("cloud", "Deployment", "Trained and served the models on Databricks with MLflow."),
      ("chart", "Benchmark", "An automated test that compares more than 7 models.")],
     [("Databricks", "databricks"), ("Spark", "spark"), ("MLflow", "mlflow"), ("Phi-4-mini", ""), ("LawBench", ""), ("LEXam", "")],
     ["SFT", "RL", "ORPO", "Model serving", "Tracing", "LLM benchmarking"]),
    ("cnot", "Intern, chatbot development", "ESPRIT and the Tunisian National Olympic Committee, Jul to Aug 2024", "Built a chatbot with live information on international sports events.", art_track,
     [("chat", "Conversation", "A chatbot that understands questions about sports events, built with Rasa."),
      ("globe", "Live data", "Event information collected from the web with Selenium.")],
     [("Rasa", ""), ("Selenium", "")],
     ["Conversational AI", "Web scraping", "Real-time data"]),
]


def experience(e):
    _, title, when, line, art, *_ = e
    drawing, css = art()
    return panel(1150, 160, f"{title}. {when}. {line}", text(40, 53, title, TITLE, INK, 700, 'letter-spacing="-.4"') + text(40, 86, when, SMALL, ACCENT, 600) + text(40, 123, line, BODY, SOFT) + f'<g transform="translate(928 24) scale(.8)">{drawing}</g>', "", css)


def chip_rows(y, tools, methods, repo=None):
    left, right = 58, 1092
    # two labelled groups of chips, wrapped on as many rows as needed
    font, chips, y, note = ImageFont.truetype("seguisb.ttf", TINY), "", y, 196
    for group, items in (("Tools", tools), ("Techniques", [(m, "") for m in methods])):
        x = left + 110
        chips += text(left + 2, y + 23, group, TINY, ACCENT, 700)
        for name, key in items:
            cw = 24 + font.getlength(name) * 1.02 + (23 if key else 0)
            if x + cw > right:
                x, y = left + 110, y + 42
            chips += f'<rect x="{x:.0f}" y="{y}" width="{cw:.0f}" height="34" rx="17" fill="none" stroke="{CHIPLINE}" stroke-width="1.5"/>' + (icon(key, x + 12, y + 9, 16, INK) if key else "")
            chips += text(round(x + 12 + (23 if key else 0)), y + 23, name, TINY, INK, 600)
            x += cw + 6
        y += 46
    if x + note > right:
        y += 40
    if repo:
        chips += (f'<rect x="{right - 178}" y="{y - 47}" width="178" height="36" rx="18" fill="{VIVID}"/>' + text(right - 100, y - 23, "See the code", TINY, "#fff", 700, 'text-anchor="middle"')
                  + f'<path d="M{right - 36} {y - 23}L{right - 25} {y - 34}M{right - 34} {y - 35}H{right - 24}V{y - 25}" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    else:
        chips += text(right, y - 23, "Full details in the CV", TINY, SOFT, 400, 'text-anchor="end"')
    h = round(y + 14)
    return chips, h


def drawer(h, label, out, chips, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1150 {h}" role="img" aria-label="{escape(label)}"><defs><linearGradient id="top" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#000" stop-opacity="{SHADE}"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient></defs>'
            f'<style>text{{font-family:{FONT}}}.drawer{{animation:drawer .55s cubic-bezier(.2,.8,.2,1) both}}@keyframes drawer{{from{{transform:translateY(-{h}px)}}}}.up{{animation:up .5s cubic-bezier(.2,.8,.2,1) both}}@keyframes up{{from{{opacity:0;transform:translateY(18px)}}}}'
            f'{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
            f'<g class="drawer"><path d="M26.75 -2V{h - 22}A20 20 0 0 0 46.75 {h - 2}H1103.25A20 20 0 0 0 1123.25 {h - 22}V-2" fill="{SURFACE}" stroke="{LINE}" stroke-width="1.5"/>{out}<g class="up" style="animation-delay:.5s">{chips}</g></g>'
            f'<rect x="27" width="1096" height="16" fill="url(#top)"/></svg>')


def experience_more(e):
    """A drawer that slides out from under the job card (same width, top edge flush with the card)."""
    points, tools, methods = e[5:8]
    left, right, gap = 58, 1092, 18
    w = (right - left - gap * (len(points) - 1)) / len(points)
    bodies = [wrap(body, TINY, w - 44) for _, _, body in points]
    tile = 76 + 25 * max(map(len, bodies))
    chips, h = chip_rows(30 + tile + 20, tools, methods)
    out = ""
    for i, ((glyph, title, _), body) in enumerate(zip(points, bodies)):
        x = left + i * (w + gap)
        out += (f'<g class="up" style="animation-delay:{.22 + i * .1:.2f}s"><rect x="{x:.0f}" y="30" width="{w:.0f}" height="{tile}" rx="16" fill="{CHIP}" stroke="{CHIPLINE}" stroke-width="1.5"/>'
                f'<rect x="{x + 22:.0f}" y="48" width="32" height="32" rx="9" fill="{VIVID}"/><path transform="translate({x + 29.6:.1f} 55.6) scale(.7)" d="{GLYPHS[glyph]}" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
                + text(round(x + 66), 71, title, SMALL, INK, 700, 'letter-spacing="-.2"') + "".join(text(round(x + 22), 108 + k * 25, l, TINY, SOFT) for k, l in enumerate(body)) + "</g>")
    label = " ".join(f"{title}: {body}" for _, title, body in points) + " Tools: " + ", ".join(n for n, _ in tools) + ". Techniques: " + ", ".join(methods) + ". Full details in the CV."
    return drawer(h, label, out, chips)


# ---------- projects: the card tells the story, the drawer shows what it can do ----------
GLYPHS |= {
    "pen": "M4 20L5 15.500L16.500 4L20 7.500L8.500 19ZM14 6.500L17.500 10",
    "mic": "M12 15A3.500 3.500 0 0 0 15.500 11.500V6.500A3.500 3.500 0 0 0 8.500 6.500V11.500A3.500 3.500 0 0 0 12 15ZM5.500 11.500A6.500 6.500 0 0 0 18.500 11.500M12 18V21.500",
    "image": "M3 5H21V19H3ZM3 16L8.500 11L13 15L16 12.500L21 17M16 9.500V9.600",
    "video": "M3 6H15V18H3ZM15 10.500L21 7V17L15 13.500",
    "text": "M5 7V5H19V7M12 5V19M9.500 19H14.500",
    "bulb": "M9 18H15M10 21H14M12 3A6 6 0 0 0 8.500 13.800C9.300 14.500 9.500 15 9.500 15.500H14.500C14.500 15 14.700 14.500 15.500 13.800A6 6 0 0 0 12 3Z",
    "person": "M12 11.500A4 4 0 1 0 12 3.500A4 4 0 0 0 12 11.500ZM4.500 20.500V19A5 5 0 0 1 9.500 14H14.500A5 5 0 0 1 19.500 19V20.500",
}
MOTION = (".go{stroke-dasharray:14 200;stroke-dashoffset:15;animation:go 6s linear infinite backwards}@keyframes go{0%{stroke-dashoffset:15}16%,100%{stroke-dashoffset:-101}}"
          ".lit{animation:lit 6s ease infinite backwards}@keyframes lit{0%{opacity:0}5%,70%{opacity:1}88%,100%{opacity:0}}"
          ".turn{opacity:.15;animation:turn 6s ease infinite backwards}@keyframes turn{0%{opacity:.15}4%,21%{opacity:1}27%,100%{opacity:.15}}"
          ".wv{transform-box:fill-box;transform-origin:center;animation:wv .7s ease-in-out infinite alternate}@keyframes wv{from{transform:scaleY(.3)}}"
          ".wr{stroke-dasharray:100 100;animation:wr 6s ease infinite backwards}@keyframes wr{0%{stroke-dashoffset:100}14%,80%{stroke-dashoffset:0;opacity:1}90%,100%{stroke-dashoffset:0;opacity:0}}"
          ".grow{transform-box:fill-box;transform-origin:left;animation:grow 6s cubic-bezier(.2,.8,.2,1) infinite backwards}@keyframes grow{0%{transform:scaleX(.05)}18%,82%{transform:none}96%,100%{transform:scaleX(.05)}}"
          ".sway{animation:sway 3s ease-in-out infinite alternate}@keyframes sway{from{transform:translateX(-14px)}to{transform:translateX(14px)}}"
          ".scan{animation:scan 2.4s ease-in-out infinite alternate}@keyframes scan{to{transform:translateY(102px)}}"
          ".calm{animation:calm 6s ease-in-out infinite}@keyframes calm{0%,12%{transform:translate(var(--x),var(--y))}48%,86%{transform:none}100%{transform:translate(var(--x),var(--y))}}")


def glyph(k, x, y, s, c="#fff", w=2):
    return f'<path transform="translate({x:.1f} {y:.1f}) scale({s / 24:.3f})" d="{GLYPHS[k]}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def link(d, delay=0.0):
    return f'<path d="{d}" fill="none" stroke="{STEEL}" stroke-width="1.6" opacity=".5"/><path class="go" style="animation-delay:{delay}s" d="{d}" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="4" stroke-linecap="round"/>'


def box(x, y, w, h, r=14, extra=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{CHIP}" stroke="{CHIPLINE}" stroke-width="1.5" {extra}/>'


def key(k, x, y, s=36, delay=None, cls="lit"):
    """An icon button; with a delay it lights up in turn."""
    on = "" if delay is None else f'<rect class="{cls}" style="animation-delay:{delay:.2f}s" x="{x}" y="{y}" width="{s}" height="{s}" rx="{s * .3:.0f}" fill="{VIVID}"/>' + f'<g class="{cls}" style="animation-delay:{delay:.2f}s">{glyph(k, x + s * .2, y + s * .2, s * .6)}</g>'
    return box(x, y, s, s, round(s * .3)) + glyph(k, x + s * .2, y + s * .2, s * .6, INK) + on


def tick(x, y, r, delay, cross=False):
    d = f"M{x - r * .32} {y - r * .32}L{x + r * .32} {y + r * .32}M{x + r * .32} {y - r * .32}L{x - r * .32} {y + r * .32}" if cross else f"M{x - r * .42} {y}L{x - r * .1} {y + r * .33}L{x + r * .45} {y - r * .33}"
    return f'<g class="lit" style="animation-delay:{delay}s"><circle cx="{x}" cy="{y}" r="{r}" fill="{INK if cross else VIVID}" stroke="{SURFACE}" stroke-width="4"/><path d="{d}" fill="none" stroke="{SURFACE if cross else "#fff"}" stroke-width="{r * .2:.1f}" stroke-linecap="round" stroke-linejoin="round"/></g>'


def bars(x, y, heights, gap=12, w=6, still=False):
    return "".join(f'<rect class="{"" if still else "wv"}" style="animation-delay:{-i * .17 % 1.4:.2f}s" x="{x + i * gap}" y="{y - h / 2}" width="{w}" height="{h}" rx="{w / 2}" fill="{ACCENT if i % 2 else INK}"/>' for i, h in enumerate(heights))


def ribs(x, y, k=1.0, extra=""):
    d = "".join(f"M46 {14 + i * 15}C{30 - i * 2} {8 + i * 15} {14 - i} {20 + i * 15} {14 - i} {34 + i * 15}M54 {14 + i * 15}C{70 + i * 2} {8 + i * 15} {86 + i} {20 + i * 15} {86 + i} {34 + i * 15}" for i in range(5))
    return f'<g transform="translate({x} {y}) scale({k}) {extra}">{box(-8, 0, 116, 112)}<path d="M50 8V104" stroke="{STEEL}" stroke-width="7" stroke-linecap="round"/><path d="{d}" fill="none" stroke="{STEEL}" stroke-width="4" stroke-linecap="round"/></g>'


def target(x, y, delay=0.0):
    return f'<g class="lit" style="animation-delay:{delay}s"><circle cx="{x}" cy="{y}" r="24" fill="{VIVID}" opacity=".45"/><circle cx="{x}" cy="{y}" r="13" fill="{ACCENT}" opacity=".8"/><path d="M{x - 28} {y - 14}V{y - 28}H{x - 14}M{x + 14} {y - 28}H{x + 28}V{y - 14}M{x + 28} {y + 14}V{y + 28}H{x + 14}M{x - 14} {y + 28}H{x - 28}V{y + 14}" fill="none" stroke="{INK}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></g>'


def face(x, y, r, mood, delay=None):
    d = f"M{x - r * .34} {y - r * .28}V{y - r * .1}M{x + r * .34} {y - r * .28}V{y - r * .1}M{x - r * .4} {y + r * .32}Q{x} {y + r * (.32 + mood * .4):.1f} {x + r * .4} {y + r * .32}"
    look = f'<path d="{d}" fill="none" stroke="%s" stroke-width="{r * .13:.1f}" stroke-linecap="round"/>'
    c = f'<circle cx="{x}" cy="{y}" r="{r}" fill="{CHIP}" stroke="{CHIPLINE}" stroke-width="1.5"/>' + look % INK
    if delay is not None:
        c += f'<g class="turn" style="animation-delay:{delay}s"><circle cx="{x}" cy="{y}" r="{r}" fill="{VIVID}"/>{look % "#fff"}</g>'
    return c


def page(x, y, w, h, lines, delay=0.0, hot=()):
    f = w * .24
    o = f'<path d="M{x} {y}H{x + w - f}L{x + w} {y + f}V{y + h}H{x}Z" fill="{CHIP}" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/><path d="M{x + w - f} {y}V{y + f}H{x + w}" fill="none" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/>'
    step = (h - f * .9) / (lines + .3)
    for i in range(lines):
        yy, ww = y + f * .95 + i * step, (w - 26) * (1, .8, .95, .6)[i % 4] * (.62 if i == 0 else 1)
        o += f'<path d="M{x + 13} {yy:.0f}H{x + 13 + ww:.0f}" stroke="{LINE}" stroke-width="5" stroke-linecap="round"/><path class="wr" style="animation-delay:{delay + i * .2:.1f}s" d="M{x + 13} {yy:.0f}H{x + 13 + ww:.0f}" pathLength="100" stroke="{ACCENT if i in hot else INK}" stroke-width="5" stroke-linecap="round"/>'
    return o


def bubble(x, y, w, h):
    return f'<path d="M{x + 12} {y}H{x + w - 12}Q{x + w} {y} {x + w} {y + 12}V{y + h - 12}Q{x + w} {y + h} {x + w - 12} {y + h}H{x + 36}L{x + 18} {y + h + 16}V{y + h}H{x + 12}Q{x} {y + h} {x} {y + h - 12}V{y + 12}Q{x} {y} {x + 12} {y}Z" fill="{CHIP}" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/>'


def web(x, y, k=1.0, hot=(1, 4)):
    pts = [(-62, -30), (-20, -48), (40, -42), (68, 2), (34, 44), (-24, 46), (-66, 20)]
    o = "".join(f'<path d="M{x} {y}L{x + a * k:.0f} {y + c * k:.0f}" stroke="{STEEL}" stroke-width="1.5" opacity=".6"/>' for a, c in pts)
    o += "".join(f'<path d="M{x + a * k:.0f} {y + c * k:.0f}L{x + e * k:.0f} {y + g * k:.0f}" stroke="{STEEL}" stroke-width="1.2" opacity=".4"/>' for (a, c), (e, g) in zip(pts, pts[1:]))
    for i, (a, c) in enumerate(pts):
        o += f'<circle cx="{x + a * k:.0f}" cy="{y + c * k:.0f}" r="7" fill="{STEEL}"/>'
        if i in hot:
            o += f'<g class="lit" style="animation-delay:{1.2 + i * .15:.2f}s"><path d="M{x} {y}L{x + a * k:.0f} {y + c * k:.0f}" stroke="{ACCENT}" stroke-width="3.5"/><circle cx="{x + a * k:.0f}" cy="{y + c * k:.0f}" r="10" fill="{ACCENT}"/></g>'
    return o + f'<circle cx="{x}" cy="{y}" r="12" fill="{INK}"/>'


def curves(x, y, w, h, delay=0.0, mark=True):
    o = f'<path d="M{x} {y}V{y + h}H{x + w}" fill="none" stroke="{STEEL}" stroke-width="2" stroke-linecap="round"/>'
    for i, (drop, c) in enumerate(((.25, INK), (.52, STEEL), (.85, ACCENT))):
        d = f"M{x} {y + 6}" + "".join(f"H{x + w * (k + 1) / 6:.0f}V{y + 6 + (h - 12) * drop * ((k + 1) / 6) ** .8:.0f}" for k in range(6))
        o += f'<path d="{d}" fill="none" stroke="{c}" stroke-width="3" opacity=".25"/><path class="wr" style="animation-delay:{delay + i * .25:.2f}s" d="{d}" pathLength="100" fill="none" stroke="{c}" stroke-width="3.2" stroke-linejoin="round"/>'
    if mark:
        o += f'<g class="lit" style="animation-delay:{delay + 1.2:.1f}s"><path d="M{x + w / 2} {y}V{y + h}" stroke="{INK}" stroke-width="2" stroke-dasharray="4 5"/><circle cx="{x + w / 2}" cy="{y + 6 + (h - 12) * .49:.0f}" r="7" fill="{INK}"/></g>'
    return o


def crowd(x, y, cols, rows, leave, gap=30, delay=0.0):
    o = ""
    for i in range(cols * rows):
        px, py = x + i % cols * gap, y + i // cols * gap * 1.18
        o += glyph("person", px, py, gap * .84, STEEL, 2.2)
        if i in leave:
            o += f'<g class="lit" style="animation-delay:{delay + leave.index(i) * .25:.2f}s">{glyph("person", px, py, gap * .84, ACCENT, 3.4)}</g>'
    return o


def noise_wave(x, y, w, n, seed):  # points thrown around, then settling into a wave
    rnd, o = random.Random(seed), ""
    for i in range(n):
        t = i / (n - 1)
        o += f'<circle class="calm" style="--x:{rnd.gauss(0, 16):.0f}px;--y:{rnd.gauss(0, 26):.0f}px" cx="{x + w * t:.0f}" cy="{y + math.sin(t * 12.6) * 26 * math.sin(t * math.pi):.0f}" r="3.4" fill="{ACCENT if i % 3 else INK}"/>'
    return o


def layers(x, y, specs, seed=4):
    rnd, o = random.Random(seed), ""
    for j, (dx, n, c, count) in enumerate(specs):
        for q in range(count):
            o += f'<g transform="matrix(.7 .28 0 1 {x + dx + q * 11} {y + j * 10 + q * 7})"><rect x="-4" y="-4" width="{n * c + 5}" height="{n * c + 5}" rx="5" fill="{SURFACE}" stroke="{STEEL}" stroke-opacity=".6"/>'
            o += "".join(f'<rect class="lit" style="animation-delay:{.8 + j * .7 + rnd.uniform(0, .4):.2f}s" x="{i % n * c}" y="{i // n * c}" width="{c - 3}" height="{c - 3}" rx="2.5" fill="{ACCENT}" fill-opacity="{rnd.uniform(.4, 1):.2f}"/>' for i in range(n * n) if rnd.random() < .55) + "</g>"
    return o


# --- stories on the cards, 620 x 150
STORY = .81


def told(names, art):
    return f'<g transform="scale({STORY})">{art}</g>' + "".join(text(round(x * STORY), 119, s, SMALL, SOFT, 600, 'text-anchor="middle"') for x, s in names)


def story_factflow():
    o = box(4, 14, 116, 92, 20) + bars(23, 60, (22, 44, 62, 34, 56, 30, 18)) + link("M124 60H218")
    for y in (20, 60, 100):
        o += link(f"M262 60C300 60 296 {y} 330 {y}", 1) + link(f"M376 {y}C420 {y} 420 60 462 60", 2.4)
    o += f'<circle cx="242" cy="60" r="22" fill="{INK}"/>' + glyph("agent", 229, 47, 26, SURFACE, 2.2)
    o += key("pen", 335, 2, 36, 1.7) + key("search", 335, 42, 36, 1.85) + key("mic", 335, 82, 36, 2)
    return told([(62, "Interview"), (306, "AI agents"), (530, "Checked article")], o + page(474, 6, 110, 108, 5, 3) + tick(588, 100, 23, 4.2))


def story_marketmind():
    o = key("bulb", 26, 24, 72, 0) + link("M104 60H196", .4) + f'<circle cx="222" cy="60" r="24" fill="{INK}"/>' + glyph("agent", 208, 46, 28, SURFACE, 2.2)
    for i, k in enumerate(("text", "image", "mic", "video")):
        x, y = 312 + i % 2 * 50, 13 + i // 2 * 50
        o += key(k, x, y, 44, 1.5 + i * .25)
    o += link("M250 60H304", 1.1) + link("M414 60H462", 2.8) + box(472, 6, 128, 108, 16)
    o += f'<path d="M488 96H584" stroke="{STEEL}" stroke-width="2" stroke-linecap="round"/><path class="wr" style="animation-delay:3.1s" d="M490 86C512 84 516 66 530 68S552 44 580 24" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="5" stroke-linecap="round"/>'
    return told([(62, "One idea"), (334, "Four formats"), (536, "Success predicted")], o + tick(582, 24, 16, 4))


def story_churn():
    o = crowd(2, 6, 4, 3, [], 31) + link("M132 60H200")
    pts = [(290, 12), (246, 56), (334, 56), (222, 100), (268, 100), (312, 100), (358, 100)]
    for a, c in ((0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)):
        o += f'<path d="M{pts[a][0]} {pts[a][1]}L{pts[c][0]} {pts[c][1]}" stroke="{STEEL}" stroke-width="2" opacity=".6"/>'
    o += f'<path class="wr" style="animation-delay:1.2s" d="M290 12L334 56L312 100" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="5" stroke-linejoin="round"/>'
    o += "".join(f'<circle cx="{x}" cy="{y}" r="11" fill="{INK if i == 0 else CHIP}" stroke="{STEEL}" stroke-width="2"/>' for i, (x, y) in enumerate(pts))
    o += "".join(f'<circle class="lit" style="animation-delay:{1.5 + i * .4}s" cx="{x}" cy="{y}" r="11" fill="{ACCENT}"/>' for i, (x, y) in enumerate((pts[2], pts[5])))
    return told([(62, "Customers"), (290, "Prediction model"), (528, "Who and when")], o + link("M382 60H444", 2.4) + curves(462, 8, 136, 102, 3))


def story_emotion():
    rnd = random.Random(8)
    o = box(0, 10, 132, 100, 20) + "".join(f'<rect class="wv" style="animation-delay:{-rnd.uniform(0, 1.4):.2f}s;animation-duration:{rnd.uniform(.25, .5):.2f}s" x="{14 + i * 7}" y="{60 - h / 2:.0f}" width="4" height="{h:.0f}" rx="2" fill="{STEEL}"/>' for i, h in enumerate(rnd.uniform(12, 70) for _ in range(15)))
    o += link("M138 60H190") + noise_wave(206, 60, 176, 44, 3) + link("M398 60H446", 2.6)
    return told([(66, "Unclear voice"), (294, "Diffusion model"), (530, "Clear emotion")], o + box(456, 10, 150, 100, 20) + face(498, 60, 26, 1, 3) + bars(538, 60, (24, 46, 60, 40, 20)))


def story_medical():
    o = page(34, 2, 80, 100, 4) + page(18, 12, 80, 100, 5, .3, (1, 3)) + link("M122 60H200", .8) + web(290, 58, 1.0) + link("M372 60H440", 2.4)
    o += bubble(456, 4, 146, 92) + f'<rect x="470" y="18" width="50" height="64" rx="8" fill="{VIVID}"/><circle cx="499" cy="32" r="5" fill="#fff"/><path d="M477 44L496 44L508 58M496 44L489 60L500 74M489 60L478 72" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    o += "".join(f'<path class="wr" style="animation-delay:{3 + i * .25}s" d="M534 {30 + i * 19}H{534 + w}" pathLength="100" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>' for i, w in enumerate((52, 40, 48)))
    return told([(66, "Medical PDFs"), (290, "Linked knowledge"), (530, "Answer with images")], o)


def story_xray():
    o = ribs(14, 4) + f'<path class="scan" d="M4 8H124" stroke="{ACCENT}" stroke-width="3"/>' + link("M130 60H196") + layers(206, 18, ((0, 5, 13, 4), (94, 4, 12, 4), (174, 3, 11, 5)))
    return told([(64, "X-ray"), (322, "Neural network"), (568, "Sign found")], o + link("M452 60H500", 2.6) + ribs(518, 4) + target(596, 72, 3.4))


# --- small scenes in the drawers, 240 x 116
def s_fake():
    return page(30, 8, 78, 98, 4, 0, (0,)) + page(134, 8, 78, 98, 4, .4) + tick(108, 94, 19, 1.4, True) + tick(212, 94, 19, 2)


def s_journalists():
    o = "".join(face(38 + i * 55, 72, 24, .6 if i % 2 else .1, i * 1.5) for i in range(4))
    for i in range(4):
        x = 38 + i * 55
        o += f'<g class="turn" style="animation-delay:{i * 1.5}s"><path d="M{x - 18} 6H{x + 18}V32H{x + 5}L{x} 41L{x - 5} 32H{x - 18}Z" fill="{INK}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>' + text(x, 27, "?", BODY, SURFACE, 800, 'text-anchor="middle"') + "</g>"
    return o


def s_reasons():
    o, x, y = "", 14, 14
    for i, (w, k) in enumerate(((52, .1), (76, 1), (58, .15), (38, .1), (92, .65), (52, .1), (68, .2), (46, .9), (62, .1))):
        if x + w > 230:
            x, y = 14, y + 34
        o += f'<rect x="{x}" y="{y}" width="{w}" height="24" rx="7" fill="{LINE}"/>' + (f'<rect class="lit" style="animation-delay:{i * .22:.2f}s" x="{x}" y="{y}" width="{w}" height="24" rx="7" fill="{ACCENT}" fill-opacity="{k}"/>' if k > .3 else "")
        x += w + 9
    return o


def s_number(big, small):
    return lambda: text(120, 66, big, NUMBER, INK, 800, 'text-anchor="middle" letter-spacing="-2"') + text(120, 104, small, round(TINY / .72), ACCENT, 600, 'text-anchor="middle"')


def s_formats():
    o = f'<circle cx="120" cy="58" r="21" fill="{INK}"/>' + glyph("bulb", 107, 45, 26, SURFACE, 2.2)
    for i, (k, x, y) in enumerate((("text", 16, 4), ("image", 184, 4), ("mic", 16, 72), ("video", 184, 72))):
        o = link(f"M120 58L{x + 20} {y + 20}", i * .3) + o + key(k, x, y, 40, .8 + i * .3)
    return o


def s_success():
    o = f'<path d="M50 98A70 70 0 0 1 190 98" fill="none" stroke="{LINE}" stroke-width="16" stroke-linecap="round"/><path class="wr" d="M50 98A70 70 0 0 1 176 56" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="16" stroke-linecap="round"/>'
    return o + f'<path d="M120 98L160 62" stroke="{INK}" stroke-width="6" stroke-linecap="round"/><circle cx="120" cy="98" r="10" fill="{INK}"/>'


def s_mood():
    return face(44, 46, 28, -1, 0) + face(120, 46, 28, 0, 1.6) + face(196, 46, 28, 1, 3.2) + f'<path d="M20 98H220" stroke="{LINE}" stroke-width="8" stroke-linecap="round"/><path class="grow" d="M20 98H196" stroke="{ACCENT}" stroke-width="8" stroke-linecap="round"/><circle cx="196" cy="98" r="9" fill="{INK}"/>'


def s_match():
    o = ""
    for i in range(3):
        x = 22 + i * 70
        o += box(x, 14, 58, 86, 12) + f'<path d="M{x + 12} 72H{x + 46}M{x + 12} 85H{x + 34}" stroke="{STEEL}" stroke-width="5" stroke-linecap="round"/><rect x="{x + 11}" y="25" width="36" height="32" rx="7" fill="{LINE}"/>'
    return o + f'<g class="lit" style="animation-delay:1s"><rect x="92" y="14" width="58" height="86" rx="12" fill="none" stroke="{ACCENT}" stroke-width="4"/><rect x="103" y="25" width="36" height="32" rx="7" fill="{ACCENT}"/></g>' + tick(150, 18, 15, 1.4)


def s_leavers():
    return crowd(16, 4, 7, 3, [3, 8, 12, 19], 31, .3)


def s_when():
    return curves(28, 6, 186, 102)


def s_why(widths=(180, 128, 92, 54)):
    return "".join(f'<rect x="{20}" y="{8 + i * 27}" width="200" height="17" rx="8" fill="{LINE}"/><rect class="grow" style="animation-delay:{i * .2:.1f}s" x="20" y="{8 + i * 27}" width="{w}" height="17" rx="8" fill="{ACCENT if i == 0 else STEEL}"/>' for i, w in enumerate(widths))


def s_race():
    o = "".join(f'<path d="M24 {14 + i * 22}H204" stroke="{LINE}" stroke-width="3" stroke-dasharray="3 7" stroke-linecap="round"/><g class="grow" style="animation-delay:{i * .1:.1f}s"><path d="M24 {14 + i * 22}H{w}" stroke="{c}" stroke-width="10" stroke-linecap="round"/></g>' for i, (w, c) in enumerate(((104, STEEL), (142, STEEL), (196, ACCENT), (164, STEEL), (178, INK))))
    return o + f'<path d="M218 4V112" stroke="{INK}" stroke-width="4" stroke-dasharray="7 6"/>'


def s_feelings():
    return "".join(face(44 + i * 76, 34, 25, m, i * 1.6) for i, m in enumerate((1, -1, .1))) + bars(24, 90, (12, 26, 38, 22, 34, 18, 40, 26, 14, 30, 38, 20, 32, 16, 26, 12), 12.6)


def s_noise():
    return noise_wave(22, 58, 196, 46, 5)


def s_paper():
    return page(20, 8, 74, 98, 5, 0) + link("M104 58H140", 1.3) + box(148, 14, 76, 86) + f'<path class="wr" style="animation-delay:1.8s" d="M176 40L160 57L176 74M196 40L212 57L196 74" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'


def s_voices():
    return "".join(box(x, 8, 100, 98, 18) + glyph("mic", x + 34, 18, 32, INK) + bars(x + 18, 80, h, 11, 5) + "" for x, h in ((12, (12, 24, 34, 20, 30, 14)), (128, (20, 32, 16, 34, 22, 12))))


def s_pdfs():
    return page(26, 8, 60, 82, 3, 0, (1,)) + page(92, 16, 60, 82, 3, .3) + page(158, 8, 60, 82, 3, .6, (2,)) + f'<g class="sway"><circle cx="118" cy="62" r="25" fill="{ACCENT}" fill-opacity=".22" stroke="{INK}" stroke-width="4"/><path d="M136 80L154 100" stroke="{INK}" stroke-width="7" stroke-linecap="round"/></g>'


def s_graph():
    return web(120, 58, 1.05, (0, 2, 4))


def s_answer():
    o = bubble(40, 2, 160, 88) + f'<rect x="54" y="16" width="58" height="60" rx="8" fill="{VIVID}"/>' + glyph("image", 65, 28, 36)
    return o + "".join(f'<path class="wr" style="animation-delay:{.6 + i * .25}s" d="M126 {28 + i * 18}H{126 + w}" pathLength="100" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>' for i, w in enumerate((56, 44, 52)))


def s_modes():
    return box(14, 10, 98, 94) + "".join(f'<path d="M30 {34 + i * 16}H{30 + w}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>' for i, w in enumerate((64, 50, 60, 34))) + box(128, 10, 98, 94) + glyph("image", 143, 18, 38, ACCENT) + "".join(f'<path d="M144 {70 + i * 16}H{144 + w}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>' for i, w in enumerate((64, 42))) + f'<rect class="turn" x="14" y="10" width="98" height="94" rx="14" fill="none" stroke="{ACCENT}" stroke-width="4"/><rect class="turn" style="animation-delay:2.4s" x="128" y="10" width="98" height="94" rx="14" fill="none" stroke="{ACCENT}" stroke-width="4"/>'


def s_pneumonia():
    return ribs(70, 2) + target(148, 70, .4)


def s_more():
    return ribs(6, 20, .62) + link("M80 56H104") + "".join(f'<g class="lit" style="animation-delay:{.8 + i * .3}s">{ribs(x, y, .4, t)}</g>' for i, (x, y, t) in enumerate(((118, 6, "rotate(9 50 56)"), (180, 6, "rotate(-9 50 56)"), (118, 62, "skewX(-8)"), (180, 62, "rotate(5 50 56)"))))


def s_transfer():
    o = ""
    for x, d in ((8, 0), (150, 2)):
        cols = [[(x + c * 36, 58 + (k - (n - 1) / 2) * 32) for k in range(n)] for c, n in enumerate((2, 3, 2))]
        o += "".join(f'<path d="M{a[0] + 6} {a[1]}L{e[0] + 6} {e[1]}" stroke="{STEEL}" stroke-width="1.3" opacity=".6"/>' for p, q in zip(cols, cols[1:]) for a in p for e in q)
        o += "".join(f'<circle cx="{a + 6}" cy="{c}" r="9" fill="{LINE}"/><circle class="lit" style="animation-delay:{d + i * .3:.1f}s" cx="{a + 6}" cy="{c}" r="9" fill="{ACCENT}"/>' for i, col in enumerate(cols) for a, c in col)
    return o + link("M100 58H142", 1.2)


def s_score():
    return "".join(f'<rect x="{62 + i % 2 * 60}" y="{2 + i // 2 * 57}" width="55" height="52" rx="12" fill="{LINE}"/>' + (f'<rect class="lit" style="animation-delay:{i * .25:.2f}s" x="{62 + i % 2 * 60}" y="{2 + i // 2 * 57}" width="55" height="52" rx="12" fill="{VIVID}"/><path d="M{78 + i % 2 * 60} {28 + i // 2 * 57}l8 9l15 -18" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>' if i in (0, 3) else f'<path d="M{82 + i % 2 * 60} {20 + i // 2 * 57}l15 15m0 -15l-15 15" stroke="{STEEL}" stroke-width="4" stroke-linecap="round"/>') for i in range(4))


# name, title, kind and year, story, scenes (drawing, hook, detail), tools, techniques, repository
PROJECTS = [
    ("factflow", "FactFlow", "AI press assistant, 2025", story_factflow,
     [(s_fake, "Catches fake news", "with a checking agent"), (s_journalists, "4 AI journalists", "ask, listen, then score"), (s_reasons, "Shows its reasons", "the words that mattered"), (s_number("784", "real interviews"), "Trained on real talk", "from 463k dialogues")],
     [("LangGraph", "langgraph"), ("LangChain", "langchain"), ("GPT-4o-mini", ""), ("Mistral-7B", "mistral"), ("BERT", ""), ("FAISS", "meta"), ("Flask", "flask"), ("W&B", "wandb")],
     ["Multi-agent system", "Tool calling", "QLoRA fine-tuning", "Explainable AI (SHAP)"], "https://github.com/adambht/Agentic-News-Bot"),
    ("marketmind", "MarketMind", "AI marketing platform, 2025", story_marketmind,
     [(s_formats, "One idea, 4 formats", "text, image, audio, video"), (s_success, "Predicts success", "before you post"), (s_mood, "Reads the mood", "with sentiment analysis"), (s_match, "Picks what fits", "with recommendations")],
     [("Python", "python"), ("LLMs", "")],
     ["Generative AI", "QLoRA fine-tuning", "NLP", "Computer vision", "Recommender systems", "Cloud deployment"], "https://github.com/adambht/MarketMind_deepThinkers"),
    ("churn", "Telecom churn", "Customer prediction, 2024", story_churn,
     [(s_leavers, "Who will leave", "spotted one by one"), (s_when, "When they leave", "with survival analysis"), (s_why, "Why they leave", "with explainable AI"), (s_race, "Models in a race", "5 types compared")],
     [("Python", "python"), ("scikit-learn", "scikit"), ("XGBoost", ""), ("SMOTE", "")],
     ["Survival analysis", "Explainable AI", "PCA", "Class balancing", "Cross-validation"], None),
    ("emotion", "Speech emotion", "Voice and diffusion, 2025", story_emotion,
     [(s_feelings, "Hears feelings", "not only words"), (s_noise, "Noise becomes voice", "step by step"), (s_paper, "From paper to code", "2024 research, rebuilt"), (s_voices, "2 voice libraries", "EmoDB and RAVDESS")],
     [("PyTorch", "pytorch"), ("EmoDB", ""), ("RAVDESS", "")], ["Diffusion models", "Variational autoencoders", "Speech processing"], None),
    ("medical", "Sports medicine chatbot", "Medical assistant, 2025", story_medical,
     [(s_pdfs, "Reads the experts", "sports medicine PDFs"), (s_graph, "Connects the facts", "in a knowledge graph"), (s_answer, "Shows, not just tells", "answers with images"), (s_modes, "2 ways to answer", "text only, or with pictures")],
     [("LangChain", "langchain")], ["RAG", "Graph-RAG", "Multimodal answers", "PDF parsing", "Image extraction"], None),
    ("xray", "Chest X-ray detection", "Medical imaging, 2024", story_xray,
     [(s_pneumonia, "Spots pneumonia", "and other signs"), (s_more, "1 image, many views", "with data augmentation"), (s_transfer, "Starts experienced", "with transfer learning"), (s_score, "Measured results", "with a full evaluation")],
     [("TensorFlow", "tensorflow"), ("Keras", "keras")], ["CNN", "Transfer learning", "Data augmentation", "Image processing"], None),
]


def project(p):
    name, kind, story = p[1:4]
    return panel(1150, 156, f"{name}. {kind}. " + ", ".join(hook for _, hook, _ in p[4]) + ".",
                 text(40, 73, name, TITLE, INK, 700, 'letter-spacing="-.4"') + text(40, 107, kind, SMALL, ACCENT, 600) + f'<g transform="translate(594 18)">{story()}</g>', "", MOTION)


def project_more(p):
    scenes, tools, methods, repo = p[4:8]
    left, right, gap = 58, 1092, 14
    w, out = (right - left - gap * 3) / 4, ""
    for i, (scene, hook, detail) in enumerate(scenes):
        x = left + i * (w + gap)
        out += (f'<g class="up" style="animation-delay:{.2 + i * .1:.1f}s"><rect x="{x:.0f}" y="30" width="{w:.0f}" height="176" rx="16" fill="{BG}" stroke="{CHIPLINE}" stroke-width="1.5"/><g transform="translate({x + w / 2 - 120 * .72:.1f} 46) scale(.72)">{scene()}</g>'
                + text(round(x + w / 2), 160, hook, SMALL, INK, 700, 'text-anchor="middle" letter-spacing="-.2"') + text(round(x + w / 2), 185, detail, TINY, SOFT, 400, 'text-anchor="middle"') + "</g>")
    chips, h = chip_rows(226, tools, methods, repo)
    label = " ".join(f"{hook}, {detail}." for _, hook, detail in scenes) + " Tools: " + ", ".join(n for n, _ in tools) + ". Techniques: " + ", ".join(methods) + "."
    return drawer(h, label, out, chips, MOTION)


# ---------- skills as tickets ----------
ICONS = json.loads((Path(__file__).resolve().parent / "icons.json").read_text(encoding="utf-8"))
GLYPHS |= {
    "data": "M4 6C4 4.300 7.600 3 12 3S20 4.300 20 6S16.400 9 12 9S4 7.700 4 6ZM4 6V18C4 19.700 7.600 21 12 21S20 19.700 20 18V6M4 12C4 13.700 7.600 15 12 15S20 13.700 20 12",
    "code": "M8 6L2.500 12L8 18M16 6L21.500 12L16 18M13.500 4L10.500 20",
    "layers": "M12 3L21 8L12 13L3 8ZM3 12L12 17L21 12M3 16L12 21L21 16",
}
SKILLS = [  # most worked on first
    ("Agents", "agent", [("LangGraph", "langgraph"), ("LangChain", "langchain"), ("Azure OpenAI", "azure"), ("Multi-agent systems", ""), ("Supervisor", ""), ("ReAct", ""), ("Tool calling", ""), ("Human-in-the-loop", ""), ("Prompt engineering", ""), ("JSON", "")]),
    ("RAG", "search", [("RAG", ""), ("GraphRAG", ""), ("Hybrid retrieval", ""), ("Embeddings", ""), ("Neo4j", "neo4j"), ("Azure AI Search", "azure"), ("FAISS", "meta")]),
    ("Fine-tuning", "sliders", [("Hugging Face", "hf"), ("PEFT", ""), ("TRL", ""), ("LoRA, QLoRA", ""), ("SFT", ""), ("RL", ""), ("ORPO", ""), ("Small language models", ""), ("Phi-4-mini", ""), ("Mistral-7B", "mistral"), ("Ministral-8B", "mistral")]),
    ("Evaluation", "check", [("Explainable AI", ""), ("SHAP", ""), ("Attention analysis", ""), ("LLM-as-a-judge", ""), ("Benchmarking", "")]),
    ("MLOps", "cloud", [("MLflow", "mlflow"), ("Model registry", ""), ("Serving endpoints", ""), ("Langfuse", ""), ("Weights & Biases", "wandb"), ("Docker", "docker"), ("Git", "git")]),
    ("Databricks", "layers", [("Spark", "spark"), ("GPU clusters", ""), ("SQL warehouse", ""), ("Jobs", ""), ("Dashboards", "")]),
    ("Machine and deep learning", "graph", [("PyTorch", "pytorch"), ("TensorFlow", "tensorflow"), ("Keras", "keras"), ("scikit-learn", "scikit"), ("XGBoost", ""), ("OpenCV", "opencv"), ("Data analysis", ""), ("Pandas", "pandas"), ("NumPy", "numpy"), ("Matplotlib", "")]),
    ("NLP / NLU", "chat", [("NLP", ""), ("NLU", ""), ("Rasa", ""), ("BERT", "")]),
    ("Data", "data", [("SQL", ""), ("MySQL", "mysql"), ("MongoDB", "mongodb"), ("Redis", "redis"), ("Oracle", ""), ("Hadoop", "hadoop"), ("Hive", "hive")]),
    ("Code", "code", [("Python", "python"), ("TypeScript", "typescript"), ("JavaScript", "js"), ("Java", "java"), ("C++", "cpp"), ("FastAPI", "fastapi"), ("Flask", "flask"), ("REST APIs", ""), ("Claude Code", ""), ("OpenAI Codex", ""), ("Gemini", "")]),
]


def icon(key, x, y, size, color):
    bx, by, bw, bh = map(float, ICONS[key]["box"].split())
    k = size / max(bw, bh)
    return f'<path transform="translate({x + (size - bw * k) / 2:.1f} {y + (size - bh * k) / 2:.1f}) scale({k:.4f}) translate({-bx} {-by})" d="{ICONS[key]["d"]}" fill="{color}"/>'


# one small scene per field, 240 x 116
def f_agents():
    o = f'<circle cx="120" cy="58" r="24" fill="{INK}"/>' + glyph("agent", 105, 43, 30, SURFACE, 2.2)
    for i, (k, x, y) in enumerate((("search", 14, 4), ("data", 186, 4), ("chat", 14, 72), ("code", 186, 72))):
        o = link(f"M120 58L{x + 20} {y + 20}", i * .5) + o + key(k, x, y, 40, .8 + i * .5)
    return o


def f_tune():
    o = ""
    for i, (d, x) in enumerate(((0, 150), (-1.1, 92), (-2, 176))):
        y = 22 + i * 36
        o += f'<path d="M24 {y}H216" stroke="{LINE}" stroke-width="9" stroke-linecap="round"/><path d="M24 {y}H{x}" stroke="{ACCENT}" stroke-width="9" stroke-linecap="round"/><g class="sway" style="animation-delay:{d}s"><circle cx="{x}" cy="{y}" r="13" fill="{INK}"/></g>'
    return o


def f_ops():
    d = "M120 58C146 18 212 14 212 58S146 98 120 58S28 18 28 58S94 98 120 58Z"
    o = f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="16"/><path d="{d}" fill="none" stroke="{STEEL}" stroke-width="2" opacity=".6"/>'
    o += f'<circle r="11" fill="{ACCENT}"><animateMotion dur="5s" repeatCount="indefinite" path="{d}"/></circle>'
    return o + glyph("code", 58, 44, 28, INK) + glyph("cloud", 154, 44, 28, INK)


def f_bricks():
    o = ""
    for i in range(3):
        y = 78 - i * 26
        d = f"M120 {y - 30}L196 {y}L120 {y + 30}L44 {y}Z"
        o += f'<path d="{d}" fill="{CHIP}" stroke="{STEEL}" stroke-width="2" stroke-linejoin="round"/><path class="lit" style="animation-delay:{i * .6}s" d="{d}" fill="{(VIVID, ACCENT, INK)[i]}" stroke="{SURFACE}" stroke-width="2.5" stroke-linejoin="round"/>'
    return o


def f_net():
    cols = [[(34 + c * 57, 58 + (k - (n - 1) / 2) * 33) for k in range(n)] for c, n in enumerate((2, 3, 3, 1))]
    o = "".join(f'<path d="M{p[0]} {p[1]}L{q[0]} {q[1]}" stroke="{STEEL}" stroke-width="1.4" opacity=".6"/>' for u, v in zip(cols, cols[1:]) for p in u for q in v)
    return o + "".join(f'<circle cx="{x}" cy="{y}" r="11" fill="{CHIP}" stroke="{STEEL}" stroke-width="2"/><circle class="lit" style="animation-delay:{c * .5}s" cx="{x}" cy="{y}" r="11" fill="{ACCENT if c < 3 else INK}"/>' for c, col in enumerate(cols) for x, y in col)


def f_data():
    o = f'<path d="M30 24V92C30 116 104 116 104 92V24" fill="{CHIP}" stroke="{INK}" stroke-width="2.4"/><ellipse cx="67" cy="24" rx="37" ry="13" fill="{VIVID}" stroke="{INK}" stroke-width="2.4"/><path d="M30 47C30 65 104 65 104 47M30 70C30 88 104 88 104 70" fill="none" stroke="{INK}" stroke-width="2.4"/>'
    return o + link("M110 58H140", .3) + "".join(f'<rect x="{148 + c * 27}" y="{10 + r * 25}" width="22" height="19" rx="5" fill="{LINE}"/><rect class="lit" style="animation-delay:{1 + r * .3 + c * .1:.1f}s" x="{148 + c * 27}" y="{10 + r * 25}" width="22" height="19" rx="5" fill="{ACCENT if c == 0 else STEEL}"/>' for r in range(4) for c in range(3))


def f_code():
    o = box(26, 6, 188, 104, 14) + f'<path d="M26 30H214" stroke="{CHIPLINE}" stroke-width="1.5"/>' + "".join(f'<circle cx="{42 + i * 14}" cy="18" r="4" fill="{(ACCENT, STEEL, INK)[i]}"/>' for i in range(3))
    for i, (x, w, c) in enumerate(((42, 60, ACCENT), (58, 96, INK), (58, 70, STEEL), (42, 40, ACCENT))):
        o += f'<path class="wr" style="animation-delay:{i * .5}s" d="M{x} {46 + i * 16}H{x + w}" pathLength="100" stroke="{c}" stroke-width="6" stroke-linecap="round"/>'
    return o


FIELD_SCENES = {
    "Agents": (f_agents, "AI that plans, uses tools and acts"), "RAG": (s_pdfs, "Answers found in real documents"),
    "Fine-tuning": (f_tune, "Models trained for one precise job"), "Evaluation": (s_score, "Results measured and explained"),
    "MLOps": (f_ops, "Models shipped, then watched"), "Databricks": (f_bricks, "Data and training at scale"),
    "Machine and deep learning": (f_net, "From classic models to neural networks"), "NLP / NLU": (s_reasons, "Machines that understand language"),
    "Data": (f_data, "Stored, queried and processed"), "Code": (f_code, "What everything is built with"),
}


def field_name(title):
    return "ML and deep learning" if title.startswith("Machine") else title


def pills(items, left, right, y, size):
    font, x, o, h = ImageFont.truetype("seguisb.ttf", size), left, "", round(size * 1.9)
    for name, logo in items:
        w = size * 1.3 + font.getlength(name) * 1.03 + (size + 7 if logo else 0)
        if x + w > right:
            x, y = left, y + h + round(size * .45)
        o += f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{h}" rx="{h / 2:.0f}" fill="{CHIP}" stroke="{CHIPLINE}" stroke-width="1.5"/>' + (icon(logo, x + size * .65, y + (h - size) / 2, size, INK) if logo else "")
        o += text(round(x + size * .65 + (size + 7 if logo else 0)), round(y + h / 2 + size * .35), name, size, INK, 600)
        x += w + size * .4
    return o, y + h


SHOW_W, SHOW_H, EACH, ROW = 1200, 412, 4, 36  # ROW: height of one line of the menu


def show_parts():
    """The menu and one group per field, shared by the picture and the live page."""
    menu, stages = f'<path d="M322 28V{SHOW_H - 28}" stroke="{LINE}" stroke-width="1.5"/><g class="bar"><rect x="22" y="26" width="282" height="34" rx="10" fill="{HOT}"/></g>', []
    for i, (title, glyph_name, items) in enumerate(SKILLS):
        scene, line = FIELD_SCENES[title]
        menu += glyph(glyph_name, 36, 33 + i * ROW, 20, INK) + text(68, 50 + i * ROW, field_name(title), SMALL, INK, 600)
        stages.append(f'<g transform="translate(944 36) scale(.95)">{scene()}</g>' + text(362, 88, field_name(title), SECTION, INK, 700, 'letter-spacing="-.8"') + text(362, 126, line, BODY, ACCENT, 600) + pills(items, 362, 1172, 196, SMALL)[0])
    return menu, stages


def skills():
    """The show: every field in turn, by itself."""
    n, (menu, stages) = len(SKILLS), show_parts()
    stops = "".join(f"{i * 100 / n:.2f}%,{(i + .9) * 100 / n:.2f}%{{transform:translateY({i * ROW}px)}}" for i in range(n)) + "100%{transform:none}"
    out = menu + "".join(f'<g class="show{" first" if not i else ""}" style="animation-delay:{i * EACH}s">{g}</g>' for i, g in enumerate(stages))
    out += text(SHOW_W - 30, SHOW_H - 26, "Click to explore", SMALL, SOFT, 600, 'text-anchor="end"')
    css = MOTION + (f".bar{{animation:bar {n * EACH}s cubic-bezier(.6,0,.2,1) infinite}}@keyframes bar{{{stops}}}.show{{opacity:0;animation:show {n * EACH}s ease infinite backwards}}.first{{opacity:1}}"
                    f"@keyframes show{{0%{{opacity:0;transform:translateY(12px)}}1%,{94 / n:.2f}%{{opacity:1;transform:none}}{100 / n:.2f}%,100%{{opacity:0;transform:none}}}}")
    label = "Skills. " + " ".join(f"{title}: " + ", ".join(a for a, _ in items) + "." for title, _, items in SKILLS)
    return panel(SHOW_W, SHOW_H, label, out, "", css)


def skills_page():
    """The same show as a small web page: it plays by itself, and every field can be clicked."""
    use({k: f"var(--{k})" for k in THEMES["dark"]})
    dark, light = (";".join(f"--{k}:{v}" for k, v in THEMES[t].items()) for t in ("dark", "light"))
    menu, stages = show_parts()
    out = menu + "".join(f'<g class="stage">{g}</g>' for g in stages)
    out += "".join(f'<rect class="hit" data-i="{i}" role="button" tabindex="0" aria-label="{escape(f[0])}" x="22" y="{26 + i * ROW}" width="282" height="34" rx="10"/>' for i, f in enumerate(SKILLS))
    css = MOTION + (".bar{transition:transform .35s cubic-bezier(.6,0,.2,1)}.stage{opacity:0;visibility:hidden;transform:translateY(12px)}.stage.on{opacity:1;visibility:visible;transform:none;transition:opacity .35s,transform .35s}"
                    ".hit{fill:var(--INK);fill-opacity:0;cursor:pointer;outline:none}.hit:hover{fill-opacity:.07}.hit:focus-visible{stroke:var(--INK);stroke-width:2}")
    svg = panel(SHOW_W, SHOW_H, "Skills", out, "", css).replace('role="img"', 'role="group"')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Adam Ben Hadj Tahar, skills</title>
<style>:root{{color-scheme:dark light;{dark}}}@media (prefers-color-scheme:light){{:root{{{light}}}}}body{{margin:0;min-height:100vh;display:grid;place-content:center;background:{BG};color:{INK};font-family:{FONT}}}main{{width:min(1200px,94vw)}}h1{{font-size:40px;margin:0 0 20px}}svg{{width:100%;display:block}}a{{display:inline-block;margin-top:20px;color:{ACCENT};text-decoration:none;font-weight:600}}a:hover{{text-decoration:underline}}</style></head>
<body><main><h1>Skills</h1>{svg}<a href="https://github.com/adambht">Back to my GitHub profile</a></main>
<script>
const stages = document.querySelectorAll(".stage"), hits = document.querySelectorAll(".hit"), bar = document.querySelector(".bar");
let now = 0, timer;
function show(i, wait) {{
  now = i;
  stages.forEach((s, k) => s.classList.toggle("on", k === i));
  hits.forEach((h, k) => h.setAttribute("aria-pressed", k === i));
  bar.style.transform = `translateY(${{i * {ROW}}}px)`;
  clearTimeout(timer);
  timer = setTimeout(() => show((now + 1) % stages.length, {EACH * 1000}), wait);
}}
hits.forEach((h, i) => {{
  h.onclick = () => show(i, 12000); // a chosen field stays longer, then the show goes on
  h.onkeydown = (e) => {{ if (e.key === "Enter" || e.key === " ") {{ e.preventDefault(); show(i, 12000); }} }};
}});
show(0, {EACH * 1000});
</script></body></html>
'''


MORE = [
    ("AI and data", "graph", ["Anaconda", "Google Colab", "Power BI", "NVIDIA"]),
    ("Code and web", "code", ["C", "C#", ".NET", "PHP", "Symfony", "R", "HTML5", "CSS3", "JavaFX", "Qt", "Streamlit", "Firebase", "Apache", "Yarn", "Bash", "PowerShell", "Windows Terminal", "GitHub"]),
    ("Design and other", "pen", ["Photoshop", "Illustrator", "Premiere Pro", "After Effects", "Blender", "Figma", "Canva", "Arduino", "Cisco", "Twilio", "Trello", "Tampermonkey"]),
]


def more_tools():
    names = [n for _, _, items in MORE for n in items]
    out = f'<rect x="22" y="23" width="38" height="38" rx="11" fill="{VIVID}"/>' + glyph("tools", 31, 32, 20) + text(76, 52, "More tools I have used", TITLE, INK, 700, 'letter-spacing="-.4"')
    return panel(1150, 84, "More tools I have used", out + text(1122, 49, f"{len(names)} tools", SMALL, ACCENT, 600, 'text-anchor="end"'))


def more_tools_open():
    out, y = "", 34
    for i, (title, glyph_name, items) in enumerate(MORE):
        chips, end = pills([(n, "") for n in items], 262, 1092, y, TINY)
        out += f'<g class="up" style="animation-delay:{.15 + i * .12:.2f}s">' + glyph(glyph_name, 58, y + 7, 20, ACCENT) + text(88, y + 23, title, TINY, INK, 700) + chips + "</g>"
        y = end + 24
        if i < len(MORE) - 1:
            out += f'<path d="M58 {y - 6}H1092" stroke="{LINE}" stroke-width="1.5"/>'
            y += 14
    return drawer(y + 4, " ".join(f"{t}: " + ", ".join(items) + "." for t, _, items in MORE), out, "")


# ---------- activity: a wall of statistics ----------
WALL_CSS = MOTION + (".rl{animation:rl 12s cubic-bezier(.2,.8,.2,1) infinite}@keyframes rl{0%{transform:translateY(0)}16%,100%{transform:translateY(var(--d))}}"
  ".rise{transform-box:fill-box;transform-origin:bottom;animation:rise 12s cubic-bezier(.2,.8,.2,1) infinite backwards}@keyframes rise{0%{transform:scaleY(0)}10%,97%{transform:none}100%{transform:scaleY(0)}}"
  ".pop{transform-box:fill-box;transform-origin:center;animation:pop 12s ease infinite backwards}@keyframes pop{0%{opacity:0;transform:scale(.2)}4%,97%{opacity:1;transform:none}100%{opacity:0}}"
  ".draw{stroke-dasharray:1000 1000;animation:draw 12s ease infinite backwards}@keyframes draw{0%{stroke-dashoffset:1000}26%,97%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}}"
  ".area{animation:area 12s ease infinite backwards}@keyframes area{0%,14%{opacity:0}30%,97%{opacity:1}100%{opacity:0}}"
  ".o{transform-box:fill-box;transform-origin:center;animation:o 2.4s ease-in-out infinite}@keyframes o{50%{transform:scale(1.5)}}")
STAR = "M12 2.500L14.900 8.600L21.500 9.500L16.700 14.100L17.900 20.700L12 17.500L6.100 20.700L7.300 14.100L2.500 9.500L9.100 8.600Z"


def roll(x, y, n, size, fill=None):
    """A number whose digits roll into place."""
    font, o = ImageFont.truetype("segoeuib.ttf", size), ""
    dw, lh = font.getlength("0"), round(size * 1.2)
    for c in f"{n:,}":
        if c == ",":
            o += text(round(x, 1), y, c, size, fill, 700)
            x += font.getlength(",")
            continue
        k = int(c)
        o += f'<svg x="{x - 2:.1f}" y="{y - size:.0f}" width="{dw + 4:.1f}" height="{lh}"><g class="rl" style="--d:{-k * lh}px;transform:translateY({-k * lh}px)">' + "".join(text(round(dw / 2 + 2, 1), size + i * lh, str(i), size, fill, 700, 'text-anchor="middle"') for i in range(k + 1)) + "</g></svg>"
        x += dw
    return o


def activity(s):
    """A wall of statistics, each one with its own small animation."""
    def tile(x, y, w, h, body):
        return f'<g transform="translate({x} {y})"><rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="20" fill="url(#bg)" stroke="{LINE}" stroke-width="1.5"/>{body}</g>'

    # contributions since the first one
    total, values = s["total"], [0] + [v for _, v in s["months"]]
    pts = [(30 + 520 * i / (len(values) - 1), 248 - v / total * 128) for i, v in enumerate(values)]
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    body = roll(28, 74, total, NUMBER) + text(184, 72, "contributions", BODY, SOFT, 600) + text(562, 46, f'Updated {s["today"].day} {s["today"]:%b %Y}', SMALL, SOFT, 400, 'text-anchor="end"') + text(562, 70, "public and private", SMALL, SOFT, 400, 'text-anchor="end"')
    body += f'<path class="area" d="{d}V248H30Z" fill="url(#up)"/><path class="draw" d="{d}" pathLength="1000" fill="none" stroke="{ACCENT}" stroke-width="4" stroke-linejoin="round"/><circle class="o" cx="{pts[-1][0]:.0f}" cy="{pts[-1][1]:.0f}" r="7" fill="{INK}"/>'
    for i, (month, _) in enumerate(s["months"]):
        if i == 0 or month.endswith("-01"):
            body += text(round(pts[i][0]), 274, month[:4], SMALL, SOFT)
    out = tile(0, 0, 590, 296, body)

    # longest streak: one dot per day
    n = s["longest"]
    body = "".join(f'<circle class="pop" style="animation-delay:{i * 2.2 / n:.2f}s" cx="{145 + 88 * math.sin(i / n * math.tau):.1f}" cy="{122 - 88 * math.cos(i / n * math.tau):.1f}" r="{min(4.6, 200 / n):.1f}" fill="{ACCENT if i % 7 else INK}"/>' for i in range(n))
    body += text(145, 142, str(n), NUMBER, INK, 700, 'text-anchor="middle" letter-spacing="-2"') + text(145, 252, "days in a row", BODY, INK, 600, 'text-anchor="middle"') + text(145, 277, "longest streak", SMALL, SOFT, 400, 'text-anchor="middle"')
    out += tile(604, 0, 291, 296, body)

    # contributions by day of the week
    week, body = s["week"], ""
    best = week.index(max(week))
    for i, v in enumerate(week):
        h, x = v / week[best] * 160, 28 + i * 34.5
        body += f'<rect class="rise" style="animation-delay:{i * .1:.1f}s" x="{x:.1f}" y="{188 - h:.0f}" width="25" height="{h:.0f}" rx="7" fill="{ACCENT if i == best else STEEL}" fill-opacity="{1 if i == best else .55}"/>' + text(round(x + 12.5), 211, "MTWTFSS"[i], SMALL, INK if i == best else SOFT, 600, 'text-anchor="middle"')
    day = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[best]
    body += text(145, 252, day, BODY, INK, 600, 'text-anchor="middle"') + text(145, 277, "my busiest day", SMALL, SOFT, 400, 'text-anchor="middle"')
    out += tile(909, 0, 291, 296, body)

    # four small tiles
    commits = f'<path d="M0 36H242" stroke="{STEEL}" stroke-width="3" opacity=".6"/>' + "".join(f'<circle cx="{14 + i * 53}" cy="36" r="11" fill="{SURFACE}" stroke="{STEEL}" stroke-width="3"/><circle class="lit" style="animation-delay:{i * .45:.2f}s" cx="{14 + i * 53}" cy="36" r="11" fill="{ACCENT}" stroke="{INK}" stroke-width="3"/>' for i in range(5))
    d = "M14 58C80 58 70 14 128 14C186 14 170 58 228 58"
    pulls = (f'<path d="M0 58H242" stroke="{STEEL}" stroke-width="3" opacity=".6"/><path d="{d}" fill="none" stroke="{STEEL}" stroke-width="3" opacity=".6"/><path class="wr" d="{d}" pathLength="100" fill="none" stroke="{ACCENT}" stroke-width="4"/><circle cx="14" cy="58" r="9" fill="{INK}"/><circle class="lit" cx="128" cy="14" r="9" fill="{ACCENT}" style="animation-delay:.5s"/>'
             f'<g class="lit" style="animation-delay:1s"><circle cx="228" cy="58" r="13" fill="{VIVID}"/><path d="M222 58l4 5l8 -9" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>')
    rnd = random.Random(5)
    squares = "".join(f'<rect class="pop" style="animation-delay:{i * .045:.2f}s" x="{i // 5 * 15.3:.1f}" y="{i % 5 * 15.3:.1f}" width="11" height="11" rx="3" fill="{ACCENT}" fill-opacity="{(.35, .6, 1)[rnd.randrange(3)]}"/>' for i in range(80))
    stars = "".join(f'<g transform="translate({i % 10 * 24.4:.1f} {i // 10 * 32})"><path class="pop" style="animation-delay:{i * .09:.2f}s" d="{STAR}" fill="{INK if i % 3 else ACCENT}"/></g>' for i in range(min(s["stars"], 20)))
    small = [(s["commits"], "commits, last 12 months", commits), (s["prs"], "pull requests", pulls), (s["active"], "active days", squares), (s["stars"], "stars", stars)]
    for i, (n, label, art) in enumerate(small):
        out += tile(round(i * 303.5, 1), 310, 289.5, 210, f'<g transform="translate(24 24)">{art}</g>' + roll(24, 150, n, SECTION) + text(24, 184, label, SMALL, SOFT))

    about = f'GitHub activity, public and private. {total:,} contributions, {s["longest"]} days longest streak, busiest day {day}, ' + ", ".join(f"{n:,} {label}" for n, label, _ in small) + "."
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 520" role="img" aria-label="{escape(about)}"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{SURFACE}"/><stop offset="1" stop-color="{BG}"/></linearGradient>'
            f'<linearGradient id="up" x1="0" x2="0" y1="0" y2="1"><stop stop-color="{ACCENT}" stop-opacity=".4"/><stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>'
            f'<style>text{{font-family:{FONT}}}{WALL_CSS}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{out}</svg>')


# ---------- education and more: four badges ----------
MID = 'text-anchor="middle"'



def cap(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})"><path d="M-34 6V30C-34 46 34 46 34 30V6" fill="{VIVID}"/><path d="M0 -26L70 2L0 30L-70 2Z" fill="{INK}" stroke="{BG}" stroke-width="3" stroke-linejoin="round"/>'
            f'<g class="tas"><path d="M0 2H0" /><path d="M56 6V40" stroke="{ACCENT}" stroke-width="4" stroke-linecap="round"/><path d="M50 40H62L64 56H48Z" fill="{ACCENT}"/></g></g>')


def podium(x, y, s=1.0):
    o = f'<g transform="translate({x} {y}) scale({s})">'
    for i, (px, h, n) in enumerate(((-90, 62, "2"), (-29, 86, "1"), (32, 42, "3"))):
        me = n == "2"
        o += f'<g class="rise" style="animation-delay:{(.5, .25, 0)[i]}s"><rect x="{px}" y="{-h}" width="58" height="{h}" rx="7" fill="{VIVID if me else LINE}"/>' + text(px + 29, -h + 33, n, TITLE, "#fff" if me else SOFT, 800, MID) + "</g>"
    return o + f'<g class="pop" style="animation-delay:1.3s"><path transform="translate(-79 -106) scale(1.5)" d="{STAR}" fill="{INK}"/></g></g>'


def xtreme(x, y, s=1.0):
    o = f'<g transform="translate({x} {y}) scale({s})"><path d="M-74 0H74" stroke="{STEEL}" stroke-width="3" opacity=".6"/>'
    for i, n in enumerate(("16", "17", "18")):
        cx = -74 + i * 74
        hexa = "".join(f"{'ML'[k > 0]}{cx + 32 * math.sin(k * math.pi / 3):.1f} {-32 * math.cos(k * math.pi / 3):.1f}" for k in range(6)) + "Z"
        o += f'<path d="{hexa}" fill="{CHIP}" stroke="{STEEL}" stroke-width="2.5" stroke-linejoin="round"/>' + text(cx, 8, n, BODY, INK, 700, MID) + f'<g class="lit" style="animation-delay:{i * .7:.1f}s"><path d="{hexa}" fill="{VIVID}" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>{text(cx, 8, n, BODY, "#fff", 700, MID)}</g>'
    return o + "</g>"


GREETINGS = ["مرحبا", "Bonjour", "Hello", "Hallo"]  # Arabic, French, English, German


def talk(x, y, w=104, gap=10):  # four greetings that light up in turn
    o = ""
    for i, hi in enumerate(GREETINGS):
        px, py = x + i % 2 * (w + gap), y + i // 2 * 64
        o += f'<g class="hey" style="animation-delay:{i * 2}s"><path d="M{px + 14} {py}H{px + w - 14}Q{px + w} {py} {px + w} {py + 14}V{py + 28}Q{px + w} {py + 42} {px + w - 14} {py + 42}H{px + 34}L{px + 20} {py + 54}V{py + 42}H{px + 14}Q{px} {py + 42} {px} {py + 28}V{py + 14}Q{px} {py} {px + 14} {py}Z" fill="{VIVID if i % 3 == 0 else CHIP}" stroke="{ACCENT}" stroke-width="1.5"/>' + text(px + w / 2, py + 28, hi, SMALL, "#fff" if i % 3 == 0 else INK, 700, MID) + "</g>"
    return o


def background():
    """Four event badges hanging from their cords, like the one in the profile photo."""
    data = [("ENGINEER", "ESPRIT, 2021 to 2026", "AI and Data Science", "Master's level", cap(0, 62)), ("COMPETITOR", "2nd of 270+ teams", "University BAL", "competition", podium(0, 116, .95)),
            ("MEMBER", "5 years in IEEE", "CS and CIS chapters", "IEEEXtreme 16 to 18", xtreme(0, 62, .9)), ("LANGUAGES", "4 languages", "French C1, English B2", "German B1, Arabic", talk(-108, 6, 103))]
    out, css = f'<path d="M0 3H1200" stroke="{STEEL}" stroke-opacity=".5" stroke-width="6"/>', (
        WALL_CSS + ".tas{transform-box:fill-box;transform-origin:top center;animation:tas 2.6s ease-in-out infinite alternate}@keyframes tas{from{transform:rotate(-14deg)}to{transform:rotate(14deg)}}"
        ".hey{opacity:.28;animation:hey 8s ease infinite backwards}@keyframes hey{0%{opacity:.28}4%,24%{opacity:1}30%,100%{opacity:.28}}@keyframes swing{from{transform:rotate(-1.8deg)}to{transform:rotate(1.8deg)}}")
    for i, (role, title, line1, line2, art) in enumerate(data):
        x = 162 + i * 292
        css += f".b{i}{{transform-origin:{x}px 0;animation:swing {4.6 + i * .5}s ease-in-out -{i * 1.3}s infinite alternate}}"
        out += (f'<g class="b{i}"><path d="M{x - 34} 0L{x} 84L{x + 34} 0" fill="none" stroke="{VIVID}" stroke-width="13" stroke-linejoin="round"/><rect x="{x - 9}" y="74" width="18" height="30" rx="5" fill="{STEEL}"/>'
                f'<rect x="{x - 133}" y="96" width="266" height="318" rx="20" fill="url(#bg)" stroke="{CHIPLINE}" stroke-width="2"/><rect x="{x - 26}" y="108" width="52" height="9" rx="4.5" fill="{BG}" stroke="{CHIPLINE}"/>'
                f'<path d="M{x - 132} 132H{x + 132}V166H{x - 132}Z" fill="{VIVID}"/>' + text(x, 156, role, SMALL, "#fff", 700, MID + ' letter-spacing="2.5"') + f'<g transform="translate({x} 184)">{art}</g>'
                + text(x, 340, title, BODY, INK, 700, MID + ' letter-spacing="-.3"') + text(x, 369, line1, SMALL, SOFT, 400, MID) + text(x, 395, line2, SMALL, SOFT, 400, MID) + "</g>")
    label = "Education and more. " + " ".join(f"{t}: {l1}, {l2}." for _, t, l1, l2, _ in data)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 430" role="img" aria-label="{escape(label)}"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{SURFACE}"/><stop offset="1" stop-color="{BG}"/></linearGradient></defs>'
            f'<style>text{{font-family:{FONT}}}{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.hey{{opacity:1}}}}</style>{out}</svg>')


# ---------- section headers: space, an icon, a big title and a line to the edge ----------
GLYPHS["eye"] = "M2 12C5 7 8.500 5 12 5S19 7 22 12C19 17 15.500 19 12 19S5 17 2 12ZM12 15A3 3 0 1 0 12 9A3 3 0 0 0 12 15"
GLYPHS["work"] = "M3 8H21V20H3ZM8.500 8V5A1.500 1.500 0 0 1 10 3.500H14A1.500 1.500 0 0 1 15.500 5V8M3 13H21"
GLYPHS["degree"] = "M12 4L23 9L12 14L1 9ZM6 11.500V16.500C8 19 16 19 18 16.500V11.500M23 9V15"
SECTIONS = [("experience", "Professional experience", "work"), ("projects", "Projects", "flow"), ("skills", "Skills", "sliders"), ("activity", "GitHub activity", "chart"), ("education", "Education and more", "degree")]


def section(title, glyph_name):
    end = 78 + ImageFont.truetype("segoeuib.ttf", SECTION).getlength(title) + 28
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 124" role="img" aria-label="{title}"><defs><linearGradient id="line"><stop stop-color="{VIVID}"/><stop offset="1" stop-color="{VIVID}" stop-opacity=".25"/></linearGradient></defs>'
            f'<style>text{{font-family:{FONT}}}</style><rect y="56" width="56" height="56" rx="16" fill="{VIVID}"/>' + glyph(glyph_name, 13, 69, 30) + text(78, 98, title, SECTION, INK, 700, 'letter-spacing="-.8"')
            + f'<rect x="{end:.0f}" y="82" width="{1200 - end:.0f}" height="4" rx="2" fill="url(#line)"/></svg>')


# ---------- contact: four parts that join into one bar ----------
CONTACT = [("LinkedIn", "linkedinfa"), ("Email", "mail"), ("X", "xfa"), ("CV", "cv")]


def contact(i):
    name, key = CONTACT[i]
    cv, first = name == "CV", i == 0
    r = 18
    if first:
        shape = f"M300 1H{r + 1}A{r} {r} 0 0 0 1 {r + 1}V{71 - r}A{r} {r} 0 0 0 {r + 1} 71H300"
    elif cv:
        shape = f"M0 1H{299 - r}A{r} {r} 0 0 1 299 {r + 1}V{71 - r}A{r} {r} 0 0 1 {299 - r} 71H0"
    else:
        shape = "M0 1H300M300 71H0"
    fill = f'<path d="{shape}Z" fill="{VIVID if cv else SURFACE}"/>' if first or cv else f'<rect y="1" width="300" height="70" fill="{SURFACE}"/>'
    color = "#ffffff" if cv else INK
    w = 24 + 12 + ImageFont.truetype("seguisb.ttf", BODY).getlength(name)
    x = 150 - w / 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 72" role="img" aria-label="{name}">{fill}<path d="{shape}" fill="none" stroke="{VIVID if cv else LINE}" stroke-width="1.5"/>'
            + (f'<path d="M299.5 18V54" stroke="{LINE}" stroke-width="1.5"/>' if i < 2 else "") + icon(key, x, 24, 24, color if cv else ACCENT)
            + f'<text x="{x + 36:.1f}" y="44" font-family="{FONT}" font-size="{BODY}" font-weight="600" fill="{color}">{name}</text></svg>')


def build(data):
    OUT.mkdir(parents=True, exist_ok=True)
    files = {"space": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 1"/>'}
    for look, theme in THEMES.items():
        use(theme)
        cards = {"hero": hero(data["views"]), "skills": skills(), "more-tools": more_tools(), "more-tools-open": more_tools_open(), "activity": activity(data), "background": background()}
        cards |= {f"exp-{e[0]}": experience(e) for e in EXPERIENCE} | {f"exp-{e[0]}-more": experience_more(e) for e in EXPERIENCE}
        cards |= {f"project-{p[0]}": project(p) for p in PROJECTS} | {f"project-{p[0]}-more": project_more(p) for p in PROJECTS}
        cards |= {f"contact-{c[0].lower()}": contact(i) for i, c in enumerate(CONTACT)} | {f"section-{part}": section(title, glyph_name) for part, title, glyph_name in SECTIONS}
        files |= {f"{name}-{look}": svg for name, svg in cards.items()}
    for name, svg in files.items():
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
    live = OUT.parent.parent / "skills" / "index.html"  # served by GitHub Pages
    live.parent.mkdir(exist_ok=True)
    live.write_text(skills_page(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    numbers = fetch()
    build(numbers)
    print({k: v for k, v in numbers.items() if k != "months"})
