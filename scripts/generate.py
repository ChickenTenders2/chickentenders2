"""Draws the solar system profile cards into assets/ from live GitHub data.

  GITHUB_TOKEN=... python scripts/generate.py   live data (what the workflow runs)
  python scripts/generate.py --snapshot         redraw from scripts/snapshot.json

Standard library only.
"""
import base64, json, math, os, random, sys, textwrap, urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

# ---------- edit these ----------
USER = "chickentenders2"
TAGLINE = ""            # empty = your top language, e.g. "Python developer."
# Up to 4 repos for the moon cards; "owner/name" for someone else's. Empty = your pinned repos, then most starred.
FEATURED = ["macos-system-security-analysis-tool", "cm3203-phishing-nlp-one-semester-project",
            "ArsalaanAhmad/CM3202-Project", "FoodLink"]
# Card text, up to about 150 characters. Repos not listed here use their GitHub description.
DESCRIPTIONS = {
    "macos-system-security-analysis-tool":
        "Audits a Mac's security settings, file permissions, user accounts and network services. Produces an HTML report with recommended fixes.",
    "cm3203-phishing-nlp-one-semester-project":
        "Compares ways to detect phishing emails, from TF-IDF baselines to DistilBERT. Tests whether larger models are worth the extra cost.",
    "CM3202-Project":
        "StreetStocks, a game that teaches financial literacy. Players practise paper trading and budgeting, with an AI chatbot for guidance.",
    "FoodLink":
        "A smart fridge assistant that cuts food waste. It scans items by camera, warns before food expires and suggests recipes to use it up.",
}
EXCLUDE_REPOS = []      # repos left out of the language maths
EXCLUDE_LANGUAGES = []  # e.g. ["Jupyter Notebook"]
# --------------------------------

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
ICONS = json.loads((ROOT / "scripts/icons.json").read_text())
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
GOLD, TEXT, MUTED = "#ffc95e", "#eef1fb", "#a3adcf"
HEAT = ["#1a1c2b", "#27357f", "#3d50cc", "#7f8fff", GOLD]

CARD = "name url description stargazerCount forkCount primaryLanguage{name color}"
QUERY = """query($u:String!){FEATURED_REPOS user(login:$u){
 name login location company avatarUrl(size:240) followers{totalCount}
 pinnedItems(first:4,types:REPOSITORY){nodes{... on Repository{CARD_FIELDS}}}
 repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC,orderBy:{field:PUSHED_AT,direction:DESC}){
  totalCount nodes{CARD_FIELDS isFork pushedAt
   languages(first:12,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
 contributionsCollection{contributionCalendar{totalContributions
  weeks{contributionDays{date contributionCount contributionLevel}}}}}}"""


def percentages(sizes):
    total = sum(sizes.values()) or 1
    return {k: max(1, round(100 * v / total)) for k, v in sizes.items()}


def streaks(days):
    """days: [(date, count)] oldest first. A quiet today doesn't end a streak."""
    longest = run = 0
    for _, n in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    tail = days[:-1] if days and not days[-1][1] else days
    current = 0
    for _, n in reversed(tail):
        if not n:
            break
        current += 1
    return current, longest


def build_query():
    parts = []
    for i, full in enumerate(FEATURED[:4]):
        owner, name = full.split("/") if "/" in full else (USER, full)
        parts.append(f"f{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)}){{{CARD}}}")
    return QUERY.replace("FEATURED_REPOS", " ".join(parts)).replace("CARD_FIELDS", CARD)


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": build_query(), "variables": {"u": USER}}).encode(),
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": USER})
    reply = json.load(urllib.request.urlopen(req, timeout=30))
    data = reply.get("data") or {}
    if not data.get("user"):
        sys.exit(f"GitHub API error: {reply.get('errors') or reply}")
    if reply.get("errors"):   # e.g. a featured repo was renamed or made private: skip it, keep going
        print("Warning:", reply["errors"])
    return shape(data["user"], [data[f"f{i}"] for i in range(len(FEATURED[:4])) if data.get(f"f{i}")])


