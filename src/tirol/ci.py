"""Local and remote CI checks: repo hygiene, derived-artifact sync, lint, format, and tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from tirol.design.apply import apply_variant, load_variant, variant_geometry
from tirol.design.checks import check_variant
from tirol.design.model import json_schema
from tirol.export import export_geometry
from tirol.paths import outputs
from tirol.plan import ROOT, Plan
from tirol.validate import validate

try:
    import yaml
except ImportError:  # pragma: no cover - optional fallback if PyYAML is absent
    yaml = None

SKIP_DIRS = {
    ".git",
    ".venv",
    ".worktrees",
    ".claude",
    ".ruff_cache",
    ".pytest_cache",
    "__pycache__",
    "scratch",
    "site",
}
BINARY_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".heic",
    ".pdf",
    ".blend",
    ".blend1",
    ".glb",
    ".dxf",
    ".fcstd",
    ".step",
    ".ifc",
    ".xlsx",
    ".docx",
    ".pyc",
    ".ico",
}
LARGE_FILE_LIMIT_BYTES = 10 * 1024 * 1024  # 10 MB
LARGE_FILE_ALLOWED_ROOTS = ("data", "derived")


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _repo_files(root: Path) -> list[Path]:
    """Return tracked files via git ls-files when available, otherwise walk the workspace."""
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "-z"],
            cwd=root,
            stderr=subprocess.DEVNULL,
        )
        paths = [root / p for p in out.decode("utf-8").split("\0") if p]
        return [p for p in paths if p.is_file()]
    except (OSError, subprocess.CalledProcessError):
        files: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                files.append(Path(dirpath) / name)
        return files


def _check_merge_conflicts(path: Path, rel: str) -> list[str]:
    if path.suffix.lower() in BINARY_EXTS or rel.startswith("data/converted/ocr/"):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []

    has_start = False
    issues: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.startswith("<<<<<<< "):
            has_start = True
            issues.append(f"{rel}:{lineno}: merge conflict marker '<<<<<<<'")
        elif has_start and line.startswith(">>>>>>> "):
            issues.append(f"{rel}:{lineno}: merge conflict marker '>>>>>>>'")
            has_start = False
    return issues


def _check_structured_syntax(path: Path, rel: str) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return [f"{rel}: invalid JSON ({exc})"]
    elif suffix == ".toml":
        try:
            tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
            return [f"{rel}: invalid TOML ({exc})"]
    elif suffix in (".yml", ".yaml"):
        if yaml is None:
            return [f"{rel}: cannot validate YAML because PyYAML is not installed"]
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            return [f"{rel}: invalid YAML ({exc})"]
    return []


def _check_large_file(path: Path, rel: str) -> list[str]:
    if any(rel.startswith(prefix + "/") for prefix in LARGE_FILE_ALLOWED_ROOTS):
        return []
    try:
        size = path.stat().st_size
    except OSError:
        return []
    if size > LARGE_FILE_LIMIT_BYTES:
        mb = size / (1024 * 1024)
        return [
            f"{rel}: file is {mb:.1f} MB (limit {LARGE_FILE_LIMIT_BYTES // (1024 * 1024)} MB outside data/ and derived/)"
        ]
    return []


def check_staged_raw_data(root: Path = ROOT) -> list[str]:
    """Ensure existing raw inputs under data/ (excluding data/converted and data/extracted) are not modified or deleted."""
    try:
        out = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=MDRT", "--no-renames", "--", "data/"],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return []
    issues: list[str] = []
    for rel in out.splitlines():
        rel = rel.strip()
        if not rel or rel.startswith(("data/converted/", "data/extracted/")):
            continue
        issues.append(f"{rel}: raw input in data/ must not be modified or deleted")
    return issues


def check_hygiene(paths: list[Path] | None = None, root: Path = ROOT, check_staged: bool = True) -> list[str]:
    """Validate syntax (JSON/TOML/YAML), merge-conflict markers, file sizes, and raw-data immutability."""
    files = _repo_files(root) if paths is None else [p for p in paths if p.is_file()]
    issues: list[str] = []
    for path in files:
        rel = _rel(path, root)
        if any(part in SKIP_DIRS for part in Path(rel).parts):
            continue
        issues.extend(_check_merge_conflicts(path, rel))
        issues.extend(_check_structured_syntax(path, rel))
        issues.extend(_check_large_file(path, rel))
    if check_staged:
        issues.extend(check_staged_raw_data(root))
    return issues


def _read_json(path: Path, rel: str, issues: list[str]) -> tuple[bool, object]:
    try:
        return True, json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        issues.append(f"{rel}: invalid or unreadable JSON ({exc})")
        return False, None


def check_derived(root: Path = ROOT) -> list[str]:
    """Verify base plan, variant schema, and derived geometry/reports are valid and up-to-date."""
    issues: list[str] = []
    plan_path = root / "model/plan.json"
    plan = Plan.load(plan_path)

    for err in validate(plan):
        issues.append(f"model/plan.json: {err}")

    base_out = outputs(derived=root / "derived")
    base_geo_path = base_out.geometry
    base_geo_rel = base_geo_path.relative_to(root).as_posix()
    expected_base_geo = json.loads(json.dumps(export_geometry(plan, out=None)))
    if not base_geo_path.exists():
        issues.append(f"{base_geo_rel} is missing — run 'uv run tirol all'")
    else:
        ok, actual_base_geo = _read_json(base_geo_path, base_geo_rel, issues)
        if ok and actual_base_geo != expected_base_geo:
            issues.append(f"{base_geo_rel} is out of sync with model/plan.json — run 'uv run tirol all'")

    variants_dir = root / "model/variants"
    schema_path = variants_dir / "variant.schema.json"
    expected_schema = json_schema()
    if not schema_path.exists():
        issues.append("model/variants/variant.schema.json is missing — run 'uv run tirol variant-schema'")
    else:
        ok, actual_schema = _read_json(schema_path, "model/variants/variant.schema.json", issues)
        if ok and actual_schema != expected_schema:
            issues.append("model/variants/variant.schema.json is out of sync — run 'uv run tirol variant-schema'")

    parts_root = root / "model/parts"
    if parts_root.is_dir():
        from tirol.design.model import Part, part_json_schema
        from tirol.design.parts import load_slots

        part_schema = parts_root / "part.schema.json"
        if not part_schema.exists():
            issues.append("model/parts/part.schema.json is missing or out of sync — run 'uv run tirol variant-schema'")
        else:
            ok, actual_part_schema = _read_json(part_schema, "model/parts/part.schema.json", issues)
            if ok and actual_part_schema != part_json_schema():
                issues.append(
                    "model/parts/part.schema.json is missing or out of sync — run 'uv run tirol variant-schema'"
                )
        try:
            slot_names = {s.name for s in load_slots(root)}
        except Exception as exc:  # noqa: BLE001
            issues.append(f"model/parts/slots.json: {exc}")
            slot_names = set()
        for pf in sorted(parts_root.glob("*/*.json")):
            rel = pf.relative_to(root).as_posix()
            if pf.parent.name not in slot_names:
                issues.append(f"{rel}: folder {pf.parent.name!r} is not a slot in model/parts/slots.json")
                continue
            try:
                Part.model_validate_json(pf.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                issues.append(f"{rel}: invalid part ({exc})")

    variant_files = sorted(p for p in variants_dir.glob("*.json") if not p.name.endswith(".schema.json"))
    for vpath in variant_files:
        name = vpath.stem
        try:
            variant = load_variant(vpath)
            av = apply_variant(variant, base=plan)
        except Exception as exc:  # noqa: BLE001 - report any schema/application error cleanly in CI
            issues.append(f"variant {name}: failed to load/apply ({exc})")
            continue

        report = check_variant(av)
        if variant.status in ("example", "owner_sketch") and not report.ok:
            for finding in report.findings:
                if finding.severity == "error":
                    issues.append(f"variant {name}: check error [{finding.check}] {finding.message}")

        v_out = outputs(name, derived=root / "derived")
        v_geo_path = v_out.geometry
        expected_v_geo = json.loads(json.dumps(variant_geometry(av)))
        if v_geo_path.exists():
            ok, actual_v_geo = _read_json(v_geo_path, f"derived/{name}/geometry.json", issues)
            if ok and actual_v_geo != expected_v_geo:
                issues.append(f"derived/{name}/geometry.json is out of sync — run 'uv run tirol render-variant {name}'")
        elif variant.status in ("example", "owner_sketch"):
            issues.append(f"derived/{name}/geometry.json is missing — run 'uv run tirol render-variant {name}'")

        v_report_path = v_out.report
        expected_report = report.to_text() + "\n"
        if v_report_path.exists():
            if v_report_path.read_text(encoding="utf-8") != expected_report:
                issues.append(f"derived/{name}/report.md is out of sync — run 'uv run tirol render-variant {name}'")
        elif variant.status in ("example", "owner_sketch"):
            issues.append(f"derived/{name}/report.md is missing — run 'uv run tirol render-variant {name}'")

    issues += _check_lighting(root, plan)
    issues += _check_costs(root)
    issues += _check_products(root)
    issues += _check_styles(root)
    issues += _check_trials(root)
    return issues


def _check_lighting(root: Path, plan: Plan) -> list[str]:
    """Lighting plans (model/lighting/<variant>.json): schema in sync, no check errors, report.md up to date (a
    variant change, e.g. moved furniture, makes the lighting report stale)."""
    from tirol.lighting.checks import check_lighting, report_text
    from tirol.lighting.model import LightingPlan
    from tirol.lighting.model import json_schema as lighting_schema

    issues: list[str] = []
    ldir = root / "model/lighting"
    if not ldir.is_dir():
        return issues
    schema = ldir / "lighting.schema.json"
    if not schema.exists():
        issues.append(
            "model/lighting/lighting.schema.json is missing or out of sync — run 'uv run tirol lighting --schema'"
        )
    else:
        ok, actual_lschema = _read_json(schema, "model/lighting/lighting.schema.json", issues)
        if ok and actual_lschema != lighting_schema():
            issues.append(
                "model/lighting/lighting.schema.json is missing or out of sync — run 'uv run tirol lighting --schema'"
            )
    for lf in sorted(p for p in ldir.glob("*.json") if not p.name.endswith(".schema.json")):
        rel = lf.relative_to(root).as_posix()
        try:
            lp = LightingPlan.model_validate_json(lf.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{rel}: failed to load/check ({exc})")
            continue
        if lp.variant != lf.stem:
            issues.append(f"{rel}: lighting variant {lp.variant!r} must equal its file name {lf.stem!r}")
            continue
        try:
            av = apply_variant(load_variant(root / "model/variants" / f"{lp.variant}.json"), base=plan)
            rep = check_lighting(av, lp)
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{rel}: failed to load/check ({exc})")
            continue
        for f in rep.findings:
            if f.severity == "error":
                issues.append(f"{rel}: check error [{f.check}] {f.message}")
        out = outputs(lp.variant, derived=root / "derived").lighting_report
        if not out.exists() or out.read_text(encoding="utf-8") != report_text(rep, lp):
            issues.append(
                f"{out.relative_to(root).as_posix()} is missing or out of sync — run 'uv run tirol lighting {lp.variant}'"
            )
    return issues


def _check_costs(root: Path) -> list[str]:
    """Cost reports (model/costs/): prices valid, reports up to date with the options, lighting plans and prices."""
    if not (root / "model/costs").is_dir():
        return []
    from tirol.cost import cost_reports

    try:
        texts = cost_reports(root)
    except Exception as exc:  # noqa: BLE001
        return [f"model/costs: failed to load/estimate ({exc})"]
    return [
        f"{p.relative_to(root).as_posix()} is missing or out of sync — run 'uv run tirol cost --all'"
        for p, text in texts.items()
        if not p.exists() or p.read_text(encoding="utf-8") != text
    ]


def _check_products(root: Path) -> list[str]:
    """Product registry (model/products/*.json): strict schema load + cross-product checks."""
    pdir = root / "model/products"
    if not pdir.is_dir():
        return []
    from tirol.products import check_all, load_product

    issues: list[str] = []
    loaded = {}
    for pf in sorted(p for p in pdir.glob("*.json") if not p.name.endswith(".schema.json")):
        rel = pf.relative_to(root).as_posix()
        try:
            loaded[pf.stem] = load_product(pf)
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{rel}: invalid product ({exc})")
    errors, _ = check_all(loaded, root=root)
    issues.extend(f"model/products/{err}" for err in errors)
    return issues


def _check_styles(root: Path) -> list[str]:
    """Style profiles (model/styles/*.json): style.schema.json freshness and profile validation."""
    sdir = root / "model/styles"
    if not sdir.is_dir():
        return []
    from tirol.style.model import StyleProfile, resolve_style_json, style_json_schema

    issues: list[str] = []
    schema = sdir / "style.schema.json"
    if not schema.exists():
        issues.append("model/styles/style.schema.json is missing — run 'uv run tirol style-schema'")
    else:
        ok, actual = _read_json(schema, "model/styles/style.schema.json", issues)
        if ok and actual != style_json_schema():
            issues.append("model/styles/style.schema.json is out of sync — run 'uv run tirol style-schema'")
    for sf in sorted(p for p in sdir.glob("*.json") if not p.name.endswith(".schema.json")):
        rel = sf.relative_to(root).as_posix()
        try:
            s = StyleProfile.model_validate(resolve_style_json(sf))
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{rel}: invalid style ({exc})")
            continue
        if s.name != sf.stem:
            issues.append(f"{rel}: style name {s.name!r} must equal its file name {sf.stem!r}")
    return issues


def _check_trials(root: Path) -> list[str]:
    """Decor trials (model/trials/*.json): schema, filename match, target variant existence, and active checks."""
    tdir = root / "model/trials"
    if not tdir.is_dir():
        return []
    from tirol.trials import Trial, check_trial

    issues: list[str] = []
    for tf in sorted(tdir.glob("*.json")):
        rel = tf.relative_to(root).as_posix()
        try:
            t = Trial.model_validate_json(tf.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{rel}: invalid trial ({exc})")
            continue
        if t.name != tf.stem:
            issues.append(f"{rel}: trial name {t.name!r} must equal its file name {tf.stem!r}")
            continue
        if not (root / "model/variants" / f"{t.variant}.json").is_file():
            issues.append(f"{rel}: references unknown variant {t.variant!r}")
            continue
        if not t.adopted and root.resolve() == ROOT.resolve():
            try:
                problems = [p for p in check_trial(t) if not p.startswith(("note:", "warning:"))]
            except Exception as exc:  # noqa: BLE001
                issues.append(f"{rel}: failed to check trial ({exc})")
                continue
            for prob in problems:
                issues.append(f"{rel}: {prob}")
    return issues


def check_pascal_schema(root: Path = ROOT) -> list[str] | None:
    """Exported Pascal scenes vs Pascal's own schemas; None = skipped (no Node / @pascal-app/core)."""
    from tirol.pascal_validate import check_scenes

    return check_scenes(root=root)


def _find_ruff() -> str:
    candidate = Path(sys.executable).parent / "ruff"
    if candidate.is_file():
        return str(candidate)
    return "ruff"


def run_ci(root: Path = ROOT) -> int:
    """Run the full local CI suite: hygiene, ruff lint/format, derived sync, and pytest."""
    env = os.environ.copy()
    src_dir = str(root / "src")
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else src_dir
    env.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

    ruff = _find_ruff()
    steps: list[tuple[str, object]] = [
        ("hygiene", lambda: check_hygiene(root=root)),
        ("ruff check", [ruff, "check", "src", "tests", "scripts"]),
        ("ruff format", [ruff, "format", "--check", "src", "tests", "scripts"]),
        ("derived sync", lambda: check_derived(root=root)),
        ("pascal schema", lambda: check_pascal_schema(root=root)),
        ("pytest", [sys.executable, "-m", "pytest", "-q"]),
    ]

    failed: list[str] = []
    for label, action in steps:
        t0 = time.monotonic()
        print(f"==> {label}")
        skipped = None
        if callable(action):
            issues = action()
            if issues is None:  # the step cannot run here: say so, don't pass silently
                from tirol.pascal_validate import skip_reason

                skipped = skip_reason() or "not available"
                issues = []
            ok = not issues
            for issue in issues:
                print(f"  ERROR: {issue}")
        else:
            proc = subprocess.run(action, cwd=root, env=env, check=False)
            ok = proc.returncode == 0
        dt = time.monotonic() - t0
        status = f"SKIPPED: {skipped}" if skipped else ("OK" if ok else "FAILED")
        print(f"    {status} ({dt:.2f}s)")
        if not ok:
            failed.append(label)

    if failed:
        print(f"\nCI FAILED ({len(failed)} step(s): {', '.join(failed)})")
        return 1
    print("\nCI PASSED")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--hygiene":
        file_args = [Path(a) for a in args[1:]]
        issues = check_hygiene(paths=file_args or None, root=ROOT)
        if issues:
            for issue in issues:
                print(f"hygiene: {issue}", file=sys.stderr)
            return 1
        return 0
    if args and args[0] == "--raw-data-guard":
        issues = check_staged_raw_data(root=ROOT)
        if issues:
            for issue in issues:
                print(f"raw-data-guard: {issue}", file=sys.stderr)
            return 1
        return 0
    if args and args[0] == "--derived":
        issues = check_derived(root=ROOT)
        if issues:
            for issue in issues:
                print(f"check-derived: {issue}", file=sys.stderr)
            return 1
        print("check-derived: OK")
        return 0
    return run_ci(root=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
