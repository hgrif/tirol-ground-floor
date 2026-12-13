"""Edit commands: `tirol op <command> <variant> …` (docs/pascal_plan.md §2; reference: docs/tools/ops.md).

The agent's way in, and the target format for Pascal imports (phase 3). Every command:

1. loads the variant's recipe and its part files into memory (a monolithic variant is its own single file);
2. finds the file that **owns** the node (the part that adds / modifies / removes it; base-plan nodes go to the
   recipe's `tweaks`, or to `--part <slot>`);
3. edits it, then validates by composing + applying the variant *and every other variant that uses a changed part*;
4. writes the JSON (unless `--dry-run`), re-runs the design checks, and prints what changed in the findings;
5. refreshes `derived/<variant>/geometry.json` + `report.md` (so `tirol check-derived` stays green);
   `--render` also redraws the 2D plan PNG + DXF.

A change to a shared part reaches every variant that uses it (the summary lists them). To change one variant only,
`op fork-part <slot> <part> <new> --in <variant>` first.
"""

from __future__ import annotations

from tirol.design.ops.cli import (
    FEATURE_ROLES,
    OPENING_KINDS,
    OPENING_LEAVES,
    WALL_SIDES,
    _affected,
    _composed_for,
    _findings,
    _load_disk,
    _refresh,
    _validate_lighting,
    main,
    parser,
    prepare,
    run,
)
from tirol.design.ops.commands import (
    COMMANDS,
    _edit_entry,
    _item_entry,
    _run,
    _wall_entry,
    op_add_appliance,
    op_add_opening,
    op_add_wall,
    op_fork,
    op_fork_part,
    op_move_appliance,
    op_move_item,
    op_move_opening,
    op_move_wall,
    op_paint,
    op_paint_wall,
    op_place,
    op_remove_item,
    op_resize_run,
    op_show,
)
from tirol.design.ops.geometry import (
    MAX_PUSH,
    _check_features,
    _face_lines,
    _module_w,
    _pair,
    _path,
    _range_args,
    _slide,
    _width,
    wall_side_towards,
)
from tirol.design.ops.workspace import (
    CATEGORY_SLOT,
    KINDS,
    OpError,
    Workspace,
    _r,
    _rel,
    _variant_path,
)
from tirol.paths import outputs
from tirol.plan import ROOT

__all__ = [
    "CATEGORY_SLOT",
    "COMMANDS",
    "FEATURE_ROLES",
    "KINDS",
    "MAX_PUSH",
    "OPENING_KINDS",
    "OPENING_LEAVES",
    "ROOT",
    "WALL_SIDES",
    "OpError",
    "Workspace",
    "_affected",
    "_check_features",
    "_composed_for",
    "_edit_entry",
    "_face_lines",
    "_findings",
    "_item_entry",
    "_load_disk",
    "_module_w",
    "_pair",
    "_path",
    "_r",
    "_range_args",
    "_refresh",
    "_rel",
    "_run",
    "_slide",
    "_validate_lighting",
    "_variant_path",
    "_wall_entry",
    "_width",
    "main",
    "op_add_appliance",
    "op_add_opening",
    "op_add_wall",
    "op_fork",
    "op_fork_part",
    "op_move_appliance",
    "op_move_item",
    "op_move_opening",
    "op_move_wall",
    "op_paint",
    "op_paint_wall",
    "op_place",
    "op_remove_item",
    "op_resize_run",
    "op_show",
    "outputs",
    "parser",
    "prepare",
    "run",
    "wall_side_towards",
]
