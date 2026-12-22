#!/usr/bin/env python3
"""Draw assets/github-stats.svg from the GitHub GraphQL API (standard library only)."""
import json, os, sys, urllib.request
from datetime import date, datetime, timezone

USER = os.getenv("GH_USER", "MithileshSP")
OUT = "assets/github-stats.svg"
LEVELS = {"NONE": "#171b21", "FIRST_QUARTILE": "#1c4428", "SECOND_QUARTILE": "#2d6a37",
          "THIRD_QUARTILE": "#46954a", "FOURTH_QUARTILE": "#6bd068"}

def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]

def fetch():
    u = gql("""query($u:String!){user(login:$u){
      createdAt followers{totalCount} pullRequests{totalCount} issues{totalCount}
      repositories(ownerAffiliations:OWNER,privacy:PUBLIC,first:100,
        orderBy:{field:STARGAZERS,direction:DESC}){totalCount nodes{stargazerCount}}
      contributionsCollection{totalCommitContributions totalPullRequestReviewContributions
        contributionCalendar{totalContributions weeks{contributionDays{
          date contributionCount contributionLevel}}}}}}""", u=USER)
    first = int(u["createdAt"][:4])
    total = 0
    for y in range(first, datetime.now(timezone.utc).year + 1):
        total += gql("""query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
          contributionsCollection(from:$f,to:$t){contributionCalendar{totalContributions}}}}""",
          u=USER, f=f"{y}-01-01T00:00:00Z", t=f"{y}-12-31T23:59:59Z"
        )["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    return u, first, total

def streaks(days):
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    # A day that is still in progress does not break the current streak.
    tail = days if days[-1]["contributionCount"] else days[:-1]
    current = 0
    for d in reversed(tail):
        if not d["contributionCount"]:
            break
        current += 1
    return longest, current

def rank(u):
    """Same estimate as the popular github-readme-stats project."""
    c = u["contributionsCollection"]
    exp = lambda x: 1 - 2 ** -x
    lognorm = lambda x: x / (1 + x)
    parts = [  # value, median, weight, curve
        (c["totalCommitContributions"], 250, 2, exp),
        (u["pullRequests"]["totalCount"], 50, 3, exp),
        (u["issues"]["totalCount"], 25, 1, exp),
        (c["totalPullRequestReviewContributions"], 2, 1, exp),
        (sum(r["stargazerCount"] for r in u["repositories"]["nodes"]), 50, 4, lognorm),
        (u["followers"]["totalCount"], 10, 1, lognorm)]
    top = (1 - sum(w * f(v / m) for v, m, w, f in parts) / sum(p[2] for p in parts)) * 100
    for limit, name in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100],
                           ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]):
        if top <= limit:
            return name, top
    return "C", top

def text(x, y, s, size=14, fill="#8b949e", anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}">{s}</text>'

def card(x, y, w, h):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#171b21" stroke="#30363d"/>'

def grade(v, good, excellent):
    return "Excellent" if v >= excellent else "Good" if v >= good else "Growing"

def render(u, first, total):
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    longest, current = streaks(days)
    repos = u["repositories"]["totalCount"]
    year = cal["totalContributions"]
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 850 760" width="850" height="760" '
         'font-family="Arial, Helvetica, sans-serif">',
         '<rect width="850" height="760" rx="12" fill="#0f1217"/>',
         text(20, 36, "GitHub activity", 17, "#6ea8fe")]

    cards = [("Contributions", f"{year:,}", "in the last year", grade(year, 500, 1500)),
             ("Longest streak", f"{longest} days", "in a row, last year", grade(longest, 7, 30)),
             ("Public repos", repos, "on GitHub", grade(repos, 10, 30)),
             ("Current streak", f"{current} days", "up to today", grade(current, 7, 30))]
    for i, (title, value, sub, label) in enumerate(cards):
        x = 20 + i * 205
        c = x + 97
        o += [card(x, 54, 195, 130), text(c, 82, title, 15, "#c9d1d9", "middle"),
              text(c, 122, value, 30, "#f0cf6e", "middle"),
              text(c, 146, sub, 12, anchor="middle"), text(c, 170, label, 13, "#6bd068", "middle")]

    o.append(text(20, 224, f"{year:,} contributions in the last year", 17, "#6ea8fe"))
    step = 810 / len(weeks)
    for i, w in enumerate(weeks):
        for d in w["contributionDays"]:
            row = date.fromisoformat(d["date"]).isoweekday() % 7  # Sunday on top
            o.append(f'<rect x="{20 + i * step:.1f}" y="{242 + row * 15}" width="{step - 3:.1f}" '
                     f'height="12" rx="3" fill="{LEVELS[d["contributionLevel"]]}"/>')

    months = {}
    for d in days:
        months[d["date"][:7]] = months.get(d["date"][:7], 0) + d["contributionCount"]
    last = list(months.items())[-12:]
    peak = max(v for _, v in last) or 1
    o.append(text(20, 375, "Monthly contributions"))
    for i, (m, v) in enumerate(last):
        x = 30 + i * 67
        h = max(v / peak * 90, 2)
        o += [f'<rect x="{x}" y="{492 - h:.1f}" width="36" height="{h:.1f}" rx="3" fill="#52a450"/>',
              text(x + 18, f"{485 - h:.1f}", v, 12, "#c9d1d9", "middle"),
              text(x + 18, 512, f"{m[5:]}/{m[2:4]}", 12, anchor="middle")]

    name, top = rank(u)
    o.append(text(20, 564, "GitHub rank and contributions", 17, "#6ea8fe"))
    for x, value, sub in [(20, name, f"Estimated rank (top {top:.0f}%)"),
                          (430, f"{total:,}", f"Total contributions since {first}")]:
        o += [card(x, 584, 400, 150), text(x + 200, 660, value, 38, "#f0cf6e", "middle"),
              text(x + 200, 704, sub, 14, anchor="middle")]
    return "\n".join(o + ["</svg>"])

if __name__ == "__main__":
    svg = render(*fetch())
    os.makedirs("assets", exist_ok=True)
    with open(OUT, "w") as f:
        f.write(svg)