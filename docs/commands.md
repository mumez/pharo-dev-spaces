# Command reference

- [Images](#images)
- [Base image: `setup-plain`, `prepare-dev-base`, `run-dev-base`](#base-image-setup-plain-prepare-dev-base-run-dev-base)
- [Registering projects: `add-project`](#registering-projects-add-project)
- [Building snapshots: `build-snapshot`](#building-snapshots-build-snapshot)
- [Slots: `slot N ...`, `list-slots`](#slots-slot-n--list-slots)
  - [Files for every slot: `slots/template/`](#files-for-every-slot-slotstemplate)
  - [Overlaying branches: `slot N reset --ref`](#overlaying-branches-slot-n-reset---ref)
  - [Launching coding agents](#launching-coding-agents)
  - [Slot status](#slot-status)
- [Configuration: `config`](#configuration-config)

The examples use `pds` on `PATH`; from a checkout without a global install, run `uv run pds` instead. Root, ports, and shared directories are described in [Configuration](configuration.md).

## Images

| Image | Directory | Description |
|---|---|---|
| plain | `plain-pharo/` | Pharo image + VM from get.pharo.org. All images share this VM and its sources file |
| dev-base | `dev-base/` | plain + [SIS](https://github.com/mumez/PharoSmalltalkInteropServer) + [AgenticBrowser](https://github.com/mumez/pharo-agentic-browser) (+ [your libraries](configuration.md#adding-libraries-to-dev-base)) |
| snapshot | `snapshots/current/` | dev-base (or the previous snapshot) + your projects at each origin branch (default `develop`), with all tests passing |
| slot | `slots/slot1..5/` | A disposable copy of the snapshot (or dev-base) for one agent session |

## Base image: `setup-plain`, `prepare-dev-base`, `run-dev-base`

```bash
pds setup-plain --version 140   # plain-pharo/: Pharo 14 image + VM from get.pharo.org
pds prepare-dev-base            # dev-base/: plain + pds/st/libs/*.st (via pds/st/load_libs.st)
pds run-dev-base                # optional: open dev-base in the GUI to check it
```

Both build commands refuse to replace an existing directory unless given `--force`. With a [`pds-locations.json`](configuration.md#sharing-plain-pharo-and-dev-base-between-pds-roots-pds-locationsjson) pointing at another root, they refuse to run at all; build in the referenced root instead.

## Registering projects: `add-project`

`st-projects.json` lists the repositories loaded into snapshots, in load order.

```bash
pds add-project ~/git/MyApp                       # print the entry
pds add-project ~/git/MyApp --write               # append it to st-projects.json
pds add-project ~/git/MyApp --groups Core,Tests --write
pds add-project ~/git/Other --branch main --write  # repos without origin/develop
```

`add-project` reads only the BaselineOf name and `srcDirectory` (from `.project`; `src` if absent). The packages to load, their order, and the platform-specific parts of the baseline are left to Metacello.

```json
[
  { "repository": "/home/me/git/MyApp", "baseline": "MyApp", "srcDir": "src", "groups": ["default"] },
  { "repository": "/home/me/git/Other", "baseline": "Other", "srcDir": "src", "groups": ["default"], "branch": "main" }
]
```

`branch` is optional and defaults to `develop`. Snapshot builds fetch `origin/<branch>` of each repository.

## Building snapshots: `build-snapshot`

```bash
pds build-snapshot --full   # first time, or to rebuild from scratch: starts from dev-base
pds build-snapshot          # daily: starts from snapshots/current
```

Both modes:

1. `git fetch` each repository and extract `srcDir` at `origin/<branch>` (`develop` unless the entry sets `branch`) into a temporary directory, without touching your working trees.
2. Load each baseline with Metacello (`tonel://<extracted srcDir>`, with its `groups`).
3. Run the tests in the package directories under `srcDir` that are loaded in the image.
4. Only if every test passes: replace `snapshots/current`, write `snapshots/<date>.json` (build time, mode, base, SHA of each repository, test results), and archive the image to `archives/<date>.tar.gz`. If a test fails, `snapshots/current` is left unchanged.
5. Print the manifest JSON to stdout — also when tests fail (with the failing tests in `tests.failures` / `tests.errors`, without saving it), so the result is visible without opening the file.

Incremental builds pick up changed methods and baseline changes (new packages or dependencies). Removing or renaming packages and classes is not reflected; run `--full` for that.

## Slots: `slot N ...`, `list-slots`

There are five fixed slots, `slot1` to `slot5`.

```bash
pds list-slots                 # status of all slots as JSON; a slot with "running": false is free
pds slot 2 status              # status of one slot
pds slot 2 reset               # recreate slots/slot2 from snapshots/current (or dev-base)
pds slot 1 reset --ref RepoA:feature/xxx          # overlay that origin branch and run tests
pds slot 1 reset --ref RepoA:feature/xxx --ref RepoB:feature/yyy
pds slot 1 reset --load        # repeat the branches saved in slots/slot1/refs.json
pds slot 1 reset --ref RepoA:feature/xxx --no-test
pds slot 1 reset --clear-refs  # drop refs.json and recreate a clean copy
pds slot 2 up                  # start headless (SIS on 8088)
pds slot 2 gui                 # or start with the GUI (pharo-ui) on the same ports
pds slot 2 gui --agentic-browser  # GUI, and evaluate `AgenticBrowser open` at startup
pds slot 2 claude              # run Claude Code with MCP pointed at slot2
pds slot 2 down                # stop
```

`reset` copies `Pharo.image`, `Pharo.changes`, and your files in [`slots/template/`](#files-for-every-slot-slotstemplate); the VM and the sources file stay in `plain-pharo/` and are shared by every slot. It replaces the image but keeps the slot's `ports.json`, `refs.json`, and `agentic-browser/` (AgenticBrowser settings saved by that slot). `--clear-refs` drops `refs.json`.

A slot counts as running only if it was started with `pds slot N up` or `pds slot N gui`, which write a pid file. `up` refuses to start when the slot's SIS or Ripple port is already in use; see [Ports](configuration.md#ports) to move a slot.

### Files for every slot: `slots/template/`

Every `reset`, with or without `--ref` / `--load`, copies the contents of `slots/template/` into the slot next to its image. `reset` creates the directory empty when it is missing. Use it for:

- shared libraries (`.so`, `.dll`, ...) that an FFI project's image looks up. An overlay copies them before it loads the branches and runs the tests.
- `agentic-browser/` settings that new slots should start with.

```
slots/template/
  libfoo.so
  agentic-browser/ab-settings.json
```

- **The slot's own settings win.** `agentic-browser/` is merged file by file, and a file the slot already has is kept. A later change to that file in the template therefore does not reach the slot; delete the slot's copy before `reset` to take it. Other files, such as `libfoo.so`, are replaced from the template on every reset.
- **Symlinks are copied as links.** Link large files instead of putting them in the template, to keep `reset` fast. A relative link resolves the same way from `slots/slotN/` as from `slots/template/`. Slots share the target of a link, so a slot that writes to it changes it for all of them.
- **Names pds manages are refused** at the top of the template, in any letter case: `Pharo.image`, `Pharo.changes`, `*.sources`, `origin.json`, `ports.json`, `refs.json`, `tests.json`, `pharo.pid`, `pharo.log`, `overlay.st`, and `test-results.json`. `reset` then fails and leaves the slot as it was.

### Overlaying branches: `slot N reset --ref`

`--ref NAME:BRANCH` resolves `NAME` to one `st-projects.json` entry: a unique baseline, otherwise a unique repository directory name, otherwise the absolute repository path. Repeat it to overlay several repositories. The set passed on that command replaces `slots/slotN/refs.json` (`[{"repository", "ref"}]`, branch names without an `origin/` prefix). `--load` reads that file and fetches the branches again, so a branch that has moved is loaded at its new commit; the file bytes stay as they were. `--ref` together with `--load` uses the `--ref` set. A plain reset still falls back to dev-base when no snapshot exists. An overlay requires `snapshots/current`.

The overlay copies that snapshot, `git fetch`es only the named branches, and Metacello-loads only those repositories. The others stay as they were built into the snapshot. Tests run unless `--no-test`, on the build port 8096: the fetched `srcDir` for named repositories, and `git archive` of the manifest sha for the others. `BaselineOf*` packages and dot-directories are skipped. The command prints one JSON document with `loaded`, `origin.refs` (repository, baseline, ref, and the fetched sha), `savedRefs`, and `tests` (`null` when tests were skipped). Exit code 0 means the load succeeded and every test passed or tests were skipped. A failed suite exits 1, keeps the loaded image, and writes `tests.json`. A fetch, archive, missing snapshot, busy build port, or Pharo run that does not write test results leaves the previous image and `refs.json` in place and prints `{"loaded": false, "error": "..."}`.

Changed methods, and packages or dependencies added by the baseline, are loaded. Removed or renamed packages and classes stay in the image, and a package removed on the branch is not tested. Rebuild the snapshot with `pds build-snapshot --full` for those changes.

### Launching coding agents

Each agent command starts the agent connected to the slot's SIS port. Arguments after `--` go to the agent, and `--workdir DIR` (default: cwd) sets the directory it works in.

Install [smalltalk-dev-plugin](https://github.com/mumez/smalltalk-dev-plugin) in each coding agent you launch first. pds only points the agent's MCP servers at the slot. Slash commands such as `/st-eval` in the examples below come from the plugin's skills and do not work without it. See the plugin's README for how to install it in each agent.

```bash
pds slot 2 claude -- -p "/st-eval Smalltalk version"
pds slot 2 claude --workdir ./repos/Stick -- -p "fix Stick"
pds slot 2 cursor-agent -- -p "/st-eval Smalltalk version"
pds slot 2 cursor-agent --approve-mcps --workdir ./repos/Stick -- -p "fix Stick"
pds slot 2 opencode -- run "/st-eval Smalltalk version"
pds slot 2 opencode --workdir ./repos/Stick -- run "fix Stick"
pds slot 2 agy -- -p "/st-eval Smalltalk version"
pds slot 2 agy --workdir ./repos/Stick -- -p "fix Stick"
pds slot 2 codex -- -p "/st-eval Smalltalk version"
pds slot 2 pi -- -p "/st-eval Smalltalk version"
pds slot 2 pi --workdir ./repos/Stick -- -p "fix Stick"
pds slot 2 grok -- -p "/st-eval Smalltalk version"
pds slot 2 grok --workdir ./repos/Stick -- -p "fix Stick"
```

**Claude Code** — `slot N claude [--workdir DIR]` exports `SIS_PORT` set to the slot's SIS port and runs `claude` in `DIR`. Claude has no directory flag, so pds changes into `DIR` before launching it. The smalltalk-dev plugin (>= [2.4.0](https://github.com/mumez/smalltalk-dev-plugin/releases/tag/v2.4.0)) reads `${SIS_PORT:-8086}`, so its `smalltalk-interop` connects to the slot while your user and project MCP servers stay available. pds warns when the installed plugin still has a fixed port; update it with `claude plugin update smalltalk-dev@smalltalk-dev-marketplace`.

**Cursor Agent** — `slot N cursor-agent [--workdir DIR]` runs `cursor-agent --workspace DIR`. It merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.cursor/mcp.json` without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "${env:SIS_PORT}"` (Cursor expands `${env:NAME}` but not `${env:NAME:-default}`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself or expect the server default 8086. `--approve-mcps` is off by default because it auto-approves every MCP server Cursor loads, not only smalltalk; pass `--approve-mcps` to opt in. Other MCP servers come from your user-level `~/.cursor/mcp.json` as usual.

**opencode** — `slot N opencode [--workdir DIR]` merges `smalltalk-interop` / `smalltalk-validator` into `DIR/opencode.json` without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "{env:SIS_PORT}"` (opencode expands `{env:NAME}`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself or expect the server default 8086. opencode has no directory flag, so pds changes into `DIR` before launching it. Use `run "..."` after `--` for non-interactive mode. Other MCP servers come from your `~/.config/opencode/opencode.json` as usual.

**Antigravity CLI** — `slot N agy [--workdir DIR]` merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.agents/mcp_config.json` without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "<port>"` set to the slot's SIS port; `pds` also exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. agy has no directory flag, so pds changes into `DIR` before launching it. Use `-p "..."` after `--` for print mode. Other MCP servers come from your `~/.gemini/config/mcp_config.json` as usual.

**Codex CLI** — `slot N codex [--workdir DIR]` passes `--cd DIR` and injects the smalltalk-dev MCP servers with repeated Codex `--config` overrides. The slot's SIS port is passed explicitly to `smalltalk-interop`; existing Codex user and project configuration remains available.

**Pi** — `slot N pi [--workdir DIR]` merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.pi/mcp.json` without dropping other existing servers; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `"SIS_PORT": "${SIS_PORT}"` (Pi expands `${NAME}` in `env`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself; without it Pi does not start the smalltalk servers. Pi reads that project file only after project trust, so pds passes `--approve` for this process unless `--approve` / `-a` or `--no-approve` / `-na` appears before `--`. Pi has no directory flag, so pds changes into `DIR` before launching it. Use `-p "..."` (or `--print`) after `--` for print mode. Other MCP servers come from your user-level `~/.pi/agent/mcp.json` as usual.

**Grok** — `slot N grok [--workdir DIR]` runs `grok --cwd DIR`. It merges `smalltalk-interop` / `smalltalk-validator` into `DIR/.grok/config.toml` without dropping other existing servers or other project tables; on name clashes, smalltalk-dev wins. `smalltalk-interop` uses `SIS_PORT = "${SIS_PORT}"` (Grok expands `${VAR}` in `env`); `pds` exports `SIS_PORT` (the slot's SIS port) on launch and warns when it changes the file. Outside pds, set `SIS_PORT` yourself; without it the smalltalk servers will not start. Project MCP servers run only after the folder is trusted, so pds passes `--trust` unless `--trust` appears before `--`. Grok stores that grant in `~/.grok/trusted_folders.toml`. Use `-p "..."` (or `--single`) after `--` for print mode. Other MCP servers come from your user-level `~/.grok/config.toml` as usual.

**`pds-context.json`** — every agent command writes `DIR/pds-context.json` before launching the agent, recording which pds slot the workdir was used with:

```json
{
  "agent": "claude",
  "slot": "slot2",
  "pdsRoot": "/home/me/pharo-dev-spaces",
  "sisPort": 8088,
  "updatedAt": "2026-12-07T15:04:05+09:00"
}
```

`agent` is the subcommand name, `pdsRoot` the absolute pds root, `sisPort` the slot's SIS port (with `pds.json` / `ports.json` overrides applied), and `updatedAt` the local launch time. An agent that pds did not start, or a reviewer, can read it to find the slot and connect to its SIS port. The file is overwritten on every launch and never deleted, so it may be stale: treat it as a hint and check the slot with `pds slot N status` before relying on it. When `DIR` is in a git repository, pds adds `pds-context.json` to the repository's `info/exclude` so it is not committed (a file git already tracks stays tracked). pds refuses to write through a symlink that resolves outside `DIR`; any write failure only prints a warning and the agent still starts.

**AgenticBrowser** — [AgenticBrowser](https://github.com/mumez/pharo-agentic-browser) is built into dev-base, so every slot image has it. `pds slot N gui --agentic-browser` starts the Pharo UI and evaluates `AgenticBrowser open`. `pds slot N gui` starts the UI without it; evaluate `AgenticBrowser open` in a Playground to open it afterwards. The flag exists only on `gui`, not on `up`. Use it if you prefer working in a GUI, or to hand context to the agent interactively with screenshots and code mentions while you develop.

### Slot status

`status` / `list-slots` include `origin`, recorded by `reset`: `{"source": "snapshots/current", "snapshot": "<date>", "builtAt": "<date>T<time>"}` (the latest `snapshots/<date>.json` manifest at reset time and its `builtAt`; `null` for manifests written before `builtAt` was recorded) or `{"source": "dev-base", "snapshot": null, "builtAt": null}`. An overlay adds `origin.refs`. It is `null` for a slot that was never reset (or was reset by an older pds). They also include `savedRefs` (the `refs.json` array, or `[]`) and `tests` (the last `tests.json`, or `null`). `origin.refs` is what this image contains. `savedRefs` is what the next `--load` uses. After a plain reset, `origin` has no `refs` key and `savedRefs` still holds the previous request.

## Configuration: `config`

`pds config` prints the resolved root, ports, and `plain-pharo/` / `dev-base/` locations, with where each value came from. See [Configuration](configuration.md#choosing-the-pds-root-and-ports-per-repository-pdsjson) for an example.
