# Plans and ideas

Where Togetherings plans its games and tools: what's being made, what's planned, ideas, and how each one stands.

- **The roadmap page:** <https://faya.togetherings.org/plans/>, built from the issues of every repository.
- **The project board:** every issue from every repository, in one place (the link is on the roadmap page).
- **Have an idea, or found a problem?** [Open an issue here](https://github.com/togetherings-org/plans/issues/new/choose),
  or in the game's own repository if you know which one it's about.

## Where things go

- **An issue about one game or tool** goes in that game's repository: a problem, an idea for it, a lesson to add.
- **This repository** holds new projects that don't have a repository yet (a new game, say) and ideas that cover
  several games at once (achievements across games, a shared question format).
- **Games inside Edugame Hub** (Wiki BLAZE and Smoke Signals) have their issues in the `edugame-hub` repository, with
  the label `wiki-blaze` or `smoke-signals`. The roadmap page gives each its own section (`parts` in `roadmap.json`),
  with its own "where it stands" issue.
- **"Where it stands":** each game has one issue labelled `status`, kept up to date, that says where it is now:
  what's done, what's open, what's next. It's edited in place rather than added to, so it always reads as now. The
  roadmap page links it by the game's name.

## Labels

Every repository has the same labels.

| Kind | Labels |
|---|---|
| What it is (GitHub's own) | `bug`, `enhancement`, `documentation`, `question`, and our `translation` |
| Where it is | `idea` (not decided yet), `planned` (decided), `in progress` (being worked on). Closing the issue means it's done. |
| Who raised it | `from-owner`, `from-claude` |
| Where it stands | `status` (one per game: see above) |
| Which game, inside Edugame Hub | `wiki-blaze`, `smoke-signals` (in `edugame-hub` only) |

On the roadmap page, an issue is under **Being made** (`in progress`), **Planned** (`planned`), **Problems to fix**
(`bug`), or **Ideas** (anything else that's open). Questions are left off, and so are issues closed as not planned.
Closed issues stay under **Done lately** for 60 days.

## How it works

- **`tools/build_roadmap.py`** reads every public repository's issues and writes the page (standard library only;
  settings in `roadmap.json`). Tests: `python -m unittest discover -s tests`. To see it with sample issues:
  `python tools/build_roadmap.py -o _site --from tests/fixtures/issues.json`.
- **`.github/workflows/pages.yml`** builds and publishes the page when something is merged here, when an issue here
  changes, and when another repository says one of its issues changed.
- **`.github/workflows/track-issues.yml`** is what every repository does when one of its issues changes: it adds new
  issues to the board and asks for the page to be built again. Each repository calls it from a small
  `.github/workflows/plans.yml` (a copy of `templates/plans.yml`), so changes made here reach them all.

### Organization settings it needs

The workflows use a GitHub App that belongs to the organization, **Togetherings plans**. Its key doesn't expire:
each time a workflow runs, it makes a token that lasts an hour at most and has only what that step needs (the board
for adding issues, and the plans repository for asking for the page to be built again).

The app has **Organization > Projects: read and write**, and **Repository > Contents: read and write**, **Issues:
read-only**, and **Pull requests: read-only**, and is installed on all the organization's repositories.

In the organization's **Settings > Secrets and variables > Actions**:

- **Variable `PLANS_PROJECT_URL`:** the board's address, `https://github.com/orgs/togetherings-org/projects/1`.
- **Variable `PLANS_APP_CLIENT_ID`:** the app's Client ID (on the app's settings page).
- **Secret `PLANS_APP_PRIVATE_KEY`:** the app's private key: the whole `.pem` file, from `-----BEGIN` to the end.

Secrets reach the public repositories (on GitHub's free plan, organization secrets can't reach private ones).
Without these settings nothing breaks: the workflows say what's missing and pass.

**If the key is ever lost or leaked:** on the app's settings page, generate a new private key, put it in the
secret, and delete the old key there.
