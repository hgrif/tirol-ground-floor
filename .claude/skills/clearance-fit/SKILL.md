---
name: clearance-fit
description: Decide whether a piece of furniture or a fixture fits at a spot in a Tirol design variant (body + clearance zones vs walls, other items, doors, walkways), answering fits / does not fit / insufficient evidence plus one next action. Use when asked "does X fit", "is there room for", "can the sofa/table/cabinet go here", or before placing or moving an item with `tirol op`.
---

# Clearance fit

Never judge by eye. The answer comes from `tirol fit`, which runs the edit in memory (nothing written) and the
design checks, then compares every nearby wall's margin with that wall's measurement uncertainty.

1. Find the item and coordinates: `uv run tirol op show <variant> items` (x, y = centre in mm; rotation 0 = front
   towards the street, 90 = towards the party wall, 180 = garden, 270 = end wall). Library types and sizes:
   `src/tirol/design/library.py`.
2. Ask the question as an op:
   - new item: `uv run tirol fit place <variant> <type> --x X --y Y --rot R [--w W --d D]`
   - move: `uv run tirol fit move-item <variant> <id> --dx DX --dy DY [--rot R]`
   - as it stands: `uv run tirol fit item <variant> <id>`
3. Report the verdict line exactly (FITS / DOES NOT FIT / INSUFFICIENT EVIDENCE), the findings it lists, and the
   `next:` action. Exit code: 0 fits, 1 does not fit, 3 insufficient evidence.
   - *insufficient evidence* means a gap is smaller than the measurement uncertainty of a wall
     (measured ±15, drawing ±50, Funda ±100, estimate ±200 mm; a cabinet standing against a wall adds that wall's ±).
     The next action names the reading (M…) to take; don't round the item into place instead.
   - *does not fit*: offer the suggested move, or try one alternative position with another `tirol fit` call.
4. Only when the owner agrees, apply it with the same arguments via `uv run tirol op …` (it writes the part file
   that owns the item and re-runs the checks). If the part is shared by other variants, the op says so: ask whether
   to `tirol op fork-part … --in <variant>` first.
