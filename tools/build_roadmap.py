"""Build the roadmap page (faya.togetherings.org/plans/) from the issues of every togetherings-org repository.

    python tools/build_roadmap.py -o _site                       read the issues on GitHub (GITHUB_TOKEN if set)
    python tools/build_roadmap.py -o _site --from FILE.json      read them from a file, for tests

Each open issue goes under one stage, decided by its labels (see README.md):
- "in progress" -> Being made; "planned" -> Planned; "bug" -> Problems to fix; anything else -> Ideas.
- Issues labelled "question" (and nothing to say they're planned) are left off: they aren't plans.
- Closed issues show under Done lately for `done_days` days, unless they were closed as not planned.
- An open issue labelled "status" ("<name>: where it stands") isn't under a stage: it's linked by the repository's
  heading, as the place that says how things stand.
- Within a stage, issues with an "area: <name>" label are grouped under that area's heading (`areas` in
  roadmap.json, in that order; the rest come last, under "Other"). A sub-issue is listed under its parent issue when
  both are in the same stage.
Pull requests are left off: the issues say what they're for.

Visits can be counted with GoatCounter (goatcounter.com), which uses no cookies: set GOATCOUNTER_CODE (the Pages
workflow sets it from the organization's variable). The page then gets GoatCounter's script, and its footer shows
"Views for this page: 1,234 · stats by GoatCounter" from GoatCounter's public counter, linking to this page on the
dashboard (hidden until the count loads).

Standard library only. Writes index.html, roadmap.css and roadmap.json (the same data, for other tools).
"""

import argparse
import datetime
import html
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STAGES = [
    ("in-progress", "Being made"),
    ("planned", "Planned"),
    ("bugs", "Problems to fix"),
    ("ideas", "Ideas"),
    ("done", "Done lately"),
]


AREA = "area:"

GOATCOUNTER_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,49}$")


class RoadmapError(Exception):
    pass


class GitHubSource:
    """Reads the organization's public repositories and their issues from GitHub's API."""

    def __init__(self, org, token=None):
        self.org, self.token = org, token

    def _get(self, path):
        items, url = [], "https://api.github.com" + path
        while url:
            headers = {"Accept": "application/vnd.github+json", "User-Agent": "togetherings-roadmap"}
            if self.token:
                headers["Authorization"] = "Bearer " + self.token
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                    items += json.load(r)
                    url = _next_link(r.headers.get("Link", ""))
            except urllib.error.HTTPError as e:
                raise RoadmapError("%s answered %s" % (url, e.code))
        return items

    def repos(self):
        return [r for r in self._get("/orgs/%s/repos?type=public&per_page=100" % self.org) if not r.get("archived")]

    def issues(self, repo):
        return self._get("/repos/%s/%s/issues?state=all&per_page=100" % (self.org, repo))


class LocalSource:
    """The same, from a file: {"repos": [{"name": ...}, ...], "issues": {"<repo>": [...]}}."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.data = json.load(f)

    def repos(self):
        return self.data["repos"]

    def issues(self, repo):
        return self.data["issues"].get(repo, [])


def _next_link(header):
    for part in header.split(","):
        if 'rel="next"' in part:
            return part[part.index("<") + 1:part.index(">")]
    return None


def _when(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)


def stage_of(issue, now, done_days):
    """The stage an issue is shown under, or None to leave it off."""
    labels = {l["name"] if isinstance(l, dict) else l for l in issue.get("labels", [])}
    if issue.get("state") == "closed":
        if issue.get("state_reason") == "not_planned" or labels & {"duplicate", "invalid", "wontfix"}:
            return None
        closed = issue.get("closed_at")
        if closed and now - _when(closed) <= datetime.timedelta(days=done_days):
            return "done"
        return None
    if "in progress" in labels:
        return "in-progress"
    if "planned" in labels:
        return "planned"
    if labels & {"duplicate", "invalid", "wontfix"}:
        return None
    if "bug" in labels:
        return "bugs"
    if "question" in labels:
        return None
    return "ideas"


def collect(source, config, now):
    """Every repository with something to show, in the page's order, each with its issues by stage."""
    names, skip = config.get("names", {}), set(config.get("skip", []))
    order = list(names)
    repos = sorted((r for r in source.repos() if r["name"] not in skip),
                   key=lambda r: (order.index(r["name"]) if r["name"] in order else len(order), r["name"].lower()))
    parts = config.get("parts", {})
    sections = []
    for repo in repos:
        issues = [i for i in source.issues(repo["name"]) if "pull_request" not in i]
        base = "https://github.com/%s/%s" % (config["org"], repo["name"])
        mine = parts.get(repo["name"], [])
        part_labels = {p["label"] for p in mine}
        rest = [i for i in issues if not (_labels(i) & part_labels)]
        groups = [(repo["name"], names.get(repo["name"], repo["name"]), base + "/issues", rest)]
        # Games that live inside another repository (Wiki Blaze in edugame-hub) get their own sections, from a label.
        for part in mine:
            groups.append((part["label"], part["name"], base + "/issues?q=" + urllib.parse.quote("label:" + part["label"]),
                           [i for i in issues if part["label"] in _labels(i)]))
        for key, name, url, group in groups:
            section = _section(key, name, url, group, now, config, repo["name"])
            if section:
                sections.append(section)
    return sections


