# Notes for working on this repository

- This is where all planning for togetherings-org lives (README.md says what goes where). **Issues are the source**:
  the roadmap pages (faya.games/plans/, faya.spot/site/plans/, and togetherings.org/plans/) are made from them, and there's no project board.
- **Keeping the issues up to date is part of every piece of work**, in any repository: when a pull request starts or
  finishes something, move its issue on (`idea` -> `planned` -> `in progress`, then close it when it's merged), and
  update that game's `status` issue ("<name>: current progress") by editing its description, not by adding comments.
  **That issue has only Version, Next, and Done, in under 2,000 characters** (README.md, "Current progress"): anything
  still to do gets its own issue, and reference goes in the repository's `docs/`. The page's build checks this.
  Mention the issue in the pull request ("Part of togetherings-org/lit#12") so GitHub links them.
- **Games that work on a `develop` branch** (Edugame Kit's docs/DEVELOP.md; Plenty Heaps first): an issue is
  `in progress` once its work is on `develop`, and closed when the pull request from `develop` into `main` merges
  (list the issues it finishes in that pull request: "Closes togetherings-org/plenty-heaps#12"). Mention the issue in
  the commits on `develop` too ("Part of #12"). Games without `develop` keep the rule above.
- **Labels** are the same in every repository (README.md). Ideas Claude suggests get `from-claude`; ideas from the
  owner get `from-owner`. Kinds use GitHub's standard labels (`bug`, `enhancement`, `question`, ...), plus
  `translation`. In edugame-hub only, `wiki-blaze` and `smoke-signals` say which of its games an issue is about (each
  is its own row on the roadmap page: `parts` in roadmap.json). This repository also has `area: ...` labels
  (`games`, `lessons`, `all games`, `server`, `organization`; README.md), which say whether an issue is on Faya Games' page,
  Faya Spot's, both, or only Togetherings', which has everything: give every new issue here one, or one for each when it belongs to both, and add a new area only with
  the owner. A new project for Faya Spot goes in `pages` in roadmap.json. When an idea is part of another, make it a sub-issue (REST: `POST
  .../issues/<parent>/sub_issues` with the child's `id`, not its number). Never add other labels without the owner.
- An issue's stage comes only from its labels (`idea`, `planned`, `in progress`) and whether it's closed.
- Everything here is public (owner's choice): write issues for anyone to read. Words people see: plain words,
  sentence case, active voice, the Oxford comma in English lists, and nothing that says the games are only for
  schools.
- `tools/build_roadmap.py`: standard library only, no build step for `site/`. Run `python -m unittest discover -s
  tests` after changing it.
- `.github/workflows/track-issues.yml` is called by every repository's `plans.yml` at `@main`: a change to it
  reaches them all at once, so keep its inputs and secrets the same. It uses the organization's GitHub App
  (`PLANS_APP_CLIENT_ID`, `PLANS_APP_PRIVATE_KEY`), not personal tokens.
- **Several pull requests at once,** in any repository: one for each feature, and if two conflict, the newer one takes in the older one (README.md,
  "Several pull requests at once").
- Changes reach `main` through pull requests whose **Checks passed** job is green; the owner merges.
