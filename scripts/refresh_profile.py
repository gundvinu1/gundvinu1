"""Generate theme-aware public GitHub activity SVGs without external services."""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USER = "gundvinu1"
API = "https://api.github.com"
THEMES = {
    "dark": ("#0d1117", "#e6edf3", "#a3b2c4", "#2c4056", "#67e8f9",
             ["#161b22", "#0c4a6e", "#0369a1", "#0891b2", "#67e8f9"]),
    "light": ("#f6f8fa", "#172b42", "#51647a", "#cbdbea", "#0369a1",
              ["#e4eaf0", "#bae6fd", "#7dd3fc", "#0284c7", "#075985"]),
}


def request(path, body=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-refresh",
               "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
    payload = json.dumps(body).encode() if body else None
    if payload:
        headers["Content-Type"] = "application/json"
    with urlopen(Request(API + path, data=payload, headers=headers), timeout=45) as res:
        result = json.load(res)
    if isinstance(result, dict) and result.get("errors"):
        raise RuntimeError(str(result["errors"]))
    return result


def frame(width, height, bg, border, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'role="img"><title>{title}</title>'
            f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="12" '
            f'fill="{bg}" stroke="{border}"/>')


def text(x, y, content, color, size=14, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-family="Arial,sans-serif" '
            f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{content}</text>')


def metrics(profile, repos, calendar, theme, today):
    bg, fg, muted, border, accent, _ = THEMES[theme]
    s = frame(900, 154, bg, border, "Public GitHub metrics")
    s += text(28, 31, "PUBLIC GITHUB METRICS", fg, 16, 700)
    s += text(872, 31, today, muted, 12, anchor="end")
    values = [(profile["public_repos"], "Public repositories"),
              (sum(r["stargazers_count"] for r in repos), "Stars on owned repos"),
              (profile["followers"], "Followers"),
              (calendar["totalContributions"], "Past-year contributions")]
    for i, (value, label) in enumerate(values):
        x = 28 + i * 217
        s += text(x, 89, f"{value:,}", accent, 31, 700)
        s += text(x, 119, label, muted, 13)
        if i:
            s += f'<path d="M{x-17} 55V128" stroke="{border}"/>'
    return s + "</svg>\n"


def snake(calendar, theme):
    bg, fg, muted, border, accent, colors = THEMES[theme]
    weeks = calendar["weeks"]
    s = frame(900, 170, bg, border, "Animated snake over the public contribution calendar")
    s += text(28, 29, "CONTRIBUTION FLOW", fg, 16, 700)
    s += text(872, 29, "Past year · public activity", muted, 12, anchor="end")
    level = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
             "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    step = min(15, 844 / max(1, len(weeks)))
    path_points = []
    for col, week in enumerate(weeks):
        days = sorted(week["contributionDays"], key=lambda day: day["weekday"])
        x = 28 + col * step
        for day in days:
            y = 43 + day["weekday"] * 14
            color = colors[level[day["contributionLevel"]]]
            s += (f'<rect x="{x:.2f}" y="{y}" width="{step-3:.2f}" height="11" '
                  f'rx="2" fill="{color}"><title>{day["date"]}: '
                  f'{day["contributionCount"]} contributions</title></rect>')
        traversal = days if col % 2 == 0 else days[::-1]
        path_points.extend((x + (step-3)/2, 48.5 + day["weekday"] * 14)
                           for day in traversal)
    if len(path_points) > 1:
        route = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in path_points)
        # Moving head and trailing body; the underlying cells always retain their true API values.
        for i in range(5, -1, -1):
            s += (f'<circle r="{4 if i==0 else 3.3}" fill="{accent}" '
                  f'stroke="{bg}" stroke-width=".7" opacity="{1-i*.09:.2f}">'
                  f'<animateMotion path="{route}" dur="60s" begin="-{(5-i)*.16:.2f}s" '
                  'repeatCount="indefinite"/></circle>')
    s += text(28, 155, "Less", muted, 11)
    for i, color in enumerate(colors):
        s += f'<rect x="{62+i*14}" y="145" width="11" height="11" rx="2" fill="{color}"/>'
    s += text(137, 155, "More", muted, 11)
    return s + "</svg>\n"


def check():
    readme = (ROOT / "README.md").read_text()
    paths = set(re.findall(r'\./assets/([a-z-]+\.svg)', readme))
    assert len(paths) == 8, paths
    for path in sorted(paths):
        tree = ElementTree.parse(ASSETS / path)
        assert tree.getroot().tag == "{http://www.w3.org/2000/svg}svg"
    print(f"Validated {len(paths)} linked SVG assets.")


def main():
    profile = request("/users/" + USER)
    repos = []
    page = 1
    while True:
        batch = request(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos.extend(r for r in batch if not r["private"])
        if len(batch) < 100:
            break
        page += 1
    query = """query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date weekday contributionCount contributionLevel } }
          }
        }
      }
    }"""
    response = request("/graphql", {"query": query, "variables": {"login": USER}})
    calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    result = {}
    for theme in THEMES:
        result[f"activity-stats-{theme}.svg"] = metrics(profile, repos, calendar, theme, today)
        result[f"activity-snake-{theme}.svg"] = snake(calendar, theme)
    for name, svg in result.items():
        ElementTree.fromstring(svg)
        (ASSETS / name).write_text(svg)
    check()


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
