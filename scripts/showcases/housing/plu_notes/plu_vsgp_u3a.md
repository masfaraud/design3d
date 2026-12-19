# PLUi Vallée Sud Grand Paris — rules for a U3a plot in Bourg-la-Reine (U3aE2T3H19A1)

Source: `plu_dl/vsgp_reglement.txt` (pdftotext of "5.1 Règlement pièce écrite", PLUi approved 11/12/2024,
modification simplifiée n°1 approved 10/12/2025). References: **article**, **p.** = printed page number of the
regulation (footer), **L** = line number in the txt.

Plot assumed: 888 m², ~37 m (street, Rue de Fontenay, NW) x 24 m deep; 2 lateral limits + 1 rear limit, all on
pavillon plots.

## 0. How the zone code works

- Zones U1..U7 use "tableaux d'indices" read from the "plan des indices" (§1.6, p.8, L224-237):
  - **A** = implantation par rapport aux voies et emprises publiques (art. 4.4.2.1.1)
  - **E** = emprise au sol (art. 4.4.2.4.1)
  - **H** = hauteur (art. 4.4.2.5.1)
  - **T** = pleine terre / espaces perméables (art. 4.4.3.1.1)
- The **sub-sector letter "a"** (U3**a**) selects the rules for limites séparatives (art. 4.4.2.2.2) and distance
  between buildings (art. 4.4.2.3.2). Bourg-la-Reine only has U3a (table p.224, L10847).
- Reading order (§1.7 p.11-12): lexique (part 2) -> dispositions générales 3.3 -> aspect extérieur of the commune
  3.5.3 (Bourg-la-Reine) -> zone U3 -> indices. **Art. 3.5 prevails over the zone rules in case of contradiction**
  (p.75, L3041-3043).

| Code | Meaning | Value | Ref |
|------|---------|-------|-----|
| A1 | street setback | recul >= **2 m** from the "limite de voie", except continuity with a neighbouring building | 4.4.2.1.1, p.227, L11078 |
| E2 | max footprint | **50 %** of plot area -> **444 m²** | 4.4.2.4.1, p.242, L11827 |
| H19 | max height | **11 m** à l'égout du toit ou à l'acrotère; **13 m** au faîtage | 4.4.2.5.1, p.247, L12191 |
| T3 | pleine terre | **35 %** of plot area in espace vert de pleine terre -> **310.8 m²** | 4.4.3.1.1, p.252, L12474 |

## 1. Implantation par rapport aux voies (A1)

- **Recul >= 2 m** from the street line, "sauf en cas de continuité avec un bâti limitrophe" (p.227, L11078).
  No maximum setback, no imposed construction band.
- Neighbour alignment exception: if neighbouring constructions (on the plot or contiguous) have a smaller setback,
  the new building may copy it, all or in part (4.4.2.1.3, p.231, L11317). Not for annexes.
- Recul is measured horizontally, perpendicular to the alignment, at every point of the façade (lexique RECUL,
  p.35, L1177).
- **In the marge de recul** (0-2 m): no construction generating emprise au sol (4.4.2.1.3, p.230, L11254).
  Allowed (lexique RECUL, L1177-1192): stairs, ramps, modénatures, roof overhangs, **underground construction**
  (basement may extend under the setback), saillies within limits.
- **Saillies (balconies, bow-windows) over the setback**: min **2.5 m** above the street level, max depth
  **1.50 m** from the façade plane (4.4.2.1.2, p.230, L11248). Over the public domain: rules of the road owner.
  Balconies not supported by posts are excluded from emprise au sol (lexique, p.24, L926).
- **Setback landscaping**: if built in recul, the setback area must be "majoritairement" pleine terre or CBS
  equivalent (4.4.2.1.3, p.230, L11271), and >= **50 %** of the setback area (excluding existing buildings) in
  pleine terre or CBS equivalent (4.4.3.1.1, p.252, L12455). For a 37 m x 2 m strip = 74 m² -> >= 37 m² green.
  Note: the vehicle ramp and paths in the setback do not count as pleine terre.
