"""Build the roadmap page (faya.togetherings.org/plans/) from the issues of every togetherings-org repository.

    python tools/build_roadmap.py -o _site                       read the issues on GitHub (GITHUB_TOKEN if set)
    python tools/build_roadmap.py -o _site --from FILE.json      read them from a file, for tests

The page is short until someone asks for more: what's in progress and just finished, then one row for each project, which
opens to show its issues. Above them are buttons (lessons, games, tools, and new things), a list of stages and kinds to
tick, and a search box (site/roadmap.js; without JavaScript, the rows still open).

Each open issue goes under one stage, decided by its labels (see README.md):
- "in progress" -> In progress; "planned" -> Planned; anything else -> Ideas.
- Issues labelled "question" (and nothing to say they're planned) are left off: they aren't plans.
- Closed issues show under Finished for `done_days` days, unless they were closed as not planned.
- An open issue labelled "status" ("<name>: where it stands") isn't under a stage: it's linked in its project's row, as
  the place that says how things stand.
- Labels that say what kind of issue it is (`kinds` in roadmap.json: bugs, accessibility ...) show as tags beside it.

Which group a project is in, its name, its icon, and the order come from the website's catalogue (its catalogue.json, by
address). `groups` in roadmap.json names the groups and says which of the catalogue's categories each has, and `extra` has
what isn't in the catalogue. The plans repository's own issues are "New things", with a row for each "area: <name>" label
(`areas` in roadmap.json, in that order; the rest come last, under "Other ideas").
Pull requests are left off: the issues say what they're for.

Visits can be counted with GoatCounter (goatcounter.com), which uses no cookies: set GOATCOUNTER_CODE (the Pages
workflow sets it from the organization's variable). The page then gets GoatCounter's script, and its footer shows
"Views for this page: 1,234 · stats by GoatCounter" from GoatCounter's public counter, linking to this page on the
dashboard (hidden until the count loads).

Standard library only. Writes index.html, roadmap.css, roadmap.js, and roadmap.json (the same data, for other tools).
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

# Each stage: its key, its heading, and the word for it after a number ("2 planned").
STAGES = [
    ("in-progress", "In progress", "in progress"),
    ("planned", "Planned", "planned"),
    ("ideas", "Ideas", "ideas"),
    ("done", "Finished", "finished"),
]
NEW = "plans"                # the repository whose issues are new things, not about one project
JUST_FINISHED = 4            # how many the page starts with, one for each project at most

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
    stages, status = {k: [] for k, _, _ in STAGES}, None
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
            "kinds": [k for k in config.get("kinds", {}) if k in labels],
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


def in_order(items):
    """[(item, whether it's a sub-issue)]: each sub-issue straight after its parent, when the parent is in the same list."""
    here = {i["number"] for i in items}
    out = []

    def add(item, sub):
        out.append((item, sub))
        for i in items:
            if i.get("parent") == item["number"] and i is not item:
                add(i, True)
    for i in items:
        if i.get("parent") not in here:
            add(i, False)
    return out


def make_rows(sections, config, catalogue):
    """[(group, [row])]: the page's groups in roadmap.json's order, each with a row for every project (or area)."""
    groups, extra = config["groups"], config.get("extra", {})
    group_of = {c: g["id"] for g in groups for c in g.get("categories", [])}
    fallback = next(g["id"] for g in groups if g.get("rest"))
    places = {key: n for n, key in enumerate(list(catalogue) + list(extra))}
    rows = {g["id"]: [] for g in groups}
    for s in sections:
        if s["repo"] == NEW:
            rows["new"] += _area_rows(s, config)
            continue
        entry = catalogue.get(s["repo"]) or extra.get(s["repo"]) or {}
        rows[group_of.get(entry.get("category"), fallback)].append(
            {"id": s["repo"], "name": entry.get("name") or s["name"], "icon": entry.get("icon"), "url": s["url"],
             "status": s["status"], "stages": s["stages"]})
    for group in rows:
        if group != "new":
            rows[group].sort(key=lambda r: places.get(r["id"], len(places)))
    return [(g, rows[g["id"]]) for g in groups if rows[g["id"]]]


def _area_rows(section, config):
    """The rows for new things: one for each area that has something, then what has no area."""
    areas, found = config.get("areas", {}), [i for v in section["stages"].values() for i in v]
    keys = list(areas) + sorted({i["area"] for i in found if i["area"] and i["area"] not in areas}) + [None]
    rows = []
    for key in keys:
        stages = {k: [i for i in v if i["area"] == key] for k, v in section["stages"].items()}
        if not any(stages.values()):
            continue
        query = "?q=" + urllib.parse.quote('is:issue label:"%s %s"' % (AREA, key)) if key else ""
        rows.append({"id": "new-" + re.sub(r"[^a-z0-9]+", "-", (key or "other").lower()),
                     "name": areas.get(key, key[:1].upper() + key[1:]) if key else "Other ideas",
                     "icon": None, "url": section["url"] + query, "status": None, "stages": stages})
    return rows


def _tags(item, config):
    return "".join(' <span class="tag tag-%s">%s</span>' % (k.replace(" ", "-"), esc(config["kinds"][k]["tag"]))
                   for k in item["kinds"])


def _row(row, group, config):
    counts, lists = [], []
    for key, title, word in STAGES:
        items = row["stages"][key]
        if not items:
            continue
        counts.append('<span class="n stage-%s" data-stage="%s"><b>%d</b> %s</span>'
                      % (key, key, len(items), "idea" if key == "ideas" and len(items) == 1 else word))
        lists.append('<div class="stage stage-%s" data-stage="%s"><h3>%s</h3><ul>%s</ul></div>' % (key, key, title, "".join(
            '<li%s data-kinds="%s"><a href="%s">%s</a>%s</li>'
            % (' class="sub"' if sub else "", esc("|".join(i["kinds"])), esc(i["url"]), esc(i["title"]), _tags(i, config))
            for i, sub in in_order(items))))
    if group["id"] == "new":
        icon = ""
    elif row["icon"]:
        icon = '<img src="%s" alt="" width="36" height="36">' % esc(row["icon"])
    else:                                    # a letter: a T for Faya Timetables
        icon = '<span class="letter" aria-hidden="true">%s</span>' % esc(re.sub(r"^(Faya|The) ", "", row["name"])[:1].upper())
    links = ('<a href="%s">Where it stands</a> ' % esc(row["status"]["url"])) if row["status"] else ""
    return ('<details class="row" id="%s"><summary>%s<span class="name">%s</span> <span class="counts">%s</span></summary>'
            '<div class="inside">%s<p class="links">%s<a href="%s">Every issue on GitHub</a></p></div></details>'
            % (esc(row["id"]), icon, esc(row["name"]), " ".join(counts), "".join(lists), links, esc(row["url"])))


def _now(groups):
    """The two boxes the page starts with: everything in progress, and what was finished last."""
    rows = [r for _, rs in groups for r in rs]
    going = [(i, r) for r in rows for i in r["stages"]["in-progress"]]
    done, seen = [], set()
    for i, r in sorted(((i, r) for r in rows for i in r["stages"]["done"]), key=lambda x: x[0]["closed"] or "", reverse=True):
        if r["id"] not in seen and len(done) < JUST_FINISHED:
            seen.add(r["id"])
            done.append((i, r))
    boxes = "".join(
        '<section class="stage-%s"><h2>%s</h2><ul>%s</ul></section>' % (key, title, "".join(
            '<li><a href="%s">%s</a> <span class="whose">%s</span></li>' % (esc(i["url"]), esc(i["title"]), esc(r["name"]))
            for i, r in items))
        for key, title, items in (("in-progress", "In progress", going), ("done", "Just finished", done)) if items)
    return '<div class="now">%s</div>' % boxes if boxes else ""


def _controls(groups, config):
    """The buttons, the stages and kinds to tick, and the search box. Hidden until roadmap.js runs."""
    buttons = '<button type="button" data-group="" aria-pressed="true">All</button>' + "".join(
        '<button type="button" data-group="%s" aria-pressed="false">%s</button>' % (esc(g["id"]), esc(g.get("button") or g["name"]))
        for g, _ in groups)
    rows = [r for _, rs in groups for r in rs]
    stages = [(k, title, sum(len(r["stages"][k]) for r in rows)) for k, title, _ in STAGES]
    kinds = [(k, v["name"], sum(k in i["kinds"] for r in rows for s, items in r["stages"].items() if s != "done"
                                for i in items)) for k, v in config.get("kinds", {}).items()]
    boxes = "".join(
        '<fieldset><legend>%s</legend>%s</fieldset>' % (legend, "".join(
            '<label><input type="checkbox" data-of="%s" value="%s"> <span class="what">%s</span> <span class="many">%d</span></label>'
            % (of, esc(k), esc(name), n) for k, name, n in choices if n))
        for of, legend, choices in (("stage", "Stage", stages), ("kind", "Kind", kinds)) if any(n for _, _, n in choices))
    return ('<div class="find" hidden><div class="groups" role="group" aria-label="Show">%s</div>'
            '<div class="pick"><button type="button" class="open" aria-expanded="false" aria-controls="choices">'
            '<span class="sr">Stages and kinds: </span><span class="chosen">Everything</span></button>'
            '<div class="choices" id="choices" hidden>%s</div></div>'
            '<input type="search" placeholder="Search the plans" aria-label="Search the plans"></div>\n'
            '<div class="found" hidden><p role="status"></p><button type="button" class="open-all">Open all</button>'
            '<button type="button" class="everything" hidden>Show everything</button></div>' % (buttons, boxes))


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


def _fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "togetherings-roadmap"})
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.read().decode("utf-8")


