# Configuration

- [Choosing the pds root and ports per repository (`pds.json`)](#choosing-the-pds-root-and-ports-per-repository-pdsjson)
- [Sharing plain-pharo and dev-base between pds roots (`pds-locations.json`)](#sharing-plain-pharo-and-dev-base-between-pds-roots-pds-locationsjson)
- [Ports](#ports)
- [Using your own Pharo VM (`PDS_PHARO_VM`)](#using-your-own-pharo-vm-pds_pharo_vm)
- [Adding libraries to dev-base](#adding-libraries-to-dev-base)

See the [command reference](commands.md) for the commands themselves.

## Choosing the pds root and ports per repository (`pds.json`)

Without further setup, `pds` uses its own checkout as its root. To pick a root and ports per repository, put a `pds.json` in the repository (or any parent directory; pds uses the nearest one above the cwd):

```json
{
  "directory": "../pharo-dev-spaces",
  "ports": { "devBasePort": 2001, "slotStartPort": 2002, "buildPort": 2010 }
}
```

- `directory` (required) is the pds root. A relative path is resolved from the directory holding `pds.json`; it must exist.
- `ports` and each of its keys are optional. They accept the same ranges as `PDS_DEV_BASE_PORT`, `PDS_SLOT_START_PORT`, and `PDS_BUILD_PORT` (see [Ports](#ports)).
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
  },
  "pharoVm": {"value": "/home/me/git/pharo-dev-spaces/plain-pharo/pharo", "source": "default"}
}
```

Per-slot ports are not included; see `pds slot N status`. `locations` is explained in the next section, `pharoVm` in [Using your own Pharo VM](#using-your-own-pharo-vm-pds_pharo_vm).

## Sharing plain-pharo and dev-base between pds roots (`pds-locations.json`)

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

## Ports

Each image `pds` starts gets its own ports, so images never collide:

| Image | SIS (`PHARO_SIS_PORT`) | Ripple / WebUI (`PHARO_RIPPLE_PORT`) | Set SIS with |
|---|---|---|---|
| standalone (`run-dev-base`) | 8086 | 9086 | `PDS_DEV_BASE_PORT` / `devBasePort` |
| slot N (1–5) | 8086 + N | 9086 + N | `PDS_SLOT_START_PORT` / `slotStartPort` (port of slot 1; slot N uses it + N − 1) |
| builds (`build-snapshot`, `prepare-dev-base`, `slot N reset --ref/--load`) | 8096 | 9096 | `PDS_BUILD_PORT` / `buildPort` |

The table shows the defaults; the last column lists the environment variable and the [`pds.json`](#choosing-the-pds-root-and-ports-per-repository-pdsjson) key. Ripple always listens on SIS + 1000. For example, `PDS_SLOT_START_PORT=18087` puts slots 1–5 on SIS 18087–18091 and Ripple 19087–19091.
When you change these, keep the three ranges apart (pds does not check that they overlap); Ripple (SIS + 1000) must stay a valid port, so the variables accept at most 64535 (64531 for `PDS_SLOT_START_PORT`, so that slot 5 fits).

To move a slot off a port another program already uses, put `slots/slotN/ports.json` next to its image.
Only the keys you write override the defaults (`ripple` still follows `sis` + 1000 unless given):

```json
{ "ripple": 9189 }
```

`pds slot N up` refuses to start when the slot's SIS or Ripple port is already in use.

## Using your own Pharo VM (`PDS_PHARO_VM`)

By default every image runs with the VM that `pds setup-plain` downloads from get.pharo.org into `plain-pharo/`. That prebuilt VM does not run everywhere (for example on NixOS). Set `PDS_PHARO_VM` to the executable of a Pharo VM you installed yourself to use it instead:

```bash
export PDS_PHARO_VM=/path/to/pharo   # or just `pharo` when it is on PATH
pds setup-plain --version 140        # downloads only the image
```

- `pds setup-plain` then downloads only the image and the sources file.
- Headless commands run `$PDS_PHARO_VM --headless <image> ...`; GUI commands (`run-dev-base`, `slot N gui`) run `$PDS_PHARO_VM <image>`.
- Keep the variable set for every `pds` command (`pds config` shows the VM in use as `pharoVm`), and use a VM that matches the Pharo version of the image.

## Adding libraries to dev-base

`prepare-dev-base` runs `pds/st/load_libs.st`, which files in every `pds/st/libs/*.st` in file name order and then saves the image.
`001_agentic_browser.st` (AgenticBrowser + SIS) is there by default.
To have more packages in every image, add a load script such as `pds/st/libs/002_neo_json.st` and rebuild with `pds prepare-dev-base --force`.
Name it with a three-digit prefix greater than `001_` (`002_` to `999_`): the order is a plain name sort, so a name such as `000_foo.st` would run before AgenticBrowser.
Each script only loads code; `load_libs.st` saves and quits. Scripts you add are ignored by git.
The build stops at the first script that fails, and the error names that script.

The `libs/` directory belongs to the pds checkout (`$PDS_HOME/pds/st/libs/`), not to a pds root, so the scripts apply to every root that runs `prepare-dev-base` from that checkout.

For example, `pds/st/libs/002_neo_json.st` to load NeoJSON:

```smalltalk
Metacello new
  baseline: 'NeoJSON';
  repository: 'github://svenvc/NeoJSON/repository';
  load.
```