def shape(u, featured=()):
    repos = [r for r in u["repositories"]["nodes"]
             if not r["isFork"] and r["name"].lower() != USER.lower()]
    sizes, colors, moons = {}, {}, {}
    for r in repos:
        if r["name"] in EXCLUDE_REPOS:
            continue
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n not in EXCLUDE_LANGUAGES:
                sizes[n] = sizes.get(n, 0) + e["size"]
                colors[n] = e["node"]["color"] or "#8b93b8"
        if r["primaryLanguage"]:
            n = r["primaryLanguage"]["name"]
            moons[n] = moons.get(n, 0) + 1
    pct = percentages(sizes)
    top = sorted(sizes, key=sizes.get, reverse=True)[:5]

    candidates = list(featured) + [p for p in u["pinnedItems"]["nodes"] if p] \
        + sorted(repos, key=lambda r: -r["stargazerCount"])
    cards = []
    for p in candidates:
        if p["url"] not in [c["url"] for c in cards]:
            cards.append(p)
    cards = cards[:4]

    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    weeks = cal["weeks"][-26:]
    best = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0)
    level = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 3}
    current, longest = streaks(days)
    since = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()

    try:
        with urllib.request.urlopen(u["avatarUrl"], timeout=30) as r:
            avatar = f"data:{r.headers.get_content_type()};base64,{base64.b64encode(r.read()).decode()}"
    except OSError:
        avatar = None
    return {
        "name": u["name"] or u["login"], "location": u["location"], "company": u["company"],
        "followers": u["followers"]["totalCount"], "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos), "avatar": avatar,
        "recent_pushes": sum((r["pushedAt"] or "") > since for r in repos),
        "languages": [[n, pct[n], colors[n]] for n in top], "moons": moons,
        "projects": [{"name": p["name"], "url": p["url"], "description": p["description"],
                      "stars": p["stargazerCount"], "forks": p["forkCount"],
                      "language": (p["primaryLanguage"] or {}).get("name"),
                      "color": (p["primaryLanguage"] or {}).get("color")} for p in cards],
        "weeks": [[4 if best and d["contributionCount"] == best else level[d["contributionLevel"]]
                   for d in w["contributionDays"]] for w in weeks],
        "streak": current, "longest": longest, "year_total": cal["totalContributions"],
    }


# ---------- drawing ----------

