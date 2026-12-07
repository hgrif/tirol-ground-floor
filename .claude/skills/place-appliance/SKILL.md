---
name: place-appliance
description: Add, move or remove an appliance module (sink, hob, fridge, freezer, oven, dishwasher, tap) inside a kitchen run or island of a Tirol design variant and judge the result — module fits in the run, work triangle, landing space, drain distance to the soil stack — as fits / does not fit / insufficient evidence plus one next action. Use for "put the hob on the island", "move the sink 300 to the left", "where can the dishwasher go".
---

# Place appliance

An appliance is a `feature` of a run: `{role, offset}` with offset = mm from the run's local left end to the
module centre (widths from `kitchen.APPLIANCES`, METOD 60/80 grid; `--w` overrides, e.g. a 700 fridge column).

1. `uv run tirol op show <variant> items` — find the run and its current features (`hob@1150`).
2. Ask as an op (nothing written):
   - add: `uv run tirol fit add-appliance <variant> <run> <role> --offset O [--w W]`
   - move: `uv run tirol fit move-appliance <variant> <run> <role> --offset O` (or `--by ±mm`)
   - remove: `uv run tirol fit move-appliance <variant> <run> <role> --remove`
   A module that runs off the end of the run is rejected straight away ("does not fit … the change itself is
   invalid"): pick another offset or `resize-run` first (kitchen-fit skill).
3. Report the verdict and the kitchen findings it lists: work-triangle legs (1200–2700 each, sum 4000–7900), landing
   space next to the hob/sink, and for a sink or dishwasher the drain to the soil stack in W_shaft (see `report.md`
   "Drains"). Give the `next:` action.
4. Apply on the owner's go-ahead with the same arguments via `uv run tirol op …`.
