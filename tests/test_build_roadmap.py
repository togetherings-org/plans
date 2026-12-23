"""The roadmap page: python -m unittest discover -s tests"""

import datetime
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_roadmap  # noqa: E402

NOW = datetime.datetime(2026, 12, 15, 12, 0, tzinfo=datetime.timezone.utc)


# What the website's catalogue.json says, enough for these tests. Its order is the page's: Singe Maps before Lit Typing here.
CATALOGUE = {"items": [
    {"id": "singe", "category": "game", "title": {"en": "Singe Maps"}, "icon": "https://faya.togetherings.org/icons/singe.svg"},
    {"id": "lit", "category": "lesson", "title": {"en": "Lit Typing"}, "icon": "https://faya.togetherings.org/icons/lit.svg"},
    {"id": "wiki-blaze", "category": "game", "title": {"en": "Wiki Blaze!"}},
    {"id": "smoke-signals", "category": "game", "title": {"en": "Smoke Signals"}},
    {"id": "edugame-hub", "category": "make", "title": {"en": "Edugame Hub"}}]}


class RoadmapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
            cls.config = json.load(f)
        cls.out = tempfile.mkdtemp()
        source = build_roadmap.LocalSource(os.path.join(ROOT, "tests", "fixtures", "issues.json"))
        cls.catalogue = build_roadmap.read_catalogue(cls.config, lambda url: json.dumps(CATALOGUE))
        cls.sections = build_roadmap.build(cls.out, source, cls.config, now=NOW, catalogue=cls.catalogue)
        with open(os.path.join(cls.out, "index.html"), encoding="utf-8") as f:
            cls.page = f.read()
        cls.by_repo = {s["repo"]: s for s in cls.sections}

    def row(self, row_id):
        """One row of the page."""
        return self.page.split('<details class="row" id="%s">' % row_id)[1].split("</details>")[0]

    def titles(self, repo, stage):
        return [i["title"] for i in self.by_repo[repo]["stages"][stage]]

    def test_order_follows_names_then_the_rest(self):
        self.assertEqual([s["repo"] for s in self.sections], ["plans", "lit", "singe", "edugame-hub", "wiki-blaze", "smoke-signals", "zebra-game"])

    def test_skipped_and_empty_repositories_are_left_off(self):
        self.assertNotIn(".github", self.by_repo)
        self.assertNotIn(".github", [s["repo"] for s in self.sections])

    def test_status_issue_is_linked_not_listed(self):
        self.assertEqual(self.by_repo["lit"]["status"]["number"], 3)
        self.assertNotIn("Lit Typing: where it stands", [i["title"] for v in self.by_repo["lit"]["stages"].values() for i in v])
        self.assertIn('<a href="https://github.com/togetherings-org/lit/issues/3">Where it stands</a>', self.row("lit"))
        # A repository with only a status issue (and a question) still has its row, with no stages.
        self.assertIn("Where it stands", self.row("singe"))
        self.assertEqual(sum(len(v) for v in self.by_repo["singe"]["stages"].values()), 0)

    def test_stages_come_from_labels(self):
        self.assertEqual(self.titles("lit", "in-progress"), ["Lessons 17 to 20"])
        self.assertEqual(self.titles("lit", "planned"), ["French lessons"])
        # A bug that nobody has planned yet is an idea, with a tag that says it's a bug.
        self.assertEqual(self.titles("lit", "ideas"), ["Typing stops after About"])
        self.assertIn('Typing stops after About</a> <span class="tag tag-bug">Bug</span></li>', self.row("lit"))
        self.assertEqual(self.titles("plans", "ideas"), ["A game about running a shop", "Achievements across games <b>",
                                                         "Badges to take elsewhere", "Something without an area"])
        self.assertEqual(self.titles("zebra-game", "ideas"), ["Stripes"])

    def test_new_things_have_a_row_for_each_area_in_the_order_of_roadmap_json(self):
        new = self.page.split('data-group="new" id="plans">')[1]
        rows = [part.split('"')[0] for part in new.split('<details class="row" id="')[1:]]
        self.assertEqual(rows, [r for r in ("new-games", "new-lessons", "new-all-games", "new-server", "new-organization",
                                            "new-other") if r in rows])
        self.assertIn("new-games", rows)
        self.assertEqual(rows[-1], "new-other")
        self.assertIn("Something without an area", self.row("new-other"))
        self.assertIn('<span class="name">New games</span>', self.row("new-games"))
        self.assertIn("label%3A%22area%3A%20games%22", self.row("new-games"))

    def test_groups_names_icons_and_order_come_from_the_catalogue(self):
        groups = build_roadmap.make_rows(self.sections, self.config, self.catalogue)
        self.assertEqual([(g["name"], [r["id"] for r in rows]) for g, rows in groups[:3]],
                         [("Lessons", ["lit"]), ("Games", ["singe", "wiki-blaze", "smoke-signals"]),
                          ("Tools and more", ["edugame-hub", "zebra-game"])])      # what it doesn't have comes last, here
        self.assertIn('<img src="https://faya.togetherings.org/icons/lit.svg" alt=""', self.row("lit"))
        self.assertIn('<span class="name">Wiki Blaze!</span>', self.row("wiki-blaze"))
        self.assertIn('<span class="letter" aria-hidden="true">W</span>', self.row("wiki-blaze"))
        for button in ("All", "Lessons", "Games", "Tools", "New"):
            self.assertIn(">%s</button>" % button, self.page)

    def test_without_the_catalogue_every_project_is_under_one_heading(self):
        for read in (lambda url: "not json", lambda url: '{"items": [{}]}', lambda url: "[]"):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build_roadmap.read_catalogue(self.config, read), {})
        page = build_roadmap.render(self.sections, self.config, NOW)
        self.assertIn("<h2>Games and tools</h2>", page)
        self.assertNotIn("<h2>Lessons</h2>", page)
        self.assertIn('<span class="name">Lit Typing</span>', page)

    def test_sub_issues_come_after_their_parent(self):
        self.assertEqual(self.by_repo["plans"]["stages"]["ideas"][2]["parent"], 2)
        row = self.row("new-all-games")
        self.assertIn('Achievements across games &lt;b&gt;</a></li><li class="sub" data-kinds=""><a '
                      'href="https://github.com/togetherings-org/plans/issues/4">Badges to take elsewhere</a></li>', row)
        self.assertEqual(self.page.count("Badges to take elsewhere"), 1)
        # Children of a child, and an issue whose parent isn't in the list.
        items = [{"number": 1, "parent": None}, {"number": 2, "parent": 9}, {"number": 3, "parent": 1}, {"number": 4, "parent": 3}]
        self.assertEqual([(i["number"], sub) for i, sub in build_roadmap.in_order(items)],
                         [(1, False), (3, True), (4, True), (2, False)])

    def test_the_page_starts_with_what_is_in_progress_and_just_finished(self):
        now = self.page.split('<div class="now">')[1].split("</div>")[0]
        self.assertIn('Lessons 17 to 20</a> <span class="whose">Lit Typing</span>', now)
        self.assertIn("Lesson 15", now)
        self.assertNotIn("Lesson 16", now)                # one for each project at most: the newest

    def test_choices_have_stages_then_kinds_and_no_empty_ones(self):
        choices = self.page.split('id="choices"')[1].split('<input type="search"')[0]
        self.assertLess(choices.index("<legend>Stage</legend>"), choices.index("<legend>Kind</legend>"))
        self.assertIn('data-of="stage" value="in-progress"> <span class="what">In progress</span>', choices)
        self.assertIn('data-of="kind" value="bug"> <span class="what">Bugs</span> <span class="many">1</span>', choices)
        self.assertNotIn("Documentation", choices)
        self.assertIn('<div class="find" hidden>', self.page)          # until roadmap.js runs

    def test_questions_and_pull_requests_are_left_off(self):
        everything = [i["title"] for s in self.sections for v in s["stages"].values() for i in v]
        self.assertNotIn("How do I add Lit Typing to Moodle?", everything)
        self.assertNotIn("A pull request", everything)

    def test_done_lately_is_recent_and_completed_newest_first(self):
        self.assertEqual(self.titles("lit", "done"), ["Lesson 15", "Lesson 16"])

    def test_names_notes_and_escaping(self):
        self.assertIn("<h2>New things</h2>", self.page)
        self.assertIn("Achievements across games &lt;b&gt;", self.page)
        self.assertNotIn("Suggested by Claude", self.page)
        self.assertIn('<span class="tag tag-translation">Translation</span>', self.page)
        self.assertIn("Updated 15 December 2026.", self.page)
        self.assertIn('href="https://github.com/togetherings-org/plans/issues/new/choose"', self.page)

    def test_each_row_says_how_many_there_are_at_each_stage(self):
        counts = self.row("lit").split('<span class="counts">')[1].split("</summary>")[0]
        for stage, words in (("in-progress", "<b>1</b> in progress"), ("planned", "<b>1</b> planned"),
                             ("ideas", "<b>1</b> idea<"), ("done", "<b>2</b> finished")):
            self.assertIn('data-stage="%s">%s' % (stage, words), counts)

    def test_files(self):
        for name in ("roadmap.css", "roadmap.js"):
            self.assertTrue(os.path.exists(os.path.join(self.out, name)))
        with open(os.path.join(self.out, "roadmap.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["sections"]), 7)

    def test_games_inside_a_repository_get_their_own_sections(self):
        self.assertEqual(self.titles("edugame-hub", "planned"), ["Scoreboards for groups"])
        self.assertEqual(self.titles("wiki-blaze", "ideas"), ["Wiki Blaze: a French Wikipedia"])
        self.assertNotIn("Wiki Blaze: a French Wikipedia", [i["title"] for v in self.by_repo["edugame-hub"]["stages"].values() for i in v])
        self.assertEqual(self.by_repo["smoke-signals"]["status"]["number"], 22)
        self.assertEqual(self.by_repo["wiki-blaze"]["name"], "Wiki Blaze")
        self.assertIn('href="https://github.com/togetherings-org/edugame-hub/issues?q=label%3Awiki-blaze"', self.page)

    def test_next_link(self):
        header = '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=5>; rel="last"'
        self.assertEqual(build_roadmap._next_link(header), "https://api.github.com/x?page=2")
        self.assertIsNone(build_roadmap._next_link(""))


class VisitCountingTest(unittest.TestCase):
    """GoatCounter's script and the footer's link to the visit numbers, only when a code is set."""

    def build(self, goatcounter):
        with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
            config = json.load(f)
        out = tempfile.mkdtemp()
        source = build_roadmap.LocalSource(os.path.join(ROOT, "tests", "fixtures", "issues.json"))
        build_roadmap.build(out, source, config, now=NOW, goatcounter=goatcounter)
        with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_no_code_no_counting(self):
        page = self.build(None)
        self.assertNotIn("goatcounter", page.lower())
        self.assertNotIn("gc-views", page)

    def test_script_and_views_line_with_a_code(self):
        page = self.build(" Togetherings ")
        self.assertIn('<script data-goatcounter="https://togetherings.goatcounter.com/count" async '
                      'src="//gc.zgo.at/count.js"></script>', page)
        self.assertIn('<footer class="wrap"><p>Made by Togetherings. <span id="gc-views" style="display:none">Views for this page: '
                      '<span class="gc-views-n"></span> &middot; <a href="https://togetherings.goatcounter.com/">'
                      'stats by GoatCounter</a></span></p></footer>', page)
        # The script that fills it in reads GoatCounter's public counter for this page.
        self.assertIn('base + "counter/" + encodeURIComponent(path) + ".json"', page)
        self.assertIn('"at:start at:end in:path " + path', page)
        self.assertLess(page.index('id="gc-views"'), page.index('getElementById("gc-views")'))

    def test_a_bad_code_is_refused(self):
        for bad in ("a", "evil.com/x", "-x", 'x"><script>'):
            with self.assertRaises(build_roadmap.RoadmapError):
                self.build(bad)


class SharedPartsTest(unittest.TestCase):
    """The website's menu and footer, from its shared.json."""
    PARTS = {"head": '<link rel="stylesheet" href="/site.css">\n', "menu": '<nav class="menu">Menu</nav>\n',
             "footer": '<footer class="foot">Foot</footer>\n'}

    def test_the_page_uses_them(self):
        with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
            config = json.load(f)
        asked = []
        shared = build_roadmap.shared_parts(config, lambda url: asked.append(url) or json.dumps({"plans": self.PARTS}))
        self.assertEqual(asked, ["https://faya.togetherings.org/shared.json"])
        page = build_roadmap.render([], config, NOW, "togetherings", shared)
        for part in self.PARTS.values():
            self.assertEqual(page.count(part), 1)
        self.assertLess(page.index("/site.css"), page.index("roadmap.css"))
        self.assertNotIn("All the games", page)
        self.assertNotIn("goatcounter", page)             # the website's parts count the visits: never twice
        self.assertIn('<html lang="en" class="teal">', page)

    def test_the_page_is_made_without_them(self):
        config = {"site": "https://example.org/"}

        def down(url):
            raise OSError("down")
        for read in (down, lambda url: "not json", lambda url: '{"plans": {"menu": "x"}}'):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build_roadmap.shared_parts(config, read), {})


if __name__ == "__main__":
    unittest.main()
