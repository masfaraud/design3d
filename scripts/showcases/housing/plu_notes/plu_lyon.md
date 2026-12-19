# PLU-H Métropole de Lyon: rules for Site B (Lyon 3e, UCe3a) and Site C (Villeurbanne, URm1)

Sources
- Written regulation: `plu_dl/lyon_reglement.txt` (pdftotext of the PDF; the PDF cover says
  "Modification n° 4 – Approbation 2024"). References below are `L<line>` in the txt and `p.<page>`
  (printed page number of the PDF). Partie I = common provisions (p. 3-114), Partie II = zones.
  UCe3 = L7486-8789 (p.169-196), URm1 = L14084-15497 (p.313-342).
- Open data (data.grandlyon.com WFS `https://data.grandlyon.com/geoserver/metropole-de-lyon/ows`,
  layers `metropole-de-lyon:plu_h_opposable.*`, queried 2026-12-17 with BBOX = plot extent, EPSG:4326,
  then overlaid on the OSM way polygons by point sampling). Marked **[OD]** below. Raw JSON in
  `scratchpad/wfs/`.
- Partie III (commune dossiers: graphic plans, PIP rules, SMS/STML tables, reserved-site list) is NOT in
  the txt. SMS/STML tables were recovered from the WFS tables `plusmsreg` / `plustmlreg` **[OD]**.
  PIP specific rules (site B) were not found.

## 0. Site facts (geometry + open-data layers)

### Site B, OSM way 979774048, Lyon 3e
- Area 1220 m² (OSM polygon, local projection). Frontage on Rue Étienne Richerand (west), 2 segments
  8.2 + 11.8 m ≈ 20 m. Depth ≈ 63 m (W→E). Long sides N (≈ 10.6+1.1+1.9+37.5+8.9 m) and S
  (≈ 10.6+20.5+29.9 m).
- Rear (east) edge: a pedestrian way "Impasse de l'Ordre" (OSM `highway=pedestrian`) runs ~3-5 m east
  of the east edge. A pedestrian way is NOT a "limite de référence" (only ways open to car traffic,
  L2787), so the east edge is treated as a limite séparative (fond de terrain). Ambiguous if the
  impasse is in fact open to cars.
- Zone **UCe3a** (100%) [OD `pluzone`].
- Graphic façade height [OD `pluhauteur`]: **16 m** on the street part (33% ≈ 400 m², the polygon
  boundary lies ≈ 20 m from the street edge, i.e. = BCP), **7 m** on the rear part (67% ≈ 820 m², BCS).
- Parking sector **Aa** (100%) [OD `plustatio`, regle=Aa].
- SMS sector **69383_1** (Lyon 3e n°1) [OD `plusms`]; STML sector n°1 (Lyon 3e, 69383_1) [OD `plustml`].
- **Périmètre d'intérêt patrimonial (PIP) A2 "Paul Bert / Lacassagne"** covers 100% [OD `plupatrim`]:
  its specific rules are in Partie III (not available) → **open point**, may constrain façades/volumes.
- Commercial polarity COM1000 (retail unit ≤ 1000 m²), hotel polarity "HOTELSPLAF" [OD].
- Runoff: "périmètre de production tertiaire" [OD `pluzonrui`] → stormwater storage ≥ 45 mm (§6).
- Sewer zoning: collective (`pluzoncol` = COLLECTI) [OD].
- No CES/CPT graphic value (`pludetail.ces` = null), no polygone d'implantation, no ligne
  d'implantation, no continuity/discontinuity prescription, no marge de recul, no EBC/EVV/DEPT on the
  plot [OD: empty layers `plupolimp`, `plulimimp`, `plucontin`, `plupaysag`, `pluboise`...].
- OSM tags the plot `landuse=construction`, name "Un Jardin à Part" (existing project).

### Site C, OSM way 1187792476, Villeurbanne
- Area 871 m² (OSM). Edges: N 28.7 m, E 32.1 m, S 26.2 m, W 31.4 m.
- **Correction to the brief: Rue Bonnet is on the EAST edge, not the west.** OSM: Rue Marguerite runs
  along the north edge (centreline ≈ 4-5 m north of it), Rue Bonnet along the east edge (centreline
  ≈ 5-7 m east of it, OSM `width=7.7`). The PLU-H reserved site and the graphic heights confirm it
  (corner = NE). Neighbours on W and S.