- Corner plots / pans coupés (not applicable here, single street): pan coupé segment 3 m in Bourg-la-Reine
  (5 m only in Sceaux, Malakoff, Châtillon, Clamart) (p.230-231, L11278).

## 2. Limites séparatives (U3a, art. 4.4.2.2.2, p.232-233, L11371-11392)

General (4.4.2.2.1, L11367): **no baies on façades built on a limite séparative**; jours de souffrance allowed
(lexique: openings > 1.90 m above floor in upper storeys, > 2.60 m at RDC, light only).

**Lateral limits:**
- Within a **band of 30 m from the alignment**: building may be **on one or both lateral limits, or in retrait**.
  The 24 m deep plot lies entirely in this band.
- Beyond 30 m: on the limit only to mask the neighbour's gable, otherwise retrait (not relevant here).

**Rear limit (fond de terrain):** **retrait mandatory**.

**Retrait values (lateral when not on the limit, and rear) — fixed, not H-dependent:**
- façade or part of façade **with baies: >= 8 m**
- façade or part **without baies: >= 3 m**
- **Bourg-la-Reine: if the façade has balconies, the retrait is reduced by the balcony depth** (L11385, L11392).
  Retrait is measured perpendicular at every point "saillies comprises" (lexique RETRAIT, p.35, L1194) excluding
  modénatures, roof overhangs, basements, elements < 60 cm above TN. Reading: with 1.5 m balconies, the balcony
  edge may be at 6.5 m and the façade wall at 8 m (ambiguous whether the wall itself may move to 8 - d; the
  conservative reading is wall >= 8 m, balcony may project into it).
- No H/2-type formula in U3a.

**Transition with a U1/U1p zone (4.4.2.2.10, p.237, L11620) — applies only if the limit is also a zone boundary
with U1/U1p (check the zoning of the neighbour plots; pavillons are often U1):** Bourg-la-Reine gabarit measured
from that limit: (1) planted retrait >= the lateral retrait rule of the zone (3 m or 8 m), then (2) height <= max
height of the adjacent U1/U1p zone over a 3 m band, then (3) a **45° plane** up to the U3a max height. U1 max height
in Bourg-la-Reine depends on its own H index (not extracted). **UNKNOWN here: neighbours' zone.**

Other: small annexes free (3 m if a baie faces the limit); swimming pools >= 4 m (L11583+).

Practical envelope (rectangle 37 x 24): front at 2 m, rear façade with windows at >= 8 m from rear limit ->
building depth <= 24 - 2 - 8 = **14 m** (more with balconies counted per the Bourg-la-Reine reduction). Width:
37 m if both gables are blind on the lateral limits; 37 - 2x3 = 31 m with blind side façades in retrait; 21 m if
side façades have windows.

## 3. Several buildings on the same plot (U3a hors Clamart, art. 4.4.2.3.2, p.239, L11698)

H = façade height of the highest building facing:
- one of the façades has baies: **L >= H, min 8 m**
- no baies: **L >= H/2, min 4 m**
- annex / building: 1 m; measured perpendicular at all points of the façades (4.4.2.3.1, L11692).
- Contiguous buildings allowed.

## 4. Emprise au sol (E2)

- **<= 50 % of plot -> 444 m²** (p.242, L11827).
- Definition (lexique EMPRISE AU SOL, p.24, L926): vertical projection of the building volume "tous débords et
  surplombs inclus", annexes included. **Excluded**: modénatures/marquises, balconies and roof overhangs not
  supported by posts, PMR ramps, bin enclosures, and **basements, terraces, stairs and infrastructure not rising more
  than 0.60 m above the terrain naturel** -> an underground car park (slab <= 0.60 m above TN) does not count.
- But underground parking destroys **pleine terre** (see §6), so basement area <= 888 - 310.8 = **577 m²** max
  (and less in practice: ramp, paths).

## 5. Hauteur (H19) and top floor

