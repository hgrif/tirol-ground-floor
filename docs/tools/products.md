# Product registry (`model/products/`)

The furniture and materials the owner actually picked (or is considering), as data, one JSON file per product.
It moves the style from a mood board towards fixed choices, one step at a time:

| Step | What it fixes | Where |
|---|---|---|
| Mood board | atmosphere | `model/styles/<style>.json` → `reference_boards` |
| Palette | colours (pixel evidence) | `palette` |
| Materials | floor, walls, fronts… with a sample image | `materials` (+ `ai_prompt`, `texture`) |
| **Products** | the real sofa, chairs, armchairs, floor | **`model/products/<id>.json`** |
| 3D model | size + shape in Blender | builders in `scripts/blender/furniture.py`, `assets/furniture/*.glb`; side by side with the shop photos: [furniture catalog](furniture_catalog.md) |
| AI mood | light, texture, realism only | `tirol mood` (geometry and products attached as images) |

## A product file

```json
{
  "id": "armchair_plump",                 // = file name
  "name": "Fauteuil Plump", "kind": "furniture",      // furniture | material | lighting (fittings, linked from model/lighting/<v>.json `product`)
  "status": "owner_pick",                 // owner_pick | candidate | rejected (only owner_pick is used)
  "brand": "Nous Living", "retailer": "wehkamp.nl", "article": "17484875", "url": "", "price_eur": null,
  "picked": "2026-12-08", "retrieved": "2026-12-08",
  "library_keys": ["armchair_plump"],     // variant items of these library types ARE this product
  "implied_by": [],                       // type prefixes whose builder draws it (Cubu: "dining_table")
  "style_material": "",                   // material products: the style material slot (floor)
  "dimensions_mm": {"listed": {"w": 900, "d": 900, "h": 800}, "estimated": {}, "source": "..."},
  "colour": {"name": "Bronze", "hex": "#7A532E", "source": "pixel median of ..."},
  "model3d": {"kind": "procedural", "builder": "scripts/blender/furniture.py:build_plump", "glb": "..."},
  "photos": [
    {"path": "data/.../eb02.jpg", "view": "front", "context": "cutout", "method": "product_page",
     "source_url": "", "image_url": "", "retrieved": "", "note": ""}
  ]
}
```

- `view`: `front | three_quarter | side | back | top | detail`; `context`: `cutout` (studio, white background) or
  `in_situ` (styled room); `method`: `owner_upload | product_page | reverse_image_search | manufacturer_cad`.
- `dimensions_mm.listed` is what the shop states; `estimated` is our guess (Fat Joe's chaise depth). The check
  compares `listed` with the library footprint (orientation-free, 20 mm tolerance).
- `model3d.kind`: `procedural` (own builder), `manufacturer_glb`, `stand_in` (a look-alike), `texture`, `none`.

## Commands

```bash
uv run tirol products                  # registry check: errors exit 1; warnings (missing photos, one angle only, …)
uv run tirol products optie_3          # per item type: real product (direct / implied) or generic (procedural / stand-in GLB)
uv run tirol products angles [<id>]    # which views exist + where to find more (see below)
uv run tirol products add-photo <id> <file|url> --view side [--context cutout] \
    [--method reverse_image_search] [--source-url <page>] [--image-url <img>] [--note ...]
```

`add-photo` copies (or downloads) the image into `data/products/<id>/NN_<view>.<ext>` and appends it to the
product file. Photos in `data/` are raw inputs: never edited afterwards.

## Getting more angles from one source

Give a product page, an image URL or a photo; then:

1. **Product page gallery** (best): most shops show front, side, back and a detail. Save each one with its view tag.
2. **Reverse image search** on an image URL: `tirol products angles <id>` prints Google Lens, Bing Visual Search
   and TinEye links for every photo with an `image_url`. They find the same product at other shops, which often
   have different angles, cutouts or real-life photos. For a local-only photo, upload it at lens.google.com.
3. **Image search by name** (brand + name), the third link the command prints.

Tag every photo you keep by the angle it shows (`--view`) and where it came from (`--method`,
`--source-url`). Check that it is really the same product: same frame, legs, stitching and colour name. Look-alikes
are common in search results.

## How the mood step uses it

`tirol mood <variant>` (`src/tirol/style/gemini.py` → `product_refs`) works this out for each camera:

1. **Which items are in frame**: `src/tirol/style/visibility.py` uses the same camera as Blender (variant
   `cameras`, `DEFAULT_EYE_LEVEL` / `DEFAULT_NAMED_CAMERAS` read from `scripts/blender/build_model.py`), the
   horizontal field of view from the lens and the image aspect ratio, and line of sight through openings and glass
   walls. It works in plan view, so vertical framing and furniture hiding furniture are ignored; when unsure it
   counts an item as visible.
2. **Which product each item is**: `library_keys`, or `implied_by` for chairs a table builder draws, but only when
   the variant places no chairs of its own.
3. **Which photo**: the angle between the item's front and the camera picks the view (front < 30° <
   three-quarter < 70° < side < 115° < back). Studio cutouts beat room shots, and any photo beats none.
4. At most `MAX_PRODUCT_PHOTOS` (4) products per call, largest on screen first, one photo each. Each photo is added
   as "Image N: product photo — <brand 'name'> = the <item>; <view> view", with the instruction to copy form,
   upholstery and colour, and to take position and size from the base render only.

The dry run (`tirol mood <variant>`, no `--yes`) lists the product photos per shot before anything is paid for.
