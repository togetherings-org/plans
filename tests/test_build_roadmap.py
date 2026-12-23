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


class RoadmapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "roadmap.json"), encoding="utf-8") as f:
            cls.config = json.load(f)
        cls.out = tempfile.mkdtemp()
        source = build_roadmap.LocalSource(os.path.join(ROOT, "tests", "fixtures", "issues.json"))
        cls.sections = build_roadmap.build(cls.out, source, cls.config, now=NOW)
        with open(os.path.join(cls.out, "index.html"), encoding="utf-8") as f:
            cls.page = f.read()
        cls.by_repo = {s["repo"]: s for s in cls.sections}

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
        self.assertIn('<p class="status"><a href="https://github.com/togetherings-org/lit/issues/3">Where it stands</a></p>', self.page)
        # A repository with only a status issue (and a question) still has its section, with no stages.
        self.assertEqual(sum(len(v) for v in self.by_repo["singe"]["stages"].values()), 0)

    def test_stages_come_from_labels(self):
        self.assertEqual(self.titles("lit", "in-progress"), ["Lessons 17 to 20"])
        self.assertEqual(self.titles("lit", "planned"), ["French lessons"])
        self.assertEqual(self.titles("lit", "bugs"), ["Typing stops after About"])
        self.assertEqual(self.titles("plans", "ideas"), ["A game about running a shop", "Achievements across games <b>",
                                                         "Badges to take elsewhere", "Something without an area"])
        self.assertEqual(self.titles("zebra-game", "ideas"), ["Stripes"])

    def test_areas_group_ideas_in_the_order_of_roadmap_json(self):
        ideas = self.by_repo["plans"]["stages"]["ideas"]
        self.assertEqual([i["area"] for i in ideas], ["games", "all games", "all games", None])
        groups = build_roadmap.group_by_area(ideas, self.config["areas"])
        self.assertEqual([(name, [i["number"] for i in g]) for name, g in groups],
                         [("New games", [1]), ("For every game", [2, 4]), ("Other", [5])])
        self.assertIn('<div class="stage stage-ideas grouped">', self.page)
        self.assertIn("<h4>New games</h4>", self.page)
        self.assertLess(self.page.index("<h4>For every game</h4>"), self.page.index("<h4>Other</h4>"))
        # A repository whose issues have no area keeps one plain list.
        self.assertEqual(build_roadmap.group_by_area(self.by_repo["zebra-game"]["stages"]["ideas"], {}),
                         [(None, self.by_repo["zebra-game"]["stages"]["ideas"])])
        self.assertNotIn("<h4>", self.page.split('id="zebra-game"')[1])

    def test_sub_issues_are_listed_under_their_parent(self):
        self.assertEqual(self.by_repo["plans"]["stages"]["ideas"][2]["parent"], 2)
        self.assertIn('Achievements across games &lt;b&gt;</a> <span class="chip">Suggested by Claude</span><ul class="subs">'
                      '<li><a href="https://github.com/togetherings-org/plans/issues/4">Badges to take elsewhere</a></li></ul>',
                      self.page)
        self.assertEqual(self.page.count("Badges to take elsewhere"), 1)

    def test_questions_and_pull_requests_are_left_off(self):
        everything = [i["title"] for s in self.sections for v in s["stages"].values() for i in v]
        self.assertNotIn("How do I add Lit Typing to Moodle?", everything)
        self.assertNotIn("A pull request", everything)

    def test_done_lately_is_recent_and_completed_newest_first(self):
        self.assertEqual(self.titles("lit", "done"), ["Lesson 15", "Lesson 16"])

    def test_names_notes_and_escaping(self):
        self.assertIn("<h2>New projects, and ideas for everything</h2>", self.page)
        self.assertIn("Achievements across games &lt;b&gt;", self.page)
        self.assertIn("Suggested by Claude", self.page)
        self.assertIn('<span class="chip">Translation</span>', self.page)
        self.assertIn("Updated 15 December 2026.", self.page)
        self.assertIn('href="https://github.com/togetherings-org/plans/issues/new/choose"', self.page)

    def test_counts_leave_out_done(self):
        self.assertIn('<a href="#lit">Lit Typing <span class="count">3</span></a>', self.page)

    def test_files(self):
        self.assertTrue(os.path.exists(os.path.join(self.out, "roadmap.css")))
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