- Zone **URm1** (100%) [OD]. Plain URm1 (not URm1a-d) → façade height is only graphic (L14608).
- Graphic façade height [OD `pluhauteur`]:
  - **19 m** on the part within ≈ 20 m of Rue Bonnet (72% ≈ 630 m², BCP along Bonnet);
  - **16 m** on the NW part (18% ≈ 160 m²: within 20 m of Rue Marguerite, > 20 m from Rue Bonnet);
  - **13 m** on the SW corner (9% ≈ 80 m²: > 20 m from both streets = BCS).
  (polygon boundaries match the 20 m BCP depth; read as HBCP 19/16, HBCS 13).
- **Emplacement réservé de voirie n°17 (ELARVOIE), "Rue Bonnet" between Rue Marguerite and Avenue
  Galline, beneficiary Métropole de Lyon** [OD `plureserv` + `pluafival` diamond symbol value 17]: on the
  plot only a corner triangle ≈ 7 m² at the NE corner (pan coupé, vertices ≈ 3-4 m from the corner).
  The value 17 is read as the target width of Rue Bonnet (17 m) — interpretation, the legend is in
  Partie III. No construction in the reserve; the reserve line becomes the limite de référence (L2789).
- Parking sector **B** [OD `plustatio`].
- SMS sector **69266_4** (Villeurbanne n°4) [OD]; STML sectors Villeurbanne **n°2 (69266_2)** and
  n°3 (69266_3) [OD; the spatial layer has no commune id, matched by polygon extent = Villeurbanne].
- Commercial polarity COM300, hotel polarity HOTEL100 [OD]; runoff "production tertiaire"; sewer
  collective [OD].
- OAQS "Galline Nord" n°11 is nearby (bbox hit) but does not cover the plot after overlay.
- OSM: plot tagged `landuse=construction`, "Haven Hall", operator Cogedim (ongoing project).

## 1. General definitions that drive the geometry (Partie I)

- **BCP / BCS** (L1739-1787, p.38-39): BCP = band along each limite de référence, measured
  perpendicular to it (or to the façade if the building is set back); depth fixed by the zone
  (**20 m in UCe3a, L7639; 20 m in URm1, L14196**). BCS = the rest of the plot.
- **Limite de référence** (L2779-2802, p.60): limit with public/private ways open to cars, squares, and
  reserved sites for roads. Easements and internal driveways are not.
- **Corner plots** (L2928-2931, p.63): limits reaching either street are "latérales"; a corner plot has
  no "fond de terrain" except the case of L2942-2949.
- **Façade**: plane part; a façade offset ≥ 7 m makes 2 façades (L2838).
- **Recul / retrait / distance exclusions** (L2864-2873, L2965-2987, L3055-3066): not counted:
  balconies, oriels, roof overhangs, marquises, sun shades ≤ **1.10 m** deep; modénature ≤ 0.40 m;
  **attic levels** (recul only, L2873); buried/semi-buried parking/technical parts ≤ **1.20 m** above
  natural ground; other parts ≤ 0.60 m.
- **Retrait formulas use Hf** (façade height) (L2959). Distance between buildings uses Hf of the facing
  façade parts (L3041).
- **Emprise au sol** (L3096-3112, p.68): vertical projection of all volumes, EXCLUDING balconies,
  overhangs/oriels/sun shades ≤ 1.10 m, modénature ≤ 0.40 m, underground parking ≤ 1.20 m above ground,
  other parts ≤ 0.60 m, pools < 25 m², PV car-park shades, EV chargers.
- **Espaces libres** = plot − emprise au sol (L3614).
- **Pleine terre** (L3581-3611, p.82): vegetated ground with nothing below except pipes/cables, public
  infrastructure, retaining walls (so NOT over an underground car park). **≥ 2/3 in one piece, every part
  ≥ 4 m wide.** CPT only applies to plots > 300 m² (L3564). Green roof = ≥ 40 cm substrate (15 cm in
  some cases) (L3632-3644) — does not count as pleine terre.
- Swift nest boxes every ~2 m under eaves for Hf 10-40 m, one per façade min; rough render band 50 cm
  under roof for façades ≥ 8 m (L3661-3667).

