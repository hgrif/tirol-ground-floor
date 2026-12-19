# Shared render store (renders across worktrees)

Since 2026-12-19 render pictures are **not tracked in git** (the history had grown to 6.3 GB, 5 GB of it old
renders). Renders are local files, so worktrees no longer get each other's renders through merges. The shared render
store fills that gap: one store per machine that every worktree and the main checkout publish to and fetch from.

## Scope

In the store (local-only, gitignored in every checkout):

- `derived/<plan>/views/**`: every style folder (`neutral`, `tirol_main`, `tirol_main_evening`, `_hires_test`, …),
  `views/pascal/` (Pascal editor shots), `overview.png` and the `render_inputs.json` stamps
- the `.blend`/`.glb` files the same Blender job writes to `derived/<plan>/model/` (+ the `.inputs.json` GLB stamp):
  they are part of the job's expected outputs, so without them a stamp never counts as current in another checkout
- `derived/_trials/<trial>/*.png` (decor trials)

**Not** in the store (still tracked in git): `views/<style>/mood/**` (paid Gemini mood renders), `plan/`,
`geometry.json`, `report.md`, `lighting/`, `_compare/`.

## Design

### Where

`<git common dir>/tirol-renders/` — the same `.git` folder the render queue already uses for its slot locks
(`src/tirol/render_queue.py`), so it is shared by the main checkout and every worktree, and `git worktree remove`
never touches it. Override with `TIROL_RENDER_STORE=<path>`; `TIROL_RENDER_STORE=off` disables the store (sandbox).
Fallback when there is no git dir: `~/.cache/tirol/renders`.

```
tirol-renders/
  objects/<aa>/<sha256>          content-addressed blobs, written once (tmp + rename), read-only
  entries/<group>/<id>.json      one entry per published render job (atomic write)
  store.lock                     flock for gc (publish/fetch don't need it: blobs and entries are write-once)
```

### Entries: one per render job, keyed like the stamps

A render job is what `scripts/blender/run.py` stamps: plan + views subdir + **arg key** (`render_queue.stamp_key`,
the canonical identity args such as `--style tirol_main --only top_ortho,birdseye --angles 0`) + **input key**
(`render_queue.input_key`: geometry, Blender scripts, assets, style chain, Blender binary).

```json
{
  "group": "optie_1/views/tirol_main",
  "plan": "optie_1", "subdir": "views/tirol_main",
  "arg_key": "--angles 0 --only top_ortho,birdseye --style tirol_main",   // null for keyless entries
  "input_key": "9f2c…",                                                   // null for keyless entries
  "glb_key": "…",                                                         // optional: GLB stamp key
  "created": "2026-12-19T14:03:11+01:00",
  "source": {"checkout": "agitated-wing-dd5f29", "branch": "claude/…", "commit": "d293b0e2"},
  "files": {"views/tirol_main/top_ortho.png": "<sha256>", "model/model_tirol_main.blend": "<sha256>", …}
}
```

Paths in `files` are relative to the plan's output root (`derived/<plan>/`, or `derived/_trials/` for trials).

**Keyless entries** (`arg_key`/`input_key` null) are for pictures without a render stamp: Pascal shots, decor trials,
`_hires_test`, and legacy files that cannot be attributed to a stamp entry. For them, newest wins.

### Why a content-addressed store with copies, not symlinks

- **Symlinking `views/` into a shared folder** fails twice: git-tracked mood renders live *inside*
  `views/<style>/mood/` (git refuses paths beyond a symlink), and one shared folder means a branch with different
  inputs overwrites what `main` sees, so stamps ping-pong and both sides re-render.
- **Per-file symlinks/hardlinks into the blob store** are unsafe: Blender and PIL overwrite PNGs in place, which would
  write through the link and corrupt the blob for every checkout.
- **Copies** (APFS `clonefile` when available, so they cost no disk; plain copy otherwise) are what a worktree sees:
  ordinary files every reader already handles. Blobs dedupe identical renders across entries.

### Which version a checkout gets ("latest")

For each (group, arg key), a checkout gets:

1. the newest entry whose `input_key` equals **this checkout's own** input key for that arg key (computed with
   `render_queue.input_key` from its `geometry.json` and scripts), so the render matches the checkout's inputs and its
   stamp counts as current; otherwise
2. the **newest** entry by `created`, so a picture is always there. Its stamp records the key it was *really* rendered
   with, which does not match, so `run.py` still re-renders when asked and `tirol dashboard` shows it as behind.

Keyless groups: newest entry wins. Per file, an entry chosen for a more specific arg key never loses a file to an
older one; when two arg keys write the same file, the newer entry wins.

A local file whose content is not in the store (an unpublished local render) is **never overwritten**: sync first
publishes it (as a keyless legacy entry, or keyed when its stamp attributes it), then fetches.

### Flow

- **Render** (`scripts/blender/run.py`, `run_job`): before rendering (pre-slot and again in-slot), if the local stamp
  is not current, look in the store for an entry with this arg key + input key that has every expected output: if
  found, copy the files in, write the stamp (+ GLB stamp) and skip Blender (`[store] … fetched from <checkout>`).
  After a successful render (after `record` and the overview sheet), publish the job's expected outputs + overview.
  `--force` renders anyway and publishes the result.
