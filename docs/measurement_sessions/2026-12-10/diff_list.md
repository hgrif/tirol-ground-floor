# Site measurements 2026-12-10 vs current plan — field diff

Base = `model/plan.json` (unchanged). **A** = every reading the pipeline can apply (M83–M87 left out: the kitchen-facet traverse fails at P1). **B** = A minus suspected misreads (M02, M27, M36, M37, M57–M60, M103). Room polygons omitted (they follow the walls). Coordinates in mm; `path.i.0` = x, `path.i.1` = y.

| element:field | before | after A | Δ A | after B | Δ B | readings (spec) |
|---|---|---|---|---|---|---|
| `F_stair:going` | — | 181 |  | 181 |  | M23 |
| `F_stair:polygon.0.0` | 4280 | 4175 | -105 | 4175 | -105 | M40 |
| `F_stair:polygon.0.1` | 2825 | 2819 | -6 | 2819 | -6 | M08 |
| `F_stair:polygon.1.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `F_stair:polygon.1.1` | 2825 | 2819 | -6 | 2819 | -6 | M08 |
| `F_stair:polygon.2.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `F_stair:polygon.2.1` | 5080 | 4431 | -649 | 5218 | +138 | M42 |
| `F_stair:polygon.3.0` | 4280 | 4175 | -105 | 4175 | -105 | M40 |
| `F_stair:polygon.3.1` | 5080 | 4431 | -649 | 5218 | +138 | M42 |
| `F_stair:risers` | 13 | 15 | +2 | 15 | +2 | M22 |
| `F_wc_ceiling_koof:polygon.1.0` | 3043 | 3074 | +31 | 3074 | +31 | M109 |
| `F_wc_ceiling_koof:polygon.2.0` | 3043 | 3074 | +31 | 3074 | +31 | M109 |
| `F_wc_ceiling_koof:z0` | 2150 | 2261 | +111 | 2261 | +111 | M21, M110 |
| `F_wc_ceiling_koof:z1` | 2450 | 2471 | +21 | 2471 | +21 | M21 |
| `O_berging_kitchen:x_range.0` | -2300 | -1243 | +1057 | -2427 | -127 | M104 |
| `O_berging_kitchen:x_range.1` | -1505 | -321 | +1184 | -1505 | +0 | M103 |
| `O_dining_doors:height` | 2300 | 2228 | -72 | 2228 | -72 | M61 |
| `O_dining_doors:x_range.0` | 1830 | 3429 | +1599 | 1830 | +0 | M59 |
| `O_dining_doors:x_range.1` | 3300 | 1894 | -1406 | 3300 | +0 | M58 |
| `O_dining_window_l:height` | 2300 | 1795 | -505 | 1795 | -505 | M63 |
| `O_dining_window_l:sill` | 0 | 312 | +312 | 312 | +312 | M62 |
| `O_dining_window_l:x_range.0` | 1030 | 4214 | +3184 | 1030 | +0 | M60 |
| `O_dining_window_l:x_range.1` | 1830 | 3429 | +1599 | 1830 | +0 | M59 |
| `O_dining_window_r:height` | 2300 | 1795 | -505 | 1795 | -505 | M63 |
| `O_dining_window_r:sill` | 0 | 312 | +312 | 312 | +312 | M62 |
| `O_dining_window_r:x_range.0` | 3300 | 1894 | -1406 | 3300 | +0 | M58 |
| `O_dining_window_r:x_range.1` | 4110 | 1137 | -2973 | 4110 | +0 | M57 |
| `O_front_door:height` | 2380 | 2382 | +2 | 2382 | +2 | M06 |
| `O_front_door:x_range.0` | 3960 | 3785 | -175 | 3785 | -175 | M05 |
| `O_front_door:x_range.1` | 5010 | 5006 | -4 | 5006 | -4 | M04 |
| `O_front_window:height` | 1500 | 1613 | +113 | 1613 | +113 | M39 |
| `O_front_window:sill` | 800 | 647 | -153 | 647 | -153 | M38 |
| `O_front_window:x_range.0` | 190 | 2307 | +2117 | 190 | +0 | M36 |
| `O_front_window:x_range.1` | 2570 | 2404 | -166 | 2570 | +0 | M37 |
| `O_kast_door:height` | 2100 | 1917 | -183 | 1917 | -183 | M67 |
| `O_kast_door:y_range.0` | 9640 | 8785 | -855 | 9572 | -68 | M65 |
| `O_kast_door:y_range.1` | 10600 | 9592 | -1008 | 10379 | -221 | M66 |
| `O_living_hall:height` | 1990 | 2048 | +58 | 2048 | +58 | M12 |
| `O_living_hall:y_range.0` | 1535 | 1401 | -134 | 1401 | -134 | M11 |
| `O_living_hall:y_range.1` | 2235 | 2224 | -11 | 2224 | -11 | M10 |
| `O_meterkast:height` | 2100 | 2464 | +364 | 2464 | +364 | M108 |
| `O_meterkast:x_range.0` | 3160 | 3148 | -12 | 3148 | -12 | M15 |
| `O_meterkast:x_range.1` | 3900 | 3957 | +57 | 3957 | +57 | M16 |
| `O_rear_1:height` | 2300 | 2226 | -74 | 2226 | -74 | M34 |
| `O_rear_1:x_range.0` | 220 | 212 | -8 | 212 | -8 | M30 |
| `O_rear_1:x_range.1` | 2600 | 2483 | -117 | 2483 | -117 | M31 |
| `O_rear_2:height` | 2300 | 2226 | -74 | 2226 | -74 | M35 |
| `O_rear_2:x_range.0` | 3230 | 3080 | -150 | 3080 | -150 | M32 |
| `O_rear_2:x_range.1` | 4830 | 4728 | -102 | 4728 | -102 | M33 |
| `O_toilet:height` | 2300 | 2453 | +153 | 2453 | +153 | M107 |
| `O_toilet:y_range.0` | 160 | 185 | +25 | 185 | +25 | M13 |
| `O_toilet:y_range.1` | 885 | 994 | +109 | 994 | +109 | M14 |
| `R_hall:ceiling_height` | 2450 | 2471 | +21 | 2471 | +21 | M21 |
| `R_kast:ceiling_height` | 2130 | 2026 | -104 | 2026 | -104 | M73 |
| `R_kitchen_dining:ceiling_height` | 2350 | 2227 | -123 | 2227 | -123 | M74, M76 |
| `R_living:ceiling_height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `R_meterkast:ceiling_height` | 2450 | 2471 | +21 | 2471 | +21 | M21 |
| `R_stair:ceiling_height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `R_storage:ceiling_height` | 2350 | 2469 | +119 | 2469 | +119 | M74, M76, M106 |
| `R_toilet:ceiling_height` | 2450 | 2471 | +21 | 2471 | +21 | M21 |
| `W_entree:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `W_entree:path.0.0` | 3030 | 3018 | -12 | 3018 | -12 | M07 |
| `W_entree:path.1.0` | 3030 | 3018 | -12 | 3018 | -12 | M07 |
| `W_entree:path.1.1` | 2825 | 2819 | -6 | 2819 | -6 | M08 |
| `W_entree:path.2.0` | 4200 | 4095 | -105 | 4095 | -105 | M40 |
| `W_entree:path.2.1` | 2825 | 2819 | -6 | 2819 | -6 | M08 |
| `W_front:path.0.0` | -380 | -264 | +116 | -264 | +116 | M52 |
| `W_front:path.1.0` | 5400 | 5402 | +2 | 5402 | +2 | M24, M25 |
| `W_left:path.1.1` | 8665 | 7894 | -771 | 8681 | +16 | M26, M27, M29 |
| `W_left:thickness` | 380 | 264 | -116 | 264 | -116 | M52 |
| `W_mk:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `W_mk:path.2.0` | 3100 | 3088 | -12 | 3088 | -12 | M07 |
| `W_party:path.0.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `W_party:path.0.1` | 8665 | 7894 | -771 | 8681 | +16 | M26, M27, M29 |
| `W_party:path.1.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `W_rear_orig:path.0.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `W_rear_orig:path.0.1` | 8400 | 7627 | -773 | 8414 | +14 | M26, M27 |
| `W_rear_orig:path.1.1` | 8400 | 7627 | -773 | 8414 | +14 | M26, M27 |
| `W_rear_orig:thickness` | 265 | 267 | +2 | 267 | +2 | M29 |
| `W_shaft:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `W_shaft:path.1.0` | 3100 | 3088 | -12 | 3088 | -12 | M07 |
| `W_stair:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `W_stair:path.0.0` | 4200 | 4095 | -105 | 4095 | -105 | M40 |
| `W_stair:path.0.1` | 2825 | 2819 | -6 | 2819 | -6 | M08 |
| `W_stair:path.1.0` | 4200 | 4095 | -105 | 4095 | -105 | M40 |
| `W_stair:path.1.1` | 5160 | 4511 | -649 | 5298 | +138 | M42 |
| `W_stair:path.2.0` | 5200 | 5202 | +2 | 5202 | +2 | M24, M25 |
| `W_stair:path.2.1` | 5160 | 4511 | -649 | 5298 | +138 | M42 |
| `W_toilet:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `W_wc_living:height` | 2450 | 2337 | -113 | 2337 | -113 | M47 |
| `X_berging_front:path.0.0` | -380 | -264 | +116 | -264 | +116 | M52 |
| `X_berging_front:path.0.1` | 2465 | 2470 | +5 | 2470 | +5 | M01 |
| `X_berging_front:path.1.0` | -1993 | -1867 | +126 | -1867 | +126 | M02, M92, M95, M96 |
| `X_berging_front:path.1.1` | 2465 | 2470 | +5 | 2470 | +5 | M01 |
| `X_berging_kitchen:path.0.0` | -2835 | -2661 | +174 | -2661 | +174 | M02, M92, M95, M96 |
| `X_berging_kitchen:path.0.1` | 7557 | 7583 | +26 | 7583 | +26 | M93 |
| `X_berging_kitchen:path.1.0` | -380 | -264 | +116 | -264 | +116 | M52 |
| `X_berging_kitchen:path.1.1` | 7557 | 7583 | +26 | 7583 | +26 | M93 |
| `X_dining_kast:path.0.0` | 4200 | 4083 | -117 | 4083 | -117 | M72 |
| `X_dining_kast:path.0.1` | 10820 | 9973 | -847 | 10760 | -60 | M55 |
| `X_dining_kast:path.1.0` | 5180 | 5156 | -24 | 5156 | -24 | M53 |
| `X_dining_kast:path.1.1` | 10820 | 9973 | -847 | 10760 | -60 | M55 |
| `X_dining_kast:thickness` | 332 | 408 | +76 | 408 | +76 | M71 |
| `X_kast:path.0.0` | 5405 | 5343 | -62 | 5343 | -62 | M53, M68 |
| `X_kast:path.0.1` | 8642 | 7871 | -771 | 8658 | +16 | M26, M27, M29 |
| `X_kast:path.1.0` | 6240 | 6061 | -179 | 6061 | -179 | M69 |
| `X_kast:path.1.1` | 8642 | 7871 | -771 | 8658 | +16 | M26, M27, M29 |
| `X_kast:path.2.0` | 6240 | 6061 | -179 | 6061 | -179 | M69 |
| `X_kast:path.2.1` | 11662 | 10771 | -891 | 11558 | -104 | M70 |
| `X_kast:path.3.0` | 4200 | 4083 | -117 | 4083 | -117 | M72 |
| `X_kast:path.3.1` | 11662 | 10771 | -891 | 11558 | -104 | M70 |
| `X_kast:path.4.0` | 4200 | 4083 | -117 | 4083 | -117 | M72 |
| `X_kast:path.4.1` | 11152 | 10381 | -771 | 11168 | +16 | M55, M71 |
| `X_rear_dining:path.0.0` | 650 | 817 | +167 | 817 | +167 | M56 |
| `X_rear_dining:path.0.1` | 10835 | 9933 | -902 | 10720 | -115 | M54 |
| `X_rear_dining:path.1.0` | 4200 | 4083 | -117 | 4083 | -117 | M72 |
| `X_rear_dining:path.1.1` | 10835 | 9933 | -902 | 10720 | -115 | M54 |
| `X_rear_kitchen:path.0.0` | -3950 | -3704 | +246 | -3704 | +246 | M02, M92, M95, M96 |
| `X_rear_kitchen:path.3.0` | 30 | 1164 | +1134 | 1164 | +1134 | M78, M79, M80, M81, M82 |
| `X_rear_kitchen:path.3.1` | 13320 | 12392 | -928 | 13179 | -141 | M78, M79, M80, M81, M82 |
| `X_rear_kitchen:path.4.0` | 610 | 821 | +211 | 821 | +211 | M56, M78, M79, M80, M81, M82 |
| `X_rear_kitchen:path.4.1` | 11530 | 10458 | -1072 | 11245 | -285 | M78, M79, M80, M81, M82 |
| `X_rear_kitchen:path.5.0` | 650 | 817 | +167 | 817 | +167 | M56 |
| `X_rear_kitchen:path.5.1` | 10835 | 9933 | -902 | 10720 | -115 | M54 |
| `X_right:path.0.0` | 5180 | 5156 | -24 | 5156 | -24 | M53 |
| `X_right:path.0.1` | 11152 | 10381 | -771 | 11168 | +16 | M55, M71 |
| `X_right:path.1.0` | 5180 | 5156 | -24 | 5156 | -24 | M53 |
| `X_right:path.1.1` | 8665 | 7894 | -771 | 8681 | +16 | M26, M27, M29 |
| `X_right:thickness` | 225 | 187 | -38 | 187 | -38 | M68 |
| `X_slant:path.0.0` | -1940 | -1817 | +123 | -1817 | +123 | M02, M92, M95, M96 |
| `X_slant:path.0.1` | 2145 | 2150 | +5 | 2150 | +5 | M01, M02, M92, M95, M96 |
| `X_slant:path.1.0` | -4005 | -3752 | +253 | -3752 | +253 | M02, M92, M95, M96 |
| `X_slant:thickness` | 300 | 115 | -185 | 300 | +0 | M02, M92, M95, M96 |
| `levels:cupboard_floor_offset` | — | 0 |  | 0 |  | M111 |

