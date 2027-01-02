"""Build a roadmap page from the issues of every togetherings-org repository: faya.games/plans/, or faya.spot/site/plans/.

    python tools/build_roadmap.py -o _site --page faya-spot      the page for Faya Spot (without --page, for Faya Games)
    python tools/build_roadmap.py -o _site                       read the issues on GitHub (GITHUB_TOKEN if set)
    python tools/build_roadmap.py -o _site --from FILE.json      read them from a file, for tests

The page is short until someone asks for more: what's in progress and just finished, then one row for each project, which
opens to show its issues. Above them are buttons (lessons, games, tools, and new things), a list of stages and kinds to
tick, and a search box (site/roadmap.js; without JavaScript, the rows still open).

Each open issue goes under one stage, decided by its labels (see README.md):
- "in progress" -> In progress; "planned" -> Planned; anything else -> Ideas.
- Issues labelled "question" (and nothing to say they're planned) are left off: they aren't plans.
- Closed issues show under Finished for `done_days` days, unless they were closed as not planned.
- An open issue labelled "status" ("<name>: current progress") isn't under a stage: its version and what's next are in a
  box at the top of its project's row. README.md says what goes in these issues, and check_status() finds the ones that
  don't keep to it (--problems FILE writes the list, for the Pages workflow).
- Labels that say what kind of issue it is (`kinds` in roadmap.json: bugs, accessibility ...) show as tags beside it.

There's one page for each website (`pages` in roadmap.json), and every issue is on at least one: a project is on the page that names
it, or else on the first page, and one of the plans repository's own issues is on every page that has one of its areas (or on
both, when it has none). Each page links to the other.

Which group a project is in, its name, its icon, and the order come from the website's catalogue (its catalogue.json, by
address). `groups` in roadmap.json names the groups and says which of the catalogue's categories each has, and `extra` has
what isn't in the catalogue. The plans repository's own issues are "New things", with a row for each "area: <name>" label
(`areas` in roadmap.json, in that order; the rest come last, under "Other ideas").
Pull requests are left off: the issues say what they're for.

Visits can be counted with GoatCounter (goatcounter.com), which uses no cookies: set GOATCOUNTER_CODE (the Pages
workflow sets it from the organization's variable). The page then gets GoatCounter's script, and its footer shows
"Views for this page: 1,234 · stats by GoatCounter" from GoatCounter's public counter, linking to this page on the
dashboard (hidden until the count loads).

Searching looks in titles, tags, and issue numbers, and in the descriptions once search.json (the words in each) loads.

Standard library only. Writes index.html, roadmap.css, roadmap.js, search.json, and roadmap.json (the same data, for other tools).
"""

import argparse
import datetime
import html
import json
import os
import re
import shutil
import sys
import unicodedata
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
STATUS_PARTS = ("Version", "Next", "Done")     # what a "current progress" issue has, and nothing else
STATUS_LONGEST = 2000                          # characters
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

    def releases(self, repo):
        return self._get("/repos/%s/%s/releases?per_page=100" % (self.org, repo))


class LocalSource:
    """The same, from a file: {"repos": [{"name": ...}, ...], "issues": {"<repo>": [...]}}."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.data = json.load(f)

    def repos(self):
        return self.data["repos"]

    def issues(self, repo):
        return self.data["issues"].get(repo, [])

    def releases(self, repo):
        return self.data.get("releases", {}).get(repo, [])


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


def page_config(config, page=None):
    """The settings for one page: everything in roadmap.json, with that page's own on top. ``elsewhere`` has the projects that
    only another page has, each with that page's address. A page with ``everything`` shows every project."""
    pages = config["pages"]
    page = page or next(iter(pages))
    out = dict(config, **pages[page])
    out["page"], out["all"] = page, out.get("everything", False)
    out["first"] = page == next(iter(pages))
    out["groups"] = [dict(g, projects=_projects(pages[g["page"]])) if "page" in g else g for g in out["groups"]]
    out["projects"] = _projects(out)
    out["elsewhere"] = {} if out["all"] else {p: other["url"] for name, other in pages.items() if name != page for p in _projects(other)}
    if out["all"]:                 # the other pages' icons and names, from their own addresses
        extra = {}
        for other in pages.values():
            for p, entry in other.get("extra", {}).items():
                extra[p] = dict(entry, **({"icon": urllib.parse.urljoin(other["url"], entry["icon"])} if entry.get("icon") else {}))
        out["extra"] = extra
    return out