### Height system (Partie I §2.5, L3137-3488, p.69-79)
- Height = façade height (Hf) + level rules + VETC (roof/crowning envelope) (L3140-3143).
- **Hf measured** from the low reference point to the top of the structural slab of the last level
  below the VETC (L3203-3205). If an attic replaces the last level, the top of the attic slab is the
  high point (L3210-3213). On slopes: measured mid-sections ≤ 20 m (L3169-3171).
- **Low reference point** (L3182-3188): pavement level at the limite de référence if the façade is
  ≤ 5 m from it; natural ground if > 5 m.
- **Graphic height** (L3227-3249, p.72) replaces the zone written rule; may differ BCP (HBCP) / BCS
  (HBCS); in BCP it applies over the BCP depth.
- **Default if no graphic height and no written rule** (L3250-3265, p.72) — applies to neither site,
  given for completeness. Hf as a function of the width of the facing street:
  ≤ 9 m → 7 m; 9.01-11 → 10 m; 11.01-13 → 13 m; 13.01-16 → 16 m; 16.01-19 → 19 m; 19.01-22 → 22 m;
  ≥ 22 → 25 m (capped by the BCS height).
- Offices/industry under a height plan: +3 m Hf without extra level (L3276-3281).
- **Levels** (L3285-3309, p.73): each level with floor area ≥ **2.75 m** floor-to-floor; 3 m max
  "privileged" and Hf may then be exceeded without adding a level → **number of levels =
  floor(Hf / 2.75)**. Ground-floor slab between the low reference point and +1.20 m.
  Basement levels mainly for garages/cellars/technical rooms (L3297).
- **VETC types** (L3354-3389):
  - VETC haut: attic up to **5 m** high, or 2 slopes of 40% on a 1.50 m knee wall.
  - VETC intermédiaire: attic up to **4 m** (**4.40 m** with green roof), or 2 slopes of 40% on a 1 m
    knee wall.
  - VETC bas: 1.50 m, or 2 slopes of 40% from the façade top.
- **Attic rules** (L3427-3465, p.77-78): attic set back **≥ 2.50 m** from the façade facing the limite de
  référence (the recul zone may hold acrotères/architectural devices). Under a height plan another
  recul or a recul from another façade may be accepted (L3432-3441). **Attic footprint ≤ 60% of the
  level below** (assessed over the whole project). Sun shades allowed up to 1.10 m beyond. If the last
  ordinary level is itself partial, last level + attic ≤ **160%** of the level below, split freely
  (L3461-3464). VETC contains **one habitable level only** (+ mezzanine) (L3424).
- **Rooftop equipment** (L3394-3423, p.76): **inside the VETC envelope must be: acrotères, ALL technical
  rooms and installations (incl. safety: lift overruns, stair exits), renewable energy systems (except
  wind), rainwater tanks and HEAT PUMPS** → HVAC/condensers/PAC cannot exceed the VETC max height.
  Allowed above the VETC: chimney stacks, wind turbines, devices strictly needed for green roofs
  (rainwater storage, composters, tool sheds...), public-interest installations.
  Zone chapters add: technical equipment in the VETC (cooling, heating, roof access) integrated
  qualitatively (UCe3 L8414-8418; URm1 L15164-15168); façade equipment (cooling, heating, blinds,
  downpipes) integrated without/with reduced emergence (UCe3 L8460-8465; URm1 L15202-15207).
  Guardrails: qualitative and integrated (UCe3 L8431; URm1 L15181). No numeric setback for equipment is
  given (beyond the attic 2.50 m recul and the VETC envelope) → ambiguous whether HVAC may sit in the
  2.50 m attic-recul strip (text only mentions acrotères and architectural devices there, L3430).
- Flat roofs > 10 m² must be green, PV, or accessible terrace (UCe3 L8357-8366; URm1 L14952-14961).

## 2. UCe3a (Site B)

### 2.1 Implantation / voies (L7673-7748, p.173-174) — applies to 1st-rank buildings only
- **On the limite de référence** (alignment) or on the marge de recul line (none here) (L7678).
  Local set-backs of the façade for architectural composition allowed (L7680-7683).
- Alternatives (L7691-7748): urban sequence, PIP (L7709 — relevant: site in PIP A2), neighbour
  contiguity, irregular/corner plots, plot served on 2 opposite sides (L7733), existing buildings.
