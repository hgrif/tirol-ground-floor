# Scale figures (people)

`man.glb` (1.80 m), `woman.glb` (1.70 m) and `child.glb` (1.20 m) are generated with MakeHuman / MPFB 2 by
`uv run python scripts/make_people.py` (definitions in `scripts/blender/make_people.py`: phenotype, skin, hair,
clothes, pose). The pose (`POSES`, 2026-12-19) is a relaxed contrapposto: weight on one leg
(the woman mirrored), the other knee soft, shoulders down, arms hanging with slightly bent elbows and palms towards
the thighs, head turned a little. Licence: **CC0**: the MakeHuman base mesh and the system-asset pack (skins,
clothes, hair) are CC0; MPFB's code (GPL) is only used to build them and is not included.

Both the plain and the styled Blender builds use them (`scripts/blender/furniture.py::build_person`): each
`person_standing` / `person_child` item gets a figure scaled to its exact height and facing its front (local -y);
adults alternate man/woman by a stable hash of the item id. Without these files the stylised procedural figure is
used. Hair, eyebrows and eyelashes export as alpha-clip (glTF MASK); everything else is opaque.
