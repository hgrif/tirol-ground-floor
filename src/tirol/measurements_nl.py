"""Dutch on-site wording for the measurement registry (sheets + zone tables).

The owner measures with Dutch instructions (less ambiguity on site, e.g. *met of zonder kozijn*); the registry in
``tirol.measurements`` keeps the English ``what``/``tip`` for code, CSV and mapping. Every reading needs an entry in
``WAT`` (tested). ``TIP`` is optional per reading.

Conventions used in every text (also printed on the overview sheet, see ``CONVENTIES``):

- *links/rechts* = gezien vanaf de straat, kijkend naar de tuin. Links = oude kopgevel / berging / schuine muur,
  rechts = de buren (woningscheidende muur).
- *sparing* = het gat in de muur **met** kozijn: meten tot waar het kozijn tegen de muur zit (buitenkant kozijn).
  De *dagmaat* (binnenkant kozijn, zonder kozijn) mag in de notitie.
"""

from __future__ import annotations

ZONES_NL = {
    "Z1": "Straatkant (buiten, linksvoor)",
    "Z2": "Hal, voordeur, wc- en meterkastdeur",
    "Z3": "Woonkamer & trap",
    "Z4": "Eetkamer & kast achter (+ metingen in de tuin)",
    "Z5": "Keuken (geknikte achtergevel met puien)",
    "Z6": "Berging & schuine muur",
}

# Short Dutch names for map labels (walls are labelled at their mid-point on the zone maps).
ROOM_NL = {
    "R_living": "Woonkamer",
    "R_hall": "Hal",
    "R_toilet": "wc",
    "R_meterkast": "Meterkast",
    "R_stair": "Trap + trapkast",
    "R_kitchen_dining": "Keuken + eetkamer",
    "R_storage": "Berging",
    "R_kast": "Kast (oude schuur)",
}
WALL_NL = {
    "W_front": "voorgevel",
    "W_left": "oude kopgevel",
    "W_party": "woningscheidende muur (buren)",
    "W_rear_orig": "oude achtergevel 1985",
    "W_entree": "wand woonkamer/hal",
    "W_stair": "trapwand",
    "X_slant": "schuine muur (erfgrens)",
    "X_berging_front": "voormuur berging",
    "X_berging_kitchen": "wand berging/keuken",
    "X_rear_kitchen": "achtergevel keuken",
    "X_rear_dining": "achtergevel eetkamer",
    "X_dining_kast": "muur eetkamer/kast",
    "X_right": "muur eetkamer/kast",
    "X_kast": "buitenmuur kast",
}

SPARING = "Sparing = MET kozijn: van muur tot muur, tot waar het kozijn tegen de muur zit. Dagmaat mag in de notitie."
ZIJKANT = (
    "'Zijkant sparing' = buitenkant kozijn, waar het kozijn tegen de muur zit (dus MET kozijn). "
    "Aftimmerlat ertussen? Meet tot de lat en schrijf 'incl. lat'."
)
HOOGTE = (
    "Afgewerkte vloer tot bovenkant sparing = bovenkant kozijn (buitenkant), bovenlicht hoort erbij. "
    "Hoogte van alleen de deur mag in de notitie."
)
DIKTE = (
    "In de opening (deur open), haaks op de muur: leg aan beide kanten een rechte lat/waterpas plat tegen de muur "
    "over de opening en meet tussen de twee latten, naast het kozijn. Afgewerkte muurkant tot afgewerkte muurkant."
)
PLAFOND = (
    "Midden in de ruimte, ±1 m van de muren; rolmaat verticaal (controleer met de waterpas). "
    "Vloer = bovenkant vloerbedekking; noteer wat erop ligt (laminaat, tegels…)."
)
OPTEL = "Optellend: haak de rolmaat één keer aan en lees alle punten af zonder te verschuiven."