- BCP depth = **20 m** from the street (L7639-7640). Graphic height 16 m covers exactly this band [OD].
- What is allowed beyond (BCS, ≈ 820 m² here): new buildings of any destination, with housing/office
  CES ≤ 50% of the BCS area (§2.4), height 7 m [OD]. Zone objective: favour non-housing/non-office uses
  at the back and vegetation (L7497-7501, L8309-8311); a BCS project must allow a future street-front
  building in the BCP (L8323-8325). BCS change of destination to housing: CES ≤ 80% (L7650-7658).

### 2.2 Limites séparatives (L7750-7835, p.174-176)
- **BCP: on both lateral limits (mandatory continuous front)** (L7754). Alternative d: lean against a
  neighbour thinner than the BCP (L7801-7805); f: retreat if an easement prevents it (L7814).
- **BCS (UCe3a/b): on the limit OR in retreat**; on-limit privileged if the neighbour building is on
  the limit (L7758-7762). Retreat:
  - façade length > 15 m: **R ≥ Hf − 4 m, min 4 m** (L7764-7766);
  - façade length ≤ 15 m: **R ≥ Hf/2, min 4 m** (L7772-7774).
  With Hf = 7 m both give **4 m**.
- No lateral/fond distinction in the BCS rule. No URi neighbour → the 3.50 m gabarit (L8015-8031) does
  not apply [OD: neighbouring zones are UCe3a/URm1].

### 2.3 Several buildings on the same plot (L7837-7859, p.176)
- Housing/office, non-contiguous, excluding césures/fractionnements:
  - both façades > 15 m long: **D ≥ Hf(max) − 4 m, min 4 m**;
  - one façade ≤ 15 m or no vis-à-vis: **D ≥ Hf(max)/2, min 4 m**.
  Ex.: 16 m front building vs 7 m rear building → D ≥ 12 m (long façades) or ≥ 8 m.
- Other destinations: D ≥ 4 m. Annexes / public facilities: free.

### 2.4 Emprise au sol (L7890-7963, p.177-178)
- **BCP: not regulated** (L7898-7899).
- **BCS (UCe3a): CES ≤ 50% of the BCS area for housing and office** (L7902-7906); other destinations not
  regulated. → Site B: ≤ ≈ 410 m² of housing footprint in the ≈ 820 m² BCS.
- Graphic CES would replace (L7943-7947): none on the plot [OD `pludetail.ces` null].

### 2.5 Heights (L7974-8133, p.179-182)
- Hf max = graphic (L7984-7988): **16 m in BCP, 7 m in BCS** [OD].
  → BCP: floor(16/2.75) = **5 levels (R+4)**; BCS: floor(7/2.75) = **2 levels (R+1)**.
- Height modulation required if BCP façade on one street ≥ 30 m (+1 level on part compensated by −1
  level elsewhere) (L7989-7996) — not relevant (20 m frontage).
- **Ground floor ≥ 3.50 m high over ≥ 7 m depth** for buildings on the limite de référence that have
  Hf ≥ 16 m, or non-housing use, or a commercial linear (L7997-8005) → applies to the 16 m street
  building (e.g. 3.50 + 4 × 3.00 = 15.50 ≤ 16 m).
- **VETC: within the VETC intermédiaire** (L8049-8051) → attic ≤ **4 m** (4.40 m with green roof),
  set back ≥ 2.50 m from the street façade, ≤ 60% of the level below; or pitched roof 40% on 1 m knee
  wall. One-level buildings: VETC bas only (L8052-8053). "Intermédiaire" privileged, "bas" admitted
  (L8408-8413).
  → Max total height ≈ 16 + 4 (4.4) = **20 (20.4) m** street side; 7 + 4 = **11 m** at the back.