def read_catalogue(config, read=None):
    """The website's catalogue: {id: {"category", "name", "icon"}}, in its order. {} when it can't be read: the page is
    still made, with every project under one heading. ``read`` is for tests: it's given the address, and returns the text."""
    url = config["site"] + "catalogue.json"
    try:
        return {i["id"]: {"category": i["category"], "name": i["title"]["en"], "icon": i.get("icon")}
                for i in json.loads((read or _fetch)(url))["items"]}
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Note: no catalogue from %s (%r), so every project is under one heading." % (url, e), file=sys.stderr)
        return {}


def shared_parts(config, read=None):
    """The website's menu, footer, colours, and visit counter, from its shared.json, so this page has the same ones:
    {"head": ..., "menu": ..., "footer": ...}. {} when they can't be read: the page is still made, with a plain link
    back and its own counter. ``read`` is for tests: it's given the address, and returns the text."""
    url = config["site"] + "shared.json"
    try:
        parts = json.loads((read or _fetch)(url))["plans"]
        return {k: parts[k] for k in ("head", "menu", "footer")}
    except (OSError, ValueError, KeyError) as e:
        print("Note: no menu and footer from %s (%s), so the page has a plain link back." % (url, e), file=sys.stderr)
        return {}


def render(sections, config, now, goatcounter=None, shared=None, catalogue=None):
    if shared:                 # the website's parts count the visits and show the views too
        head, menu, footer, back = shared["head"], shared["menu"], shared["footer"], ""
    else:
        head, menu = tracker(goatcounter) if goatcounter else "", ""
        footer = '<footer class="wrap"><p>Made by %s.%s</p></footer>\n%s' % (
            esc(config["maker"]), views(goatcounter) if goatcounter else "", VIEWS_SCRIPT if goatcounter else "")
        back = '<p class="back"><a href="%s">All the games</a></p>\n' % esc(config["site"])
    org = config["org"]
    idea_url = "https://github.com/%s/plans/issues/new/choose" % org
    if not catalogue:            # nothing says which are lessons, games, or tools
        config = dict(config, groups=[dict(g, name="Games and tools", button="Games and tools") if g.get("rest") else g
                                      for g in config["groups"]], extra={})
    groups = make_rows(sections, config, catalogue or {})
    # The new things have the plans repository's name, so old links to #plans still work.
    body = "\n".join('<section class="group" data-group="%s"%s><h2>%s</h2><div class="rows">%s</div></section>'
                     % (esc(g["id"]), ' id="plans"' if g["id"] == "new" else "", esc(g["name"]),
                        "".join(_row(r, g, config) for r in rows)) for g, rows in groups)
    board = (' or on the <a href="%s">project board</a>' % esc(config["board"])) if config.get("board") else ""
    nothing = '<p class="nothing">Nothing is planned yet.</p>' if not sections else ""
    controls = _controls(groups, config) if groups else ""
    return """<!DOCTYPE html>
<html lang="en" class="teal">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s, %(maker)s</title>
<meta name="description" content="What's in progress, what's planned, and ideas for %(maker)s' games and tools.">
<link rel="canonical" href="%(url)s">
%(head)s<link rel="stylesheet" href="roadmap.css">
</head>
<body>
<a class="skip" href="#main">Skip to the plans</a>
%(menu)s<header class="top"><div class="wrap">
%(back)s<h1>%(title)s</h1>
<p class="intro">What's in progress, what's planned, and ideas for every game and tool. Have an idea, or found a problem?
<a href="%(idea)s">Tell us</a>.</p>
</div></header>
<main id="main" class="wrap">
%(nothing)s%(controls)s
%(started)s
<p class="nothing" id="nothing" hidden>Nothing matches. Try fewer words or choices.</p>
%(body)s
</main>
<p class="wrap updated">Updated %(date)s. Every item is an issue on GitHub%(board)s.</p>
%(footer)s<script src="roadmap.js"></script>
</body>
</html>
""" % {"title": esc(config["title"]), "maker": esc(config["maker"]), "url": esc(config["url"]),
       "head": head, "menu": menu, "footer": footer, "back": back, "idea": esc(idea_url), "controls": controls,
       "started": _now(groups), "body": body,
       "date": "%d %s" % (now.day, now.strftime("%B %Y")), "board": board, "nothing": nothing}


def build(out_dir, source, config, now=None, goatcounter=None, shared=None, catalogue=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    goatcounter = goatcounter_code(goatcounter)
    sections = collect(source, config, now)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(render(sections, config, now, goatcounter, shared, catalogue))
    with open(os.path.join(out_dir, "roadmap.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sections": sections}, f, ensure_ascii=False, indent=1)
    for name in ("roadmap.css", "roadmap.js"):
        shutil.copy(os.path.join(ROOT, "site", name), os.path.join(out_dir, name))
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
        sections = build(args.out, source, config, goatcounter=args.goatcounter, shared=shared_parts(config),
                         catalogue=read_catalogue(config))
    except RoadmapError as e:
        sys.exit("Couldn't build the roadmap: %s" % e)
    print("Wrote %s: %d repositories, %d items." % (args.out, len(sections),
          sum(len(v) for s in sections for v in s["stages"].values())))


if __name__ == "__main__":
    main()
