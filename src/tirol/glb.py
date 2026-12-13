"""Tiny glTF 2.0 binary (.glb) writer for box-shaped models and stdlib GLB reader/inspector (no Blender).

Used for own Pascal models that are plain boxes, e.g. the wall-mounted TV (``assets/furniture/tv_wall.glb``): a dark
body with a glossy black screen on its front. The output is deterministic (same input -> same bytes, same sha256), so
the committed file can be checked against the generator in the tests.

Also provides :func:`glb_info` for reading a ``.glb`` file's SHA-256 digest and TRS world bounding box directly from
its JSON chunk.

    uv run python -m tirol.glb        # (re)write every model in MODELS
"""

from __future__ import annotations

import hashlib
import itertools
import json
import struct
from dataclasses import dataclass
from pathlib import Path

_GLB_MAGIC, _CHUNK_JSON, _CHUNK_BIN = 0x46546C67, 0x4E4F534A, 0x004E4942
_FLOAT, _USHORT, _ARRAY_BUFFER, _ELEMENT_ARRAY_BUFFER = 5126, 5123, 34962, 34963

# the 6 faces of a box: (normal, axis of the face, sign, the two in-plane axes in counter-clockwise order)
_FACES = [
    ((1, 0, 0), 0, 1, (1, 2)),
    ((-1, 0, 0), 0, 0, (2, 1)),
    ((0, 1, 0), 1, 1, (2, 0)),
    ((0, -1, 0), 1, 0, (0, 2)),
    ((0, 0, 1), 2, 1, (0, 1)),
    ((0, 0, -1), 2, 0, (1, 0)),
]


@dataclass(frozen=True)
class Box:
    """Axis-aligned box in model metres (glTF: +y up, front +z) with a PBR material."""

    name: str
    lo: tuple[float, float, float]
    hi: tuple[float, float, float]
    color: tuple[float, float, float]  # linear RGB 0..1
    roughness: float = 0.6
    metallic: float = 0.0

    def __post_init__(self) -> None:
        if len(self.lo) != 3 or len(self.hi) != 3:
            raise ValueError(f"Box {self.name!r}: lo and hi must be 3-tuples")
        if any(a > b for a, b in zip(self.lo, self.hi, strict=True)):
            raise ValueError(f"Box {self.name!r}: lo {self.lo} must be <= hi {self.hi} on every axis")


