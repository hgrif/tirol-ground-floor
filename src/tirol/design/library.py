"""Furniture / fixture library: typical Dutch / IKEA-scale dimensions (mm) and required clearances.

Clearances are free floor zones next to the item, keyed by side of the item's own frame (front = local -y, see
`tirol.design.model`). They are design guidance, not law. Sources / rationale:

- Kitchen: 600 deep base units (IKEA METOD 60 cm + ~2 cm front); worktop height 900; free floor in front of a
  counter >= 900 (one person), >= 1200 between two runs or a run and an island (two people / open dishwasher).
  Work triangle (sink-hob-fridge) legs 1200-2700, sum 4000-7900 (classic NKBA guidance). Landing space >= 300-400
  each side of the hob; >= 600 prep space between sink and hob.
- Sanitary: Bouwbesluit 2012 toilet room >= 0.85 x 1.2 m (Bbl keeps this); bathroom >= 1.6 m2 with width >= 0.8 m.
  Common NEN 1814 / Woonkeur-style practice: free zone 600-800 deep in front of a toilet, washbasin and shower
  entry; 700 x 900 free in front of a shower (dressing); 900 in front of a washing machine (door + basket).
  Wheelchair (Woonkeur) zones are larger: 1500 turning circle - reported as info only.
- Living / dining: >= 750 behind a dining chair to a wall, >= 900 to pass behind a seated person; 400-450 between
  sofa and coffee table; 900 main walking routes (800 minimum, 1200 comfortable).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal, get_args

Category = Literal[
    "kitchen",
    "appliance",
    "dining",
    "living",
    "sanitary",
    "storage",
    "study",
    "bedroom",
    "technical",
    "people",
]
Shape = Literal["rect", "circle", "oval", "organic", "l", "u"]
KitchenTier = Literal["base", "wall", "tall"]
SanitaryKind = Literal["toilet", "bathing", "basin"]

_VALID_CATEGORIES = frozenset(get_args(Category))


@dataclass(frozen=True)
class LibraryItem:
    key: str
    name: str
    category: Category
    w: float  # along local x
    d: float  # along local y (front at -y)
    h: float
    clearance: dict[str, float] = field(default_factory=dict)  # front/back/left/right -> mm free floor
    z0: float = 0  # bottom (wall-hung items)
    resizable: bool = False
    min_w: float | None = None
    max_w: float | None = None
    wet: bool = False  # needs water supply
    drain: bool = False  # needs a drain (relevant for the soil-stack distance)
    role: str | None = None  # sink | hob | fridge | oven | dishwasher  (work triangle) for single units
    counter: bool = False  # part of a counter run (worktop)
    soft: bool = False  # may stand inside another item's clearance zone (rug, coffee table, chairs, stool)
    l_leg: float | None = None  # L/U-shaped footprint: depth of legs (main run at the back, return(s) at sides)
    shape: Shape | None = None  # footprint outline inside the w x d box: None/"rect" = rectangle, "circle", "oval",
    # "organic" = pebble, "l" = L (with l_leg), "u" = U (with l_leg)
    kitchen_tier: KitchenTier | None = (
        None  # cabinet expansion tier for tirol.design.kitchen ("base" | "wall" | "tall")
    )
    freestanding: bool = False  # freestanding kitchen counter / island / peninsula (checked for aisles & crossings)
    tall_unit: bool = False  # tall kitchen unit / fridge / oven column (checked for aisles facing islands)
    sanitary_kind: SanitaryKind | None = None  # "toilet" | "bathing" | "basin" (sanitary room & drain rules)
    note: str = ""


def _i(key: str, name: str, cat: Category, w: float, d: float, h: float, **kw) -> LibraryItem:
    return LibraryItem(key, name, cat, w, d, h, **kw)


def build_registry(items: Iterable[LibraryItem]) -> dict[str, LibraryItem]:
    """Build a key -> LibraryItem registry, rejecting duplicate keys or invalid categories."""
    reg: dict[str, LibraryItem] = {}
    for it in items:
        if it.key in reg:
            raise ValueError(f"duplicate library key {it.key!r}")
        if it.category not in _VALID_CATEGORIES:
            raise ValueError(f"library item {it.key!r}: unknown category {it.category!r}")
        reg[it.key] = it
    return reg


# fmt: off
_ITEMS: tuple[LibraryItem, ...] = (
    # --- kitchen (runs are resizable; place sink/hob/fridge positions as `features`) ---------------------------
    _i("kitchen_run", "Kitchen base run (worktop)", "kitchen", 2400, 620, 900, clearance={"front": 900},
       resizable=True, min_w=600, max_w=8000, counter=True, wet=True, drain=True, kitchen_tier="base",
       note="IKEA METOD base 60 cm + front. Features: sink/hob/dishwasher offsets along the run."),
    _i("kitchen_run_tall", "Tall kitchen units (oven/fridge columns)", "kitchen", 1200, 620, 2200,
       clearance={"front": 900}, resizable=True, min_w=600, max_w=3600, kitchen_tier="tall", tall_unit=True,
       note="METOD high cabinets 60 cm wide; 2200 fits under a 2350 ceiling with a 150 filler."),
    _i("kitchen_island", "Kitchen island", "kitchen", 2400, 1000, 900,
       clearance={"front": 1200, "back": 1000, "left": 900, "right": 900}, resizable=True, min_w=1200,
       max_w=3600, counter=True, kitchen_tier="base", freestanding=True,
       note="Front = working side (1200 to the opposite run). Back = seating overhang side (1000)."),
    _i("kitchen_peninsula", "Kitchen peninsula / breakfast bar", "kitchen", 1800, 900, 900,
       clearance={"front": 1200, "back": 900}, resizable=True, min_w=900, max_w=3000, counter=True,
       kitchen_tier="base", freestanding=True),
    _i("kitchen_counter_through_wall", "Custom counter built through the 1985 rear wall (600 + wall + 400)",
       "kitchen", 4000, 1250, 900, clearance={"front": 1200, "back": 900}, resizable=True, min_w=1200,
       max_w=6000, counter=True, wet=True, drain=True, kitchen_tier="base", freestanding=True,
       note="Owner option III: 600 deep working side (garden), the 250 wall band (openings filled, pier enclosed) "
            "and a 400 deep counter on the house side. Front = 600 working side; back = 400 side (stools). "
            "Custom joinery; list the rear wall in `encloses`."),
    _i("wall_cabinets", "Kitchen wall cabinets", "kitchen", 2400, 370, 800, z0=1450, resizable=True,
       min_w=400, max_w=8000, kitchen_tier="wall", note="Wall-hung; does not block the floor."),
    _i("sink_unit", "Sink base unit", "kitchen", 800, 620, 900, clearance={"front": 900}, role="sink",
       wet=True, drain=True, counter=True, kitchen_tier="base"),
    _i("hob_unit", "Hob base unit (induction 60/80)", "kitchen", 800, 620, 900, clearance={"front": 900},
       role="hob", counter=True, kitchen_tier="base"),
    _i("dishwasher", "Dishwasher (integrated)", "appliance", 600, 620, 900, clearance={"front": 1100},
       role="dishwasher", wet=True, drain=True, counter=True, kitchen_tier="base",
       note="Open door needs ~600 + standing room."),
    _i("fridge_tall", "Fridge-freezer, integrated column", "appliance", 600, 620, 2000,
       clearance={"front": 1000}, role="fridge", kitchen_tier="tall", tall_unit=True),
    _i("fridge_american", "American fridge-freezer (freestanding)", "appliance", 910, 740, 1780,
       clearance={"front": 1100}, role="fridge", tall_unit=True),
    _i("oven_column", "Oven / microwave column", "kitchen", 600, 620, 2200, clearance={"front": 1000},
       role="oven", kitchen_tier="tall", tall_unit=True),
    # --- dining -----------------------------------------------------------------------------------------------
    _i("bar_stool", "Bar stool", "dining", 400, 400, 750, soft=True),
    _i("dining_table_4", "Dining table, 4 seats", "dining", 1400, 900, 750,
       clearance={"front": 750, "back": 750}, resizable=True, min_w=1200, max_w=1600,
       note="Clearance = chair zone; chairs are part of the table item."),
    _i("dining_table_6", "Dining table, 6 seats", "dining", 1800, 900, 750,
       clearance={"front": 750, "back": 750, "left": 600, "right": 600}, resizable=True, min_w=1600,
       max_w=2200),
    _i("dining_table_8", "Dining table, 8 seats (rectangular)", "dining", 2400, 1000, 750,
       clearance={"front": 750, "back": 750, "left": 600, "right": 600}, resizable=True, min_w=2000,
       max_w=2800, note="Rectangular 2.40 x 1.00 table from the owner's optie_5 sketch ('1x2,40'); chairs included "
                        "(3 per long side + 1 at each end)."),
    _i("dining_table_oval", "Oval dining table, 6-8 seats", "dining", 2000, 1000, 750,
       clearance={"front": 750, "back": 750, "left": 600, "right": 600}, resizable=True, min_w=1600,
       max_w=2400, shape="oval", note="Softened oval silhouette matching owner sketches; chairs included."),
    _i("dining_table_round", "Round dining table D120 (4-5 seats)", "dining", 1200, 1200, 750,
       clearance={"front": 750, "back": 750, "left": 750, "right": 750}, shape="circle"),
    _i("dining_table_round_d140", "Round dining table D140 (6 seats)", "dining", 1400, 1400, 750,
       clearance={"front": 750, "back": 750, "left": 750, "right": 750}, shape="circle",
       note="Round table for 6 (option IV); chairs are part of the table item; needs ~2.9 x 2.9 m incl. chairs."),
    _i("dining_table_organic", "Organic-shaped dining table, 8 seats", "dining", 2400, 1100, 750,
       clearance={"front": 750, "back": 750, "left": 600, "right": 600}, resizable=True, min_w=2200,
       max_w=2800, shape="organic",
       note="Owner 2026-12-06: organic (pebble / free-form) top seating 8 = 3 per long side + 1 at each end. "
            "Footprint = the pebble outline inside the w x d box (tirol.design.shapes.organic_outline); chair "
            "zones as the rectangular tables. Typical free-form 8-seaters are 240-260 x 105-120. Owner 2026-12-10: "
            "the real table is model/products/dining_table_organic.json (photo data/products/dining_table_organic/"
            "01_three_quarter.jpg, brand unidentified): pale grey-blue high-gloss lacquer (#A1B2B1), ~60 mm top with "
            "a rounded bullnose edge, base = one broad oval pedestal at one end + two slim round legs at the other "
            "(Blender: furniture.build_organic_table). Real dimensions unknown; footprint kept."),
    _i("dining_chair", "Dining chair Cubu (nickel tube, cognac leather)", "dining", 460, 610, 770, soft=True,
       note="Owner pick 2026-12-08: Mondo Collection 'Cubu' chair (mondocollection.com/cubu-chair), photo "
            "data/inspiratie/tirol-meubels/cubu_chair_mondo.jpg. Listed W 18.1 x D 24 x H 30.3 in (460 x 610 x 770), "
            "seat height 18.9 in (480); one continuous polished-nickel tube frame, upholstered seat and rolled back "
            "cushion (fabric or leather; cognac leather as in the photo). Also every chair drawn around a table."),
    _i("bench", "Bench", "dining", 1400, 400, 450, clearance={"front": 400}, resizable=True),
    # --- living -----------------------------------------------------------------------------------------------
    _i("sofa_2", "Sofa, 2.5 seats", "living", 1900, 950, 800, clearance={"front": 450}),
    _i("sofa_3", "Sofa, 3 seats", "living", 2300, 950, 800, clearance={"front": 450}),
    _i("sofa_1_5", "Loveseat / 1.5-seat lounge sofa", "living", 1300, 900, 800, clearance={"front": 450},
       resizable=True, min_w=1100, max_w=1500,
       note="Wide 'snuggle' chair / love seat for one adult lounging or an adult + child; between armchair (850) "
            "and sofa_2 (1900)."),
    _i("sofa_corner", "Corner sofa (bounding box)", "living", 2800, 1700, 800, clearance={"front": 450},
       note="L-shape drawn as its bounding box; place the chaise towards local +x."),
    _i("sofa_l", "L-shaped corner sofa (one piece)", "living", 2800, 2200, 800, clearance={"front": 450},
       resizable=True, min_w=1600, max_w=3800, l_leg=950, shape="l",
       note="True L footprint: main run (w) with its back at local +y, return leg (d) with its back at local +x; "
            "both legs 950 deep (as sofa_2/3). Front clearance runs along both inner edges. For the mirrored L, "
            "turn it (rotation) and swap w/d."),
    _i("sofa_chaise_l", "Low sofa with chaise longue (one piece, L)", "living", 2600, 2000, 700,
       clearance={"front": 450}, resizable=True, min_w=1600, max_w=3800, l_leg=950, shape="l",
       note="Same L footprint as sofa_l (main run = w with its back at local +y, return = d at local +x), but the "
            "main run is a chaise longue: open free end (no arm), one long lounge cushion. Low, relaxed build: "
            "seat ~400, back top ~700 (sofa_l: 420 / 800). Arm only at the return's free end."),
    _i("sofa_chaise_end", "Chaise longue end module of a modular sofa", "living", 900, 1700, 800,
       clearance={"front": 450}, resizable=True, min_w=750, max_w=1100,
       note="Lounge module at the end of a sofa run: w = seat width, d = lying length; back (head end) at local +y "
            "in line with the run's backrest, foot end = front, one arm on the local +x (outer) side, open towards "
            "the run (-x)."),
    _i("sofa_fat_joe", "Corner sofa Fat Joe, chaise left (tufted velvet)", "living", 1700, 3200, 670,
       clearance={"front": 450}, l_leg=1000, shape="l",
       note="Owner pick 2026-12-06: Loods 5 'Hoekbank Fat Joe royal wood links' (art. 713825), brown/ochre velvet, "
            "deep-tufted cushions; inspiration photo data/inspiratie/couch.jpg. Listed 320 x 170 x 67, seat 42, "
            "arm 68.5 (loods5.nl); seat depth / chaise width not listed -> l_leg 1000 is an estimate. Modelled "
            "in the sofa_l frame with w/d swapped: the main run (w 1700, back side at local +y) is the chaise "
            "(no back rest, open free end) and the return (d 3200, back at local +x) is the backed run with one "
            "arm at its free end. Seen from the front of the backed run the chaise is on the LEFT ('links'). "
            "Not resizable (catalogue product)."),
    _i("sofa_fat_joe_right", "Corner sofa Fat Joe, chaise right (tufted velvet)", "living", 3200, 1700, 670,
       clearance={"front": 450}, l_leg=1000, shape="l",
       note="Owner 2026-12-10: alternative to sofa_fat_joe with the chaise on the other side (mirrored; Loods 5 "
            "'links' is the pick, a 'rechts' version is not checked). Same size and tufted velvet: 320 x 170 x 67, "
            "l_leg 1000 estimated. Unlike sofa_fat_joe it is in the plain sofa_l frame (no w/d swap): main run "
            "(w 3200, back at local +y) = the backed run, arm at its -x end; return at local +x (d 1700) = the "
            "backless chaise, on the RIGHT seen from the front. Not resizable. Own model only (GLB, catalog); the "
            "variant Blender builds still draw it as a plain L sofa."),
    _i("sofa_fat_joe_u", "U-sofa Fat Joe, chaise on both ends (tufted velvet)", "living", 3200, 1700, 670,
       clearance={"front": 450}, l_leg=1000, shape="u", resizable=True, min_w=3200, max_w=4400,
       note="Owner 2026-12-10: alternative to sofa_fat_joe with a second chaise instead of the arm: the 3200 backed "
            "run (back at local +y) with a backless 1000 x 1700 chaise at each end, open towards the front (-y). "
            "Same tufted velvet; our own design from the Fat Joe parts, not a Loods 5 product. Footprint: U "
            "(shape 'u', both chaises l_leg deep), inner seating well 1200 x 700 at the default 3200. Resizable in w "
            "only (3200-4400, owner sketch 2026-12-19 'bigger couch' on optie_2): being our own modular build, a "
            "longer backed run = extra seat modules between the two 1000 x 1700 chaises; d and the chaises stay. "
            "Own model (GLB, catalog) is built at 3200 and stretched along w by Pascal; Blender's Fat Joe builder "
            "is parametric in w."),
    _i("sofa_l_rose_velvet", "L sofa, dusty-rose velvet, low rail backs (owner photo)", "living", 3000, 3150, 880,
       clearance={"front": 450}, resizable=True, min_w=2400, max_w=3800, l_leg=1050, shape="l",
       note="Owner pick 2026-12-10 from the inspiration photo data/inspiratie/tirol-woonkamer/27_504121752061968349.jpg "
            "(no brand or shop visible). Modular low lounge sofa in crushed dusty-rose velvet (#AB746B): deep square "
            "seat modules (thick cushion on a velvet-wrapped base, tiny dark feet), low separate rail blocks as back "
            "and arm (~250 above the seat), big loose back pillows leaning on the rails, an oak tray insert between "
            "the corner and the return's seats, and a backless ottoman end on the main run. The photo arranges the "
            "modules as a U; this is its L (main run = near leg in the photo, return = the long run on the right). "
            "Same frame as sofa_l: main run (w) with its back at local +y, return (d) with its back at local +x, "
            "open end of the main run at -x, end rail (arm) at the return's -y end. Sizes estimated from the "
            "photo's module proportions (seat module ~ as wide as deep, rail ~1/4 of the leg depth) on a typical "
            "1050 lounge seat depth; w x d chosen to fill optie_4's L spot."),
    _i("armchair", "Armchair", "living", 850, 850, 900, clearance={"front": 450}),
    _i("armchair_luca", "Armless lounge chair Luca (chenille, peach)", "living", 920, 1070, 740,
       clearance={"front": 450},
       note="Owner pick 2026-12-06: Bronx71 'Fauteuil Luca chenille peach' (livin24.com), photo "
            "data/inspiratie/fauteuil-shed.webp. Listed W 92 x D 107 x H 74, seat height 42, seat depth 65, "
            "back 38 high above the seat; armless, channel-tufted (3 vertical channels). Two side by side read "
            "as a 2-seat couch."),
    _i("armchair_evani", "Lounge chair Evani (chrome tube, beige chenille)", "living", 850, 940, 800,
       clearance={"front": 450},
       note="Sklum 'Fauteuil van chenille en ijzer Evani' (ref 215880-606494, Tapiocabeige, EUR 359.95, 2026-12-08). "
            "Listed W 85 x D 94 x H 80 (+-3), seat 50, arm 73, 19 kg; chrome-plated iron tube sled frame, canvas "
            "slings, loose polyester-chenille seat, back and arm cushions."),
    _i("armchair_plump", "Lounge chair Plump (bronze, ruched)", "living", 900, 900, 800,
       clearance={"front": 450},
       note="Owner pick 2026-12-08: Nous Living 'fauteuil Plump', colour Bronze (wehkamp.nl 17484875), photos "
            "data/inspiratie/tirol-meubels/plump_fauteuil_bronze_wehkamp*.jpg. Listed W 90 x D 90 x H 80, seat "
            "height 38, seat depth 55; 100% polyester; legless and armless, soft full ruched cushions (beanbag look "
            "on a firm base). Bronze = pixel median of the product photo, #7A532E."),
    _i("armchair_mani", "Armchair Mani (Jotex)", "living", 880, 740, 760, clearance={"front": 450},
       note="Owner pick 2026-12-10: Jotex 'MANI leunstoel' (art. 2195625-01, EUR 799), natuurlijk wit polyester "
            "faux fur on a stainless-steel tube sled frame. Listed W 88 x D 74 x H 76, seat height 42, seat depth "
            "60, seat width 80; arm rolls, rail height and frame inset estimated from the product photos "
            "(data/inspiratie/tirol-meubels/mani_jotex_*.jpg)."),
    _i("kids_chair", "Kids' chair (toddler / pre-school)", "living", 350, 350, 550, soft=True,
       note="Owner 2026-12-08: small child's chair, seat ~300 high, back to ~550. Footprint 350 x 350; front "
            "(local -y) = the side the child faces. Soft (moved around, like a dining chair)."),
    _i("ottoman", "Ottoman / pouf (movable, on glides)", "living", 700, 700, 420, soft=True, resizable=True,
       min_w=450, max_w=1200,
       note="Loose footrest / extra seat; soft = may stand in a sofa's front zone (it is moved, not walked around)."),
    _i("coffee_table", "Coffee table", "living", 1200, 600, 420, soft=True),
    _i("side_table", "Side table, round (pedestal)", "living", 450, 450, 520, soft=True, resizable=True, min_w=350,
       max_w=600, shape="circle",
       note="Small round side table beside an armchair or sofa (owner sketch 2026-12-19 'Seats' on optie_3: 'green "
            "is a small table'). Generic, no product picked: top ~450 dia, ~520 high. Soft (light, moved around)."),
    _i("side_table_pilastro", "Side table / stool Pilastro (Kartell, pink)", "living", 350, 350, 460, soft=True,
       shape="circle",
       note="Owner's pick 2026-12-19 for optie_3's pocket between the Luca chairs (model/products/"
            "side_table_pilastro.json): Kartell 'Pilastro', glossy pink plastic, listed dia 35 x H 46 (loods5.nl). "
            "Three stacked rounded rings on a narrower core; ring/core profile from the cutout photo. Soft."),
    _i("tv_unit", "TV / media unit", "living", 1800, 420, 500, clearance={"front": 600}),
    _i("tv_wall", "TV, wall-mounted (65\", flat bracket)", "living", 1450, 60, 830, z0=750, soft=True,
       resizable=True, min_w=900, max_w=1900,
       note="Screen only, no cabinet: floor stays free. z0 750 puts the screen centre at ~1.17 m (seated eye ~1.1 m). "
            "Soft: a 60 mm flat panel does not block walking. Front = screen side. Needs a fixing-grade wall "
            "(stud/blocking in a partition) and a cable duct to the socket."),
    _i("rug", "Rug", "living", 2000, 3000, 5, soft=True, resizable=True),
    _i("rug_round", "Round rug", "living", 2000, 2000, 5, soft=True, resizable=True, min_w=1200, max_w=3200,
       shape="circle"),
    _i("rug_shag_pink", "Pink shag rug", "living", 2500, 3500, 50, soft=True,
       note="Owner 2026-12-10, inspiration piece (Pinterest photo data/inspiratie/rug_shag_pink_pinterest.jpg); no "
            "shop product. Deep long-pile wool shag / rya rug in magenta-lilac (#B96A8A) (all pink / purple, no "
            "orange; owner 2026-12-10). Size estimated (2000 x 3000 also plausible); pile 50. Soft: "
            "may lie under the sofa, coffee table and chairs. Not resizable (the GLB builder has fixed W, D, H)."),
    _i("pendant_light", "Pendant light (ceiling-hung)", "living", 450, 450, 240, z0=1820, soft=True,
       resizable=True, min_w=200, max_w=1400, note="Suspended above dining table or kitchen island; does not block floor."),
    _i("floor_lamp", "Floor lamp", "living", 450, 450, 1550, soft=True,
       note="Owner pick 2026-12-10: oxblood dome shade on a twisted bobbin stem (model/products/"
            "floor_lamp_bobbin_dome_oxblood.json); footprint = shade Ø, dims estimated from the photo."),
    _i("wall_light", "Wall light (opal glass pebble sconce)", "living", 220, 110, 190, z0=1165, soft=True,
       resizable=True, min_w=120, max_w=600,
       note="Owner pick 2026-12-11: irregular opal-glass pebble sconce, hung in a vertical trio on a plain pier "
            "(model/products/wall_light_pebble_opal.json); wall-hung, does not block the floor. z0 = underside."),
    _i("plant", "Indoor potted plant", "living", 450, 450, 1450, soft=True, resizable=True, min_w=250, max_w=800),
    _i("plant_floor", "Floor plant in a pot (large)", "living", 500, 500, 1400, soft=True,
       note="Indicative footprint (pot ~D45-50); owner's round symbol on the sketches."),
    _i("plant_hanging", "Hanging plant on a wall bracket (trailing)", "living", 500, 500, 1000, z0=1100,
       soft=True, resizable=True, min_w=300, max_w=800,
       note="Wall bracket (arm ~300) at ~2.15 m with the pot hanging from it; back of the footprint (local +y) = the "
            "wall. Foliage trails down to ~1.1 m: above head height when seated, not when standing - hang it where "
            "nobody walks (e.g. past a sofa end)."),
    _i("wall_art", "Framed wall art", "living", 1000, 40, 1100, z0=1000, soft=True, resizable=True,
       min_w=100, max_w=2000, note="Wall-hung art frame or panel; does not block floor. `art` names the artwork "
       "(assets/art/<set>/manifest.json: image, shape, colour)."),
    _i("curtain", "Curtain (linen on a ceiling rail, stacked open beside the glazing)", "living", 400, 120, 2330,
       soft=True, resizable=True, min_w=150, max_w=4000,
       note="Decor: a ceiling-to-floor (or sill) curtain panel, drawn open; w = stack width along the wall, d = depth "
            "off the wall incl. the pleats, h = rail to hem (z0 = hem). Does not block the floor."),
    _i("styling", "Loose styling piece (cushion, vase, books, small lamp)", "living", 400, 400, 300, soft=True,
       resizable=True, note="Decor: render only; `prop` says what it is (scripts/blender/decor_props.py). Lies on "
       "furniture, never blocks the floor; outlined without a label on the plan, not exported to Pascal."),
    _i("slat_screen", "Slatted screen (vertical fins) standing on a counter", "living", 1600, 150, 1400, z0=900,
       resizable=True, min_w=400, max_w=4000,
       note="Owner reference photo 2026-12-04: vertical painted fins ~30 wide x 150 deep at ~130 c/c (opened up from 40 @ 100, owner 2026-12-04), from the "
            "worktop (z0 = counter height 900) up to the opening head / ceiling. See-through divider, not a wall. "
            "Fin size/pitch: SLAT_W / SLAT_PITCH in scripts/blender."),
    _i("stove", "Wood/pellet stove (if any)", "living", 600, 500, 1100, clearance={"front": 800}),
    # --- study / bedroom (ground-floor flexibility, e.g. future bedroom) ---------------------------------------
    _i("desk", "Desk (chair zone in front)", "study", 1400, 700, 750, clearance={"front": 900},
       note="The chair is a separate item (desk_chair) placed in the front clearance."),
    _i("desk_160x80", "Desk 160x80 (top only; place a chair as a separate item)", "study", 1600, 800, 750,
       clearance={"front": 900}, resizable=True, min_w=1200, max_w=2000,
       note="Common desk size 160x80 (also 120/140/180 x 80). Front = sitting side."),
    _i("desk_chair", "Desk chair (swivel, on castors)", "study", 600, 600, 1000, soft=True,
       note="Footprint = 5-star base (~D60). Front (local -y) = the side the sitter faces, i.e. towards the desk."),
    _i("bed_double", "Double bed 160x200", "bedroom", 1600, 2000, 500,
       clearance={"front": 600, "left": 600, "right": 600}, note="Front = foot end."),
    # --- storage ----------------------------------------------------------------------------------------------
    _i("bookcase", "Bookcase (BILLY-size)", "storage", 800, 300, 2020, clearance={"front": 600}),
    _i("sideboard", "Sideboard", "storage", 1600, 450, 800, clearance={"front": 700}),
    _i("wardrobe", "Wardrobe (PAX 100x58x201)", "storage", 1000, 600, 2010, clearance={"front": 900},
       resizable=True, min_w=500, max_w=4000, note="Use the 201 cm height: 236 cm does not fit 2.35 m ceilings."),
    _i("coat_cabinet", "Coat / shoe cabinet (hall)", "storage", 800, 400, 2000, clearance={"front": 700},
       resizable=True),
    _i("shelving", "Utility shelving", "storage", 1000, 400, 2000, clearance={"front": 700}, resizable=True),
    _i("tall_wall_cabinet", "Tall wall-hung cabinet (floating column)", "storage", 600, 350, 1800, z0=350,
       clearance={"front": 600}, resizable=True, min_w=300, max_w=1200,
       note="Wall-hung on rails, floor stays free underneath (robot vacuum, UFH). 350 + 1800 = 2150 under a 2450 "
            "ceiling. Vertical accent to break long horizontal lines (low sofa, bench)."),
    _i("bench_cabinet", "Low bench cabinet with drawers (window seat)", "storage", 2540, 500, 450,
       clearance={"front": 600}, resizable=True, min_w=800, max_w=4000,
       note="Low built-in storage cabinet with deep drawers (front = local -y, drawer side) and a sit-on top/cushion "
            "at ~450 mm under the front window sill (900 mm)."),
    _i("wc_wall_cabinet", "Flush cabinet on a WC koof (up to the ceiling / ceiling koof)", "storage", 940, 150, 950,
       z0=1200, resizable=True, min_w=300, max_w=1600,
       note="Handleless push-to-open doors standing on the koof (voorzetwand) and flush with its face, the koof "
            "clad in the same panel (reference photo 2026-12-10). Depth = the koof's (~150): toilet rolls, cleaning "
            "things. Put the wall it stands on in `encloses`."),
    _i("bike_parking", "Bicycle parking place, one bike (1800 long, 600 handlebar)", "storage", 1800, 600, 1100,
       clearance={"front": 900}, resizable=True, min_w=1600, max_w=2000,
       note="One bike along local x; front = the side you stand on to wheel it in/out. Bikes side by side: "
            "one item per bike at 600 c/c."),
    # --- sanitary & laundry -----------------------------------------------------------------------------------
    _i("toilet_wall_hung", "Toilet, wall-hung (incl. frame)", "sanitary", 400, 540, 400,
       clearance={"front": 600}, wet=True, drain=True, sanitary_kind="toilet",
       note="Bouwbesluit toilet room >= 0.85 x 1.2 m; free zone >= 600 deep, ~800 wide in front."),
    _i("toilet_bowl_wall_hung", "Toilet bowl, wall-hung (on a koof / Duofix frame)", "sanitary", 360, 490, 400,
       clearance={"front": 600}, wet=True, drain=True, sanitary_kind="toilet",
       note="Compact wall-hung bowl (~490 deep) only: the in-wall frame (e.g. Geberit Duofix UP320, 112 mm) and its "
            "tiled koof (voorzetwand, ~150 mm, ~1.2 m high) are modelled as a wall behind it."),
    _i("toilet_floor", "Toilet, floor-standing", "sanitary", 380, 680, 780, clearance={"front": 600}, wet=True,
       drain=True, sanitary_kind="toilet"),
    _i("washbasin", "Washbasin (wall-hung 60)", "sanitary", 600, 460, 850, clearance={"front": 700}, wet=True,
       drain=True, sanitary_kind="basin"),
    _i("washbasin_double", "Double washbasin unit", "sanitary", 1200, 460, 850, clearance={"front": 700},
       wet=True, drain=True, resizable=True, min_w=1000, max_w=1600, sanitary_kind="basin"),
    _i("hand_basin", "Hand basin (fonteintje)", "sanitary", 400, 250, 850, clearance={"front": 500}, wet=True,
       drain=True, sanitary_kind="basin"),
    _i("wall_tiles", "Wall tiling (tiled wall face, as a thin layer)", "sanitary", 1000, 8, 2350, soft=True,
       resizable=True, min_w=100, max_w=6000,
       note="Tile layer on a wall face (~8 mm incl. adhesive); back of the footprint (local +y) = the wall. "
            "Blender styled renders draw a tile grid (style_tag 'tiles_grid_50': 50 mm square, dark grout)."),
    _i("shower", "Shower (tray or tiled, glass screen)", "sanitary", 900, 900, 2000,
       clearance={"front": 700}, wet=True, drain=True, resizable=True, min_w=800, max_w=1600, sanitary_kind="bathing",
       note="Walk-in: >= 900 x 1200 incl. screen. 700 x 900 dressing zone in front."),
    _i("bathtub", "Bathtub 170x75", "sanitary", 1700, 750, 600, clearance={"front": 700}, wet=True, drain=True,
       sanitary_kind="bathing"),
    _i("washing_machine", "Washing machine", "appliance", 600, 620, 850, clearance={"front": 900}, wet=True,
       drain=True),
    _i("dryer", "Tumble dryer (heat pump)", "appliance", 600, 640, 850, clearance={"front": 900}),
    _i("washer_dryer_stack", "Washer + dryer stacked", "appliance", 600, 650, 1750, clearance={"front": 900},
       wet=True, drain=True),
    # --- technical --------------------------------------------------------------------------------------------
    _i("hp_indoor_unit", "Heat-pump indoor unit / hot-water cylinder (~200 l)", "technical", 600, 700, 1850,
       clearance={"front": 700}, wet=True, drain=True,
       note="Typical air-water split/monobloc indoor module with integrated tank; service space in front."),
    _i("ufh_manifold", "Underfloor-heating manifold (verdeler) in cabinet", "technical", 700, 150, 700, z0=300,
       clearance={"front": 500}, note="Wall-mounted; central position keeps loop lengths short."),
    # --- scale figures (people) -------------------------------------------------------------------------------
    _i("person_standing", "Person, standing (scale figure, 1.75 m)", "people", 500, 300, 1750, soft=True,
       note="Scale figure only: no clearance, ignored by the checks. Footprint = shoulder width x body depth; "
            "front = the side the person faces."),
    _i("person_child", "Child, standing (scale figure, 1.20 m)", "people", 340, 220, 1200, soft=True,
       note="Scale figure only (about 7 years old)."),
)
# fmt: on

LIBRARY: dict[str, LibraryItem] = build_registry(_ITEMS)


def get(key: str) -> LibraryItem:
    try:
        return LIBRARY[key]
    except KeyError:
        raise KeyError(f"unknown library item type {key!r}; known: {sorted(LIBRARY)}") from None


def table() -> list[dict]:
    """Library as rows (for docs / reports)."""
    return [
        {"key": it.key, "name": it.name, "category": it.category, "w": it.w, "d": it.d, "h": it.h,
         "clearance": it.clearance, "resizable": it.resizable}
        for it in _ITEMS
    ]  # fmt: skip


def is_person(key: str) -> bool:
    """Scale figure: drawn for a sense of scale, never an obstacle or a furniture finding."""
    return key.startswith("person_")