**Values:** **11 m à l'égout du toit ou à l'acrotère; 13 m au faîtage** (p.247, L12191). No R+n stated in H19
(compare H6: 9/13 m => R+2+C). No street-width (prospect) rule in H19.

**How measured (lexique, p.27-33, L1030-1105):**
- From the **terrain avant travaux and après travaux**, the most restrictive (larger height) is retained;
  "hauteur de façade" measured at the façade plane up to égout or top of acrotère (L1096).
- Highest point = faîtage, or top of acrotère "dans le cas de toitures-terrasses ou de terrasses en attique".
- **Green flat roof**: height measured at the **top slab of the last level**, excluding insulation, vegetation
  build-up and acrotère (L1050) — gains ~0.6-1.2 m.
- At ramps/stairs to basement, the semi-buried part is ignored.
- Slope > 8 %: façade cut into sections <= 15 m, height measured at mid-section (p.31).
- Bonuses: **timber frame +0.20 m per level** (4.4.2.5.2, p.251, L12416); RDC commerce with >= 3.8 m slab-to-slab
  -> +1 m (4.4.2.5.1, L11949).

**Top floor / "demi-étage":**
- Bourg-la-Reine (3.5.3, p.90-101) has **no attique-specific rule** (no setback, no area cap). Lexique ATTIQUE
  (p.16, L505) only defines it as the last level(s) set back from at least one façade.
- **Roofs** (3.5.3.4.1, p.95, L4100): pitched roofs **<= 40°**; Mansart allowed, brisis **<= 70°**, brisis not in
  front of the façade plane. Dormers (lucarnes) set back from the façade plane (3.5.3.4.3, L4163). Flat roofs
  allowed (no ban).
