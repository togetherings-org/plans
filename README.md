# <img src="https://faya.games/brand/togetherings-small.svg" alt="" width="32" height="32"> Plans and ideas

Where Togetherings plans its games and tools: what's in progress, what's planned, ideas, and how each one stands.

- **The roadmap pages,** built from the issues of every repository: <https://togetherings.org/plans/> has
  everything, <https://faya.games/plans/> has the games and lessons, and <https://faya.spot/site/plans/> has Faya Spot and its projects.
- **Have an idea, or found a problem?** [Open an issue here](https://github.com/togetherings-org/plans/issues/new/choose),
  or in the game's own repository if you know which one it's about.

## Where things go

- **An issue about one game or tool** goes in that game's repository: a problem, an idea for it, a lesson to add.
- **This repository** holds new projects that don't have a repository yet (a new game, say) and ideas that cover
  several games at once (achievements across games, a shared question format).
- **Games inside Edugame Hub** (Wiki Blaze and Smoke Signals) have their issues in the `edugame-hub` repository, with
  the label `wiki-blaze` or `smoke-signals`. The roadmap page gives each its own row (`parts` in `roadmap.json`),
  with its own "current progress" issue.
- **"Current progress":** each project has one issue labelled `status` that says how things are now (below).

## Current progress

Each project (and each game inside Edugame Hub) has one open issue with the label `status`, called "<name>: current
progress". It says how things are now, in three parts and nothing else:

```markdown
**Version:** 0.25.0 is out, and 0.26.0 is on the way.

**Next:** Play every lesson through, then release Lit Typing 1.0.0 (#48).

**Done:**
- **English:** lessons 1 to 20, and Reviews #1 to #5.
```

- **Next** is a sentence or two that points to issues. **Anything still to do has an issue of its own,** so it's found
  under its stage, by its labels, and by its title. (Publishing a release doesn't need one.)
- **Reference goes in the repository's `docs/`:** how something works, how it was made, and decisions with their reasons.
- **What changed lately is in the CHANGELOG,** not here: it goes out of date.
- **Under 2,000 characters.** If it needs more, something in it belongs in one of the places above.
- It's edited in place, not commented on.

The roadmap page shows Version and Next in a box at the top of the project's row. Each time the page is built, it checks
these issues: one for each project, the three parts, the length, the latest release in Version, and no closed issues in
Next. What it finds is listed in an issue here, "Current progress: needs tidying", which opens and closes by itself.

## Labels

Every repository has the same labels, and this repository also has area labels (below).

| Kind | Labels |
|---|---|
| What it is (GitHub's own) | `bug`, `enhancement`, `documentation`, `question`, `help wanted` (it needs other people, like a review by Krio speakers), and our `accessibility` and `translation` |
| Where it is | `idea` (not decided yet), `planned` (decided), `in progress` (being worked on). Closing the issue means it's finished. |
| Who raised it | `from-owner`, `from-claude` |
| Current progress | `status` (one per project: see above) |
| Which game, inside Edugame Hub | `wiki-blaze`, `smoke-signals` (in `edugame-hub` only) |

On a roadmap page, each issue is listed once, under its stage: **In progress** (`in progress`), **Planned** (`planned`),
or **Ideas** (anything else that's open). Closed issues stay under **Finished** for 60 days. Questions are left off, and
so are issues closed as not planned.

Labels that say what kind of issue it is show as tags beside it, and people can tick them to see only those: `bug`,
`accessibility`, `translation`, `documentation`, and `help wanted` (`kinds` in `roadmap.json`). So a bug nobody has
planned yet is under Ideas, with a "Bug" tag.

A game that works on a `develop` branch (Plenty Heaps) marks an issue `in progress` once its work is on `develop`,
and closes it when that work reaches `main`, ready for the next release.

### Areas (this repository only)

Each issue here has an area label, so ideas for many different things stay easy to find, and each one goes on the right
roadmap page. There, each area is a row under **New things**, with the names in `roadmap.json` (`areas`), and GitHub can filter
by them (`label:"area: server"`). Issues in a project's own repository don't need one: the repository says what they're about.

Togetherings' page shows every issue, whatever its area.

| Label | What goes there | Shows on |
|---|---|---|
| `area: games` | New games | Faya Games |
| `area: lessons` | New lessons and subjects | Faya Games |
| `area: all games` | Features every game shares, through Edugame Kit, Edugame Hub, or the website | Faya Games |
| `area: server` | The box (a Faya Spot, or any Internet-in-a-Box) and the programs on it | Faya Spot |
| `area: organization` | GitHub and how the project runs | Only Togetherings |

**An issue that belongs to both gets a label for each,** such as `area: lessons` and `area: server` for a reading program on the
box. It shows on both of their pages. Something that would only run on a box some day, like a new game, needs just its own.
An issue with no area label shows on every page, under Other ideas.

### Sub-issues

When an idea is part of a bigger one, it's added to that issue as a sub-issue (on GitHub, **Create sub-issue** or
**Add existing issue** at the bottom of the parent). The parent shows how many are done, and the roadmap page lists
a sub-issue straight after its parent. For example, the command line and HTML lessons are part of the coding lessons, and
a subject from "Subjects not covered yet" that's taken further becomes a sub-issue of it.

## Several pull requests at once

Different chats often work on the same repository at the same time. In every repository:

1. **One pull request for each feature,** each starting from `main`, whoever makes it. A fix to a feature whose pull request is still open goes
   in that pull request.
2. **Before opening or updating one, try it with the others that are open.** If nothing conflicts, they stay separate, and can be merged in any order.
3. **If two conflict, the newer one takes in the older one:** it merges the older one's branch into its own, fixes the conflict, and runs the
   tests. Its description starts with "Includes #73, so merging this merges both." Merging the newer one marks the older one as merged too.

**What a pull request changes goes in files of its own in `changes/`**, not in CHANGELOG.md, which is where most conflicts came from. Edugame Kit's
[docs/RELEASING.md](https://github.com/togetherings-org/edugame-kit/blob/main/docs/RELEASING.md) explains it, and how GitHub keeps the next release
ready as a draft. A repository without a `changes/` folder yet still uses CHANGELOG.md.

## When a release has a bad bug

Publish the fix as the next release, then mark the bad one, so nobody picks it by mistake (in any repository):

1. On GitHub, open **Releases**, then the bad release, and edit it.
2. Tick **Set as a pre-release**.
3. Put a warning at the top of its notes:

   > ⚠️ **Don't use this version**: what goes wrong, in one line. Fixed in vX.Y.Z. Use vX.Y.Z or later.

Don't delete the release or its tag, unless using it could do harm: anything that still names that version would break.

## How it works

- **Three pages,** one for each website (`pages` in `roadmap.json`). Faya Spot's page has the projects named there,
  Faya Games' page has every other project, and Togetherings' page has everything. Each links to the others, and old links such as `faya.games/plans/#front-desk` go on to
  the right one. A new project for Faya Spot has to be added to `projects` there, which puts it in its group on Togetherings' page too.
- **`tools/build_roadmap.py`** reads every public repository's issues and writes one page (standard library only;
  settings in `roadmap.json`). `--page faya-spot` or `--page togetherings` writes another one. Tests: `python -m unittest discover -s tests`. To see it with sample issues:
  `python tools/build_roadmap.py -o _site --from tests/fixtures/issues.json`.
- **Lessons, games, or tools:** the page puts each project in the same group as the website, with the same name, icon,
  and order, from <https://faya.games/catalogue.json>. So a change to the website's `catalogue.json`, or to a
  game's own manifest, changes this page too, the next time it's built. `extra` in `roadmap.json` has the website itself,
  which isn't in the catalogue. If the catalogue can't be read, every project is under one heading.
- **Searching the page** looks in titles, tags, project names, and issue numbers (`#48`, or `lit 48`), and in the
  descriptions: the words in each are in `search.json`, which loads when someone starts to search.
- **The other two are published with their websites,** by the `pages.yml` in [faya-spot](https://github.com/togetherings-org/faya-spot)
  and [togetherings.org](https://github.com/togetherings-org/togetherings.org), which get this repository and run the script. They
  have the menu, footer, and visit counter of those websites. Faya Spot's has the names and icons in `roadmap.json`.
- **The menu, footer, and visit counter** of Faya Games' page are the website's: the build puts in what's in
  <https://faya.games/shared.json>. Change them in
  [togetherings-org.github.io](https://github.com/togetherings-org/togetherings-org.github.io), and this page has the
  change a few minutes after the website is published, which has it built again. If the website can't be read, the page has a plain link back instead.
- **`.github/workflows/pages.yml`** builds and publishes the page when something is merged here, when an issue here
  changes, when another repository says one of its issues changed, when the website is published, and once a day. Each time, it also
  has the other two pages built again.
- **`.github/workflows/track-issues.yml`** is what every repository does when one of its issues changes: it asks
  for the page to be built again. Each repository calls it from a small
  `.github/workflows/plans.yml` (a copy of `templates/plans.yml`), so changes made here reach them all.

### Organization settings it needs

The workflows use a GitHub App that belongs to the organization, **Togetherings plans**. Its key doesn't expire:
each time a workflow runs, it makes a token that lasts an hour at most and can only reach this
repository, to ask for the page to be built again. (The website's token can reach the `.github` repository too, whose
profile page it also keeps up to date, and this repository's own token can only reach faya-spot and togetherings.org, to have their pages built again.)

The app needs **Repository > Contents: read and write**, and nothing else. It's installed on all the organization's
repositories.

In the organization's **Settings > Secrets and variables > Actions**:

- **Variable `PLANS_APP_CLIENT_ID`:** the app's Client ID (on the app's settings page).
- **Secret `PLANS_APP_PRIVATE_KEY`:** the app's private key: the whole `.pem` file, from `-----BEGIN` to the end.

Secrets reach the public repositories (on GitHub's free plan, organization secrets can't reach private ones).
Without these settings nothing breaks: the workflows say what's missing and pass.

**If the key is ever lost or leaked:** on the app's settings page, generate a new private key, put it in the
secret, and delete the old key there.

## Licence

[MIT](LICENSE).