- Alternatives (L8069-8133): modulate ±1 level to match neighbours; with a height plan, contiguous
  neighbour 1 level lower/higher → **must** be minored/majored by one level (L8081-8092, "est minorée /
  majorée"); PIP adaptation (L8093-8097); **energy/environmental exemplarity: + up to 20% of Hf, max one
  extra level** (L8124-8129) → 16 m → 19.2 m (+1 level).

### 2.6 Espaces libres / pleine terre (L8143-8283, p.183-185)
- **CPT ≥ 15%** (UCe3a/b) (L8196-8197) → ≥ **183 m²** on 1220 m² (2/3 in one piece, ≥ 4 m wide).
- Pleine terre fully planted (no gravel/stabilised paths) (L8213-8216); **1 tall tree per full 50 m² of
  required pleine terre** (L8220-8221) → 3 trees.
- Slab areas not private: mostly vegetated (L8225-8228). Surface parking: 1 tree / 4 places (≤ 1500 m²)
  (L8242-8246). Space between street and 1st-rank building: quality treatment; ramps discreet (L8279-8283).
- Earthworks outside footprint ≤ 1 m if slope < 15% (L8372-8380).

### 2.7 Aspect constraints with geometric effect (L8295-8666, p.186-193)
- Double-orientation dwellings and natural ventilation privileged (L8346-8348).
- Vertical openings dominant in street fronts (L8450-8454); limit blind gable walls (L8457-8459).
- **Projections over the public domain: only above 4.30 m; habitable volumes in overhang prohibited
  (except punctual); balconies "in moderate proportions"; max overhang 0.60 m if street width ≤ 12 m,
  0.80 m if > 12 m**; corner pan coupé: widest street (L8466-8501). Width of Rue Étienne Richerand not
  found (OSM has no width tag) → assume ≤ 12 m → 0.60 m (to be checked).
- **Underground car-park access integrated in the building volume, aligned with the façade** unless
  technically impossible (L8525-8526). Halls preferably through-going (L8521-8523).
- Street fences: railing on ≤ 1 m low wall, total ≤ 2 m; side fences ≤ 2 m; 15 cm fauna gap every
  15 m (L8572-8621). Network connections (electrical/gas substations) integrated in the building
  (L8629-8632). Waste storage preferably inside the building (L8662-8666).

## 3. URm1 (Site C)

### 3.1 Implantation / voies (L14256-14348, p.317-318) — 1st-rank only
- **On the limite de référence or set back ≤ 5 m (Rl ≤ 5 m)** (L14262-14266); choice justified by
  ground-floor use, urban sequence or street nuisance (L14267-14275).
- Alternatives (L14283-14348) incl. **corner plots** (e, L14320-14327) and bike/waste structures (i).
- BCP depth **20 m** from each limite de référence (L14196). Here BCP ≈ 795 m², BCS ≈ 76 m² (SW corner,
  > 20 m from both streets).
- "Morphologie en peigne" needs ≥ 60 m frontage on one street (L14218-14223) → not applicable.
- BCS change of destination to housing: CES ≤ 70% (L14199-14205).

### 3.2 Limites séparatives (L14354-14483, p.319-321)
- **BCP, lateral limits** (L14358-14368): frontage ≤ 18 m → retreat from at least one lateral limit;
  **frontage > 18 m → retreat from both lateral limits.** **R ≥ Hf/3, min 4 m, max required 12 m.**
  Site C: frontage 28.7 m (Marguerite) and 32.1 m (Bonnet) are each > 18 m (frontage counted per street,
  L2831-2832) → retreat from **W and S limits** (both lateral, corner rule L2928). For Hf 19 m:
  R ≥ 6.33 m; Hf 16 m: R ≥ 5.33 m; Hf 13 m: R ≥ 4.33 m.
- **BCP, fond de terrain** (L14369-14376): R ≥ Hf/2, min 4, max 12; buildings with Hf ≤ 3.50 m may sit
  on it. (Corner plot: no fond de terrain.)
- **Leaning on a neighbour** (L14377-14393): on a lateral limit allowed against an existing neighbour
  building with Hf ≥ 9 m built on the limit: within its thickness, or if deeper, gabarit = neighbour
  thickness (≥ 10 m) + 45° line; in the 45° triangle only **parts needed for underground car-park ramps**
  are allowed (L14391-14393).
- **BCS** (L14424-14433): retreat **R ≥ Hf/2, min 4 m, max 12 m**; on the limit only for Hf ≤ 3.50 m,
  over a length ≤ 1/3 of the total length of separative limits. Alternative d (L14467-14472): on the
  limit higher than 3.50 m if inside the neighbour's héberge.
- No URi neighbour → the 3.50 m gabarit (L14637-14653) does not apply [OD: USP, URc2, UEi1 around].

### 3.3 Several buildings (L14494-14511, p.322)
- **D ≥ Hf(max) − 4 m, min 12 m** if both façades > 15 m; **D ≥ Hf(max)/2, min 8 m** if one façade
  ≤ 15 m or no vis-à-vis; **never more than 20 m required**. Annexes and public facilities: free.
- **Désaccolement** (L14546-14559): a building (or 2 contiguous ones) **cannot straddle BCP and BCS**
  (exceptions: retail/industrial ground floors, public facilities). A césure cannot be used between BCP
  and BCS (L15069-15071).

### 3.4 Emprise au sol (L14543-14581, p.323)
- **Not regulated** (L14545); graphic CES would replace — none [OD]. Effective limit comes from retreats,
  CPT 25% and désaccolement.

### 3.5 Heights (L14592-14732, p.323-326)
- URm1 (plain): **Hf = graphic height in BCP and BCS** (table L14605-14612; for reference URm1a 22/16,
  URm1b 19/13, URm1c 16/13, URm1d 13/10 m BCP/BCS). Site C [OD]: **19 m** (Bonnet BCP),
  **16 m** (Marguerite BCP beyond 20 m from Bonnet), **13 m** (BCS).
  → levels: 19 m → **6 (R+5)**; 16 m → **5 (R+4)**; 13 m → **4 (R+3)**.
- **Ground floor ≥ 3.50 m over ≥ 7 m depth** if on the limite de référence and Hf ≥ 16 m (or non-housing
  / commercial linear) (L14617-14625). Ex.: 3.50 + 5 × 2.90 = 18.0 ≤ 19 m.
- **VETC within VETC haut** (L14655-14660): attic ≤ **5 m**, recul ≥ 2.50 m from the façades facing the
  limites de référence (2 street façades here — for a corner the text says "la façade faisant face à
  la limite de référence"; applying it to both streets is the safe reading), footprint ≤ 60%; or 40%
  slopes on a 1.50 m knee wall. "Haut" privileged, "bas"/"intermédiaire" admitted (L15158-15163).
  One-level buildings: VETC bas. → total height ≈ 19 + 5 = **24 m** (Bonnet), 21 m (Marguerite part).
- Alternatives (L14665-14732): ±1 level to match neighbours ("peut être" in URm1, optional); corner /
  several streets adaptation (c, L14705-14712); **exemplarity +20% Hf, max one level** (L14723-14728)
  → 19 m → 22.8 m.

### 3.6 Espaces libres / pleine terre (L14739-14880, p.327-329)
- **CPT ≥ 25%** (L14796) → ≥ **218 m²** (2/3 in one piece, each part ≥ 4 m wide, not over the car park).
- 1 tall tree per full 50 m² of required pleine terre (L14819-14820) → 4 trees. Other open spaces:
  "significant vegetal composition" (L14822-14823); slabs mostly green (L14824-14827).
- Space between street and 1st-rank building: mainly vegetal; ramps discreet (L14876-14880).

### 3.7 Voids in the street volume, "15% de vide" (L15030-15156, p.333-336) — URm1-specific, geometric
- "Façade constructible" = Hf max × buildable frontage length (L15034-15038).
- **≥ 15% void of the façade constructible along the street** (BCP / 1st rank), by césures,
  fractionnements (créneau, porche, partial recul) or a height reduction of ≥ 1 level, or by larger
  retreats (L15049-15060). **Corner: the 15% may be distributed freely over both street façades**
  (L15066-15068). Building façade > 40 m → a césure is mandatory (L15063-15065).
  Alternatives (L15073-15079): continuity prescription, continuous street context, frontage < 18 m.
- Césure width ≥ Hf/3 (of the lower side), ≥ 4 m; no car ramp inside except impossibility; no
  balcony/footbridge at ground and 1st level (L15082-15104). Créneau: ≥ 1 level high, width ≥ H/3,
  ≥ 4 m. Porche: ≥ 2 levels high, width ≥ H/3, ≥ 4 m. Partial recul: full height, ≥ 5 m deep, ≥ 4 m
  wide. Balconies/footbridges in voids ≤ 5 m deep (L15105-15151). Definitions L3823-3856.
- Site C (interpretation): compute the façade constructible as Σ(Hf_max,i × buildable length_i) over
  both street façades (Bonnet ≈ 32 m − 6.3 m S retreat at 19 m; Marguerite ≈ 28.7 m − 5.3 m W retreat at
  16/19 m) and leave ≥ 15% of that area void (e.g. one créneau/attic-level drop or a ≥ 6.3 m césure).

### 3.8 Aspect constraints (L14890-15389, p.330-340)
- Same projection rule as UCe3: over public domain only > 4.30 m, overhang **0.60 m (street ≤ 12 m) /
  0.80 m (> 12 m)**, corner pan coupé → widest street (L15208-15237). Rue Bonnet 7.7 m carriageway
  today (OSM), reserved widening to 17 m [OD] → 0.60 m today (width definition is ambiguous: PLU
  "largeur des voies" = carriageway only, L3971).
- Underground parking access integrated in the building volume, aligned with the façade
  (L15270-15271); halls through-going (L15266-15267). Double orientation privileged (L14941-14943).
- Limit blind gables, especially near street corners (L15199-15201).
- Fences / networks / waste: as UCe3 (L15312-15398).

## 4. Parking (Partie I §5.2, L4117-4631, p.95-104; zone §5.2)

### Car norms, housing (table L4274-4318, p.98)
| Sector | Free-market housing | Social housing (incl. BRS) |
|---|---|---|
| **Aa** (Site B) | 1 place / **690 m² SDP**, min **0.1 place/dwelling** | 0.1 / dwelling |
| Ab | 1 / 230 m², min 0.3 / dwelling | 0.3 |
| **B** (Site C) | 1 place / **135 m² SDP**, min **0.6 place/dwelling** | **0.4 / dwelling** |
| C | 1 / 108 m², min 0.7 | 0.5 |
| C bis | 1 / 74 m², min 0.88 | 0.5 |
| Da / Dab, Db / Dc | 1/55, 1/60, 1/55 m², min 1 | 0.5 (Da-Db), 0.6 (Dc) |
| E | 1 / 45 m², min 1.3 + 1 visitor / 10 dwellings | 0.8 + 1 visitor / 10 |
(column alignment of the pdftotext table re-read manually; the "visitor" note belongs to E.)
- Housing: both SDP and per-dwelling norms apply, **the higher result wins** (L4165-4171).
- **Never more than 2 places/dwelling can be required** (L4267-4268). No maximum for housing (maxima
  exist only for offices, L4343-4359).
- Rounding: total rounded half-up; < 0.50 → 0 (L4217-4223). **In sectors Aa, Ab, B, C: if the total is
  ≤ 3 places, none is required** (L4225-4229).
- Site B examples: 2000 m² SDP / 25 dwellings → max(2000/690 = 2.9, 25 × 0.1 = 2.5) = 2.9 → 3 → **0
  required**. Site C: 2500 m² / 35 dwellings → max(18.5, 21) = **21 places**.
- Terrain on several sectors → least demanding applies (L4135-4138).
- Places: if #places ≤ #dwellings, **each place has independent access**; beyond, tandem places allowed
  (L4535-4538). Motorbikes may take part of the car places, ≤ 3 m² / 1000 m² SDP (L4548-4551).
  Off-site in a nearby car park concession allowed (L4552-4564).
- **Underground obligation**:
  - UCe3 (Site B): in sectors Aa, Ab, B, C, Cbis, housing places **in basement** (L8701-8702);
    surface boxes forbidden (L8730-8731); exceptions: PMR places, deliveries, technical risk, steep
    slope, silo (L8733-8753).
  - URm1 (Site C): in sectors Aa-Cbis, **basement if SDP ≥ 1.5 × plot area** (L15420-15423) → Site C
    1.5 × 871 = **1306 m² SDP** threshold; surface boxes forbidden (L15438-15439); same exceptions
    (L15450-15470).
- **Ramp / access**: number of accesses limited to the strict minimum; on the street with the least
  traffic risk (L4064-4077); **the first 5 m of the internal driveway from the access: slope ≤ 5%**
  (L4078-4080). Ramp integrated in the building volume, aligned with the façade (UCe3 L8525, URm1
  L15270); not inside a URm1 césure (L15098-15100); allowed in the 45° adossement triangle (L14391).
  **Ramp width, ramp slope, parking-space dimensions and aisle widths are NOT given by the PLU-H**
  ("conçues ... pour garantir leur fonctionnement et leur accessibilité", L4532-4534) → use NF P 91-120
  as external reference (not from the PLU).
- New internal roads (not needed here): 4.50 m two-way / 3 m one-way, except ≤ 2 buildings & 4 dwellings
  (L3997-4003); dead ends > 60 m need turning (L4017-4019).

### Bikes (L4483-4528, p.102)
- Housing (from 2 dwellings): **3 m² per 60 m² SDP** (excluding circulation), with min **1 space per
  dwelling ≤ 2 rooms and 2 spaces per dwelling ≥ 3 rooms**. **Halved** if at ground floor, step-free,
  clear height ≥ 3 m and two-tier racks (L4522-4524). Example 2500 m² → 125 m² (62.5 m² halved).
- Built per CCH R113-11 and arrêté 13/07/2016 mod. 30/06/2022 (L4570-4572).

## 5. Mixité sociale and dwelling sizes [OD tables, Partie I L1516-1600]
- SMS: % of the **SDP of the housing programme** above a threshold (L1517-1526).
- **Site B, SMS 69383_1 (Lyon 3e)** [OD `plusmsreg`]:
  - from 4 dwellings created: 25% PLUS-PLAI-PLS (probably the row for creation in existing buildings —
    ambiguous, the table has no "type of operation" column);
  - 800-1500 m² SDP: **30% PLUS-PLAI**;
  - > 1500 up to 5000 m² SDP: **35% PLUS-PLAI-PLS, of which ≥ 30% PLAI and ≤ 20% PLS**;
  - > 5000 m²: 45% (35% PLUS-PLAI + 10% PLS-PLI-BRS).
- **Site C, SMS 69266_4 (Villeurbanne)** [OD]: < 1000 m² SDP: none; 1000-2000 m²: **30% PSLA-BRS or
  PLUS-PLAI-PLS**; 2000-5000 m²: **35% PLUS-PLAI-PLS**; 5000-15000: 40% (30% PLUS-PLAI-PLS + 10% PSLA-BRS);
  > 15000: 49%.
- **STML** (minimum dwelling size, L1562-1600):
  - Site B, STML 69383_1: applies only to operations on **existing** housing buildings (2-9 dwellings:
    70% T2+; > 9: 80% T3+) → **not applicable to a new building**.
  - Site C, STML **69266_2**: **new construction or change of destination > 1000 m² SDP → 20% of
    dwellings T4 or larger**; STML 69266_3: existing buildings only (80% T2+) → n/a.
- SRU carence (Duflot 30% PLUS-PLAI for > 12 dwellings or > 800 m²) only in communes under arrêté de
  carence (L1554-1560) — Lyon and Villeurbanne status not checked.

## 6. Networks, stormwater, misc.
- Stormwater (L4859-4868, p.109): managed on the plot (infiltration/reuse); **no overflow to the public
  network**; in "périmètre de production tertiaire" (both sites [OD]) storage **≥ 45 mm (45 l/m² of
  developed surface), emptying < 72 h** (L2309-2321). Public network only as exception (L4907-4929).
- Network substations (electricity, gas, telecom) integrated in the building (UCe3 L8629; URm1 L15365+).
- Waste collection door to door if street allows; waste room preferably in the building (L4931+, L8662).

## 7. Open points / ambiguities
1. **PIP A2 "Paul Bert / Lacassagne" rules (Site B)** — Partie III Lyon 3e not available.
2. Partie III legend of reserved site n°17 (Site C): "17" read as target width of Rue Bonnet; affects
   only a ≈ 7 m² NE corner triangle.
3. Street widths for the 0.60/0.80 m projection rule: not in the data (Rue Bonnet 7.7 m carriageway
   per OSM; Richerand and Marguerite unknown).
4. Attic recul on a corner plot (both street façades or one?) — L3429 speaks of "la façade" facing the
   limite de référence; HVAC location within the 2.50 m attic-recul strip not explicit (L3430).
5. Whether "Impasse de l'Ordre" (east of Site B) is a limite de référence: pedestrian in OSM → no.
6. Ramp/space dimensions: not regulated by the PLU-H.
7. SMS 69383_1 row "à partir de 4 logements créés" — which operations it targets is not stated in the
   OD table.
8. The txt is "Modification n°4 (2024)"; the WFS layers are the currently opposable ones (last updates
   ≤ 2023-11) — consistent but not cross-checked against a newer modification.