def _labels(issue):
    return {l["name"] if isinstance(l, dict) else l for l in issue.get("labels", [])}


def _section(key, name, url, issues, now, config, repo):
    """One section of the page: its issues by stage, and its "where it stands" issue. None when it has nothing."""
    stages, status = {k: [] for k, _ in STAGES}, None
    for issue in issues:
        labels = _labels(issue)
        if "status" in labels:
            if issue.get("state") == "open" and (status is None or issue["number"] < status["number"]):
                status = {"number": issue["number"], "title": issue["title"], "url": issue["html_url"]}
            continue
        stage = stage_of(issue, now, config.get("done_days", 60))
        if stage is None:
            continue
        areas = sorted(l[len(AREA):].strip() for l in labels if l.startswith(AREA))
        stages[stage].append({
            "number": issue["number"], "title": issue["title"], "url": issue["html_url"],
            "area": areas[0] if areas else None, "parent": _parent(issue, config["org"], repo),
            "from_claude": "from-claude" in labels, "translation": "translation" in labels,
            "updated": issue.get("updated_at"), "closed": issue.get("closed_at"),
        })
    if not any(stages.values()) and status is None:
        return None
    for k, items in stages.items():
        if k == "done":
            items.sort(key=lambda i: i["closed"] or "", reverse=True)
        else:
            items.sort(key=lambda i: i["number"])
    return {"repo": key, "name": name, "url": url, "status": status, "stages": stages}


def _parent(issue, org, repo):
    """The number of the issue's parent issue, when the parent is in the same repository."""
    url = issue.get("parent_issue_url") or ""
    prefix = "https://api.github.com/repos/%s/%s/issues/" % (org, repo)
    if url.lower().startswith(prefix.lower()) and url[len(prefix):].isdigit():
        return int(url[len(prefix):])
    return None


def esc(text):
    return html.escape(str(text), quote=True)


def group_by_area(items, areas):
    """[(heading, items)]: the areas in roadmap.json's order, then any others by name, then "Other". A single
    (None, items) when no item has an area."""
    if not any(i.get("area") for i in items):
        return [(None, items)]
    keys = list(areas) + sorted({i["area"] for i in items if i.get("area") and i["area"] not in areas})
    groups = [(areas.get(k, k[:1].upper() + k[1:]), [i for i in items if i.get("area") == k]) for k in keys]
    groups.append(("Other", [i for i in items if not i.get("area")]))
    return [(name, group) for name, group in groups if group]


def _item(i, children):
    notes = []
    if i["from_claude"]:
        notes.append('<span class="chip">Suggested by Claude</span>')
    if i["translation"]:
        notes.append('<span class="chip">Translation</span>')
    sub = ('<ul class="subs">%s</ul>' % "".join(_item(c, []) for c in children)) if children else ""
    return ('<li><a href="%s">%s</a>%s%s</li>'
            % (esc(i["url"]), esc(i["title"]), (" " + " ".join(notes)) if notes else "", sub))