def _projects(page):
    """The projects a page names in its own groups."""
    return [p for g in page["groups"] for p in g.get("projects", [])]


def other_pages(config):
    """The sentence under a page's introduction, with its links to the other pages."""
    parts = re.split(r"\{([\w-]+):([^}]+)\}", config["other"])
    return "".join(esc(text) + ('<a href="%s">%s</a>' % (esc(config["pages"][page]["url"]), esc(words)) if page else "")
                   for text, page, words in zip(parts[::3], parts[1::3] + [None], parts[2::3] + [None]))


def on_page(sections, config):
    """What one page shows of collect()'s sections: its own projects, and the new things in its areas."""
    known = {a for p in config["pages"].values() for a in p["areas"]}
    out = []
    for s in sections:
        if s["repo"] == NEW:
            stages = {k: [i for i in items if _on_page(i["areas"], config, known)] for k, items in s["stages"].items()}
            if any(stages.values()):
                out.append(dict(s, stages=stages))
        elif config["all"] or (s["repo"] not in config["elsewhere"] if config["first"] else s["repo"] in config["projects"]):
            out.append(s)
    return out


def _on_page(areas, config, known):
    """Whether an issue's areas put it on this page. One with no area that a page knows is on every page."""
    areas = [a for a in areas if a in known]
    return not areas or any(a in config["areas"] for a in areas)


def collect(source, config, now, only=None):
    """Every repository with something to show, in the page's order, each with its issues by stage. ``only``: the names of the
    repositories to read, when a page doesn't need the others."""
    names, skip = config.get("names", {}), set(config.get("skip", []))
    order = list(names)
    repos = sorted((r for r in source.repos() if r["name"] not in skip and (only is None or r["name"] in only)),
                   key=lambda r: (order.index(r["name"]) if r["name"] in order else len(order), r["name"].lower()))
    parts = config.get("parts", {})
    sections = []
    for repo in repos:
        everything = source.issues(repo["name"])
        closed = {i["number"] for i in everything if i.get("state") == "closed"}       # pull requests too
        issues = [i for i in everything if "pull_request" not in i]
        released = latest_release(source.releases(repo["name"])) if issues else None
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
                section.update(closed=closed, release=released if key == repo["name"] else None)
                sections.append(section)
    return sections


def _labels(issue):
    return {l["name"] if isinstance(l, dict) else l for l in issue.get("labels", [])}


def latest_release(releases):
    """The newest published version ("0.6.0"), or None. Releases of other files (faya-spot's ZIM files) don't count."""
    tags = [r["tag_name"] for r in releases if not r.get("draft") and re.match(r"v\d", r["tag_name"])]
    return max((t[1:] for t in tags), key=lambda t: tuple(int(n) for n in re.findall(r"\d+", t)), default=None)


def status_parts(body):
    """{"Version": its text, "Next": ..., "Done": ...}: the parts of a "current progress" issue that are there."""
    found = re.split(r"^\*\*(%s)(?::\*\*|\*\*)" % "|".join(STATUS_PARTS), (body or "").replace("\r", ""), flags=re.M)
    return {name: re.split(r"^---", text, flags=re.M)[0].strip() for name, text in zip(found[1::2], found[2::2])}


def words_of(text):
    """The words in an issue's description, once each, in lower case without accents: what search.json has."""
    text = re.sub(r"https?://\S+|Generated by \[Claude Code\]", " ", text or "")
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(sorted({w for w in re.findall(r"[^\W_]{2,}", text) if not w.isdigit()}))


