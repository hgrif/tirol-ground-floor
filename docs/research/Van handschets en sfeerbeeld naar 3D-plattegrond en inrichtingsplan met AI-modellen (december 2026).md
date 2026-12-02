# Van handschets en sfeerbeeld naar 3D-plattegrond en inrichtingsplan met Claude en andere AI-modellen (stand december 2026)

De betrouwbaarste route voor "Tirol" is: laat AI de schets níet zelf opmeten, maar zet de maten eerst handmatig (of uit de originele bouwtekening) om in een klein tekstbestand met coördinaten, en laat Claude Code daar een parametrisch Blender-script (bpy) van genereren dat je via een Blender-MCP-server visueel controleert; sfeerbeelden vertaal je vervolgens met een multimodaal model naar een gestructureerd stijl- en materialenprofiel en visualiseer je met depth/line-geconditioneerde beeldbewerking bovenop je eigen Blender-render.

## TL;DR

- **Schets → 3D:** vision-modellen lezen tekst en maatcijfers goed, maar symbolen, verhoudingen en aantallen in tekeningen nog onbetrouwbaar (AECV-Bench, arXiv 2601.04819: de beste modellen halen gemiddeld over vier objectklassen 0,42–0,51 exacte telnauwkeurigheid — Gemini 3 Pro 0,51, GPT-5.2 0,49, Claude Opus 4.5 0,42 — en het tellen van deuren en ramen "remains unsolved"); gebruik AI daarom als scriptgenerator op basis van door jou gecontroleerde maten, niet als opmeter. Blender heeft sinds april 2026 een officiële MCP-server (Blender Lab, Blender 5.1+) naast de community-variant `mcp-for-blender`.
- **Sfeerbeelden → inrichting:** laat Claude Opus 5.5 / Gemini 4 Neon / GPT-6 een stijlprofiel (palet, materialen, meubeltypen, licht) extraheren en tegen je plattegrond toetsen in code; visualiseer met een Blender-clay-render plus depth/canny-conditionering (ComfyUI/Flux) of conversationele bewerking (Nano Banana 2.1, GPT Image 2.6), wetende dat alleen expliciete conditionering de geometrie vasthoudt.
- **Workflow-keuze:** voor een particulier met Python/Claude Code is "plan.json → bpy-script → Blender-MCP-check → AI-render" de beste verhouding nauwkeurigheid/moeite; Sweet Home 3D is de snelste niet-AI-route, Bonsai (IFC) de meest "bouwkundige" maar zwaarste. Image-to-3D-modellen (TRELLIS.2, Hunyuan3D) zijn bruikbaar voor losse meubels, niet voor een maatvaste plattegrond.

## Key Findings

### 1. Welke modellen bestaan echt (geverifieerd per 2 december 2026)

| Leverancier | Model (status) | Relevant voor Tirol |
|---|---|---|
| Anthropic | **Claude Opus 5.5** (22 sep 2026, `claude-opus-5-5`) | Sterkste Claude voor agentisch coderen; Chartography 89,0% mét tools, 64,4% zonder\[1\] |
| Anthropic | **Claude Sonnet 5.5** (28 sep 2026) | Goedkoper; Chartography 61,6% zonder tools; output is alleen tekst\[2\]\[3\]\[4\] |
| Anthropic | **Claude Fable 5.2** (9 nov 2026) is de nieuwste Fable | **"Fable 5.5" bestaat niet** (alleen geruchten/een kort verschenen catalogus-string); "Opus 5.6" is onbevestigd\[5\]\[6\] |
| Google | **Gemini 4 Neon** (18 nov 2026, `gemini-4-neon`, 1M context) | "Gemini Neon" = Gemini 4 Neon, middenmodel tussen Carbon en Hydrogen\[7\]\[8\] |
| Google | **Nano Banana 2.1** (6 okt 2026, `gemini-nano-banana-2.1`) | Beeldgeneratie/-bewerking, tot 14 referentiebeelden; Nano Banana Pro (nov 2025) bestaat nog; "Nano Banana Pro 2" alleen gerapporteerd, niet aangekondigd\[9\]\[10\]\[11\] |
| OpenAI | **GPT-6** (ChatGPT-standaard sinds 7 okt 2026), **GPT-6.2 Astra/Sol** (17 nov 2026, API/Codex/Work) | GPT-5.5 is op 14 okt 2026 uit ChatGPT gehaald (nog wel in de API)\[12\]\[13\]\[14\]\[15\] |
| OpenAI | **GPT Image 2.5** (8 sep 2026, met "@Sketch") en **GPT Image 2.6** (4 nov 2026) | Sketch zet een in ChatGPT getekende schets om in een beeld — een *illustratie*, geen maatvast model\[16\]\[17\] |
| Black Forest Labs | Flux.1 Kontext / Depth / Canny; Flux.3-serie (jul 2026) | Kontext = instructie-bewerking; Depth/Canny = structuurconditionering\[18\] |
| 3D-generatief | **TRELLIS.2-4B** (Microsoft Research, MIT, NVIDIA-GPU ≥24 GB, alleen op Linux getest, één beeld); **Hunyuan3D 2.1** (open) en **3.1** (alleen gehost, tot 8 views, 3.000–1,5 mln faces) | Voor losse objecten/meubels, niet voor ruimtes met maatvoering |