def _list(items):
    """A list of issues, with each sub-issue under its parent when the parent is in the same list."""
    here = {i["number"] for i in items}
    children = {}
    for i in items:
        if i.get("parent") in here:
            children.setdefault(i["parent"], []).append(i)
    return "<ul>%s</ul>" % "".join(_item(i, children.get(i["number"], []))
                                   for i in items if i.get("parent") not in here)


def goatcounter_code(given):
    """The GoatCounter code to use, or None for no counting."""
    code = (given or "").strip().lower()
    if not code:
        return None
    if not GOATCOUNTER_RE.match(code):
        raise RoadmapError("a GoatCounter code is the part before .goatcounter.com, like 'togetherings'")
    return code


def tracker(code):
    return ('<!-- Visits are counted with GoatCounter (no cookies). -->\n'
            '<script data-goatcounter="https://%s.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>\n'
            % code)


def views(code):
    """The footer's line with this page's views, filled in and shown by its script once GoatCounter answers."""
    return (' <span id="gc-views" style="display:none">Views for this page: <span class="gc-views-n"></span> &middot; '
            '<a href="https://%s.goatcounter.com/">stats by GoatCounter</a></span>' % code)


VIEWS_SCRIPT = """<script>
  // Shows this page's views from GoatCounter's public counter, with a link to this page on the dashboard.
  // Stays hidden if the counter can't be read (no script, an ad blocker, or a page with no views yet).
  (function () {
    var box = document.getElementById("gc-views"), tries = 0;
    if (!box || !window.XMLHttpRequest) return;
    function show() {
      var gc = window.goatcounter, tag = document.querySelector("script[data-goatcounter]");
      if (!gc || !gc.get_data || !tag) {
        if (++tries < 50) setTimeout(show, 200);
        return;
      }
      var base = tag.getAttribute("data-goatcounter").replace(/count$/, ""), path = gc.get_data().p;
      var x = new XMLHttpRequest();
      x.open("GET", base + "counter/" + encodeURIComponent(path) + ".json");
      x.onload = function () {
        var n;
        try { n = String(JSON.parse(x.responseText).count).replace(/[^0-9]/g, ""); } catch (e) { return; }
        if (x.status !== 200 || !n) return;
        var lang = document.documentElement.lang || "en";
        box.querySelector(".gc-views-n").textContent = Number(n).toLocaleString(lang);
        box.querySelector("a").href = base + "?filter=" + encodeURIComponent("at:start at:end in:path " + path);
        box.style.display = "";
      };
      x.send();
    }
    show();
  })();
</script>
"""


def shared_parts(config, read=None):
    """The website's menu, footer, colours, and visit counter, from its shared.json, so this page has the same ones:
    {"head": ..., "menu": ..., "footer": ...}. {} when they can't be read: the page is still made, with a plain link
    back and its own counter. ``read`` is for tests: it's given the address, and returns the text."""
    url = config["site"] + "shared.json"
    try:
        if read:
            text = read(url)
        else:
            request = urllib.request.Request(url, headers={"User-Agent": "togetherings-roadmap"})
            with urllib.request.urlopen(request, timeout=30) as r:
                text = r.read().decode("utf-8")
        parts = json.loads(text)["plans"]
        return {k: parts[k] for k in ("head", "menu", "footer")}
    except (OSError, ValueError, KeyError) as e:
        print("Note: no menu and footer from %s (%s), so the page has a plain link back." % (url, e), file=sys.stderr)
        return {}