def text(x, y, s, size, fill=TEXT, font=MONO, weight=400, extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" {extra}>{escape(str(s))}</text>')


def heading(x, y, s):
    return text(x, y, s, 14, GOLD, weight=700, extra='letter-spacing="2"')


def clip(s, n):
    return s if len(s) <= n else s[:n - 1] + "…"


def stars(w, h, n, seed):
    rnd, out = random.Random(seed), []
    for i in range(n):
        x, y, r = rnd.uniform(8, w - 8), rnd.uniform(8, h - 8), rnd.choice([.6, .8, 1, 1.4])
        tw = f' class="tw" style="animation-delay:-{rnd.uniform(0, 6):.1f}s"' if i % 4 == 0 else ""
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#fff" opacity="{rnd.uniform(.2, .7):.2f}"{tw}/>')
    return "".join(out)


def card(w, h, title, body, seed, n_stars, css="", defs=""):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">
<title>{escape(title)}</title>
<style>.tw{{animation:tw 6s ease-in-out infinite}}@keyframes tw{{50%{{opacity:.1}}}}{css}
@media (prefers-reduced-motion:reduce){{*{{animation-play-state:paused!important}}}}</style>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0d1022"/><stop offset="1" stop-color="#08090f"/></linearGradient>{defs}</defs>
<rect width="{w}" height="{h}" rx="20" fill="url(#bg)"/>{stars(w, h, n_stars, seed)}
{body}
</svg>
'''


def ink(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#14151c" if .299 * r + .587 * g + .114 * b > 165 else "#fff"


def icon(name, cx, cy, size, color):
    if name in ICONS:
        s = size / 24
        return f'<path transform="translate({cx - size / 2:.2f} {cy - size / 2:.2f}) scale({s:.3f})" fill="{color}" d="{ICONS[name]}"/>'
    return text(cx, cy + size * .3, name[:2], round(size * .75), color, weight=700, extra='text-anchor="middle"')


def sun(d, cx, cy, r):
    ring = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GOLD}" stroke-width="{r * .09:.1f}"/>'
    if d["avatar"]:
        return (f'<clipPath id="sun"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>'
                f'<image href="{d["avatar"]}" x="{cx - r}" y="{cy - r}" width="{2 * r}" height="{2 * r}" '
                f'preserveAspectRatio="xMidYMid slice" clip-path="url(#sun)"/>' + ring)
    parts = d["name"].split()
    initials = (parts[0][0] + parts[-1][0]).upper() if len(parts) > 1 else parts[0][:2].upper()
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#d3bce6"/>' + ring
            + text(cx, round(cy + r * .24, 1), initials, round(r * .68), "#33244a", SANS, 800, 'text-anchor="middle"'))


def hero(d):
    w, h, cx, cy = 860, 600, 430, 282
    langs = d["languages"]
    css = ["""
.x,.y,.z{animation-timing-function:cubic-bezier(.3642,0,.6358,1);animation-iteration-count:infinite;animation-direction:alternate}
.x{animation-name:x}.y{animation-name:y}.z{animation-name:z}
@keyframes x{from{transform:translateX(var(--rx))}to{transform:translateX(calc(var(--rx)*-1))}}
@keyframes y{from{transform:translateY(calc(var(--ry)*-1))}to{transform:translateY(var(--ry))}}
@keyframes z{from{transform:scale(.8)}to{transform:scale(1.12)}}
.m{animation:m linear infinite}@keyframes m{to{transform:rotate(360deg)}}
.glow{animation:g 7s ease-in-out infinite;transform-origin:430px 282px}@keyframes g{50%{transform:scale(1.08)}}
.c{opacity:0;animation:c linear infinite}
@keyframes c{0%{transform:translate(0,0);opacity:0}2%{opacity:.9}10%{transform:translate(-560px,250px);opacity:0}100%{transform:translate(-560px,250px);opacity:0}}"""]
    defs = f'<radialGradient id="glow"><stop offset=".3" stop-color="{GOLD}" stop-opacity=".5"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>' \
           '<radialGradient id="shade" cx=".32" cy=".28" r=".8"><stop stop-color="#fff" stop-opacity=".32"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".45"/></radialGradient>' \
           '<linearGradient id="tail"><stop stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    orbits, planets = [], []
    for i, (name, pct, color) in enumerate(langs):
        rx, ry = 150 + i * 56, 104 + i * 29
        r = min(34, 15 + 2.1 * math.sqrt(pct))
        period = 34 * (1 + .34 * i)
        phase = (.13 + i * .382) % 1          # golden-angle spacing keeps planets apart
        half = period / 2
        orbits.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#8fa0e8" stroke-opacity=".3" stroke-dasharray="3 6"/>')

        def anim(offset):
            return f"animation-duration:{half:.2f}s;animation-delay:-{((phase + offset) % 1) * period:.2f}s"
        n = min(4, max(1, d["moons"].get(name, 1)))
        moons = "".join(
            f'<g class="m" style="animation-duration:{6 + 1.5 * k}s;animation-delay:-{k * 2.3 + i:.1f}s"><circle cx="{r + 7 + k * 3.5:.1f}" r="2.4" fill="#e9ecff"/></g>'
            for k in range(n))
        label = "Jupyter" if name == "Jupyter Notebook" else name
        planets.append(
            f'<g class="x" style="--rx:{rx}px;{anim(0)}"><g class="y" style="--ry:{ry}px;{anim(.25)}"><g class="z" style="{anim(.25)}">'
            f'<circle r="{r:.1f}" fill="{color}"/>{icon(name, 0, 0, r * 1.05, ink(color))}<circle r="{r:.1f}" fill="url(#shade)"/>{moons}'
            + text(0, round(r + 30), f"{label} {pct}%", 15, weight=600,
                   extra='text-anchor="middle" stroke="#090a12" stroke-width="4" stroke-linejoin="round" paint-order="stroke"')
            + '</g></g></g>')
    comets = "".join(
        f'<g transform="translate({700 + 60 * k} {30 + 90 * k})"><g class="c" style="animation-duration:{17 + 6 * k}s;animation-delay:{2 + 5 * k}s">'
        f'<g transform="rotate(-24)"><rect width="80" height="1.6" y="-.8" fill="url(#tail)"/><circle r="2" fill="#fff"/></g></g></g>'
        for k in range(min(3, d["recent_pushes"])))
    body = (comets + "".join(orbits)
            + f'<circle class="glow" cx="{cx}" cy="{cy}" r="112" fill="url(#glow)"/>' + sun(d, cx, cy, 50)
            + f'<g transform="translate({cx} {cy})">' + "".join(reversed(planets)) + "</g>"
            + text(28, 40, f"SOLAR SYSTEM · @{USER.upper()}", 15, extra='letter-spacing="2"')
            + text(w - 28, h - 22, "planets = languages · moons = repos · comets = recent pushes", 13, MUTED, extra='text-anchor="end"'))
    title = f"{d['name']} as the sun, orbited by " + ", ".join(f"{n} {p}%" for n, p, _ in langs)
    return card(w, h, title, body, 7, 110, "".join(css), defs)


def plural(n, one, many):
    return f"{n:,} {one if n == 1 else many}"


def about(d):
    line = TAGLINE or (f"{d['languages'][0][0]} developer." if d["languages"] else "Developer.")
    facts = [d["location"], (d["company"] or "").lstrip("@"), plural(d["followers"], "follower", "followers"),
             plural(d["repos"], "repository", "repositories"), "★ " + plural(d["stars"], "star", "stars")]
    rows = textwrap.wrap(line, 54)[:2]
    y = 126 + 26 * len(rows)
    body = (heading(36, 48, "THE SUN") + text(36, 92, d["name"], 32, font=SANS, weight=800)
            + "".join(text(36, 126 + 26 * i, r, 18, "#cdd3ea", SANS) for i, r in enumerate(rows))
            + text(36, y + 6, " · ".join(f for f in facts if f), 14, MUTED) + sun(d, 754, 104, 60))
    return card(860, 208, f"{d['name']}. {line}", body, 21, 40)


def moon(d, i, p):
    color = next((c for n, _, c in d["languages"] if n == p["language"]), p.get("color") or "#8b93b8")
    desc = DESCRIPTIONS.get(p["name"]) or p["description"] or ""
    rows = textwrap.wrap(desc, 42)
    if len(rows) > 4:
        rows = rows[:3] + [clip(rows[3] + " " + rows[4], 42)]
    body = (heading(28, 44, f"MOON {i:02d}")
            + f'<circle cx="376" cy="40" r="12" fill="{color}"/><ellipse cx="376" cy="40" rx="21" ry="5.5" fill="none" stroke="{MUTED}" stroke-width="1.3" transform="rotate(-14 376 40)"/>'
            + text(28, 84, clip(p["name"], 44), min(18, round(364 / .605 / min(44, len(p["name"])), 1)), weight=700)
            + "".join(text(28, 112 + 23 * k, r, 16, "#c3c9e2", SANS) for k, r in enumerate(rows))
            + text(28, 224, f"★ {p['stars']}   ⑂ {p['forks']}", 15, MUTED, extra='xml:space="preserve"'))
    if p["language"]:
        body += (f'<rect x="132" y="208" width="22" height="22" rx="5" fill="{color}"/>' + icon(p["language"], 143, 219, 14, ink(color))
                 + text(163, 224, p["language"], 15, MUTED))
    return card(420, 252, f"{p['name']}: {desc}".rstrip(": "), body, 40 + i, 18)


def planets(d):
    body = heading(36, 48, "PLANETS")
    top = max((p for _, p, _ in d["languages"]), default=1)
    for i, (name, pct, color) in enumerate(d["languages"]):
        y = 84 + 36 * i
        body += (f'<rect x="36" y="{y - 12}" width="24" height="24" rx="6" fill="{color}"/>' + icon(name, 48, y, 15, ink(color))
                 + text(72, y + 6, name, 17, font=SANS, weight=700)
                 + f'<rect x="236" y="{y - 8}" width="524" height="16" rx="8" fill="#ffffff" fill-opacity=".1"/>'
                 + f'<rect x="236" y="{y - 8}" width="{max(16, 524 * pct / top):.0f}" height="16" rx="8" fill="{color}"/>'
                 + text(824, y + 6, f"{pct}%", 16, MUTED, weight=600, extra='text-anchor="end"'))
    return card(860, 76 + 36 * len(d["languages"]) + 10, "Languages: " + ", ".join(f"{n} {p}%" for n, p, _ in d["languages"]), body, 63, 34)


def log(d):
    body = heading(36, 48, "ORBIT LOG · 26 WEEKS")
    for i, week in enumerate(d["weeks"]):
        for j, lv in enumerate(week):
            body += f'<rect x="{36 + 19 * i}" y="{76 + 19 * j}" width="15" height="15" rx="3.5" fill="{HEAT[lv]}"/>'
    stats = [("DAYS IN ORBIT", plural(d["streak"], "day", "days")), ("LONGEST ORBIT", plural(d["longest"], "day", "days")),
             ("REVOLUTIONS THIS YEAR", f"{d['year_total']:,}")]
    for i, (k, v) in enumerate(stats):
        body += text(590, 72 + 54 * i, k, 13, MUTED, extra='letter-spacing="1"') + text(590, 98 + 54 * i, v, 24, font=SANS, weight=800)
    return card(860, 236, f"Current streak {stats[0][1]}, longest {stats[1][1]}, {stats[2][1]} contributions this year", body, 84, 34)


def readme(d):
    def img(f, alt, width="100%"):
        return f'<img src="assets/{f}.svg" width="{width}" alt="{escape(alt)}">'
    moons = [f'<a href="{p.get("url") or f"https://github.com/{USER}/{p['name']}"}">{img(f"moon-{i}", p["name"], "49%")}</a>'
             for i, p in enumerate(d["projects"], 1)]
    rows = "\n".join('<p align="center">\n  ' + "\n  ".join(moons[i:i + 2]) + "\n</p>\n" for i in range(0, len(moons), 2))
    langs = ", ".join(f"{n} {p}%" for n, p, _ in d["languages"])
    return f"""{img("solar-system", f"{d['name']} as the sun, with languages in orbit: {langs}")}

I am the sun; my languages are the planets and my projects their moons.

{img("sun", f"About {d['name']}")}

{rows}
{img("planets", f"Languages: {langs}")}

{img("orbit-log", f"Contributions: {d['year_total']:,} this year")}
"""


def main():
    d = json.loads((ROOT / "scripts/snapshot.json").read_text()) if "--snapshot" in sys.argv else fetch()
    OUT.mkdir(exist_ok=True)
    files = {"solar-system": hero(d), "sun": about(d), "planets": planets(d), "orbit-log": log(d)}
    files |= {f"moon-{i}": moon(d, i, p) for i, p in enumerate(d["projects"], 1)}
    for name, svg in files.items():
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
    (ROOT / "README.md").write_text(readme(d), encoding="utf-8")


if __name__ == "__main__":
    main()