Let op: veel 2026-bronnen over modelnamen zijn SEO-blogs; bovenstaande is gecontroleerd tegen Anthropic-, Google- en OpenAI-pagina's waar mogelijk.

### 2. Hoe goed lezen vision-modellen plattegronden en schetsen?

- **AECV-Bench** (arXiv 2601.04819, jan 2026, 120 plattegronden): OCR en tekstgerichte vragen tot 0,95 nauwkeurig, ruimtelijk redeneren "mid-range" (0,6 tot hoog 0,7), maar het tellen van deuren en ramen blijft "unsolved": Gemini 3 Pro 0,39 (deuren) / 0,34 (ramen), Claude Opus 4.5 slechts 0,16 / 0,16. Typische fouten: draairichting van deuren verkeerd lezen, ramen verwarren met openingen, gehallucineerde sanitaire objecten.\[19\] Dit betrof *nette CAD-plattegronden*, geen handschetsen, en modellen van een generatie vóór Opus 5.5.
- **StateSight** (arXiv 2608.20414): bij het reconstrueren van ruimtelijke toestanden haalde GPT-5.5 59,3% / 33,3% / 28,3% en Claude Sonnet 5 53,3% / 18,7% / 7,3% op drie taken, tegen 80,8% / 68,8% / 64,3% voor mensen. Kanttekening: beide modellen draaiden met minimale instellingen (GPT-5.5 "with reasoning effort disabled, low text verbosity, low image detail", Sonnet 5 "with thinking disabled, low effort, and a 64-token output limit"), met 300 items per taak, en de menselijke baseline betrof 30 deelnemers op een subset van 60 items.
- **Anthropic-cijfers voor de 5.5-generatie** gaan over grafieken (Chartography) en CAD-code: Sonnet 5.5 scoort volgens secundaire bronnen die de system card citeren een voxel-IoU van 0,963 mét tools en 0,747 zonder op BenchCAD (beeld → CAD-code), Opus 5.5 0,962 mét tools.\[20\]\[21\] Het grote verschil mét/zonder tools (Chartography Opus 5.5: 64,4% → 89,0%) is de kernles: laat het model *croppen, meten en rekenen in code* in plaats van "op het oog" te schatten.\[1\] Een in zoekresultaten genoemde "SpatialBench Verified"-score kon niet in Anthropic-bronnen worden bevestigd en is hier weggelaten.
- **FloorplanQA** (Rodionov e.a., ICML 2026, arXiv 2507.07644) toetst ruimtelijk redeneren op plattegronden die "encoded symbolically in JSON or XML" zijn, en vindt dat modellen ook dan "often fail to respect physical constraints, preserve spatial coherence" — het formaat dat ook in de aanbevolen workflow wordt gebruikt, maar met validatie in code als noodzakelijke aanvulling.

**Conclusie:** huidige modellen lezen een handgeschreven maatcijfer ("3600") meestal correct, maar je kunt er niet op vertrouwen dat ze ongemaatvoerde verhoudingen, wanddiktes of de positie van een deur juist afleiden. Elke maat die niet expliciet op de schets staat, wordt geschat.

### 3. Blender MCP: officieel versus community

