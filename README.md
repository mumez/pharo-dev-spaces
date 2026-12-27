# pharo-dev-spaces

Disposable Pharo images and snapshots for AI coding agents.

`pds` is a small CLI that builds AI-coding-ready Pharo images, merges your repositories into tested snapshots, and gives each coding agent session its own disposable copy of an image.

Currently targets:
 - Pharo 12+ (`build-snapshot` and slot overlays need a base image whose Metacello includes the July 2025 lock/register fix, pharo-project/pharo #18377 / #18395; verified with Pharo 14)
 - Claude Code / Cursor Agent / OpenCode / Antigravity CLI / Codex CLI / Pi / Grok
 - Linux, Mac, Windows (WSL)

## The problem

Developing Pharo code with AI coding agents raises a few chores:

- **Preparing an image every time.** An agent needs an image with an MCP server ([PharoSmalltalkInteropServer (SIS)](https://github.com/mumez/PharoSmalltalkInteropServer)) and its tools loaded. Setting that up by hand for every task is tedious.
- **Starting from a tested multi-repository state.** You want to start from an image that already has several repositories, each at its own branch, loaded and tested together. [smalltalkCI](https://github.com/hpi-swa/smalltalkCI) runs the tests of a single repository; there is no simple way to build such a combined snapshot.
- **Running several agents on the same code.** Git has worktrees to keep parallel work apart, but a Pharo image does not: two agents working in one image mix their changes.

## What pds does

| Problem | pds command |
|---|---|
| Get a plain Pharo image + VM | `pds setup-plain` |
| Build an AI-coding-ready image (plain + SIS + [AgenticBrowser](https://github.com/mumez/pharo-agentic-browser)) | `pds prepare-dev-base` |
| Load several repositories at their branches, run their tests, and keep the result only if everything passes | `pds build-snapshot` |
| Give each agent its own copy of the snapshot (up to 5 in parallel), and launch the agent connected to it | `pds slot N reset`, `pds slot N claude` (also `cursor-agent`, `opencode`, `agy`, `codex`, `pi`, `grok`) |

Other features:

- **Fast, cheap slots.** A slot copies only the image and changes files. The VM and the sources file are shared, so a reset writes little to disk.
- **Many images without much build time or disk space.** Several pds roots can share one plain image and dev-base (see [Linking pds roots](#linking-pds-roots)); snapshots build incrementally from the previous one.
- **Workdirs remember their slot.** Launching an agent writes `pds-context.json` (agent, slot, pds root, SIS port) in its workdir, so another agent or a reviewer can later find the slot it worked against (see [Launching coding agents](docs/commands.md#launching-coding-agents)).
- **Operated by your coding agent.** An [Agent Skill](#coding-agent-skill) lets you ask your agent in plain language ("create a snapshot", "run the tests in a free slot") and it runs pds for you.

## Installation

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
git clone https://github.com/mumez/pharo-dev-spaces.git
cd pharo-dev-spaces
uv sync
uv tool install -e .    # puts `pds` on PATH (editable, so it follows this checkout)
```

Set `PDS_HOME` to this checkout if you use the [coding agent skill](#coding-agent-skill).

Without a `pds.json` (see [Use cases](#use-cases)), `pds` uses this checkout as its root.

## Getting started

```bash
# 1. Base image (once per Pharo version)
pds setup-plain --version 140      # plain-pharo/: Pharo 14 image + VM
pds prepare-dev-base               # dev-base/: plain + SIS + AgenticBrowser
pds run-dev-base                   # optional: open it in the GUI to check

# 2. Register the repositories to load
pds add-project ~/git/MyApp --groups Core,Tests --write
pds add-project ~/git/MyLib --branch main --write

# 3. Build a tested snapshot (origin/develop of each repository by default)
pds build-snapshot --full          # first time; later just `pds build-snapshot`

# 4. Work in a slot
pds slot 1 reset                   # fresh copy of the snapshot
pds slot 1 up                      # start it headless
pds slot 1 claude                  # Claude Code connected to slot 1
pds slot 1 down
```

To try a feature branch on top of the snapshot, overlay it when resetting a slot; pds loads the branch and runs the tests:

```bash
pds slot 2 reset --ref MyApp:feature/xxx
pds slot 2 up
pds slot 2 claude -- -p "review the feature/xxx changes"
```

`pds list-slots` shows which slots are free. See the [command reference](docs/commands.md) for every command and option, and [Configuration](docs/configuration.md) for ports, `pds.json`, `pds-locations.json`, and extra libraries in dev-base.

## Use cases

A **pds root** is the directory that holds the images (`plain-pharo/`, `dev-base/`, `snapshots/`, `slots/`) and the project list (`st-projects.json`). How you lay out pds roots depends on how your repositories relate.

### One pds for everything (global pds)

You keep one image that integrates all the repositories you develop.

Use a single pds root (for example this checkout) and register every project in it. Each snapshot then contains all of them, tested together.

### One pds per repository (local pds)

You want a development image dedicated to one repository.

Put a `pds.json` at the repository root that points to a pds root inside it:

```bash
cd ~/git/MyApp
mkdir dev-spaces
echo '{ "directory": "dev-spaces" }' > pds.json
echo -e "pds.json\ndev-spaces/" >> .gitignore
pds add-project . --write
```

Every `pds` command run anywhere under `~/git/MyApp` now uses `~/git/MyApp/dev-spaces/`. Give each local pds different ports in `pds.json` if their slots run at the same time (see [Configuration](docs/configuration.md#choosing-the-pds-root-and-ports-per-repository-pdsjson)).

### One pds per group of related libraries (module pds)

You develop several libraries that belong together, such as DB access, a query builder, and an ORM.

Create one pds root for the group, register all its libraries there, and point the `pds.json` of each library repository at that root. Whichever library you work on, you get the same snapshot with the whole group loaded and tested.

### Linking pds roots

With several pds roots, each would download its own Pharo and build its own dev-base. A `pds-locations.json` in a pds root lets it use the `plain-pharo/` and `dev-base/` of another root instead:

```json
{ "plainPharoPds": "../global", "devBasePds": "../global" }
```

```mermaid
flowchart LR
  subgraph global["global pds"]
    plain["plain-pharo/"] --> devbase["dev-base/"]
    devbase -->|build-snapshot| gsnap["snapshots/ + slots/"]
  end
  subgraph appA["MyApp/dev-spaces (local pds)"]
    aloc[/"pds-locations.json"/]
    asnap["snapshots/ + slots/"]
  end
  subgraph db["db-libs (module pds)"]
    dloc[/"pds-locations.json"/]
    dsnap["snapshots/ + slots/"]
  end
  devbase -->|build-snapshot| asnap
  devbase -->|build-snapshot| dsnap
  aloc -.->|refers to| global
  dloc -.->|refers to| global
  classDef ref fill:#fff3e0,stroke:#e67e22,color:#e67e22
  class aloc,dloc ref
  linkStyle 4,5 stroke:#e67e22,stroke-width:2px,color:#e67e22
```

Solid arrows show what each image is built from; orange dotted arrows show which pds a `pds-locations.json` refers to.

`setup-plain` and `prepare-dev-base` run once, in the shared root; linked roots keep no copy of the VM, sources file, or dev-base image. Each root still builds its own snapshots. Details in [Configuration](docs/configuration.md#sharing-plain-pharo-and-dev-base-between-pds-roots-pds-locationsjson).

## Directory layout

```
<pds root>/
  plain-pharo/          # VM + plain image (shared by every image in this root)
  dev-base/
  pds-locations.json    # optional: use plain-pharo/ and dev-base/ of another pds root
  st-projects.json      # repositories loaded into snapshots
  snapshots/
    current/            # image that slots start from
    <date>.json         # build manifests
  archives/<date>.tar.gz
  slots/template/       # optional files copied into every slot on reset
  slots/slot{1..5}/     # Pharo.image/.changes, pharo.pid, pharo.log, refs.json, tests.json
```

When this checkout is used as a pds root, its generated artifacts (`plain-pharo/`, `dev-base/`, `snapshots/`, `slots/`, `archives/`, `logs/`, `repos/`, `st-projects.json`) are ignored by git, as is a root-local `pds-locations.json`. Everything else in the checkout (`pds/`, `skills/`, `docs/`, `tests/`, `tasks/`, `pyproject.toml`, …) is tracked source.

## Coding agent skill

`skills/pharo-dev-spaces/` is an [Agent Skill](https://docs.claude.com/en/docs/claude-code/skills) that lets a coding agent (e.g. Claude Code) operate `pds` for you, from any project. Ask it things like "create a snapshot", "clone <URL> and add it to the projects", or "run the Stick tests in a free slot". The skill runs `pds` when it is on `PATH` (so a repository's `pds.json` applies), otherwise `uv run --project "$PDS_HOME" pds`, and follows guardrails like these:

- It asks before `--force` replaces an existing base image.
- It never stops a running slot that it only picked as free.
- It runs long builds in the background with a log.
- It launches a child agent in a slot non-interactively for a concrete task. Without a task, it prints the command for you to start an interactive session.

Install it with the [GitHub CLI](https://cli.github.com/):

```bash
gh skill install mumez/pharo-dev-spaces
gh skill install mumez/pharo-dev-spaces --agent claude-code --scope user   # Claude Code, user scope
```

Or copy or symlink `skills/pharo-dev-spaces/` into another project's skills directory (or point your agent's skill search path at this repo). Either way, set `PDS_HOME` to this checkout in that project's environment.

## Development

```bash
uv run pytest            # unit tests
uv run pytest -m pharo   # integration tests that launch a real Pharo (needs plain-pharo/ and dev-base/)
```

Past implementation plans are kept in `tasks/archive/`.

## License

MIT
