"""Tiny glTF 2.0 binary (.glb) writer for box-shaped models, stdlib only (no Blender).

Used for own Pascal models that are plain boxes, e.g. the wall-mounted TV (``assets/furniture/tv_wall.glb``): a dark
body with a glossy black screen on its front. The output is deterministic (same input -> same bytes, same sha256), so
the committed file can be checked against the generator in the tests.

    uv run python -m tirol.glb        # (re)write every model in MODELS
"""

from __future__ import annotations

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
        path.write_bytes(make())
        print(f"wrote {rel} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