| | **Blender Lab MCP Server** (officieel) | **mcp-for-blender** (ahujasid, community) |
|---|---|---|
| Maker | Blender Lab / Blender Foundation | Siddharth Ahuja c.s., "not affiliated" met de Foundation\[22\]\[23\]\[24\]\[25\] |
| Blender-versie | 5.1 of nieuwer | 3.0 of nieuwer\[24\]\[26\] |
| Versie | 1.0.0 op 27 apr 2026; 1.0.3 op 11 sep 2026 | hernoemd van `blender-mcp` op 16 sep 2026; PyPI 2.4.1 (2 dec 2026)\[22\]\[26\]\[27\]\[28\] |
| Installatie | add-on via Blender Lab-extensierepository (link twee keer in Blender slepen), luistert op localhost:9876 | `uvx mcp-for-blender setup` of `claude mcp add blender uvx mcp-for-blender`\[26\]\[27\]\[28\]\[29\]\[30\]\[31\] |
| Tools | o.a. `execute_blender_code`, scene-/objectsamenvattingen, screenshots van venster/area, viewport-render, zoeken in meegeleverde Python-API- en handleiding-docs | o.a. `execute_blender_code`, viewport-screenshot, asset-integraties (Poly Haven, generatieve 3D-diensten)\[25\]\[32\]\[33\]\[34\] |
| Claude-integratie | de officiële "Blender connector" in Claude (aangekondigd 28 apr 2026 bij "Claude for Creative Work") | werkt met Claude Code, Codex, Cursor e.d.\[35\]\[36\]\[37\]\[38\] |