def _section(key, name, url, issues, now, config, repo):
    """One section of the page: its issues by stage, and its "current progress" issue. None when it has nothing."""
    stages, status, statuses = {k: [] for k, _, _ in STAGES}, None, 0
    for issue in issues:
        labels = _labels(issue)
        if "status" in labels:
            if issue.get("state") == "open":
                statuses += 1
                if status is None or issue["number"] < status["number"]:
                    status = {"number": issue["number"], "title": issue["title"], "url": issue["html_url"],
                              "id": "%s#%d" % (repo, issue["number"]), "updated": issue.get("updated_at"),
                              "body": issue.get("body") or ""}
            continue
        stage = stage_of(issue, now, config.get("done_days", 60))
        if stage is None:
            continue
        areas = sorted(l[len(AREA):].strip() for l in labels if l.startswith(AREA))
        stages[stage].append({
            "number": issue["number"], "title": issue["title"], "url": issue["html_url"],
            "id": "%s#%d" % (repo, issue["number"]), "words": words_of(issue.get("body")),
            "areas": areas, "parent": _parent(issue, config["org"], repo),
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
    return {"repo": key, "name": name, "url": url, "status": status, "statuses": statuses, "stages": stages}


def check_status(sections, config):
    """What's wrong with the "current progress" issues, as [(project, its issue's address or None, what to do)]."""
    closed = {s["repo"]: s["closed"] for s in sections}
    out = []
    for s in sections:
        if s["repo"] == NEW:
            continue
        status, found = s["status"], []
        if status is None:
            out.append((s["name"], None, 'It has no "current progress" issue: open one with the label `status`.'))
            continue
        if s["statuses"] > 1:
            found.append("It has %d open issues with the label `status`: keep one." % s["statuses"])
        parts = status_parts(status["body"])
        missing = [p for p in STATUS_PARTS if not parts.get(p)]
        if missing:
            found.append("It has no %s." % " or ".join("**%s:**" % p for p in missing))
        if len(status["body"]) > STATUS_LONGEST:
            found.append("It's {:,} characters long, and the most is {:,}: give what's still to do issues of its own, and "
                         "move reference to the repository's `docs/`.".format(len(status["body"]), STATUS_LONGEST))
        if s["release"] and parts.get("Version") and s["release"] not in parts["Version"]:
            found.append("**Version** doesn't mention %s, the latest release." % s["release"])
        for repo, number in _refs(parts.get("Next", ""), config["org"], status["id"].split("#")[0]):
            if number in closed.get(repo, ()):
                found.append("**Next** mentions %s#%d, which is closed." % (repo, number))
        out += [(s["name"], status["url"], f) for f in found]
    return out


def problems_page(problems):
    """The text of the issue that lists them (the Pages workflow opens it, keeps it up to date, and closes it)."""
    lines = ["Each project has one issue that says how it's going: its version, what's next, and what's done "
             "([what goes there](https://github.com/togetherings-org/plans#current-progress)). These need tidying:", ""]
    for name, url, what in problems:
        lines.append("- **%s:** %s" % ("[%s](%s)" % (name, url) if url else name, what))
    return "\n".join(lines + ["", "This list is made each time the plans page is built. The issue closes by itself once "
                              "everything here is done.", ""])


REF = re.compile(r"(?<![\w/&])(?:(?:([\w.-]+)/)?([\w.-]+))?#(\d+)\b")


def _refs(text, org, repo):
    """[(repository, number)]: the issues a text mentions, like #12, plans#12, or togetherings-org/plans#12."""
    return [(m.group(2) or repo, int(m.group(3))) for m in REF.finditer(text) if m.group(1) in (None, org)]


def inline(text, org, repo):
    """A line of an issue as HTML: bold, code, links, and mentions of issues. Everything else is plain text."""
    kept = []

    def keep(out):
        kept.append(out)
        return "\0%d\0" % (len(kept) - 1)

    text = " ".join(text.replace("\0", "").split())
    text = re.sub(r"`([^`]+)`", lambda m: keep("<code>%s</code>" % esc(m.group(1))), text)
    text = re.sub(r"\[([^\]]+)\]\((https://[^\s)]+)\)",
                  lambda m: keep('<a href="%s">%s</a>' % (esc(m.group(2)), esc(m.group(1)))), text)
    text = REF.sub(lambda m: keep('<a href="https://github.com/%s/%s/issues/%s">%s#%s</a>' % (
        esc(m.group(1) or org), esc(m.group(2) or repo), m.group(3), esc(m.group(2) or ""), m.group(3))), text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(text))
    return re.sub("\0([0-9]+)\0", lambda m: kept[int(m.group(1))], text)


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
    named = {p: g["id"] for g in groups for p in g.get("projects", [])}
    fallback = next((g["id"] for g in groups if g.get("rest")), None)
    places = {key: n for n, key in enumerate(dict.fromkeys(list(named) + list(catalogue) + list(extra)))}
    rows = {g["id"]: [] for g in groups}
    for s in sections:
        if s["repo"] == NEW:
            rows["new"] += _area_rows(s, config)
            continue
        entry = dict(catalogue.get(s["repo"], {}), **extra.get(s["repo"], {}))
        rows[named.get(s["repo"]) or group_of.get(entry.get("category"), fallback)].append(
            {"id": s["repo"], "name": entry.get("name") or s["name"], "icon": entry.get("icon"), "url": s["url"],
             "status": s["status"], "release": s.get("release"), "stages": s["stages"]})
    for group in rows:
        if group != "new":
            rows[group].sort(key=lambda r: places.get(r["id"], len(places)))
    return [(g, rows[g["id"]]) for g in groups if rows[g["id"]]]


def _area_rows(section, config):
    """The rows for new things: one for each area that has something, then what has no area. An issue with several of the page's
    areas is in the first one's row."""
    areas, found = config["areas"], [i for v in section["stages"].values() for i in v]
    elsewhere = {a for p in config["pages"].values() for a in p["areas"]} - set(areas)
    keys = list(areas) + sorted({a for i in found for a in i["areas"]} - set(areas) - elsewhere) + [None]
    place = {(i["number"]): next((k for k in keys if k in i["areas"]), None) for i in found}
    rows = []
    for key in keys:
        stages = {k: [i for i in v if place[i["number"]] == key] for k, v in section["stages"].items()}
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
            '<li%s data-issue="%s" data-kinds="%s"><a href="%s">%s</a>%s</li>'
            % (' class="sub"' if sub else "", esc(i["id"]), esc("|".join(i["kinds"])), esc(i["url"]), esc(i["title"]), _tags(i, config))
            for i, sub in in_order(items))))
    if group["id"] == "new":
        icon = ""
    elif row["icon"]:
        icon = '<img src="%s" alt="" width="36" height="36">' % esc(row["icon"])
    else:                                    # a letter: a T for Faya Timetables
        icon = '<span class="letter" aria-hidden="true">%s</span>' % esc(re.sub(r"^(Faya|The) ", "", row["name"])[:1].upper())
    return ('<details class="row" id="%s"><summary>%s<span class="name">%s</span> <span class="counts">%s</span></summary>'
            '<div class="inside">%s%s<p class="links"><a href="%s">Every issue on GitHub</a></p></div></details>'
            % (esc(row["id"]), icon, esc(row["name"]), " ".join(counts), _progress(row, config) if row["status"] else "",
               "".join(lists), esc(row["url"])))


