#!/usr/bin/env python3
"""Draws a GitHub year as a patient monitor: contributions are heartbeats, quiet stretches flatline.

    GH_TOKEN=... python scripts/vitals.py neckmnull --repo neckmnull/Lecturial-2 --out assets/vitals.svg

Only the standard library, so the nightly workflow needs no setup. --repo is optional: its
releases give the second lead its pulses.
"""
import argparse
import json
import os
import random
import urllib.request
from datetime import date, timedelta
from xml.sax.saxutils import escape

W, H = 720, 326
TX, TW = 18, 520  # The traces. The numbers stand to the right of them.
PX = 552
BASE1, BASE2, BASE3 = 172, 232, 274
TOP, AXIS = 44, 296
BEAT_ROOM = 10  # A day with a beat gets this many days of room, so a beat stays readable.
DUR, SWEEP = 17, 0.82  # Seconds a round takes, and the share of it the sweep spends drawing.
QUIET_AFTER = 7  # Days without a contribution before the monitor stops calling it a rhythm.

SCREEN, EDGE, GRID = "#010409", "#30363D", "#141A22"
GREEN, BLUE, AMBER, RED, TEXT, MUTED = "#39D353", "#58A6FF", "#D29922", "#F85149", "#C9D1D9", "#6E7681"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()

# (along the beat, up in shares of its height): the shape of one heartbeat and of one pulse.
QRS = ((0, 0), (.08, .06), (.16, .1), (.24, .02), (.3, 0), (.37, -.12), (.46, 1), (.55, -.28), (.63, 0), (.74, .14), (.86, .16), (.95, .03), (1, 0))
PULSE = ((0, 0), (.18, .6), (.32, 1), (.46, .72), (.56, .6), (.64, .64), (.8, .3), (1, 0))


# ------------------------------------------------------------------ data
def graphql(query, variables, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": f"bearer {token}", "User-Agent": "vitals-monitor", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(body["errors"][0]["message"])
    return body["data"]


def fetch_calendar(login, token):
    user = graphql(
        """query($login: String!) { user(login: $login) { createdAt contributionsCollection {
             contributionCalendar { weeks { contributionDays { date contributionCount } } } } } }""",
        {"login": login}, token,
    )["user"]
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [(date.fromisoformat(d["date"]), d["contributionCount"]) for week in weeks for d in week["contributionDays"]]
    return days, date.fromisoformat(user["createdAt"][:10])


def fetch_releases(repo, token):
    owner, name = repo.split("/")
    nodes = graphql(
        """query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) {
             releases(first: 100, orderBy: {field: CREATED_AT, direction: DESC}) { nodes { publishedAt } } } }""",
        {"owner": owner, "name": name}, token,
    )["repository"]["releases"]["nodes"]
    return sorted(date.fromisoformat(n["publishedAt"][:10]) for n in nodes if n["publishedAt"])


# ------------------------------------------------------------------ readings
def longest_flatline(days, created):
    """The longest stretch without a contribution since the account appeared: (days, from, to)."""
    first = max(days[0][0], created)
    marks = [first] + [d for d, count in days if count and d > first] + [days[-1][0]]
    return max(((b - a).days, a, b) for a, b in zip(marks, marks[1:])) if len(marks) > 1 else (0, first, first)


def beats_lately(days):
    """A monitor's big number: contributions over the last seven days."""
    return sum(count for _, count in days[-7:])


def has_rhythm(days):
    """Whether something happened recently enough to call it a rhythm."""
    return any(count for _, count in days[-QUIET_AFTER - 1:])


def timeline(days, busy):
    """Where each day starts and ends on screen. Days with a beat get more room."""
    widths = [1 + BEAT_ROOM * (day in busy) for day, _ in days]
    scale = TW / sum(widths)
    spans, x = {}, TX
    for (day, _), width in zip(days, widths):
        spans[day] = (x, x + width * scale)
        x += width * scale
    return spans


def trace(days, spans, base, heights, shape, since):
    """A lead from the day the patient was admitted: a shape on busy days, a trembling line otherwise."""
    points = []
    for day, _ in days:
        if day < since:
            continue
        x0, x1 = spans[day]
        height = heights.get(day)
        if height:
            points += [(x0 + (x1 - x0) * u, base - height * v) for u, v in shape]
        else:
            # Seeded by the date, so a quiet day looks the same every night.
            points.append(((x0 + x1) / 2, base + random.Random(day.toordinal()).uniform(-.7, .7)))
    return points


def sweep_times(xs):
    """When the sweep reaches each x, as SMIL key times. They have to keep rising or the browser drops the animation."""
    return [(x - TX) / TW * SWEEP for x in xs]


def head_track(points):
    """The dot on the trace: every corner of a beat, thinned on the flat parts."""
    kept, last_x = [], None
    for x, y in points:
        if last_x is None or x - last_x >= 2:
            kept.append((x, y))
            last_x = x
    return kept


def heart_flashes(times):
    """Key times and values for the heart: lit for an instant at each beat, as long as beats don't run together."""
    keys, values, last = ["0"], [".22"], -1.0
    for t in times:
        if t - last < .012 or t <= 0 or t + .006 >= 1:
            continue
        keys += [f"{t:.4f}", f"{t + .006:.4f}"]
        values += ["1", ".22"]
        last = t
    return ";".join(keys), ";".join(values)


# ------------------------------------------------------------------ the monitor
def as_path(points):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) if points else ""


