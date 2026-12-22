# Cost range per option

`tirol cost` multiplies quantities from the model by sourced Dutch guide prices and gives a low–high range per option.
It is for **comparing options**; it is not a quote.

```bash
uv run tirol cost optie_3      # derived/optie_3/costs.md
uv run tirol cost --all        # every option + derived/_compare/costs.md (side by side, against the budget)
uv run tirol cost --prices     # the price list, incl. keys without a price
```

`tirol check-derived` (CI) fails when a report is out of date, so re-run `--all` after changing an option (after
`render-variant`), a lighting plan or a price.

## Where things live

- `model/costs/prices.json`: one entry per key: `unit`, `low`, `high`, `confidence`, `sources` (URL, date, quoted figure),
  `note`. EUR incl. VAT, incl. labour and materials unless the note says otherwise.
- `model/costs/scope.json`: contingency, rooms without new finishes, what is left out, and the budget lines from the
  owner's tracker.
- `src/tirol/cost.py`: the quantity rules.

Confidence, best first: `quote` > `supplier_price` > `guide_price` > `estimate`. When a quote comes in, replace `low` and
`high`, set `confidence: quote` and add the quote as the source. A key without a source stays `null`: the report then says
the total is incomplete instead of counting it as zero.

## Quantity rules worth knowing

- **Floor, heating, plaster, paint:** all rooms except the side storage, meter cupboard and stair. Walls and ceilings are
  assumed to be plastered and painted everywhere.
- **Load-bearing openings:** charged per metre over the full new width, at least 2 m (1 m in the old shed's
  single-leaf wall), because small openings cost more per metre. A new frame in an existing opening
  is not charged as an opening.
- **Roof corner:** removing `X_right` and `X_dining_kast` counts as one steel corner; the lining pillars belong to it.
- **Cupboards in the old shed** drawn as `kitchen_run_tall` are priced as tall kitchen units.
- **Fitted cupboards:** priced per metre floor to ceiling (2.4 m); lower ones are scaled by height.
- **Electrics:** every point in the lighting plan counts as new, so this is an upper bound.
- **Islands and through-wall counters** get a stainless worktop (`tirol_main`), runs a standard one.

## Limits

- The kubus floor (Dutz "Spello", EUR 355/m² listed 2026-12-22) is the largest single line. The listing does not say
  whether laying is included. The comparison sheet also shows the total with plain oak.
- Cabinet prices are the weakest: IKEA unit prices at the low end, a derived upper-mid factor at the high end.
- Structural steel is a rough allowance until the engineer has looked at it.
- Low and high totals add up all lows or all highs, so the real outcome is more likely somewhere in between.
- Differences between options are more reliable than the totals: most lines are the same in every option.