def _progress(row, config):
    """The box at the top of a row: its version and what's next, from its "current progress" issue. When a newer version is
    out than the issue says, the version comes from the release."""
    status, repo = row["status"], row["status"]["id"].split("#")[0]
    parts = status_parts(status["body"])
    version, following = (parts.get(p, "").split("\n\n")[0] for p in ("Version", "Next"))
    if row["release"] and row["release"] not in version:
        version = "%s is out." % row["release"]
    lines = "".join("<p><b>%s:</b> %s</p>" % (name, inline(text, config["org"], repo))
                    for name, text in (("Version", version), ("Next", following)) if text)
    when = _when(status["updated"]) if status["updated"] else None
    return ('<div class="progress" data-issue="%s"><h3>Current progress</h3>%s<p class="rest"><a href="%s">What\'s done, and '
            'the rest</a>%s</p></div>' % (esc(status["id"]), lines, esc(status["url"]),
                                         " &middot; updated %d %s" % (when.day, when.strftime("%B %Y")) if when else ""))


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
            '<span class="sr" hidden>Filters: </span><span class="chosen">Filters</span></button>'
            '<div class="choices" id="choices" hidden>%s</div></div>'
            '<input type="search" placeholder="Search the plans, or #12" aria-label="Search the plans, or type an issue\'s number, like #12"></div>\n'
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


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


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
    url = config["shared"]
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
        if any(g.get("rest") for g in config["groups"]):
            config = dict(config, groups=[dict(g, name="Games and tools", button="Games and tools") if g.get("rest") else g
                                          for g in config["groups"]], extra={})
    groups = make_rows(sections, config, catalogue or {})
    # The new things have the plans repository's name, so old links to #plans still work.
    body = "\n".join('<section class="group" data-group="%s"%s><h2>%s</h2><div class="rows">%s</div></section>'
                     % (esc(g["id"]), ' id="plans"' if g["id"] == "new" else "", esc(g["name"]),
                        "".join(_row(r, g, config) for r in rows)) for g, rows in groups)
    nothing = '<p class="nothing">Nothing is planned yet.</p>' if not sections else ""
    controls = _controls(groups, config) if groups else ""
    return """<!DOCTYPE html>
<html lang="en" class="%(colors)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s, %(name)s</title>
<meta name="description" content="%(about)s">
<link rel="canonical" href="%(url)s">
%(head)s<link rel="stylesheet" href="roadmap.css">
</head>
<body>
<a class="skip" href="#main">Skip to the plans</a>
%(menu)s<header class="top"><div class="wrap">
%(back)s<h1>%(title)s</h1>
<p class="intro">%(intro)s Have an idea, or found a problem?
<a href="%(idea)s">Tell us</a>.</p>
<p class="intro">%(other)s</p>
</div></header>
<main id="main" class="wrap"%(elsewhere)s>
%(nothing)s%(controls)s
%(started)s
<p class="nothing" id="nothing" hidden>Nothing matches. Try fewer words or choices.</p>
%(body)s
</main>
<p class="wrap updated">Updated %(date)s. Every item is an issue on GitHub.</p>
%(footer)s<script src="roadmap.js"></script>
</body>
</html>
""" % {"colors": esc(config["colors"]), "about": esc(config["about"]), "intro": esc(config["intro"]),
       "other": other_pages(config),
       # Old links to a project that moved to another website's page go on to it (roadmap.js).
       "elsewhere": ' data-elsewhere="%s"' % esc(" ".join("%s=%s" % x for x in config["elsewhere"].items())) if config["elsewhere"] else "",
       "title": esc(config["title"]), "name": esc(config["name"]), "maker": esc(config["maker"]), "url": esc(config["url"]),
       "head": head, "menu": menu, "footer": footer, "back": back, "idea": esc(idea_url), "controls": controls,
       "started": _now(groups), "body": body,
       "date": "%d %s" % (now.day, now.strftime("%B %Y")), "nothing": nothing}