def render(sections, config, now, goatcounter=None, shared=None):
    if shared:                 # the website's parts count the visits and show the views too
        head, menu, footer, back = shared["head"], shared["menu"], shared["footer"], ""
    else:
        head, menu = tracker(goatcounter) if goatcounter else "", ""
        footer = '<footer class="wrap"><p>Made by %s.%s</p></footer>\n%s' % (
            esc(config["maker"]), views(goatcounter) if goatcounter else "", VIEWS_SCRIPT if goatcounter else "")
        back = '<p class="back"><a href="%s">All the games</a></p>\n' % esc(config["site"])
    org = config["org"]
    idea_url = "https://github.com/%s/plans/issues/new/choose" % org
    jump = "".join('<li><a href="#%s">%s <span class="count">%d</span></a></li>'
                   % (esc(s["repo"]), esc(s["name"]), sum(len(v) for k, v in s["stages"].items() if k != "done"))
                   for s in sections)
    body = []
    for s in sections:
        columns = []
        for key, title in STAGES:
            items = s["stages"][key]
            if not items:
                continue
            groups = group_by_area(items, config.get("areas", {}))
            if len(groups) == 1 and groups[0][0] is None:
                inner, grouped = _list(items), ""
            else:
                inner = '<div class="areas">%s</div>' % "".join(
                    '<div class="area"><h4>%s</h4>%s</div>' % (esc(name), _list(group)) for name, group in groups)
                grouped = " grouped"
            columns.append('<div class="stage stage-%s%s"><h3>%s</h3>%s</div>' % (key, grouped, title, inner))
        status = ('<p class="status"><a href="%s">Where it stands</a></p>' % esc(s["status"]["url"])) if s["status"] else ""
        stages = '<div class="stages">%s</div>' % "".join(columns) if columns else ""
        body.append('<section class="repo" id="%s"><h2>%s</h2>%s%s'
                    '<p class="more"><a href="%s">Every issue on GitHub</a></p></section>'
                    % (esc(s["repo"]), esc(s["name"]), status, stages, esc(s["url"])))
    board = (' or on the <a href="%s">project board</a>' % esc(config["board"])) if config.get("board") else ""
    nothing = '<p class="nothing">Nothing is planned yet.</p>' if not sections else ""
    return """<!DOCTYPE html>
<html lang="en" class="teal">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s, %(maker)s</title>
<meta name="description" content="What's being made, what's planned, and ideas for %(maker)s' games and tools.">
<link rel="canonical" href="%(url)s">
%(head)s<link rel="stylesheet" href="roadmap.css">
</head>
<body>
<a class="skip" href="#main">Skip to the plans</a>
%(menu)s<header class="top"><div class="wrap">
%(back)s<h1>%(title)s</h1>
<p class="intro">What's being made, what's planned, and ideas for every game and tool. It comes straight from the
issues on GitHub, so it's always up to date. Have an idea, or found a problem? <a href="%(idea)s">Tell us</a>.</p>
</div></header>
<main id="main" class="wrap">
%(nothing)s<nav aria-label="Games and tools"><ul class="jump">%(jump)s</ul></nav>
%(body)s
</main>
<p class="wrap updated">Updated %(date)s. Every item is an issue on GitHub%(board)s.</p>
%(footer)s</body>
</html>
""" % {"title": esc(config["title"]), "maker": esc(config["maker"]), "url": esc(config["url"]),
       "head": head, "menu": menu, "footer": footer, "back": back, "idea": esc(idea_url), "jump": jump, "body": "\n".join(body),
       "date": "%d %s" % (now.day, now.strftime("%B %Y")), "board": board, "nothing": nothing}


def build(out_dir, source, config, now=None, goatcounter=None, shared=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    goatcounter = goatcounter_code(goatcounter)
    sections = collect(source, config, now)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(render(sections, config, now, goatcounter, shared))
    with open(os.path.join(out_dir, "roadmap.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sections": sections}, f, ensure_ascii=False, indent=1)
    shutil.copy(os.path.join(ROOT, "site", "roadmap.css"), os.path.join(out_dir, "roadmap.css"))
    return sections


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the roadmap page from the organization's issues.")
    parser.add_argument("-o", "--out", default="_site", help="where to write the page (default _site)")
    parser.add_argument("--from", dest="source", help="read repositories and issues from this JSON file")
    parser.add_argument("--goatcounter", default=os.environ.get("GOATCOUNTER_CODE") or None,
                        help="count visits with this GoatCounter code (or set GOATCOUNTER_CODE)")
    args = parser.parse_args(argv)
    with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
        config = json.load(f)
    source = LocalSource(args.source) if args.source else GitHubSource(config["org"], os.environ.get("GITHUB_TOKEN"))
    try:
        sections = build(args.out, source, config, goatcounter=args.goatcounter, shared=shared_parts(config))
    except RoadmapError as e:
        sys.exit("Couldn't build the roadmap: %s" % e)
    print("Wrote %s: %d repositories, %d items." % (args.out, len(sections),
          sum(len(v) for s in sections for v in s["stages"].values())))


if __name__ == "__main__":
    main()