WAT = {
    # Z1 straatkant (buiten)
    "M01": "BUITEN: van de hoek linksvoor van het huis (buitenkant voorgevel) langs de kopgevel tot de buitenkant "
    "van de voormuur van de berging",
    "M02": "BUITEN: breedte voorkant berging, van de buitenkant kopgevel tot de buitenhoek van de schuine muur",
    "M03": "Dikte voorgevel in de voordeuropening: binnenkant stucwerk tot buitenkant baksteen",
    # Z2 hal
    "M04": "Hal: woningscheidende muur (rechts) tot de dichtstbijzijnde zijkant van de voordeursparing",
    "M05": "Breedte voordeursparing (MET kozijn, van muur tot muur)",
    "M06": "Hoogte voordeursparing (incl. bovenlicht)",
    "M07": "Breedte hal achterin (±20 cm vóór de trapwand): wand woonkamer/hal tot woningscheidende muur",
    "M08": "Diepte hal langs de woningscheidende muur: binnenkant voorgevel tot de dwarswand bij de trap",
    "M09": "Dikte wand woonkamer/hal, gemeten in de deuropening woonkamer→hal",
    "M10": "Hal: dwarswand bij de trap tot de dichtstbijzijnde zijkant van de deursparing woonkamer→hal",
    "M11": "Breedte deursparing woonkamer→hal (MET kozijn)",
    "M12": "Hoogte deursparing woonkamer→hal",
    "M13": "Hal: binnenkant voorgevel tot de dichtstbijzijnde zijkant van de wc-deursparing",
    "M14": "Breedte wc-deursparing (MET kozijn)",
    "M15": "Hal: wand woonkamer/hal tot de dichtstbijzijnde zijkant van de meterkastdeursparing",
    "M16": "Breedte meterkastdeursparing (MET kozijn)",
    "M17": "Kruipluik: woningscheidende muur tot de dichtstbijzijnde rand van het luik",
    "M18": "Kruipluik: binnenkant voorgevel tot de dichtstbijzijnde rand van het luik",
    "M19": "Kruipluik: maat evenwijdig aan de voorgevel (links-rechts)",
    "M20": "Kruipluik: maat van voor naar achter",
    "M21": "Plafondhoogte hal",
    "M22": "Trap: aantal optreden tot de verdieping (tellen, geen mm)",
    "M23": "Trap: aantrede, neus tot neus van twee treden",
    "M107": "Hoogte wc-deursparing",
    "M108": "Hoogte meterkastdeursparing",
    "M109": "Koof in het wc-plafond: diepte, van de achterwand (achter de pot) tot de voorkant van de koof",
    "M110": "Koof in het wc-plafond: hoe ver hij onder het plafond hangt (plafond tot onderkant koof)",
    # Z3 woonkamer & trap
    "M24": "Breedte woonkamer op ±5,5 m van de voorgevel: linkermuur (oude kopgevel) tot woningscheidende muur",
    "M25": "Breedte woonkamer ±30 cm vóór de oude achtergevel: linkermuur tot woningscheidende muur",
    "M26": "Diepte woonkamer langs de linkermuur (±10 cm ervan af): binnenkant voorgevel tot oude achtergevel 1985",
    "M27": "Diepte bij het penant (x≈2,8 m): woonkamerkant van het wc/schachtblok tot oude achtergevel (penant)",
    "M28": "Diagonaal woonkamer: hoek linksvoor (voorgevel × linkermuur) tot hoek rechtsachter "
    "(oude achtergevel × woningscheidende muur)",
    "M29": "Dikte oude achtergevel 1985, gemeten in de linker doorgang",
    "M30": "Optellend vanaf de linkermuur langs de oude achtergevel: linker doorgang, linkerzijkant",
    "M31": "Optellend vanaf de linkermuur langs de oude achtergevel: linker doorgang, rechterzijkant",
    "M32": "Optellend vanaf de linkermuur langs de oude achtergevel: rechter doorgang, linkerzijkant",
    "M33": "Optellend vanaf de linkermuur langs de oude achtergevel: rechter doorgang, rechterzijkant",
    "M34": "Hoogte linker doorgang in de oude achtergevel (vloer tot onderkant latei/balk)",
    "M35": "Hoogte rechter doorgang in de oude achtergevel (vloer tot onderkant latei/balk)",
    "M36": "Optellend vanaf de linkermuur langs de voorgevel: linkerzijkant voorraamsparing",
    "M37": "Optellend vanaf de linkermuur langs de voorgevel: rechterzijkant voorraamsparing",
    "M38": "Voorraam: vloer tot bovenkant vensterbank (binnen)",
    "M39": "Voorraam: vloer tot bovenkant sparing",
    "M40": "Linkermuur tot de woonkamerkant van de trapwand (op ±4 m van de voorgevel)",
    "M41": "Linkermuur tot de woonkamerkant van de wand woonkamer/hal (op ±2 m van de voorgevel)",
    "M42": "Oude achtergevel tot de achterkant van de trapwand, langs de woningscheidende muur",
    "M43": "Achterkant trapwand tot de dichtstbijzijnde zijkant van de trapkastdeursparing",
    "M44": "Breedte trapkastdeursparing (MET kozijn)",
    "M45": "Hoogte trapkastdeursparing",
    "M46": "Dikte trapwand, gemeten in de trapkastdeuropening",
    "M47": "Plafondhoogte woonkamer (midden in de kamer)",
    "M48": "Standleiding (afvoer) in de schacht: linkermuur tot het hart van de buis (paneel openmaken)",
    "M49": "Standleiding: hoe diep het hart van de buis achter de woonkamerkant van de schacht zit",
    "M50": "Standleiding: buitendiameter",
    # Z4 eetkamer & kast
    "M51": "Hoogteverschil vloer in de linker doorgang: eetkamervloer min woonkamervloer (+ = eetkamer hoger)",
    "M52": "Eetkamerkant: van de achterhoek van de oude kopgevel (keukenkant) langs de oude achtergevel tot de "
    "linkerzijkant van de linker doorgang",
    "M53": "Breedte eetkamer langs de oude achtergevel: hoek oude kopgevel (keukenkant) tot de rechtermuur (kastmuur)",
    "M54": "Diepte eetkamer op x≈0,8 m: oude achtergevel (eetkamerkant) tot achtergevel eetkamer",
    "M55": "Diepte eetkamer op x≈4,8 m: oude achtergevel tot de achtermuur (vóór het kastbeen)",
    "M56": "Langs de achtergevel eetkamer: rechtermuur tot de binnenhoek waar de keukenknikken beginnen (P5)",
    "M57": "Optellend vanaf de rechtermuur langs de achtergevel eetkamer: rechterkant rechter raam",
    "M58": "Optellend vanaf de rechtermuur: linkerkant rechter raam (= rechterkant tuindeuren)",
    "M59": "Optellend vanaf de rechtermuur: linkerkant tuindeuren (= rechterkant linker raam)",
    "M60": "Optellend vanaf de rechtermuur: linkerkant linker raam",
    "M61": "Hoogte sparing tuindeuren eetkamer",
    "M62": "Ramen eetkamer: vloer tot onderkant kozijn (borstwering)",
    "M63": "Ramen eetkamer: vloer tot bovenkant sparing",
    "M64": "Dikte achtergevel eetkamer, gemeten in de tuindeuropening",
    "M65": "Oude achtergevel (eetkamerkant) langs de rechtermuur tot de dichtstbijzijnde zijkant van de kastdeursparing",
    "M66": "Breedte kastdeursparing (MET kozijn)",
    "M67": "Hoogte kastdeursparing",
    "M68": "Dikte muur eetkamer/kast (X_right), gemeten in de kastdeuropening",
    "M69": "In de kast, ±1 m naar binnen: kastkant van de eetkamermuur tot de muur aan de burenkant",
    "M70": "In de kast, langs de burenmuur: voormuur (lijn oude achtergevel) tot de achtermuur",
    "M71": "Kastbeen achter de eetkamer: diepte van de voormuur (X_dining_kast) tot de achtermuur (X_kast)",
    "M72": "Kastbeen: burenmuur langs de achtermuur tot de linker eindmuur van het been",
    "M73": "Plafondhoogte kast (in beide benen controleren)",
    "M74": "Plafondhoogte eetkamer (midden)",
    "M75": "TUIN (buiten): buitenkant achtergevel eetkamer tot buitenkant achtermuur kast, langs het kastbeen",
    "M111": "Hoogteverschil vloer bij de kastdeur: kastvloer min eetkamervloer (+ = kast hoger, − = lager)",
    "M112": "In de kast langs de muur eetkamer/kast (X_dining_kast): binnenhoek van de L tot de linker eindmuur",
    "M113": "TUIN (buiten): terrastegel tot bovenkant dakrand aanbouw, bij de hoek eetkamer/kast",
    "M114": "TUIN (buiten): dezelfde terrastegel tot bovenkant dakrand kast/schuur",
    # Z5 keuken
    "M76": "Plafondhoogte keuken (midden)",
    "M77": "Diagonaal: ankerpunt A (achterhoek oude kopgevel, keukenkant) tot P5 (hoek linksachter eetkamer)",
    "M78": "Achtergevel keuken, binnenkant: lengte korte terugsprong P5→P4",
    "M79": "Diagonaal: ankerpunt A tot hoek P4",
    "M80": "Achtergevel keuken, binnenkant: lengte glasdeel P4→P3",
    "M81": "Diagonaal: ankerpunt A tot hoek P3",
    "M82": "Achtergevel keuken, binnenkant: lengte deel met tuindeuren P3→P2",
    "M83": "Diagonaal: ankerpunt A tot hoek P2",
    "M84": "Achtergevel keuken, binnenkant: lengte glasdeel P2→P1",
    "M85": "Diagonaal: ankerpunt A tot hoek P1",
    "M86": "Achtergevel keuken, binnenkant: lengte dicht muurdeel P1→P0 (hoek met de schuine muur)",
    "M87": "Diagonaal: ankerpunt A tot hoek P0",
    "M88": "Dikte achtergevel keuken, gemeten in de tuindeuropening",
    "M89": "Hoogte sparing tuindeuren keuken",
    "M90": "Glas keuken: vloer tot onderkant kozijn",
    "M91": "Glas keuken: vloer tot bovenkant sparing",
    "M92": "Breedte keuken langs de wand berging/keuken: oude kopgevel tot de schuine muur",
    # Z6 berging
    "M93": "Diepte berging langs de oude kopgevel: binnenkant voormuur tot de wand berging/keuken",
    "M94": "Diagonaal berging: hoek rechtsvoor (voormuur × kopgevel) tot hoek linksachter (wand keuken × schuine muur)",
    "M95": "Breedte berging voorin: oude kopgevel tot de schuine muur, langs de voormuur",
    "M96": "Breedte berging achterin: oude kopgevel tot de schuine muur, langs de wand naar de keuken",
    "M97": "Diagonaal berging: hoek rechtsachter (wand keuken × kopgevel) tot hoek linksvoor (voormuur × schuine muur)",
    "M98": "Dikte wand berging/keuken, gemeten in de deuropening",
    "M99": "Dikte voormuur berging, gemeten in de bergingsdeuropening",
    "M100": "Oude kopgevel langs de voormuur tot de dichtstbijzijnde zijkant van de bergingsdeursparing",
    "M101": "Breedte bergingsdeursparing (MET kozijn)",
    "M102": "Hoogte bergingsdeursparing",
    "M103": "Oude kopgevel langs de wand berging/keuken tot de dichtstbijzijnde zijkant van de deursparing naar de keuken",
    "M104": "Breedte deursparing berging→keuken (MET kozijn)",
    "M105": "Hoogte deursparing berging→keuken",
    "M106": "Plafondhoogte berging",
}

