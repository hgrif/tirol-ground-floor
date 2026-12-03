"""Parallel multi-backend render entrypoint (Matplotlib + Blender + LibreCAD + FreeCAD).

Examples:
    uv run python scripts/render_all.py
    uv run python scripts/render_all.py --variant optie_1
    uv run python scripts/render_all.py --all-variants --only mpl,librecad,freecad
    uv run python scripts/render_all.py --all --workers 4
"""

from __future__ import annotations

import sys

from tirol.cad.parallel import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