Beperkingen en betrouwbaarheid:
- Beide voeren door het LLM geschreven Python direct uit.\[39\] De officiële pagina waarschuwt letterlijk dat de server "will execute LLM generated code in Blender without any guards in place to protect your data from removal or being sent to a remote location."\[30\] Sla je .blend-bestand op vóór elke sessie en werk in een kopie.
- De officiële variant bundelt de Blender Python-API-documentatie, wat hallucinaties van verouderde bpy-aanroepen moet verminderen; dat is een plausibel maar niet onafhankelijk gemeten voordeel.\[40\]\[41\]
- De community-repo heeft open issues rond o.a. falende viewport-screenshots onder Windows (#372) en een socketbug waardoor commando's onbeantwoord blijven (#391).\[42\]
- Beide gebruiken standaard poort 9876: draai ze niet tegelijk zonder een andere poort in te stellen.
- De Blender Foundation verklaarde na de Anthropic-donatie: "No generative AI functionality is currently available or planned to be integrated in Blender." MCP blijft dus een externe koppeling; de datering van die verklaring verschilt per bron (1 mei of 26 mei 2026).\[36\]\[37\]\[43\]\[44\]
- WSL2-aandachtspunt (eigen inschatting, niet getest): als Claude Code in WSL2 draait en Blender onder Windows, moet de MCP-server Blender op Windows-localhost kunnen bereiken; WSL2's netwerkmodus (NAT vs. mirrored) bepaalt of `localhost:9876` direct werkt.

### 4. Alternatieven voor schets → 3D

| Route | Nauwkeurigheid | Moeite | Opmerking |
|---|---|---|---|
| **Sweet Home 3D** | Hoog (je tekent zelf over) | Laag | Scan als achtergrondafbeelding importeren, schaal kalibreren met twee punten en een bekende maat, muren overtrekken; geen DWG/DXF-import. Laatste versie volgens SourceForge 7.6.1 (20 okt 2026), met 78 nieuwe 3D-modellen in de standaard meubelcatalogus. |
| **Bonsai (ex-BlenderBIM), IFC** | Hoog, semantisch (IfcWall, IfcDoor) | Hoog | Gelaagde parametrische muren, slabs uit muurcontour; v0.9.0 vermeldt Blender 4.2–5.1 — controleer compatibiliteit met 5.2 LTS. Bekende regressie: ontbrekende muren bij oudere IFC (issue #7853). Ook scriptbaar via ifcopenshell.\[45\]\[46\]\[47\]\[48\] |
| **Eigen bpy-script via Claude Code** | Zo hoog als je invoerdata | Middel | Beste fit voor jouw profiel; zie workflow. |
| **Archimesh / Floorplanner / Planner 5D / RoomSketcher / IKEA Kreativ** | — | — | Niet in dit onderzoek geverifieerd op 2026-status; behandel als optioneel. |
| **Image-to-3D (TRELLIS.2, Hunyuan3D 3.1, Meshy, Tripo)** | Laag voor ruimtes | Laag | Gemaakt voor objecten; maatvoering, wanddiktes en rechte hoeken worden niet gegarandeerd. Wel nuttig om een specifiek meubel uit een inspiratiefoto als GLB te benaderen. Een Tripo-MCP-server kan resultaten direct in Blender importeren.\[26\]\[49\]\[50\]\[51\] |
| **GPT Image @Sketch / Nano Banana** | Geen (2D-beeld) | Zeer laag | Alleen voor sfeer, niet voor 3D of maten.\[52\] |

## Details: aanbevolen end-to-end workflow

**Stap 0 — Haal de originele bouwtekening op.** Voor een woning uit 1985 in Utrecht ligt het bouwdossier bij Het Utrechts Archief (de gemeente zelf beheert dossiers vanaf 1996). Tekeningen vanaf 1911 zijn niet online in te zien maar je kunt een digitale kopie aanvragen; volgens Het Utrechts Archief zelf zijn tekeningen uit 1911–1995 online aan te vragen en ontvang je ze als ZIP-bestand per e-mail, terwijl ze in de studiezaal niet in te zien of te printen zijn. Dit is je referentie voor wanddiktes, draagmuren en kozijnmaten — veel betrouwbaarder dan AI-interpretatie.

**Stap 1 — Digitaliseer de schets.** Scan of fotografeer recht van boven (geen perspectief), met een liniaal of bekende maat in beeld. Optioneel: laat Claude Opus 5.5 of Gemini 4 Neon in een eerste ronde alle zichtbare maatcijfers, ruimtenamen en openingen uitlezen naar JSON, met per item een betrouwbaarheidsindicatie. Controleer elk getal handmatig tegen de bouwtekening en een eigen meting (laserafstandsmeter).

**Stap 2 — Maak een `plan.json` (bron van waarheid).** Muren als lijnsegmenten in millimeters (start, eind, dikte, hoogte, draagfunctie ja/nee), openingen (muur-ID, offset, breedte, hoogte, borstwering, draairichting) en ruimtes (polygoon, naam). Laat Claude Code hier een validatiescript bij schrijven: sluiten de contouren, kloppen de som van de binnenmaten plus wanddiktes met de buitenmaat, zitten openingen binnen hun muur. Dit is de stap waar fouten goedkoop te vangen zijn.

**Stap 3 — Genereer het 3D-model.** Laat Claude Code (Opus 5.5) een idempotent bpy-script schrijven dat `plan.json` inleest: scène-eenheden metrisch, muren als geëxtrudeerde meshes, openingen via booleans of losse segmenten, vloer/plafond per ruimte, alles in aparte collecties. Draai het headless (`blender -b -P build.py`) zodat het reproduceerbaar is, en gebruik de MCP-server alleen voor inspectie: screenshots, objectafmetingen opvragen, kleine correcties. Wil je IFC, laat het script dan ifcopenshell gebruiken zodat Bonsai het model semantisch kan openen.

**Stap 4 — Controleer tegen de werkelijkheid.** Laat Claude via MCP een bovenaanzicht in orthografische camera renderen, leg dat over de scan, en vraag per ruimte de afmetingen terug uit Blender (niet uit het beeld). Verschillen groter dan een paar centimeter terug naar `plan.json`.

**Stap 5 — Sfeerbeelden naar stijlprofiel.** Geef 10–30 inspiratiebeelden aan Claude Opus 5.5 of Gemini 4 Neon met de opdracht een gestructureerd profiel te maken: kleurpalet (hex-waarden, laat Python de dominante kleuren uit de pixels berekenen in plaats van het model te laten schatten), materialen (bijv. eikenfineer, kalkverf, terrazzo), meubeltypen met typische afmetingen, lichtkarakter (kleurtemperatuur, indirect/direct). Laat het model expliciet aangeven welke elementen in meerdere beelden terugkomen versus eenmalig.

**Stap 6 — Van profiel naar opstelling.** Laat Claude een meubelopstelling voorstellen als data (meubel, afmetingen, positie, rotatie) en die in code toetsen tegen `plan.json`: vrije loopruimte, draaicirkels van deuren, afstand tot radiatoren en ramen. Bied liever 2–3 varianten dan één "beste" oplossing. Plaats de meubels met het bpy-script als eenvoudige blokken of als GLB-assets (Poly Haven, BlenderKit, of fabrikant-modellen).

**Stap 7 — Visualiseren.** Twee lagen:
1. *Blender zelf:* materialen en licht toewijzen, renderen met EEVEE (snel) of Cycles (fysiek correct licht). Dit is de enige laag waarin maten gegarandeerd kloppen.
2. *AI-render bovenop een clay-render:* exporteer uit Blender een clay-render plus depth- en lijnpass, en gebruik die als ControlNet-conditionering (depth/canny) in ComfyUI met Flux, of geef render + moodboard aan een instructie-editor (Flux Kontext, Nano Banana 2.1, GPT Image 2.6). Depth/line-conditionering houdt wanden, ramen en perspectief vast; puur conversationele editors blijven grotendeels trouw aan de bron maar geven geen garantie dat meubels op schaal of op dezelfde plek blijven.\[53\]\[54\]\[55\]

**Inschatting moeite vs. nauwkeurigheid:**
- Sweet Home 3D handmatig: 1 avond, centimeter-nauwkeurig, weinig AI-meerwaarde.
- plan.json + bpy + MCP: 1–2 weekenden opzet, daarna snel itereren; nauwkeurigheid = jouw invoerdata.
- Bonsai/IFC: meerdere weekenden leercurve; alleen zinvol als je het model later met aannemer of constructeur wilt delen.
- Volledig AI (schets-foto → beeld/3D): minuten, maar maten onbetrouwbaar; alleen voor sfeer.

## Recommendations

1. **Gebruik AI voor code en interpretatie, niet voor metingen.** Elke maat moet uit `plan.json` komen, gecontroleerd tegen bouwtekening en meetlint.
2. **Start met Blender 5.1** als je zowel de officiële Blender Lab MCP (5.1+) als Bonsai (opgegeven tot 5.1) wilt gebruiken; ga pas naar 5.2 LTS als Bonsai daar aantoonbaar werkt.
3. **Kies één MCP-server.** De officiële Blender Lab-server voor inspectie en docs-lookup; de community-server alleen als je de asset-integraties nodig hebt. Werk altijd in een kopie van het .blend-bestand.
4. **Laat de modellen tools gebruiken.** Zet in Claude Code expliciet een werkwijze neer: crop, meet pixels in Python, reken door — de benchmarkcijfers laten grote sprongen zien mét tools versus zonder.
5. **Visualiseer in twee lagen:** Blender voor maat en licht, AI-beeldbewerking met depth/canny-conditionering voor sfeer. Beslis over meubelafmetingen nooit op basis van een AI-beeld.
6. **Laat draagmuren en constructieve ingrepen beoordelen door een constructeur;** dit valt buiten wat deze tools betrouwbaar kunnen.

## Caveats

- Er zijn geen onafhankelijke benchmarks gevonden van Opus 5.5, Gemini 4 Neon of GPT-6 specifiek op **handgetekende** plattegronden; AECV-Bench en StateSight testten oudere modellen. De verbetering in de 5.5-/Gemini 4-generatie is aannemelijk maar voor dit taaktype niet gemeten.
- Enkele cijfers (Sonnet 5.5 Chartography 90,2% mét tools, BenchCAD-scores) komen uit secundaire bronnen die de system card citeren; de betreffende sectie kon niet direct worden gelezen.
- Versie-informatie over de officiële Blender Lab MCP (1.0.3, 11 sep 2026) komt uit secundaire gidsen, omdat blender.org niet direct kon worden opgehaald; de vereiste Blender 5.1+ en de veiligheidswaarschuwing komen wel van de officiële pagina.\[27\]\[30\]
- Een bron meldt dat de Claude-Blender-connector Blender 4.2+ vereist; dat strookt niet met de officiële eis van 5.1+ en lijkt onjuist.\[39\]
- Hunyuan3D 3.x is alleen gehost beschikbaar; de open variant is 2.1 onder de Tencent Community License (met territoriumbeperkingen), niet MIT.\[36\] TRELLIS.2-4B (Microsoft Research) is MIT-gelicentieerd, maar volgens de README "An NVIDIA GPU with at least 24GB of memory is necessary"; het is naar verluidt geverifieerd op A100/H100, alleen op Linux getest, met CUDA 12.4 aanbevolen.
- Floorplanner, Planner 5D, RoomSketcher, IKEA Kreativ, Archimesh en specifieke interieur-apps (Interior AI, RoomGPT, Spacely) zijn in dit onderzoek niet op hun huidige status gecontroleerd.
- Nano Banana Pro 2 en Claude Opus 5.6 zijn op 2 december 2026 alleen geruchten.\[56\]\[57\]

## Sources

1. [Introducing Claude Opus 5.5](https://www.anthropic.com/claude-opus-5-5)
2. [Claude Sonnet 5.5: Faster Everyday Coding Beside Opus 5.5](https://llm-stats.com/blog/research/claude-sonnet-5-5-launch)
3. [Introducing Claude Sonnet 5.5 \\ Anthropic](https://www.anthropic.com/claude-sonnet-5-5)
4. <https://www.anthropic.com/claude-sonnet-5-5-system-card>
5. [Claude Fable 5.5: Release Date, Leaks & What's Confirmed](https://geotoolbox.ai/blog/claude-fable-5-5)
6. [Claude Fable 5.5 Release Date & API Status · Kunavo](https://kunavo.com/guides/claude-fable-5-5-api)
7. [Gemini 4 Neon: Features, Benchmarks, Pricing, and Access](https://www.datacamp.com/blog/gemini-4-neon)
8. [Models - Gemini API](https://aistudio.google.com/docs/models)
9. [Gemini Nano Banana 2.1 - Gemini API](https://ai.google.dev/gemini-api/docs/models/gemini-nano-banana-2.1)
10. [Nano Banana 2.1 Launches, Cuts Image Price 50% \[2026\]](https://tech-insider.org/nano-banana-2-1-launches-halves-image-price-2026/)
11. [Nano Banana Release Dates: Every Model From 2025 to 2.1](https://kenerateai.com/blogs/nano-banana-release-dates)
12. [ChatGPT Models Explained: GPT-6, Astra and Which Is Best](https://www.ai-toolbox.co/chatgpt-models/chatgpt-models-explained-complete-comparison-2026)
13. [GPT-6 and Intelligent UI for everyone](https://openai.com/index/gpt-6-for-everyone/)
14. [ChatGPT-5 Explained: Features, Every Version & GPT-6 News](https://www.tekrevol.com/blogs/openai-gpt-5-release-date-features/)
15. [Google’s Gemini 4 Neon extends its rapid run of model releases](https://www.therundown.ai/news/google-gemini-4-neon-release)
16. [GPT Image](https://en.wikipedia.org/wiki/GPT_Image)
17. [ChatGPT Images 2.5 Adds Sketch, Cuts Latency Up to 50%](https://www.implicator.ai/openai-ships-chatgpt-images-2-5-with-sketch-tool-and-up-to-50-faster-generation/)
18. [Flux (text-to-image model)](<https://en.wikipedia.org/wiki/Flux_(text-to-image_model)>)
19. <https://arxiv.org/pdf/2601.04819>
20. [BenchCAD - Klu.ai](https://klu.ai/benchmarks/benchcad)
21. [Claude Sonnet 5.5 Benchmark Scores & Evals](https://benchmarklist.com/models/anthropic-claude-sonnet-5.5/)
22. [Is There an Official Blender MCP? Blender Lab vs MCP for Blender vs Paid Servers (2026)](https://www.strayspark.studio/blog/official-blender-mcp-server-comparison-2026)
23. [Blender MCP: Official Server and Community Add-on Setup](https://omidsaffari.com/blog/blender-mcp)
24. [Official Blender MCP vs community MCP for Blender](https://aztech3d.com/en/guides/blender-mcp-official-vs-community/)
25. [GitHub - ahujasid/mcp-for-blender: Community plugin to control Blender 3D with any LLM of your choice. Not affiliated with the official Blender Foundation. · GitHub](https://github.com/ahujasid/blender-mcp)
26. [Blender MCP servers — every option compared](https://mcp.film/apps/blender/)
27. [Blender MCP: official vs community server and setup · Voyager](https://voyager.so/blog/blender-mcp)
28. [Blender MCP setup: install the official add-on and server](https://aztech3d.com/en/guides/blender-official-mcp-setup/)
29. [blender · Plugin Catalog](https://hermes-agent.nousresearch.com/docs/plugins/blender)
30. [MCP Server — Blender](https://www.blender.org/lab/mcp-server/)
31. [mcp-for-blender/README.md at main · ahujasid/mcp-for-blender · GitHub](https://github.com/ahujasid/mcp-for-blender/blob/main/README.md)
32. [Blender Lab MCP Server — 3D scenes tutorial and best practices for AI video](https://varg.ai/how-to/skills/blender-lab-mcp)
33. [Blender Lab MCP — install & setup](https://mcp.film/mcps/blender-lab-mcp/)
34. [MCP for Blender Changelog](https://www.mcp-for-blender.com/docs/reference/changelog)
35. [Blender MCP Server: Official Blender Lab vs MCP for Blender (2026)](https://mcpplaygroundonline.com/blog/blender-mcp-server)
36. [Blender AI: Claude via MCP, scripts, 3D generators](https://www.le-artist.cz/en/blog/blender-ai-mcp)
37. [Claude for Creative Work \\ Anthropic](https://www.anthropic.com/news/claude-for-creative-work)
38. [Claude for Creative Work: Anthropic ships connectors for](https://explainx.ai/blog/anthropic-claude-for-creative-work-connectors-2026)
39. [Claude Connectors for Creative Tools: All 9 Explained (2026)](https://www.buildfastwithai.com/blogs/claude-connectors-creative-tools-2026)
40. <https://projects.blender.org/lab/blender_mcp/raw/branch/main/readme.md>
41. [Connect Blender and AI with Drag & Drop! The Official MCP Has Arrived, So I Compared It with the Traditional Version｜YaroTech｜生成AIの傾奇者](https://note.com/yaoyoroztech/n/n2c1f2ff3cabe?hl=en-US)
42. [Issues · ahujasid/mcp-for-blender · GitHub](https://github.com/ahujasid/mcp-for-blender/issues)
43. [Upcoming Blender Development Fund and AI Policies — Blender](https://www.blender.org/news/upcoming-blender-development-fund-and-ai-policies/)
44. [Blender MCP: What It Is and How to Set It Up](https://bake3d.ai/guides/blender-mcp)
45. [Bonsai (previously BlenderBIM Add-on) on X: "Go #OpenBIM. Go #OpenSource. #Bonsai v0.8.2 released! Layered parametric walls! Blender 4.4 support. Better drawing & snapping. Free software that lets you author BIM to ISO standards. By you, for you. Get it today: https://t.co/e1kYEUE1my - release … / X](https://x.com/BonsaiBIM/status/1912431832681050396)
46. [Missing walls since the latest bonsai Version · Issue #7853 · IfcOpenShell/IfcOpenShell · GitHub](https://github.com/IfcOpenShell/IfcOpenShell/issues/7853)
47. [Bonsai new release!](https://community-test.osarch.org/thread/26/p17)
48. [Bonsai: Free BIM and IFC Authoring Inside Blender - 3DxDEV](https://3dxdev.com/tools/bonsai/)
49. [GitHub - ceeyang/blender\_mcp: Local MCP server + Blender 5.2 extension: 159 tools to drive Blender from Claude Code · GitHub](https://github.com/ceeyang/blender_mcp)
50. [GitHub - naab007/blender\_mcp: Blender integration through the Model Context Protocol · GitHub](https://github.com/naab007/blender_mcp)
51. [7 Best Free Open-Source Image-to-3D AI Models in 2026 (TRELLIS 2 & Hunyuan3D)](https://aitoolsdirectory.si/blog/best-free-open-source-image-to-3d-ai-models-2026)
52. [ChatGPT Sketch Turns Doodles Into Finished Images](https://wersm.com/chatgpt-sketch-images-2-5-draw-prompts/)
53. [AI Interior Design](https://comfy.org/workflows/use-cases/ai-interior-design/)
54. [ComfyUI-mflux-AnyModel - ComfyUI Cloud](https://comfy.icu/extension/fxd0h__ComfyUI-mflux-AnyModel)
55. [AI Interior Design: The Complete 2026 Guide (Tools, Workflow & Real Examples)](https://www.reviz.design/blog/ai-interior-design-guide)
56. [Claude Opus 5.6 Release Date: Testing Reports, Timeline, and What's Confirmed](https://emergent.sh/news/claude-opus-5-6-release-date)
57. [What Is Nano Banana Pro 2? Everything We Know So Far (Coming Soon to WaveSpeedAI)](https://wavespeed.ai/blog/ai-news/what-is-nano-banana-pro-2/)
