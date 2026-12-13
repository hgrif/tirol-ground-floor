"""LibreCAD headless 2D CAD renderer: DXF -> PDF (dxf2pdf) -> PNG (pdftoppm).

Also provides an optional pure-Python ezdxf.addons.drawing fallback renderer so
DXF -> PDF/PNG works even on machines where LibreCAD.app is not installed.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

PAPER_DEFAULT = "297x420"  # A3 Portrait (matches 1:50 architectural sheet)
PNG_DPI_DEFAULT = 200

LIBRECAD_CANDIDATES = [
    "/Applications/LibreCAD.app/Contents/MacOS/LibreCAD",
    "/Applications/LibreCAD.app/Contents/MacOS/librecad",
    str(Path.home() / "Applications/LibreCAD.app/Contents/MacOS/LibreCAD"),
    str(Path.home() / "Applications/LibreCAD.app/Contents/MacOS/librecad"),
]


@dataclass
class LibreCADResult:
    ok: bool
    renderer: str  # "librecad" | "ezdxf_fallback" | "skipped"
    pdf: Path | None = None
    png: Path | None = None
    elapsed_s: float = 0.0
    message: str = ""


def find_librecad() -> str | None:
    """Locate the LibreCAD executable via $LIBRECAD_BIN, PATH, or /Applications."""
    env_bin = os.environ.get("LIBRECAD_BIN")
    candidates = [env_bin, shutil.which("librecad"), shutil.which("LibreCAD"), *LIBRECAD_CANDIDATES]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def find_pdftoppm() -> str | None:
    return shutil.which("pdftoppm") or (
        "/opt/homebrew/bin/pdftoppm" if Path("/opt/homebrew/bin/pdftoppm").exists() else None
    )


def librecad_cmd(
    librecad_bin: str,
    dxf_path: Path,
    pdf_path: Path,
    paper: str = PAPER_DEFAULT,
    monochrome: bool = False,
) -> list[str]:
    """Build the headless `librecad dxf2pdf` command line."""
    cmd = [librecad_bin, "dxf2pdf", "-a", "-p", paper, "-o", str(pdf_path)]
    if monochrome:
        cmd.append("-m")
    cmd.append(str(dxf_path))
    return cmd


def pdftoppm_cmd(pdftoppm_bin: str, pdf_path: Path, png_stem: Path, dpi: int = PNG_DPI_DEFAULT) -> list[str]:
    """Build the `pdftoppm` command to rasterize a single-page PDF to PNG."""
    return [pdftoppm_bin, "-png", "-r", str(dpi), "-singlefile", str(pdf_path), str(png_stem)]


def render_dxf_ezdxf(
    dxf_path: Path,
    out_dir: Path,
    dpi: int = PNG_DPI_DEFAULT,
    stem: str = "cad_plan",
) -> LibreCADResult:
    """Pure-Python fallback: render the DXF directly to A3 portrait PDF + PNG using ezdxf.addons.drawing."""
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    t0 = time.monotonic()
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{stem}.pdf"
    png_path = out_dir / f"{stem}.png"

    doc = ezdxf.readfile(str(dxf_path))
    msp = doc.modelspace()
    # A3 Portrait inches: 297 x 420 mm -> 11.69 x 16.54 in
    fig = Figure(figsize=(297.0 / 25.4, 420.0 / 25.4))
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ctx = RenderContext(doc)
    cfg = Configuration().with_changes(
        background_policy=BackgroundPolicy.WHITE,
        color_policy=ColorPolicy.COLOR,
        min_lineweight=0.18,
    )
    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend, config=cfg).draw_layout(msp, finalize=True)
    ax.set_axis_off()
    fig.savefig(pdf_path, format="pdf", facecolor="white")
    fig.savefig(png_path, format="png", dpi=dpi, facecolor="white")
    fig.clear()

    return LibreCADResult(
        ok=True,
        renderer="ezdxf_fallback",
        pdf=pdf_path,
        png=png_path,
        elapsed_s=round(time.monotonic() - t0, 2),
        message="rendered via ezdxf drawing backend (LibreCAD binary not installed)",
    )


def render_librecad(
    dxf_path: Path,
    out_dir: Path,
    paper: str = PAPER_DEFAULT,
    dpi: int = PNG_DPI_DEFAULT,
    monochrome: bool = False,
    allow_fallback: bool = True,
    stem: str = "cad_plan",
) -> LibreCADResult:
    """Render a DXF file headlessly via LibreCAD (dxf2pdf + pdftoppm), with optional ezdxf fallback."""
    t0 = time.monotonic()
    if not dxf_path.exists():
        return LibreCADResult(ok=False, renderer="librecad", message=f"missing DXF: {dxf_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{stem}.pdf"
    png_stem = out_dir / stem
    png_path = out_dir / f"{stem}.png"

    lc = find_librecad()
    if lc is None:
        if allow_fallback:
            return render_dxf_ezdxf(dxf_path, out_dir, dpi=dpi, stem=stem)
        return LibreCADResult(
            ok=False,
            renderer="skipped",
            elapsed_s=round(time.monotonic() - t0, 2),
            message="LibreCAD not found (install from https://github.com/LibreCAD/LibreCAD/releases or set LIBRECAD_BIN)",
        )

    cmd = librecad_cmd(lc, dxf_path, pdf_path, paper=paper, monochrome=monochrome)
    env = os.environ.copy()
    # Try normal execution first; if Qt fails without display, retry with offscreen platform.
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)
    if proc.returncode != 0 or not pdf_path.exists():
        env["QT_QPA_PLATFORM"] = "offscreen"
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)

    if proc.returncode != 0 or not pdf_path.exists():
        if allow_fallback:
            res = render_dxf_ezdxf(dxf_path, out_dir, dpi=dpi, stem=stem)
            res.message = f"LibreCAD failed ({proc.returncode}); fell back to ezdxf"
            return res
        err = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        return LibreCADResult(
            ok=False,
            renderer="librecad",
            elapsed_s=round(time.monotonic() - t0, 2),
            message=f"LibreCAD dxf2pdf failed (rc={proc.returncode}): {' | '.join(err)}",
        )

    ppm = find_pdftoppm()
    if ppm is not None:
        p2 = subprocess.run(pdftoppm_cmd(ppm, pdf_path, png_stem, dpi=dpi), capture_output=True, text=True, check=False)
        if p2.returncode != 0 or not png_path.exists():
            err = (p2.stderr or p2.stdout or "").strip().splitlines()[-3:]
            detail = f": {' | '.join(err)}" if err else ""
            return LibreCADResult(
                ok=False,
                renderer="librecad",
                pdf=pdf_path,
                png=None,
                elapsed_s=round(time.monotonic() - t0, 2),
                message=f"pdftoppm failed (rc={p2.returncode}){detail}",
            )
    else:
        png_path = None

    return LibreCADResult(
        ok=True,
        renderer="librecad",
        pdf=pdf_path,
        png=png_path,
        elapsed_s=round(time.monotonic() - t0, 2),
        message="OK",
    )
