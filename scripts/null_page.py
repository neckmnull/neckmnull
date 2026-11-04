#!/usr/bin/env python3
"""Draws this account's real GitHub API response as a page of code, with the comments it deserves.

    python scripts/null_page.py neckmnull --out assets/profile.svg

Only the standard library, so the nightly workflow needs no setup. GH_TOKEN is optional: the
response is public, and a token only raises the rate limit.
"""
import argparse
import json
import os
import urllib.request
from xml.sax.saxutils import escape

W = 520
X, CODE_SIZE, LINE, GAP = 30, 17, 24, 9
MAX_CHARS = 42  # What fits across the page at this size in the widest common monospace font.
ICON, ICON_GAP = 20, 8.5

PAGE, TEXT, MUTED, COMMENT = "#0D1117", "#E6EDF3", "#8B949E", "#39D353"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"
ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stack_icons.json")


def fetch_user(login, token=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-page"}
    if token:
        headers["Authorization"] = f"bearer {token}"
    request = urllib.request.Request(f"https://api.github.com/users/{login}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def literal(key, value, last=False):
    """One line of the response. A long value is cut to fit the page, the way an editor's view would be."""
    start = f'  "{key}": '
    end = "" if last else ","
    text = json.dumps(value, ensure_ascii=False)
    room = MAX_CHARS - len(start) - len(end)
    if len(text) > room:
        text = text[:room - 2] + '…"'
    return start, text, end


def blocks(user):
    """The response in reading order: (comments, [(key, value)]) for each group of lines."""
    followers, hireable = user["followers"], user["hireable"]
    was = 'was "Systems Thinker". meant nothing.' if user["bio"] is None else "sounded smart. meant nothing."
    if hireable:
        hire = ["yes. write to me."]
    elif hireable is None:
        hire = ["this one you can change."]
    else:
        hire = ["for now."]
    return [
        (["it's in the name."], [("login", user["login"])]),
        (["on purpose."], [("name", user["name"]), ("company", user["company"]), ("location", user["location"])]),
        ([was], [("bio", user["bio"])]),
        (["open one: Lecturial 2."], [("public_repos", user["public_repos"])]),
        (["be the first. no pressure." if followers == 0 else "thank you."], [("followers", followers)]),
        (["then 227 days of nothing."], [("created_at", user["created_at"])]),
        (hire, [("hireable", hireable)]),
    ]


def text(y, parts, size=CODE_SIZE, x=X, anchor="start"):
    """A line of text whose runs follow one another, so it holds in any monospace font the viewer has."""
    runs = "".join(f'<tspan fill="{color}">{escape(content)}</tspan>' for content, color in parts)
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" xml:space="preserve">{runs}</text>'


def comment(y, words, indent="  "):
    return text(y, [(f"{indent}// {words}", COMMENT)])


def draw(user, icons):
    art, y = [], 34
    art.append(text(y, [(f"GET /users/{user['login']}", MUTED)], 13))
    art.append(text(y, [("200 OK", MUTED)], 13, W - X, "end"))
    y += 34
    art.append(text(y, [("{", MUTED)]))
    y += LINE
    groups = blocks(user)
    for index, (notes, lines) in enumerate(groups):
        for note in notes:
            art.append(comment(y, note))
            y += LINE
        for key, value in lines:
            last = index == len(groups) - 1
            start, shown, end = literal(key, value, last)
            parts = [(start, MUTED), (shown, TEXT), (end, MUTED)]
            if last:
                # The cursor waits on the one field the reader is invited to change.
                runs = "".join(f'<tspan fill="{color}">{escape(content)}</tspan>' for content, color in parts)
                art.append(f'<text x="{X}" y="{y}" font-size="{CODE_SIZE}" xml:space="preserve">{runs}<tspan class="cursor" fill="{COMMENT}">▌</tspan></text>')
            else:
                art.append(text(y, parts))
            y += LINE
        y += GAP
    y -= GAP
    art.append(text(y, [("}", MUTED)]))
    y += 40
    art.append(comment(y, "stack", ""))
    y += 12
    x = X
    for path in icons:
        art.append(f'<svg x="{x:.1f}" y="{y}" width="{ICON}" height="{ICON}" viewBox="0 0 24 24"><path fill="{MUTED}" d="{path}"/></svg>')
        x += ICON + ICON_GAP
    y += ICON + 30
    art.append(comment(y, "also a 1,673-character commit subject.", ""))
    height = y + 26
    style = (".cursor{animation:blink 1.1s steps(2,jump-none) infinite}@keyframes blink{from{opacity:1}to{opacity:0}}"
             "@media (prefers-reduced-motion:reduce){.cursor{animation:none}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" font-family="{MONO}">'
            f'<style>{style}</style><rect width="{W}" height="{height}" rx="10" fill="{PAGE}"/>{"".join(art)}</svg>')


def load_icons():
    with open(ICONS, encoding="utf-8") as source:
        return list(json.load(source).values())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("login")
    parser.add_argument("--out", default="profile.svg")
    args = parser.parse_args()
    # A failed request ends here, so last night's page stays up.
    user = fetch_user(args.login, os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        out.write(draw(user, load_icons()))
    print(f"{args.out}: {user['followers']} followers, {user['public_repos']} repos, hireable {user['hireable']}")


if __name__ == "__main__":
    main()