def _box_mesh(b: Box) -> tuple[list[float], list[float], list[int]]:
    """24 vertices (flat normals per face) + 36 indices, counter-clockwise seen from outside."""
    pos, nrm, idx = [], [], []
    for normal, axis, side, (u, v) in _FACES:
        base = len(pos) // 3
        for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
            p = [0.0, 0.0, 0.0]
            p[axis] = (b.lo, b.hi)[side][axis]
            p[u] = (b.lo, b.hi)[du][u]
            p[v] = (b.lo, b.hi)[dv][v]
            pos += p
            nrm += normal
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def boxes_glb(boxes: list[Box]) -> bytes:
    """A .glb with one node + mesh per box (node name = box name), each with its own material."""
    if not boxes:
        raise ValueError("boxes_glb requires at least one box")
    gltf: dict = {
        "asset": {"version": "2.0", "generator": "tirol.glb"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(boxes)))}],
        "nodes": [],
        "meshes": [],
        "materials": [],
        "accessors": [],
        "bufferViews": [],
        "buffers": [],
    }
    blob = bytearray()

    def view(data: bytes, target: int) -> int:
        blob.extend(b"\0" * (-len(blob) % 4))
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        return len(gltf["bufferViews"]) - 1

    def accessor(**kw) -> int:
        gltf["accessors"].append(kw)
        return len(gltf["accessors"]) - 1

    for i, b in enumerate(boxes):
        pos, nrm, idx = _box_mesh(b)
        p_acc = accessor(bufferView=view(struct.pack(f"<{len(pos)}f", *pos), _ARRAY_BUFFER), componentType=_FLOAT,
                         count=len(pos) // 3, type="VEC3", min=list(b.lo), max=list(b.hi))  # fmt: skip
        n_acc = accessor(bufferView=view(struct.pack(f"<{len(nrm)}f", *nrm), _ARRAY_BUFFER), componentType=_FLOAT,
                         count=len(nrm) // 3, type="VEC3")  # fmt: skip
        i_acc = accessor(bufferView=view(struct.pack(f"<{len(idx)}H", *idx), _ELEMENT_ARRAY_BUFFER),
                         componentType=_USHORT, count=len(idx), type="SCALAR")  # fmt: skip
        gltf["materials"].append(
            {
                "name": b.name,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [*b.color, 1.0],
                    "metallicFactor": b.metallic,
                    "roughnessFactor": b.roughness,
                },
            }
        )
        gltf["meshes"].append(
            {
                "name": b.name,
                "primitives": [{"attributes": {"POSITION": p_acc, "NORMAL": n_acc}, "indices": i_acc, "material": i}],
            }
        )
        gltf["nodes"].append({"name": b.name, "mesh": i})
    blob.extend(b"\0" * (-len(blob) % 4))
    gltf["buffers"].append({"byteLength": len(blob)})
    js = json.dumps(gltf, separators=(",", ":"), sort_keys=True).encode()
    js += b" " * (-len(js) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    return (
        struct.pack("<III", _GLB_MAGIC, 2, total)
        + struct.pack("<II", len(js), _CHUNK_JSON)
        + js
        + struct.pack("<II", len(blob), _CHUNK_BIN)
        + bytes(blob)
    )


# ---------------------------------------------------------------- reader


def _quat_rotate(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return [v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx]


def _gltf_bbox(gltf: dict) -> tuple[list[float], list[float]]:
    """World bounding box of all mesh primitives (POSITION accessor min/max), through the node hierarchy (TRS)."""
    nodes = gltf.get("nodes", [])
    pts: list[list[float]] = []

    def visit(i: int, chain: list) -> None:
        n = nodes[i]
        if "matrix" in n:
            raise ValueError("glTF node matrices are not supported; export with TRS")
        chain = [(n.get("translation", [0, 0, 0]), n.get("rotation", [0, 0, 0, 1]), n.get("scale", [1, 1, 1])), *chain]
        for prim in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
            acc = gltf["accessors"][prim["attributes"]["POSITION"]]
            for corner in itertools.product(*zip(acc["min"], acc["max"], strict=True)):
                v = list(corner)
                for t, r, s in chain:  # innermost node first
                    v = _quat_rotate(r, [v[k] * s[k] for k in range(3)])
                    v = [v[k] + t[k] for k in range(3)]
                pts.append(v)
        for c in n.get("children", []):
            visit(c, chain)

    roots = gltf["scenes"][gltf.get("scene", 0)]["nodes"] if gltf.get("scenes") else range(len(nodes))
    for i in roots:
        visit(i, [])
    if not pts:
        raise ValueError("GLB has no mesh")
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]


def glb_info(path: Path) -> dict:
    """sha256 of a .glb and its bounding box from the JSON chunk (stdlib only): dimensions [w, h, d] m, min, max."""
    data = Path(path).read_bytes()
    if len(data) < 20:
        raise ValueError(f"{path}: not a glTF 2.0 binary")
    magic, version, _ = struct.unpack_from("<III", data, 0)
    clen, ctype = struct.unpack_from("<II", data, 12)
    if magic != _GLB_MAGIC or version != 2 or ctype != _CHUNK_JSON or 20 + clen > len(data):
        raise ValueError(f"{path}: not a glTF 2.0 binary")
    lo, hi = _gltf_bbox(json.loads(data[20 : 20 + clen]))
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "dimensions": [round(b - a, 4) + 0.0 for a, b in zip(lo, hi, strict=True)],
        "min": [round(v, 4) + 0.0 for v in lo],
        "max": [round(v, 4) + 0.0 for v in hi],
    }


# ---------------------------------------------------------------- models

TV_BEZEL = 0.008  # m: screen border
TV_GLASS = 0.004  # m: screen layer on the front


def tv_wall_boxes(w_mm: float, h_mm: float, d_mm: float) -> list[Box]:
    """Flat-panel TV for a wall: origin at the bottom centre of its *back* (the wall face), screen facing +z.
    A charcoal body ``w x h x (d - glass)`` and a glossy black screen inset by the bezel on its front."""
    w, h, d = w_mm / 1000, h_mm / 1000, d_mm / 1000
    body = Box("tv body", (-w / 2, 0.0, 0.0), (w / 2, h, d - TV_GLASS), (0.02, 0.02, 0.022), roughness=0.5)
    screen = Box("tv screen", (-w / 2 + TV_BEZEL, TV_BEZEL, d - TV_GLASS), (w / 2 - TV_BEZEL, h - TV_BEZEL, d),
                 (0.003, 0.003, 0.004), roughness=0.12)  # fmt: skip
    return [body, screen]


def tv_wall_glb() -> bytes:
    """The TV model at the library's default size (``tv_wall``)."""
    from tirol.design.library import LIBRARY

    lib = LIBRARY["tv_wall"]
    return boxes_glb(tv_wall_boxes(lib.w, lib.h, lib.d))


# repo-relative path -> generator; the files are committed (tests check they match the generator)
MODELS = {"assets/furniture/tv_wall.glb": tv_wall_glb}


def main() -> None:
    from tirol.plan import ROOT

    for rel, make in MODELS.items():
        path = Path(ROOT) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(make())
        print(f"wrote {rel} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