def build(out_dir, source, config, now=None, goatcounter=None, shared=None, catalogue=None):
    """Writes one page (``config`` from page_config()), and returns every section it read: the first page reads every project,
    so check_status() can go through them all."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    goatcounter = goatcounter_code(goatcounter)
    everything = collect(source, config, now, None if config["first"] or config["all"] else set(config["projects"]) | {NEW})
    sections = on_page(everything, config)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(render(sections, config, now, goatcounter, shared, catalogue))
    # The words in each description, for the search box: a file of its own, so only people who search load it.
    words = {i["id"]: i.pop("words") for s in sections for v in s["stages"].values() for i in v}
    words.update((s["status"]["id"], words_of(s["status"]["body"])) for s in sections if s["status"])
    with open(os.path.join(out_dir, "search.json"), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, separators=(",", ":"))
    public = [{k: v for k, v in s.items() if k not in ("closed", "statuses")} for s in sections]
    with open(os.path.join(out_dir, "roadmap.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sections": public}, f, ensure_ascii=False, indent=1)
    for name in ("roadmap.css", "roadmap.js"):
        shutil.copy(os.path.join(ROOT, "site", name), os.path.join(out_dir, name))
    return everything


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the roadmap page from the organization's issues.")
    parser.add_argument("-o", "--out", default="_site", help="where to write the page (default _site)")
    parser.add_argument("--page", help="which page to build, from roadmap.json's pages (default the first one)")
    parser.add_argument("--shared", metavar="FILE", help="read the website's menu and footer from this file, not its address")
    parser.add_argument("--from", dest="source", help="read repositories and issues from this JSON file")
    parser.add_argument("--goatcounter", default=os.environ.get("GOATCOUNTER_CODE") or None,
                        help="count visits with this GoatCounter code (or set GOATCOUNTER_CODE)")
    parser.add_argument("--problems", metavar="FILE", help="write what's wrong with the \"current progress\" issues here "
                                                           "(empty when nothing is)")
    args = parser.parse_args(argv)
    with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
        config = json.load(f)
    if args.page and args.page not in config["pages"]:
        parser.error("roadmap.json has no page %r, only %s" % (args.page, ", ".join(config["pages"])))
    config = page_config(config, args.page)
    source = LocalSource(args.source) if args.source else GitHubSource(config["org"], os.environ.get("GITHUB_TOKEN"))
    try:
        sections = build(args.out, source, config, goatcounter=args.goatcounter,
                         shared=shared_parts(config, (lambda url: _read(args.shared)) if args.shared else None),
                         catalogue=read_catalogue(config) if any("categories" in g for g in config["groups"]) else {})
    except RoadmapError as e:
        sys.exit("Couldn't build the roadmap: %s" % e)
    problems = check_status(sections, config)
    for name, _, what in problems:
        print("Current progress, %s: %s" % (name, what))
    if args.problems:
        with open(args.problems, "w", encoding="utf-8") as f:
            f.write(problems_page(problems) if problems else "")
    print("Wrote %s: %d repositories, %d items." % (args.out, len(sections),
          sum(len(v) for s in sections for v in s["stages"].values())))


if __name__ == "__main__":
    main()
