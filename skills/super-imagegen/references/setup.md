# Dependencies and setup

Read this before first use, or whenever the installed private skill, the doctor gate, the runtime lock, or the handoff path fails.

## Runtime requirements

| Requirement | Source | Purpose |
|---|---|---|
| Private `azhou-imagegen` skill install | The machine's already-installed skill root (for example `~/.agents/skills/azhou-imagegen/`); resolved through the harness skill roots, never downloaded here | The generation CLI, its doctor gate, the runtime lock, and the export command |
| Python 3 | The runtime that executes the installed skill's standard-library CLI | Run `azhou_gen.py`, the doctor gate, and the export helper |
| Local inference stack and model weights | Installed and licensed inside the private environment only | The actual raster generation; never vendored, fetched, or reinstalled by this package |
| macOS | The host the private pipeline is currently hardened on | Resource observation; the doctor gate reports the real machine state |

This package contains the contract layer only. The generation code, prompt templates, style masters, character references, model weights, runtime locks, and receipt stores of the private install are **not vendored** and are never copied into this package or any checkout. A missing install is a named hold, not a prompt for a substitute.

**Fail closed:** when the installed private skill cannot be resolved, its Python entry point is broken, or the doctor gate reports a blocking item, stop with `🔒 阿舟暂停这一项` and name the gap. Do not fall back to another generator, a different model, an online image service, or a partial copy of the private install. Do not install or download models to "fix" the gate; fixing the private environment is the owner's authorized action.

## Locate and inspect before executing

Resolve the install through the harness skill roots in order, then verify the CLI responds:

```bash
python <installed>/scripts/azhou_gen.py --help
python <installed>/scripts/azhou_gen.py --doctor --json
```

Treat `--help` as the parameter authority — flags, defaults, and profiles are read from the installed copy, not from memory or from this document. `--doctor --json` must be run with the request's actual profile, model, and output parameters; a doctor pass on different parameters proves nothing for this request. The doctor reports model components, applicable LoRAs, the runtime lock, the output directory, and observed machine resources. It never downloads anything, and it never installs anything.

On a machine without a captured runtime lock, the first run may capture one with the installed runtime tool (`azhou_runtime.py --create` pointing at a new lock file). Capture records the runtime identity; it does not install, download, or overwrite an existing lock, and a captured lock is handed to `--runtime-lock` or the private environment's default location — never committed anywhere.

## Execution lock and concurrency

The installed CLI holds a non-blocking machine-local file lock while a generation task runs. When another local inference task owns the lock, the new task is refused: report the hold and wait for the owner task to finish instead of bypassing, killing, or queuing silently. A timeout budget is a resource bound, not a duration promise; a started process is not a delivered image.

## Outputs, exports, and cleanliness

- Write outputs only to explicit new paths chosen for the request; never overwrite an existing image, lock, receipt, or master.
- A plain image delivers the export copy: the installed export command writes it to the requested new path and a pixel-level read-back verifies it; the internal original is never modified.
- Prompt files, receipts, dispatch records, and the engine-written original can carry private content: keep every private path inside the authorized root and out of Git.

### Preflight

Before any write and before the doctor gate, run the checks below on each private path and on one requested delivery path per seed, each check on the paths it names. A requested delivery path gets only the delivery-path checks and neither Git check; those take private paths alone. A failed check stops the attempt with a named hold and no write.

- A plain image lands in private paths first: write `--out` to a new file under `.azhou/super-imagegen/` at the authorized project root, so that the run directory the CLI creates beside it (prompt, logs, and a receipt with machine-local paths) stays private as well; use `--run-dir` to place that run directory elsewhere (single-seed runs only). A prompt file this entry writes goes under `.azhou/super-imagegen/` as well.
- Check the requested delivery path before the doctor gate: the installed export command writes a new `.png` only, so a path with another extension, a path that already exists, or one outside the authorized root stops this attempt with a named hold that names a usable path. Reject a final symlink even when it is dangling and reject any existing ancestor that is not a directory. No inference runs for a path that preflight identifies as undeliverable.
- Resolve existing destination ancestors before checking the authorized root; do not create directories or probe writes during this check. A non-writable nearest existing parent, or a path whose containment cannot be established, is a named hold before inference; missing intermediate directories may be created by the exporter after inference. These checks cannot guarantee a later export against permission changes or concurrent path replacement; report an export failure if one occurs. When there are multiple seeds, check the actual delivery destinations below, not the base name used only to derive them.
- Keep the run area private in its modes as well: create the run area's directories as `0700`, write any file of your own there as `0600`, and run the generation command under `umask 077`, so the prompt, logs, and receipt stay readable by the current user only; check those modes after the run.
- Before any write, prove where each private path lands — the private `--out`, its run directory wherever `--run-dir` puts it, and any prompt file this entry writes: inside the root authorized for this request, with no symbolic link from that root down. The private CLI rejects only a link at the final name and then follows the rest, so a linked directory would move the prompt, logs, and receipt outside the root. A linked or out-of-root path stops this attempt with a named hold and no write.
- For a multi-seed request, before any write, expand the actual output for every seed from `--out`: `<stem>-seed-<seed><suffix>` in the same directory, and its default run directory `<output>.run/`. Apply the private-path and Git checks below to each output and its own run directory, as well as the prompt file. If any fails, stop the entire attempt with a named hold before creating any of them. The installed CLI allows `--run-dir` only for a single seed; check that explicit directory for a single-seed request instead.
- For a plain multi-seed request, plan one distinct delivery `.png` per seed before the doctor gate. If the user gives one base delivery path, require a `.png` suffix and derive each as `<stem>-seed-<seed>.png` beside it; if the user names individual paths, require exactly one mapped path per seed. Duplicate seeds or duplicate delivery paths stop the attempt with a named hold. Apply the delivery-path checks above to every planned destination before inference, then export each successful run's receipt to its matching destination. Never reuse one output path for multiple exports or deliver the private original as a fallback.
- In a Git work tree, that write waits on two checks for each private path inside it: `git check-ignore -q <path>` exits 0 — with a trailing slash for a directory that does not exist yet — and `git --literal-pathspecs ls-files -- <path>` exits 0 and prints nothing, so nothing private lands where Git would track or stage it. A private path inside a Git work tree besides the one the request runs in waits on the same two checks, wherever the request runs. Establish that first: `git -C <the path's nearest existing directory> rev-parse --show-toplevel` exits 0 and prints the root of the work tree that owns the path. When it fails, the path lies outside every work tree, and gets neither check, only if that directory and every directory above it hold no `.git` entry; otherwise the work tree cannot be established. Inside one, run both checks from that same directory with the path written in absolute form. When a check fails or that work tree cannot be established, stop before the write with a named hold that says which path failed and what would make it pass, and leave the project's ignore rules alone; the user makes that change and asks again, or names a location outside every Git work tree.

## Maintenance boundary

The private install is upgraded inside its authorized environment by its owner; this package pins no version and must not reach into, patch, or reconfigure it. When the private CLI's command surface changes in a way this contract depends on, update this package's workflow and [provenance](provenance.md) baseline hashes together in one reviewed change, and re-run the skill validator before the change lands. Do not silently drift the contract ahead of or behind the installed reality.
