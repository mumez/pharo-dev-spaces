# pharo-dev-spaces

Disposable Pharo images and daily snapshots for AI coding agents.

`pds` is a small CLI that gives each AI coding agent session its own Pharo image, so up to 5 agents can work in parallel without interfering with each other. Every image has [PharoSmalltalkInteropServer (SIS)](https://github.com/mumez/PharoSmalltalkInteropServer) and [AgenticBrowser](https://github.com/mumez/pharo-agentic-browser) loaded. At the end of the day, the configured branches of your projects (default: `develop`) are loaded into a tested snapshot, which becomes the starting point for the next day's slots.

Currently targets Pharo 14, Claude Code, Cursor Agent (CLI), and Linux (WSL).

## Concepts

| Image | Directory | Description |
|---|---|---|
| plain | `plain-pharo/` | Pharo image + VM from get.pharo.org. All images share this VM and its sources file |
| dev-base | `dev-base/` | plain + SIS + AgenticBrowser |
| snapshot | `snapshots/current/` | dev-base (or the previous snapshot) + your projects at each origin branch (default `develop`), with all tests passing |
| slot | `slots/slot1..5/` | A disposable copy of the snapshot (or dev-base) for one agent session |

A pds root can also connect to another pds root and use its `plain-pharo/` and `dev-base/` instead of building its own, which saves build time and disk space when you keep several roots (see [`pds-locations.json`](#sharing-plain-pharo-and-dev-base-between-pds-roots-pds-locationsjson)).

Each image `pds` starts gets its own ports, so images never collide:

| Image | SIS (`PHARO_SIS_PORT`) | Ripple / WebUI (`PHARO_RIPPLE_PORT`) | Set SIS with |
|---|---|---|---|
| standalone (`run-dev-base`) | 8086 | 9086 | `PDS_DEV_BASE_PORT` / `devBasePort` |
| slot N (1–5) | 8086 + N | 9086 + N | `PDS_SLOT_START_PORT` / `slotStartPort` (port of slot 1; slot N uses it + N − 1) |
| builds (`build-snapshot`, `prepare-dev-base`, `slot N reset --ref/--load`) | 8096 | 9096 | `PDS_BUILD_PORT` / `buildPort` |

The table shows the defaults; the last column lists the environment variable and the [`pds.json`](#running-pds-from-your-repositories-pdsjson) key. Ripple always listens on SIS + 1000. For example, `PDS_SLOT_START_PORT=18087` puts slots 1–5 on SIS 18087–18091 and Ripple 19087–19091.
When you change these, keep the three ranges apart (pds does not check that they overlap); Ripple (SIS + 1000) must stay a valid port, so the variables accept at most 64535 (64531 for `PDS_SLOT_START_PORT`, so that slot 5 fits).

To move a slot off a port another program already uses, put `slots/slotN/ports.json` next to its image.
Only the keys you write override the defaults (`ripple` still follows `sis` + 1000 unless given):

```json
{ "ripple": 9189 }
```

`pds slot N up` refuses to start when the slot's SIS or Ripple port is already in use.

`pds slot N reset` replaces the image but keeps the slot's `ports.json`, `refs.json`, and `agentic-browser/` (AgenticBrowser settings saved by that slot). `--clear-refs` drops `refs.json`.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
uv run pds setup-plain --version 140   # plain-pharo/: Pharo 14 image + VM
uv run pds prepare-dev-base            # dev-base/: plain + pds/st/libs/*.st (via pds/st/load_libs.st)
uv run pds run-dev-base                # optional: open dev-base in the GUI to check it
```

### Running pds from your repositories (`pds.json`)

Install `pds` on your `PATH` so you can run it from any directory (editable, so it follows this checkout):

```bash
uv tool install -e "$PDS_HOME"   # PDS_HOME: this checkout
```

Without further setup, `pds` uses this checkout as its root. To pick a root and ports per repository, put a `pds.json` in the repository (or any parent directory; pds uses the nearest one above the cwd):

```json
{
  "directory": "../pharo-dev-spaces",
  "ports": { "devBasePort": 2001, "slotStartPort": 2002, "buildPort": 2010 }
}
```

- `directory` (required) is the pds root. A relative path is resolved from the directory holding `pds.json`; it must exist.
- `ports` and each of its keys are optional. They accept the same ranges as `PDS_DEV_BASE_PORT`, `PDS_SLOT_START_PORT`, and `PDS_BUILD_PORT`.
- Unknown keys are errors, both at the top level and inside `ports`.
- `pds.json` is a local setting: add it to the repository's `.gitignore` rather than committing it.

pds does not change directory: `--workdir`, `add-project .`, and the agent a slot launches still use your cwd. Register the repository explicitly with `pds add-project . --write`.

Precedence, highest first: `slots/slotN/ports.json` (per slot) > environment variables (`PDS_*_PORT`) > `pds.json` > defaults. `pds config` prints what it resolved and where each value came from. For example, in `~/git/MyApp` with the `pds.json` above (saved as `~/git/MyApp/pds.json`, with the checkout at `~/git/pharo-dev-spaces`) and `PDS_BUILD_PORT` overriding its `buildPort`:

```bash
PDS_BUILD_PORT=18096 pds config
```

```json
{
  "root": {"value": "/home/me/git/pharo-dev-spaces", "source": "pds.json:/home/me/git/MyApp/pds.json"},
  "configFile": "/home/me/git/MyApp/pds.json",
  "ports": {
    "devBasePort": {"value": 2001, "source": "pds.json"},
    "slotStartPort": {"value": 2002, "source": "pds.json"},
    "buildPort": {"value": 18096, "source": "env:PDS_BUILD_PORT"}
  },
  "locations": {
    "plainPharoDir": {"value": "/home/me/git/pharo-dev-spaces/plain-pharo", "source": "default"},
    "devBaseDir": {"value": "/home/me/git/pharo-dev-spaces/dev-base", "source": "default"}
  }
}
```

Per-slot ports are not included; see `pds slot N status`. `locations` is explained in the next section.

### Sharing plain-pharo and dev-base between pds roots (`pds-locations.json`)

When several pds roots (for example one per repository via `pds.json`) use the same Pharo, each would otherwise download its own `plain-pharo/` and build its own `dev-base/`.
`pds-locations.json` connects pds roots: put it in a pds root to use the `plain-pharo/` and `dev-base/` another pds root has already built.
You set up plain-pharo and dev-base once, in one shared root, and every connected root skips `setup-plain` and `prepare-dev-base` (saving build time) and keeps no copy of the VM, sources file, or dev-base image (saving disk space).
Each connected root still builds its own snapshots from the shared dev-base.

For example:

```json
{
  "plainPharoPds": "/home/me/pds/global/",
  "devBasePds": "/home/me/pds/global/"
}
```

With this file in `/home/me/pds/projA/`, projA uses `/home/me/pds/global/plain-pharo/` (VM and `*.sources`) and `/home/me/pds/global/dev-base/` (`run-dev-base`, `build-snapshot --full`, and `slot N reset` without a snapshot). Its snapshots, slots, `st-projects.json`, and archives stay in projA.

- Each value is the root of another pds, not the `plain-pharo/` or `dev-base/` directory itself. A relative path is resolved from the directory holding `pds-locations.json`; it must exist.
- Both keys are optional and independent. With only `plainPharoPds`, `pds prepare-dev-base` builds projA's own `dev-base/` from the shared plain image.
- A `pds-locations.json` in the referenced pds is not followed.
- Unknown keys, non-string values, malformed JSON, and a `pds-locations.json` that is not a file (e.g. a directory) are errors.
- `pds setup-plain` (with `plainPharoPds`) and `pds prepare-dev-base` (with `devBasePds`) refuse to run, even with `--force`; run them in the referenced pds.
- `pds config` shows the resolved directories under `locations`, with `source` `pds-locations.json:<path>` or `default`.

### Adding libraries to dev-base

`prepare-dev-base` runs `pds/st/load_libs.st`, which files in every `pds/st/libs/*.st` in file name order and then saves the image.
`001_agentic_browser.st` (AgenticBrowser + SIS) is there by default.
To have more packages in every image, add a load script such as `pds/st/libs/002_neo_json.st` and rebuild with `pds prepare-dev-base --force`.
Name it with a three-digit prefix greater than `001_` (`002_` to `999_`): the order is a plain name sort, so a name such as `000_foo.st` would run before AgenticBrowser.
Each script only loads code; `load_libs.st` saves and quits. Scripts you add are ignored by git.
The build stops at the first script that fails, and the error names that script.

For example, `pds/st/libs/002_neo_json.st` to load NeoJSON:

```smalltalk
Metacello new
  baseline: 'NeoJSON';
  repository: 'github://svenvc/NeoJSON/repository';
  load.
```

## Registering projects

`st-projects.json` lists the repositories loaded into snapshots, in load order.

```bash
uv run pds add-project ~/git/MyApp                       # print the entry
uv run pds add-project ~/git/MyApp --write               # append it to st-projects.json
uv run pds add-project ~/git/MyApp --groups Core,Tests --write
uv run pds add-project ~/git/Other --branch main --write  # repos without origin/develop
```

`add-project` reads only the BaselineOf name and `srcDirectory` (from `.project`). The packages to load, their order, and the platform-specific parts of the baseline are left to Metacello.

```json
[
  { "repository": "/home/me/git/MyApp", "baseline": "MyApp", "srcDir": "src", "groups": ["default"] },
  { "repository": "/home/me/git/Other", "baseline": "Other", "srcDir": "src", "groups": ["default"], "branch": "main" }
]
```

`branch` is optional and defaults to `develop`. Snapshot builds fetch `origin/<branch>` of each repository.

## Building snapshots

```bash
uv run pds build-snapshot --full   # first time, or to rebuild from scratch: starts from dev-base
uv run pds build-snapshot          # daily: starts from snapshots/current
```

Both modes:

1. `git fetch` each repository and extract `srcDir` at `origin/<branch>` (`develop` unless the entry sets `branch`) into a temporary directory, without touching your working trees.
2. Load each baseline with Metacello (`tonel://<extracted srcDir>`, with its `groups`).
3. Run the tests in the package directories under `srcDir` that are loaded in the image.
4. Only if every test passes: replace `snapshots/current`, write `snapshots/<date>.json` (build time, mode, base, SHA of each repository, test results), and archive the image to `archives/<date>.tar.gz`. If a test fails, `snapshots/current` is left unchanged.
5. Print the manifest JSON to stdout — also when tests fail (with the failing tests in `tests.failures` / `tests.errors`, without saving it), so the result is visible without opening the file.

Incremental builds pick up changed methods and baseline changes (new packages or dependencies). Removing or renaming packages and classes is not reflected; run `--full` for that.

## Slots

```bash
uv run pds list-slots                 # status of all slots as JSON; a slot with "running": false is free
uv run pds slot 2 status              # status of one slot
uv run pds slot 2 reset               # recreate slots/slot2 from snapshots/current (or dev-base)
uv run pds slot 1 reset --ref RepoA:feature/xxx          # overlay that origin branch and run tests
uv run pds slot 1 reset --ref RepoA:feature/xxx --ref RepoB:feature/yyy
uv run pds slot 1 reset --load        # repeat the branches saved in slots/slot1/refs.json
uv run pds slot 1 reset --ref RepoA:feature/xxx --no-test
uv run pds slot 1 reset --clear-refs  # drop refs.json and recreate a clean copy
uv run pds slot 2 up                  # start headless (SIS on 8088)
uv run pds slot 2 gui                 # or start with the GUI (pharo-ui) on the same ports
uv run pds slot 2 claude              # run Claude Code with MCP pointed at slot2
uv run pds slot 2 claude -- -p "/st-eval Smalltalk version"   # arguments after -- go to claude
uv run pds slot 2 claude --workdir ./repos/Stick -- -p "fix Stick"
uv run pds slot 2 cursor-agent        # run Cursor Agent with MCP pointed at slot2
uv run pds slot 2 cursor-agent -- -p "/st-eval Smalltalk version"   # arguments after -- go to cursor-agent
uv run pds slot 2 cursor-agent --workdir ./repos/Stick -- -p "fix Stick"
uv run pds slot 2 cursor-agent --approve-mcps --workdir ./repos/Stick -- -p "fix Stick"
uv run pds slot 2 opencode            # run opencode with MCP pointed at slot2
uv run pds slot 2 opencode -- run "/st-eval Smalltalk version"   # arguments after -- go to opencode
uv run pds slot 2 opencode --workdir ./repos/Stick -- run "fix Stick"
uv run pds slot 2 agy                 # run Antigravity CLI with MCP pointed at slot2
uv run pds slot 2 agy -- -p "/st-eval Smalltalk version"   # arguments after -- go to agy
uv run pds slot 2 agy --workdir ./repos/Stick -- -p "fix Stick"
uv run pds slot 2 down                # stop
```

`slot N claude [--workdir DIR]` exports `SIS_PORT` set to the slot's SIS port and runs `claude` in `DIR` (default: cwd). Claude has no directory flag, so pds changes into `DIR` before launching it. The smalltalk-dev plugin (>= [2.4.0](https://github.com/mumez/smalltalk-dev-plugin/releases/tag/v2.4.0)) reads `${SIS_PORT:-8086}`, so its `smalltalk-interop` connects to the slot while your user and project MCP servers stay available. pds warns when the installed plugin still has a fixed port; update it with `claude plugin update smalltalk-dev@smalltalk-dev-marketplace`.

`slot N cursor-agent [--workdir DIR]` runs `cursor-agent --workspace DIR` (`DIR` defaults to cwd). It merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.cursor/mcp.json` without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "${env:SIS_PORT}"` (Cursor expands `${env:NAME}` but not `${env:NAME:-default}`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself or expect the server default 8086. `--approve-mcps` is off by default because it auto-approves every MCP server Cursor loads, not only smalltalk; pass `--approve-mcps` to opt in. Arguments after `--` go to `cursor-agent`. Other MCP servers come from your user-level `~/.cursor/mcp.json` as usual.

`slot N opencode [--workdir DIR]` merges `smalltalk-interop` / `smalltalk-validator` into `DIR/opencode.json` (`DIR` defaults to cwd) without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "{env:SIS_PORT}"` (opencode expands `{env:NAME}`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself or expect the server default 8086. opencode has no directory flag, so pds changes into `DIR` before launching it. Arguments after `--` go to `opencode` (e.g. `run "..."` for non-interactive mode). Other MCP servers come from your `~/.config/opencode/opencode.json` as usual.

`slot N agy [--workdir DIR]` merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.agents/mcp_config.json` (`DIR` defaults to cwd) without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "<port>"` for the slot; `pds` also exports `SIS_PORT=8086+N` on launch and warns when it changes the file. agy has no directory flag, so pds changes into `DIR` before launching it. Arguments after `--` go to `agy` (e.g. `-p "/st-eval Smalltalk version"` for print mode). Other MCP servers come from your `~/.gemini/config/mcp_config.json` as usual.

`--ref NAME:BRANCH` resolves `NAME` to one `st-projects.json` entry: a unique baseline, otherwise a unique repository directory name, otherwise the absolute repository path. Repeat it to overlay several repositories. The set passed on that command replaces `slots/slotN/refs.json` (`[{"repository", "ref"}]`, branch names without an `origin/` prefix). `--load` reads that file and fetches the branches again, so a branch that has moved is loaded at its new commit; the file bytes stay as they were. `--ref` together with `--load` uses the `--ref` set. A plain reset still falls back to dev-base when no snapshot exists. An overlay requires `snapshots/current`.

The overlay copies that snapshot, `git fetch`es only the named branches, and Metacello-loads only those repositories. The others stay as they were built into the snapshot. Tests run unless `--no-test`, on the build port 8096: the fetched `srcDir` for named repositories, and `git archive` of the manifest sha for the others. `BaselineOf*` packages and dot-directories are skipped. The command prints one JSON document with `loaded`, `origin.refs` (repository, baseline, ref, and the fetched sha), `savedRefs`, and `tests` (`null` when tests were skipped). Exit code 0 means the load succeeded and every test passed or tests were skipped. A failed suite exits 1, keeps the loaded image, and writes `tests.json`. A fetch, archive, missing snapshot, busy build port, or Pharo run that does not write test results leaves the previous image and `refs.json` in place and prints `{"loaded": false, "error": "..."}`.

Changed methods, and packages or dependencies added by the baseline, are loaded. Removed or renamed packages and classes stay in the image, and a package removed on the branch is not tested. Rebuild the snapshot with `pds build-snapshot --full` for those changes.

`status` / `list-slots` include `origin`, recorded by `reset`: `{"source": "snapshots/current", "snapshot": "<date>", "builtAt": "<date>T<time>"}` (the latest `snapshots/<date>.json` manifest at reset time and its `builtAt`; `null` for manifests written before `builtAt` was recorded) or `{"source": "dev-base", "snapshot": null, "builtAt": null}`. An overlay adds `origin.refs`. It is `null` for a slot that was never reset (or was reset by an older pds). They also include `savedRefs` (the `refs.json` array, or `[]`) and `tests` (the last `tests.json`, or `null`). `origin.refs` is what this image contains. `savedRefs` is what the next `--load` uses. After a plain reset, `origin` has no `refs` key and `savedRefs` still holds the previous request.

A slot counts as running only if it was started with `pds slot N up` or `pds slot N gui`, which write a pid file.

## Coding agent skill

`skills/pharo-dev-spaces/` is an [Agent Skill](https://docs.claude.com/en/docs/claude-code/skills) that lets a coding agent (e.g. Claude Code) operate `pds` for you, from any project. Ask it things like "create a snapshot", "clone <URL> and add it to the projects", or "run the Stick tests in a free slot". The skill runs the commands above with `pds` when it is on `PATH` (so a repository's `pds.json` applies), otherwise via `uv run --project "$PDS_HOME" pds`, and follows guardrails like these:

- It asks before `--force` replaces an existing base image.
- It never stops a running slot that it only picked as free.
- It runs long builds in the background with a log.
- It launches a child agent in a slot non-interactively for a concrete task. Without a task, it prints the command for you to start an interactive session.

To use it, copy or symlink `skills/pharo-dev-spaces/` into another project's skills directory (or point your agent's skill search path at this repo), and set `PDS_HOME` to this checkout in that project's environment.

You can also install it with the [GitHub CLI](https://cli.github.com/) `gh skill install` command:

```
gh skill install mumez/pharo-dev-spaces
```

For Claude Code with a user-scoped install:

```
gh skill install mumez/pharo-dev-spaces --agent claude-code --scope user
```

## Layout

```
pharo-dev-spaces/
  pds/                  # the CLI (Python) and its .st scripts
  skills/pharo-dev-spaces/   # Agent Skill for operating pds
  plain-pharo/          # VM + plain image
  dev-base/
  pds-locations.json    # optional: use plain-pharo/ and dev-base/ of another pds root
  st-projects.json
  snapshots/
    current/            # image that slots start from
    <date>.json         # build manifests
  archives/<date>.tar.gz
  slots/slot{1..5}/    # Pharo.image/.changes, pharo.pid, pharo.log, refs.json, tests.json
```

Everything except `pds/`, `skills/`, `tests/`, and `tasks/` is generated and ignored by git. Set `directory` in a [`pds.json`](#running-pds-from-your-repositories-pdsjson) to use a different root directory.

## Development

```bash
uv run pytest            # unit tests
uv run pytest -m pharo   # integration tests that launch a real Pharo (needs plain-pharo/ and dev-base/)
```

## License

MIT

Past implementation plans are kept in `tasks/archive/`.