TIP = {
    "M01": "Haak de rolmaat aan de hoek van de voorgevel en volg de kopgevel op ±1 m hoogte.",
    "M02": "Langs de voormuur van de berging, haaks op de kopgevel; geeft de dikte van de schuine muur. "
    "Lukt het niet: meet de dikte van de schuine muur aan de voorkant (kopse kant) en zet die in de notitie.",
    "M03": DIKTE + " Hier: binnenkant stuc tot buitenkant baksteen (spouwmuur, dus ±25–30 cm).",
    "M04": ZIJKANT,
    "M05": SPARING,
    "M06": HOOGTE,
    "M07": "Haaks meten: één houdt de haak, de ander zwaait de rolmaat iets en leest de KORTSTE waarde.",
    "M09": DIKTE,
    "M10": ZIJKANT,
    "M11": SPARING,
    "M12": HOOGTE,
    "M13": ZIJKANT,
    "M14": SPARING,
    "M15": ZIJKANT,
    "M16": SPARING,
    "M17": "Volgens 1985 zit het luik in de hal. Zit het ergens anders: meet vanaf de twee dichtstbijzijnde muren "
    "en schrijf welke in de notitie.",
    "M21": PLAFOND,
    "M23": "Vervalt als de trap toch vervangen wordt.",
    "M107": HOOGTE,
    "M108": HOOGTE,
    "M109": "Boven je hoofd langs het plafond, van de achterwand (achter de pot) tot de verticale voorkant van de koof.",
    "M110": "Plafond tot onderkant koof (of: plafondhoogte min vloer-tot-onderkant-koof).",
    "M24": "Haaks meten: één houdt de haak tegen de linkermuur, de ander zwaait de rolmaat en leest de KORTSTE waarde.",
    "M26": "Lange rolmaat (8/10 m) op de vloer langs de plint; lees af tegen de muur aan de overkant.",
    "M28": "Twee personen, rolmaat op de vloer. Wijkt het >15 mm af van het model, dan is een hoek niet haaks.",
    "M29": DIKTE,
    "M30": OPTEL + " Haak aan de linkermuur; zijkanten = de muurkanten van de doorgangen.",
    "M31": OPTEL,
    "M32": OPTEL,
    "M33": OPTEL,
    "M34": "Vloer tot onderkant latei/balk boven de doorgang.",
    "M35": "Vloer tot onderkant latei/balk boven de doorgang.",
    "M36": OPTEL + " Zijkant = waar het raamkozijn tegen de muur zit (MET kozijn).",
    "M37": OPTEL,
    "M38": "Bovenkant van de vensterbank binnen = onderkant van de sparing.",
    "M39": HOOGTE,
    "M43": ZIJKANT,
    "M44": SPARING,
    "M45": HOOGTE,
    "M46": DIKTE,
    "M47": PLAFOND,
    "M48": "Meet tot de dichtstbijzijnde kant van de buis en tel de halve diameter erbij op.",
    "M51": "Leg een rechte lat/waterpas op de woonkamervloer over de drempel; meet de spleet tot de eetkamervloer. "
    "Kan negatief zijn (schrijf + of −).",
    "M52": "Dikte oude kopgevel = deze meting − M30.",
    "M54": "Haaks op de oude achtergevel meten.",
    "M55": "Haaks op de oude achtergevel meten.",
    "M57": OPTEL + " Haak aan de rechtermuur; randen = buitenkant kozijn (MET kozijn).",
    "M58": OPTEL,
    "M59": OPTEL,
    "M60": OPTEL,
    "M61": HOOGTE,
    "M63": HOOGTE,
    "M64": DIKTE,
    "M65": ZIJKANT,
    "M66": SPARING,
    "M67": HOOGTE + " Noteer of er een latei/balk zichtbaar is en welke kant de deur opendraait.",
    "M68": DIKTE + " Belangrijk: tekening 1995 toont ±360 mm spouwmuur. Klinkt hij hol? Noteer bij N02.",
    "M71": "Tekening 1995 suggereert ±430 mm. Fotografeer met de rolmaat erin (N07).",
    "M73": PLAFOND + " Noteer plafondmateriaal en balkrichting bij N03.",
    "M74": PLAFOND,
    "M75": "Bekijk ook het metselwerk buiten (scheuren, vocht, aansluiting op de schuur van nr. 106) → N02/N05.",
    "M111": "Waterpas over de drempel vanaf de eetkamervloer (+ als de kast hoger ligt, − als lager). "
    "Noteer vloerafwerking en scheuren bij N04.",
    "M112": "Haak in de binnenhoek van de L en meet naar links tot de eindmuur. Controle: M69 + M112 = M72.",
    "M113": "Meet M113 en M114 vanaf PRECIES dezelfde terrastegel; M113 − M114 = de dakstap (verwacht ±400 mm).",
    "M114": "Zelfde terrastegel als M113. Noteer dakbedekking, afvoer en aansluiting op nr. 106 bij N05.",
    "M76": PLAFOND,
    "M77": "A = de verticale hoek waar de oude kopgevel ophoudt (keukenkant). Haak ALLE keukendiagonalen daar aan, "
    "steeds op ±1 m hoogte. Plak eerst schilderstape op A en P0…P5.",
    "M78": "Hoek tot hoek langs de binnenkant op ±1 m (bij glas: tegen de binnenkant van het kozijn).",
    "M80": "Hoek tot hoek langs de binnenkant op ±1 m (bij glas: tegen de binnenkant van het kozijn).",
    "M82": "Hoek tot hoek langs de binnenkant op ±1 m (bij glas: tegen de binnenkant van het kozijn).",
    "M84": "Hoek tot hoek langs de binnenkant op ±1 m (bij glas: tegen de binnenkant van het kozijn).",
    "M86": "Hoek tot hoek langs de binnenkant op ±1 m.",
    "M88": DIKTE,
    "M89": HOOGTE,
    "M91": HOOGTE,
    "M92": "Rolmaat tegen de wand berging/keuken houden, dan blijft hij haaks op de kopgevel.",
    "M95": "Op ±1 m hoogte, rolmaat tegen de voormuur.",
    "M98": DIKTE,
    "M99": DIKTE,
    "M100": ZIJKANT,
    "M101": SPARING,
    "M102": HOOGTE,
    "M103": ZIJKANT,
    "M104": SPARING,
    "M105": HOOGTE,
    "M106": PLAFOND,
}