## Readings far from the model (> 150 mm, pipeline warning)

| reading | value | model | Δ | note |
|---|---|---|---|---|
| M02 | 1672 | 1867 | -195 | [2026-12-10 Henk] ongeveer halverwege muur met buren |
| M05 | 1221 | 1050 | +171 |  |
| M27 | 5690 | 7250 | -1560 |  |
| M36 | 2307 | 190 | +2117 |  |
| M37 | 2404 | 2570 | -166 | [2026-12-10 Henk] hele binnenbreedte is 2490 |
| M38 | 647 | 800 | -153 |  |
| M56 | 4339 | 4530 | -191 |  |
| M57 | 4019 | 1070 | +2949 |  |
| M58 | 3262 | 1880 | +1382 |  |
| M59 | 1727 | 3350 | -1623 |  |
| M60 | 942 | 4150 | -3208 |  |
| M62 | 312 | 0 | +312 |  |
| M63 | 2107 | 2300 | -193 |  |
| M66 | 807 | 960 | -153 |  |
| M67 | 1917 | 2100 | -183 |  |
| M78 | 525 | 696 | -171 |  |
| M79 | 2784 | 3031 | -247 |  |
| M103 | 57 | 1125 | -1068 |  |
| M107 | 2453 | 2300 | +153 |  |
| M108 | 2464 | 2100 | +364 |  |