def fmt(day):
    return f"{MONTHS[day.month - 1].capitalize()} {day.day}"


def label(x, y, content, size=10.5, color=MUTED, anchor="start", family=MONO, weight="", extra=""):
    bold = f' font-weight="{weight}"' if weight else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}"{bold}{extra}>{escape(str(content))}</text>')


def tile(y, name, value, unit, color):
    return (label(PX + 8, y + 14, name, 10.5, color) +
            label(PX + 8, y + 47, value, 36, color, family=SANS, weight="700") +
            label(PX + 8, y + 60, unit, 9.5) +
            f'<path d="M{PX} {y + 66} H{W - 14}" stroke="{EDGE}" stroke-width=".6"/>')


def draw(login, days, created, releases=()):
    end = days[-1][0]
    admitted = max(created, days[0][0])
    counts = dict(days)
    shown = [d for d in releases if days[0][0] <= d <= end]
    pulses = {d: shown.count(d) for d in set(shown)}
    spans = timeline(days, {d for d, c in days if c} | set(pulses))
    heights = {d: min(106, 16 + 20 * c ** .5) for d, c in days if c}
    lead1 = trace(days, spans, BASE1, heights, QRS, admitted)
    lead2 = trace(days, spans, BASE2, {d: min(36, 14 + 6 * n) for d, n in pulses.items()}, PULSE, admitted)

    active = [d for d, c in days if c]
    flat, flat_from, flat_to = longest_flatline(days, created)
    rhythm = has_rhythm(days)
    lately = beats_lately(days)

    art = [f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="{SCREEN}" stroke="{EDGE}"/>']

    # Who is in the bed.
    art.append(label(18, 27, login, 15, TEXT, weight="600"))
    art.append(label(30 + len(login) * 9.6, 27, "NAME null   BED null   ATTENDING null", 10.5))

    # A faint line at each month, then the month's name below the traces.
    month = date(days[0][0].year, days[0][0].month, 1)
    previous = -99.0
    while month <= end:
        if month in spans and spans[month][0] - previous >= 24:
            x = spans[month][0]
            art.append(f'<path d="M{x:.1f} {TOP} V{AXIS - 10}" stroke="{GRID}"/>')
            art.append(label(x + 2, AXIS + 4, MONTHS[month.month - 1], 9))
            previous = x
        month = date(month.year + month.month // 12, month.month % 12 + 1, 1)

    # Before the account there was nobody to monitor.
    start_x = spans[admitted][0]
    if admitted > days[0][0]:
        for base in (BASE1, BASE2):
            art.append(f'<path d="M{TX} {base} H{start_x:.1f}" stroke="{MUTED}" stroke-opacity=".4" stroke-dasharray="1 5"/>')
        if start_x - TX > 62:
            art.append(label((TX + start_x) / 2, BASE1 - 8, "no patient", 10, anchor="middle", extra=' font-style="italic"'))
        art.append(label(start_x + 3, BASE1 + 15, f"admitted {fmt(admitted)}", 9.5))

    # The leads: dim copies that are always there, so the chart is whole with or without animation.
    defs = f'<path id="ii" d="{as_path(lead1)}" fill="none"/><path id="pl" d="{as_path(lead2)}" fill="none"/>'
    art.append(f'<use href="#ii" stroke="{GREEN}" stroke-opacity=".3" stroke-width="1.2"/><use href="#pl" stroke="{BLUE}" stroke-opacity=".3" stroke-width="1.1"/>')
    bright = (f'<use href="#ii" stroke="{GREEN}" stroke-opacity=".2" stroke-width="4.5" stroke-linejoin="round"/>'
              f'<use href="#ii" stroke="{GREEN}" stroke-width="1.5" stroke-linejoin="round"/>'
              f'<use href="#pl" stroke="{BLUE}" stroke-opacity=".2" stroke-width="4"/>'
              f'<use href="#pl" stroke="{BLUE}" stroke-width="1.3"/>')
    timing = f'dur="{DUR}s" repeatCount="indefinite"'
    live = [f'<clipPath id="swept"><rect x="{TX}" y="{TOP}" width="{TW}" height="{AXIS - TOP}">'
            f'<animate attributeName="width" values="0;{TW};{TW}" keyTimes="0;{SWEEP};1" {timing}/></rect></clipPath>'
            f'<g clip-path="url(#swept)">{bright}</g>']
    if lead1:
        track = head_track(lead1)
        keys = sweep_times([x for x, _ in track])
        values = ";".join(f"{x:.1f},{y:.1f}" for x, y in track)
        key_times = ";".join(f"{t:.4f}" for t in keys)
        live.append(f'<circle r="2.6" fill="#fff" opacity="0"><animateMotion values="{values};{track[-1][0]:.1f},{track[-1][1]:.1f}" keyTimes="{key_times};1" {timing}/>'
                    f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;{SWEEP};{SWEEP + .01};1" {timing}/></circle>')
    live.append(f'<rect x="{TX}" y="{TOP}" width="10" height="{AXIS - TOP - 10}" fill="{SCREEN}" opacity="0">'
                f'<animateTransform attributeName="transform" type="translate" values="0 0;{TW} 0;{TW} 0" keyTimes="0;{SWEEP};1" {timing}/>'
                f'<animate attributeName="opacity" values=".85;.85;0;0" keyTimes="0;{SWEEP};{SWEEP + .01};1" {timing}/></rect>')
    art.append(f'<g class="live">{"".join(live)}</g><g class="still">{bright}</g>')

    # What the traces say, written on them.
    if flat >= 30:
        x0, x1 = spans[flat_from][1], spans[flat_to][0]
        if x1 - x0 > 150:
            art.append(label((x0 + x1) / 2, BASE1 - 22, f"ASYSTOLE · {flat} DAYS", 13, RED, "middle", weight="700"))
        if counts.get(flat_to):
            art.append(f'<path transform="translate({x1 - 8:.1f} {BASE1 - 52})" d="M-3 -8 L3 -8 L-1 -1 L4 -1 L-5 9 L-2 1 L-6 1 Z" fill="{AMBER}"/>')
            art.append(label(x1 - 16, BASE1 - 47, "CLEAR!", 13, AMBER, "end", weight="700"))
    if active:
        peak = max(active, key=lambda d: (counts[d], d))
        x0, x1 = spans[peak]
        x = min((x0 + x1) / 2, TX + TW - 26)
        art.append(label(x, BASE1 - heights[peak] - 5, f"{counts[peak]} on {fmt(peak)}", 9.5, GREEN, "middle"))

    art.append(label(TX, TOP + 12, "II  CONTRIBUTIONS", 10, GREEN))
    art.append(label(TX, BASE2 - 22, "PLETH  RELEASES", 10, BLUE))
    if not pulses:
        art.append(label(TX + TW / 2, BASE2 - 6, "NO SIGNAL", 10, BLUE, "middle"))
    art.append(label(TX, BASE3 - 10, "RESP  SLEEP", 10, AMBER))
    art.append(f'<path d="M{TX} {BASE3} H{TX + TW}" stroke="{AMBER}" stroke-opacity=".55" stroke-dasharray="7 7"/>')
    art.append(label(TX + TW / 2, BASE3 - 5, "LEADS OFF", 10.5, AMBER, "middle", weight="700"))

    # The numbers.
    art.append(tile(TOP, "HR", lately, "contributions a week", GREEN if lately else RED))
    art.append(tile(TOP + 68, "FLATLINE", flat, f"days, {fmt(flat_from)} to {fmt(flat_to)}", RED))
    art.append(tile(TOP + 136, "PULSE", len(shown) if releases else "--", "releases this year" if releases else "no repository", BLUE))
    art.append(label(PX + 8, TOP + 204 + 14, "SLEEP", 10.5, AMBER))
    art.append(label(PX + 8, TOP + 204 + 47, "--", 36, AMBER, family=SANS, weight="700"))
    art.append(label(PX + 8, TOP + 204 + 60, "no signal", 9.5))

    # The alarm on top: what is true today when nothing moves, and what the sweep is passing through when it does.
    t_from, t_to = sweep_times([spans[flat_from][1], spans[flat_to][0]]) if flat >= 14 else (None, None)
    alarm_keys = f'values="0;1;{0 if rhythm else 1}" keyTimes="0;{t_from:.4f};{t_to:.4f}" calcMode="discrete" {timing}' if t_from else ""
    calm_keys = f'values="1;0;{1 if rhythm else 0}" keyTimes="0;{t_from:.4f};{t_to:.4f}" calcMode="discrete" {timing}' if t_from else ""
    beat_keys, beat_values = heart_flashes(sweep_times([spans[d][0] + (spans[d][1] - spans[d][0]) * .46 for d in active]))
    heart = (f'<text x="{W - 124}" y="27" font-family="{SANS}" font-size="14" fill="{GREEN}" opacity=".5">♥'
             f'<animate attributeName="opacity" values="{beat_values}" keyTimes="{beat_keys}" calcMode="discrete" {timing}/></text>') if active else ""
    art.append(f'<g opacity="{1 if rhythm else 0}">{label(W - 14, 27, "SINUS RHYTHM", 11, GREEN, "end", weight="700")}{heart}'
               + (f'<animate attributeName="opacity" {calm_keys}/>' if calm_keys else "") + "</g>")
    art.append(f'<g opacity="{0 if rhythm else 1}"><rect x="{W - 98}" y="13" width="84" height="20" rx="3" fill="{RED}">'
               f'<animate attributeName="opacity" values="1;.35;1" dur="1s" repeatCount="indefinite"/></rect>'
               f'{label(W - 56, 27, "ASYSTOLE", 11, SCREEN, "middle", weight="700")}'
               + (f'<animate attributeName="opacity" {alarm_keys}/>' if alarm_keys else "") + "</g>")

    style = (".still{display:none}"
             "@media (prefers-reduced-motion:reduce){.live{display:none}.still{display:inline}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f"<style>{style}</style><defs>{defs}</defs>{''.join(art)}</svg>")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("login")
    parser.add_argument("--repo", help="owner/name whose releases give the second lead its pulses")
    parser.add_argument("--out", default="vitals.svg")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GH_TOKEN: GitHub's calendar is only available through its authenticated API.")
    days, created = fetch_calendar(args.login, token)
    releases = fetch_releases(args.repo, token) if args.repo else ()
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        out.write(draw(args.login, days, created, releases))
    flat, since, until = longest_flatline(days, created)
    print(f"{args.out}: flatline {flat} days ({since} to {until}), {beats_lately(days)} contributions this week")


if __name__ == "__main__":
    main()