# Printed on the overview sheet (one line each).
CONVENTIES = [
    (
        "Alles in MILLIMETERS. Meet op ±1 m hoogte, tenzij anders vermeld. Afgewerkte vlakken (stuc, tegels); "
        "plinten tellen niet mee."
    ),
    "Links/rechts = gezien vanaf de straat, kijkend naar de tuin. Links = oude kopgevel/berging, rechts = buren.",
    (
        "Haaks meten: één houdt de haak vast, de ander zwaait de rolmaat iets op/neer en links/rechts en leest de "
        "KORTSTE waarde af."
    ),
    (
        "Sparing (deur/raam) = MET kozijn: van muur tot muur, tot waar het kozijn tegen de muur zit. "
        "Dagmaat (binnenkant kozijn) mag in de notitie."
    ),
    "Hoogte sparing = afgewerkte vloer tot bovenkant kozijn (buitenkant), bovenlicht hoort erbij.",
    "Muurdikte = in de opening, met aan beide kanten een lat plat tegen de muur; meten tussen de latten.",
    "'Optellend' = rolmaat één keer aanhaken en alle punten aflezen zonder te verschuiven.",
    "Diagonalen (stippellijn) zijn controles. Schrijf de waarde op, ook als hij 'raar' lijkt.",
    "Twijfel? Schrijf op wat je gemeten hebt (bijv. 'incl. lat', 'tot binnenkant kozijn') en maak een foto.",
]

# Readings already taken before the *sparing MET kozijn* convention was written down: it is not certain whether they
# include the door frame. Shown in amber on the sheets (the CSV and plan.json stay untouched) until re-measured.
HERCONTROLE = {
    rid: "HERCONTROLE: met of zonder kozijn gemeten? Meet opnieuw MET kozijn."
    for rid in ("M10", "M11", "M13", "M14", "M15", "M16")
}