- **Other writers** publish keyless entries after writing: `scripts/blender/render_trial.py` (trial PNGs),
  `tirol pascal --shots` (`views/pascal/`).
- **Readers** (`build_mood_gallery.py`, `build_share_view.py`, `variant_discussion.py`, `build_furniture_catalog.py`,
  `tirol dashboard`) call `render_store.sync(...)` scoped to what they read before reading, so they always see the
  newest pictures without a manual step. Paths still come only from `src/tirol/paths.py`.
- **New worktree**: a `post-checkout` hook (pre-commit stage, fires on `git worktree add`) runs
  `tirol renders sync --quiet`; a `post-merge` hook does the same on `main` after a merge (it picks the renders that
  match the merged inputs). Without hooks: one command, `uv run tirol renders sync`.

### Commands

```bash
uv run tirol renders status [<plan>…]        # per plan/style: current / behind (newest store render, other inputs) / missing / unpublished
uv run tirol renders sync [<plan>…] [--dry-run] [--quiet]   # publish unpublished local renders, then fetch the best version
uv run tirol renders publish [<plan>…]       # publish local renders (first-time import of existing views folders)
uv run tirol renders gc [--keep N] [--dry-run]   # keep the newest N entries per (group, arg key) (default 3) + every entry
                                                 # less than 14 days old; delete unreferenced blobs
```

### Usage

```bash
uv run tirol renders status            # what a sync would do, per folder (read-only)
uv run tirol renders sync              # publish your unpublished renders, then copy in the best version of the rest
uv run tirol renders publish           # first-time import of a checkout's views (main checkout, once)
pre-commit install                     # (re-run once) also installs the post-checkout + post-merge sync hooks
TIROL_RENDER_STORE=off uv run …        # work without the store (tests do this automatically, tests/conftest.py)
```

A no-op sync of all plans (~470 MB of views, ~270 files) takes ~0.03 s: local file hashes are cached by size + mtime
in `<store>/local/<checkout>.json`, so only changed files are read. A first publish of everything takes < 1 s on APFS
(blobs are clones).

### Implementation notes (built 2026-12-19, src/tirol/render_store.py)

Where the build refines or deviates from the design above:

- **Entry fields**: besides the fields shown, `kind` (`render` / `glb` / `keyless`), `created_ts`, `expected` (the
  job's expected outputs: what `fetch_job` requires and what must be the entry's own content before its stamp is
  written) and, for jobs that export a GLB, `glb` + `glb_key` + `glb_arg_key`.
- **GLB-only exports** (`run.py --style tirol_main --glb --no-render`, the share view's models) are published as
  `kind: glb` entries in group `<plan>/model/<stem>`, keyed by the GLB stamp key; fetching one writes only the
  `.inputs.json` GLB stamp, never a render stamp (a `--no-render` key would otherwise "cover" every camera on the
  dashboard). `run.py` still never skips `--no-render` runs.
- **Stamps are not stored as files**: `render_inputs.json` and `model*.inputs.json` are rebuilt from the entry keys
  (`render_queue.record` / `record_glb`, merged per arg key). A stamp value that is current for this checkout is never
  replaced by another entry's key.
- **Per file**, the entry whose input key matches this checkout wins; otherwise the newest (keyed or keyless) wins.
  Keyless "newest wins" is per file across all keyless entries of a group (each publish holds only some files). The
  checkout's input keys are computed only when a choice depends on them.
- **Sync attributes** unpublished files to a keyed entry only when the views folder's stamp is current for this checkout
  *and* every expected output exists (including the `.blend`); otherwise they go into a keyless legacy entry.
  `tirol renders publish` also publishes keyed entries for current stamps whose files are already in the store.
  Legacy entries are dated by their newest file's mtime (not the publish time), so an old picture never beats a newer
  render in another checkout; installed files get the entry's date as mtime (the dashboard compares mtimes).
- **Git-tracked files are never overwritten** by a sync (safety while renders were still tracked).
- The furniture catalog reads no store-scope files (only `derived/_compare/furniture_catalog/`), so it does not sync.
- The hooks run `sh -c '… renders sync --quiet || true'` (the `|| true` covers a checkout without a usable venv);
  `--quiet` catches every error and skips file-only checkouts (`PRE_COMMIT_CHECKOUT_TYPE=0`).
- The Blender lookup moved to `src/tirol/blender_bin.py` (run.py, the dashboard and the store share it).
- gc also keeps a keyless entry while it is the newest source of one of its files, and never deletes a blob younger
  than an hour (a publish may still be writing its entry).

### Backup / off-machine (not built)

Recommended if wanted: `rsync -a <git common dir>/tirol-renders/ <backup disk or NAS>/tirol-renders/` (write-once blobs
and entries make incremental copies trivial), or Time Machine (the main checkout's `.git` is included by default).
Not GitHub/Git LFS: renders are regenerable and the point of the change is to keep them out of git hosting.

### Open questions

- A picture that is no longer rendered (a removed camera) keeps coming back from older entries until gc drops them.

- Should the share view's GLBs (`model_tirol_main.glb`) also come from the store when building `site_share/`? (They do
  if the job published them; the builder syncs first.)
- gc policy: 3 newest per job + 14 days is a guess; the store will grow with every bird's-eye refresh (~1–5 MB) and
  every `.blend` (up to 40 MB).