- **Ambiguity for a flat-roof attique**: H19 gives 11 m "à l'égout ou à l'acrotère" and 13 m "au faîtage". Two
  readings: (a) strict — every acrotère (incl. the attique's) <= 11 m, so the 13 m only serves pitched/Mansart
  roofs => "demi-étage" = combles under a <= 40° roof or a Mansart, ridge <= 13 m; (b) permissive (common
  practice) — main façade acrotère <= 11 m, set-back attique top <= 13 m. Recommend (a) as the safe default,
  (b) as a flagged variant; reading (b) would require an instructor's confirmation.
- Typical fit: R+2 + combles/Mansart (floor-to-floor ~3.0 m, égout ~9.5-11 m, ridge 13 m); R+3 only if floor-to-
  floor ~2.75 m and green roof measurement trick (top slab <= 11 m).

**Rooftop technical equipment (HVAC, lift overrun, stair exits, guardrails, PV):**
- Lexique HAUTEUR (L1044): **installations techniques and garde-corps à claire-voie are excluded from the height
  "dans une limite fixée dans le chapitre 3.5"**, and provided they are not visible from the public space.
  Lexique INSTALLATION TECHNIQUE (L1118) lists climatiseurs, PAC, antennas, **édicules d'ascenseur**.
- Bourg-la-Reine 3.5.3.4.4 (p.97, L4181): superstructures on terraces (chimneys, **lift and refrigeration
  machinery**, emergency exits, stairs, édicules) must be integrated in the architectural composition and are
  allowed if set back **>= 3 m from the façades visible from the street** (or leaning against a taller building).
  **No numeric height allowance is given for Bourg-la-Reine** (gap: the lexique refers to 3.5, which is silent ->
  instructor's appreciation; e.g. U3 H25 elsewhere allows 3 m for stair/lift édicules — not applicable here).
  With combles: lift and refrigeration machinery must be inside the roof volume.
- 3.5.3.2.4 (p.93, L3991): **AC/heat-pump units forbidden on façades visible from the public domain**; integration
  in the building or landscaped integration on the terrace expected.
- **Underground car park exhaust must vent at roof level** unless technically impossible (L4181+).
- 3.3.7 (p.58, L2314): if flat roofs total **> 250 m², >= 50 % of the roof must be vegetated and/or renewable
  energy** (PV). 3.5.3.4.5: vegetation of non-accessible terraces strongly encouraged.
- Solar panels (3.5.3.6.1, p.100): integrated, follow roof slope, aligned with façade bays, no glare.

## 6. Espaces libres, pleine terre, plantations

- **T3: >= 35 % pleine terre = 310.8 m²** (p.252, L12474). No CBS component in T3.
- Pleine terre definition (lexique p.25, L967): unbuilt **above and below ground**, free infiltration; excludes
  terraces, pools, **circulation, parking, ramps to basement**. Unsupported balconies/overhangs above do not
  disqualify it.
- CBS weights (lexique p.17, L542): pleine terre 1; vegetated substrate >= 80 cm: 0.7; >= 40 cm: 0.5 (only used
  where a CBS share is allowed: setback 50 % rule).
- Setback: >= 50 % pleine terre/CBS (see §1). Exterior parking spaces must be permeable (L12455+).
- Plantations (4.4.3.2, p.253-254, L12562): all pleine terre planted; if pleine terre >= 200 m²: **1 large tree
  (>= 15 m at maturity, >= 2 m at planting) per complete 100 m²** -> 310.8 m² => **3 large trees**; each medium or
  large tree needs a **2 m radius of pleine terre around the trunk**.
- Outdoor car parks: 1 medium/large tree per 4 spaces (3.3.5.2, p.50, L1856).

## 7. Stationnement

**Cars (3.3.5.1, table p.47-48, L1620-1720):** Bourg-la-Reine, logement:
- inside the 500 m station perimeter: **1 place min / logement**
- outside: **1 place min / logement** (same value)
- **social or intermediate housing: 0.5 place min / logement** (both columns).
- Code de l'urbanisme L151-35/36 (3.1.4, p.41-42, L1364): for state-funded social housing the PLU cannot require
  > 1 place/logement, and **> 0.5 within 500 m of a station**.
- **2-roues motorisés: 1 place per 10 logements**.
- **Places commandées** (tandem) allowed but **not counted** in Bourg-la-Reine (L1606).
- Rounding: up when first decimal >= 5 (L1612).
- Bourg-la-Reine is **not** in the lists requiring 50 % or 100 % of spaces underground/in a built volume
  (Antony, Bagneux... / Clamart, Montrouge, Sceaux, Le Plessis-Robinson) (L1535-1548). Surface parking possible,
  but it consumes non-pleine-terre area.
- Off-street, technically accessible and functional (L1525).
- **Dimensions**: no numbers in the PLU; refers to **NF P91-120** (private car parks) and NF P91-100 (public)
  (3.3.5.2, p.50, L1856+). (NF P91-120 typical: 2.30 x 5.00 m for a 90° space with 5.0-5.5 m aisle; PMR 3.30 m
  wide — from the norm, not from the PLU.)
- **Ramps** (3.3.5.2, p.50): no change of sidewalk level; **slope <= 5 % over the first 4 m from the alignment**
  (unless technically impossible); **max slope 18 %**. Ramp width: not specified (norm).
- **"800 m" perimeter: NOT FOUND in the written regulation.** Only the 500 m station perimeter is used. The 800 m
  prescription from Géoportail is not referenced in this text (possibly for office parking caps or another plan);
  it does not change the logement norm in Bourg-la-Reine.

**Bikes (3.3.5.3, p.51-55, L1883-1960):**
- **1 space per dwelling up to 2 main rooms; 2 spaces per dwelling of 3+ main rooms**; +**1 cargo/special-bike
  space per 10** standard spaces. Not applicable if < 2 dwellings.
- **1.5 m² per space** excluding circulation; double-stack racks allowed if ceiling >= 2.80 m (1.5 m² = 2 spaces).
- Closed, covered, lit, secure room(s) on the same plot, exclusive use.
- Location: **>= 1/3 at ground floor, <= 2/3 in the 1st basement** if reachable safely by lift or bike ramp.

## 8. Mixité sociale ("Secteur mixité sociale 30 800")

- Zone text (4.4.1.2, p.227, L11031) only says: in perimeters of plan **6.13** (art. L151-15 CU) "des dispositions
  particulières précisées sur ce document graphique s'appliquent". **The rule is on plan 6.13, not in this text.**
- No typology/minimum-size rule for Bourg-la-Reine (only Fontenay-aux-Roses recommendation 30 % T4+, Montrouge
  15 % T5).
- **Interpretation (unverified)**: "30 / 800" = at least **30 %** social housing (of dwellings or of SDP) for
  programmes from **800 m² of surface de plancher**. Must be checked on plan 6.13 legend. Practical impact: if SDP
  >= 800 m², 30 % social -> those units only need 0.5 parking place each.

## 9. Accès, voirie, aspect extérieur

- **Access** (3.3.6.1, p.56, L2155-2185): plot must be served by a road fit for fire/safety, **min width 2 m**.
  **One vehicle access per unit foncière**; extra accesses: 1 per complete 20 m of frontage beyond the first 20 m
  -> 37 m frontage => **1 access only**. On a route départementale: 1 per 30 m (check if Rue de Fontenay is an RD).
- Accesses designed to limit impact on the façade; closing in harmony with the façade (3.5.3.1, p.90, L3784).
- **Façades** (3.5.3.2): U3 façades treated as solid walls in which baies are composed; **<= 3 cladding materials
  and <= 3 colours** (railings, joinery not counted) (L3953); roller-shutter boxes inside, not protruding (L3974).
  The ">15 m façade must be sequenced" rule applies to U1 only, not U3 (L3822).
- **Balconies/loggias**: only geometry rules are the saillie limits (1.5 m depth, >= 2.5 m height over the
  setback) and the balcony reduction of side/rear retraits. No specific loggia rule in Bourg-la-Reine U3.
- **Clôtures** (3.5.3.5, p.97-100, L4206-4340): on street **<= 2.30 m** (pillars/gates <= 2.50 m), openwork, solid
  base <= 1.20 m, planted; on limites séparatives (U3) **<= 2.30 m**, with ground-level openings for small fauna.
- Waste room mandatory (3.3.6.3, L2300).
- **Stormwater** (3.3.6.2.3, p.56-58): zero-discharge preferred; the 10-year-rain zero-discharge objective applies
  to plots > 1000 m² (not this one); **buried retention tanks with pumps forbidden** (rainwater reuse tanks
  allowed); downpipes outside/embedded in façade.
- **Clay risk "fort"** (3.3.1, p.43, L1432): adapted construction (CCH L132-4, i.e. G2 geotechnical study,
  deep/rigid foundations), and **no discharge of current rains (10 mm/24 h)** to the network; excess limited to
  2 L/s/ha for a 10-year rain. Bourg-la-Reine is outside the old-quarries PPR (L1448).
- Acoustic classification of roads: **not in this text** (separate annex; affects façade insulation, not envelope).

## 10. Vues, dwelling sizes

- No separate "vues" rule: views are handled by the **baie-dependent setbacks** (8 m with baies / 3 m without,
  on limits: no baies, only jours de souffrance). Baie definition (lexique p.16, L512): fixed translucent frames,
  opaque doors, jours de souffrance and roof windows with sill > 1.90 m are **not** baies.
- **No minimum dwelling size and no typology mix** in Bourg-la-Reine.
- SDP definition (lexique p.36, L1242): includes the 10 % deduction for dwellings served by common indoor parts,
  excludes parking, technical rooms, cellars, < 1.80 m headroom.

## Open points / ambiguities

1. Zone of the neighbour plots (U1 or U3a?) -> triggers the U1 transition gabarit (§2).
2. Attique top: 11 m or 13 m (§5).
3. Height allowance for rooftop technical items in Bourg-la-Reine: none numeric; 3 m setback from street façades.
4. Plan 6.13 legend for "30 800" (§8); "800 m" perimeter meaning (§7).
5. Balcony reduction of retrait: whether it lets the wall or only the balcony come closer (§2).
6. Whether Rue de Fontenay is a route départementale (access rule) and possible opposite-alignment widening
   (emplacement réservé) that would move the alignment.
