---
name: kitchen-fit
description: Check whether a kitchen run, island, counter or tall column fits in a Tirol design variant — its size and position against walls and clearances (1200 working aisle, 1000 island back, 900 front) and the kitchen checks (work triangle, landing space, drains) — answering fits / does not fit / insufficient evidence plus one next action. Use for "does a 3.6 m island fit", "can the run be longer", "move the island", "resize the counter".
---

# Kitchen fit

Kitchen modules come from one model (`src/tirol/design/kitchen.py`); runs are resizable library items with
`features` (sink/hob/fridge/... at an offset in mm from the run's local left end). Never estimate from a picture.

1. `uv run tirol op show <variant> items` — the run/island id, centre, rotation, width x depth and its features
   (`sink@1120` = sink centre 1120 mm from the left end).
2. Ask the question as an op (nothing is written):
   - longer/shorter: `uv run tirol fit resize-run <variant> <id> --w W --anchor left|right|centre`
     (the anchored end stays put; with rotation 270 the local *right* end is the street end — check `op show`)
   - move: `uv run tirol fit move-item <variant> <id> --dx DX --dy DY`
   - new run/island: `uv run tirol fit place <variant> kitchen_island --x X --y Y --rot R --w W --d D`
   - as it stands: `uv run tirol fit item <variant> <id>`
3. Report the verdict, the findings (aisle/clearance warnings, new kitchen-check warnings such as the work
   triangle) and the `next:` action. *Insufficient evidence* = a gap smaller than the measurement uncertainty: name
   the M… reading it gives rather than squeezing the run.
4. Apply only on the owner's go-ahead: same arguments with `uv run tirol op …`. Appliance moves inside a run:
   use the place-appliance skill.
