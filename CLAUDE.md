# Wilsonville neighborhood sections

Splits every single-family home in Wilsonville, Oregon (5,873 homes) into 87 walkable
**sections** of roughly 45–90 homes, grouped into 13 neighborhoods. Volunteers get one
section each: a phone-friendly web map with a walk list, or a printed one-page PDF with a
QR code that opens that section on the web map.

- Live site (GitHub Pages, `main` branch, repo root): https://danportertr.github.io/wilsonville-sections/
- Repo: https://github.com/danportertr/wilsonville-sections
- Deep link to one section: append `#<ID>`, e.g. `…/wilsonville-sections/#VB-07`
- An older copy also lives as a Claude artifact (https://claude.ai/artifact/UKZWpZS538nkVMAp5P1M9q).
  QR codes no longer point there: the Claude app hijacks claude.ai links on phones and drops
  the `#section` part. GitHub Pages is now the source of truth.

## Ground rules (from the owner)

1. **Don't reshuffle sections casually.** Volunteers already have links and printed pages.
   The default build is *locked* (see below). Only run `--reassign` when asked, and say
   clearly that every section's houses and numbering will change.
2. Sections must be **contiguous**, with no detached patches people have to walk or drive to.
3. Prefer **whole city blocks**: don't split a block between two sections when avoidable.
4. Keep **both sides of a street** together where possible.
5. Size can vary (about 45–90) if that buys better shapes.
6. Drop **lone homes** not connected to a neighborhood (no other home within 250 ft).
   Small clusters are fine.
7. Wording: say "sections", not "turfs". Internal code still uses `turf` in variable names;
   that's fine, but anything user-facing says "section".

## Hand edits to sections

The owner sometimes moves homes between sections by hand. Do it by moving the home rows between
sections in `sections.json` (only each section's `homes` list matters; drop a section that ends up
empty, from `turfs` and from its neighborhood's list), then run the locked build, which redraws
everything else. Keep the other IDs as they are; gaps in numbering are fine.

- Dec 2, 2026: MC-05 dissolved (into MC-03, MC-04 and MC-07) and MC-03's Highland Cir/Ct homes
  moved to MC-01. MC-03 is 105 homes by the owner's choice. There is no MC-05 any more.
- Dec 2, 2026: AM-02 merged into AM-01, and the 73 numbered units there (apartments) were removed
  from the data in step 1. AM-01 is now 69 homes: Vale Ct / Greenway / Terrene plus a separate
  pocket of 12 on Ryber Rd about 900 ft east. There is no AM-02 any more.
- Dec 2, 2026: the old VB-37 is the Hazelwood neighborhood, not Villebois. It was renamed HW-01
  and is listed as its own neighborhood (`OWN_NBHD` in step 4, locked mode only; `--reassign`
  would fold it back into Villebois and renumber). Old `#VB-37` links and QR codes are redirected
  to HW-01 by `RENAMED` in `index.html`; add to that map if another section is ever renamed. Three lots there that aren't single-family homes were
  added to `EXCLUDE`.
- Dec 2, 2026: the 13 Vlahos Dr homes in MC-06 moved to MC-08, and 28915 SW Meadows Loop moved
  from MC-10 to MC-09.

## Layout

```
index.html          web map (hand-maintained; Leaflet 1.9.4 JS from cdnjs, its CSS inlined)
sections.json       GENERATED - section data the web map loads
streets.json        GENERATED - simplified street layer the web map draws
lots.json           GENERATED - property lines (lot outlines) per section, for the web map
water.json          GENERATED - Willamette River shape, for the web map
README.md           short public readme for the GitHub repo
data/raw/           county data snapshot (Nov 2026), input to the pipeline
pipeline/           build scripts (see below)
tools/              diagnostics for judging section quality
build/              GENERATED intermediates (pickles), gitignored
pdfs/               GENERATED PDFs, gitignored
```

GitHub Pages serves the repo root, so `index.html`, `sections.json`, `streets.json`,
`lots.json` and `water.json` must stay at the top level. Everything else in the repo is harmless to publish (it's all
public county data), but don't commit `build/` or `pdfs/`.

## Build

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python pipeline/build.py              # full build, LOCKED to current sections.json (~40 s)
python pipeline/build.py --from 5     # only redraw the web data and PDFs
python pipeline/build.py --reassign   # recompute ALL sections from scratch (reshuffles!)
```

Each step runs with `build/` as its working directory and reads and writes pickles there.

| step | file | does |
|---|---|---|
| 1 | `step1_load.py` | parse raw lots; clean addresses; drop isolated homes; project to EPSG:2913 (Oregon North, feet) |
| 2 | `step2_neighborhoods.py` | link homes within 260 ft unless a barrier lies between them; connected groups = neighborhoods |
| 3 | `step3_blocks.py` | polygonize all streets into city blocks; tag each home with its block |
| 4 | `step4_sections.py` | split each neighborhood into sections (or reuse existing ones when locked); draw section outlines |
| 5 | `step5_finalize.py` | assign map colors so neighbors differ; write `sections.json`, `streets.json`, `lots.json` and `water.json` (plus `build/lots.pkl` for the PDFs) |
| 6 | `step6_pdfs.py` | overview page plus one letter page per section (map, odd/even checklist, QR); zip |

`pipeline/fetch_data.py` re-downloads the raw data from Oregon Metro's public ArcGIS
services. **The full script hasn't been run yet**: it mirrors the browser queries used for the
original download. Check its printed counts before trusting it. The one part that has been run
is `python pipeline/fetch_data.py --lots-only`, which downloads only the lot outlines
(`data/raw/wilsonville_lots.json`, Dec 2, 2026; all 6,000 matched the Nov homes).

### Locked vs reassign

- **Locked (default):** step 4 reads the current `sections.json` and keeps every home in its
  current section with the same ID. Homes that appear in new data join the section of the
  nearest assigned home. Removed homes simply disappear. A section always stays in one
  neighborhood, even if step 2 would now group some of its homes elsewhere. Outlines, colors, web data and PDFs
  are all regenerated.
- **`--reassign`:** runs the full algorithm below. It is deterministic (same input, same
  output), but even a small data change can ripple through a whole neighborhood.

## How sections are made (step 4, reassign mode)

Per neighborhood, with k = round(homes / 67):

1. **Initial split:** street-run "units" (same street, gaps under 450 ft, max 14 homes)
   recursively bisected using the graph's Fiedler vector (spectral bisection).
2. **`capacitated`:** home-level k-medoids. Distance is shortest path over a 260 ft home
   graph, with min/max size enforced by `linear_sum_assignment`. This gives compact, roughly
   equal blobs.
3. **`assign_units`:** re-solve at the **block** level as a MILP (`scipy.optimize.milp`).
   Units are whole city blocks of up to 50 homes; oversized "blocks" (open loops) fall back to
   street runs. Cost is the sum of squared graph distances to the section's medoid (squared
   keeps shapes rounder). Sizes are bounded to about 45–90. A few medoid-update iterations.
4. **`fix_frag`:** any detached piece of a section moves to the neighboring section it touches
   most (within 260 ft, or 450 ft if nothing is closer), if size bounds allow.

Neighborhood **barriers**: Metro street TYPE 1110 (freeway), 1121–1122 (ramps), 1300, and
1400 (arterials), except internal Villebois loops (`VILLEBOIS DR`, `COSTA CIR`), plus the
Willamette River.

Approaches that were tried and dropped (don't reintroduce): one-house-at-a-time edge
balancing (it produced snaking "string of houses" sections, e.g. the old MC-04), and pure
coordinate bisection (patchy sections in dense Villebois).

## Data cleaning (step 1)

- Source: Metro RLIS `Taxlots_(Public)` layer 3, `JURIS_CITY='WILSONVILLE' AND LANDUSE='SFR'`
  (6,000 lots, data dated Nov 5, 2026). Apartments and condos are excluded by design.
- Addresses with a unit number (`8230 SW MAXINE LN UNIT 54`; 73 lots on Ash Meadows Blvd, Maxine Ln
  and Roger Blvd) are apartments and are dropped (owner's request, Dec 2026).
- Lots with no address (`NO SITUS`) are dropped.
- Street typos fixed: Palmermo→Palermo, Orchards→Orchard Dr, Villeobois→Villebois Dr N,
  Wehlers→Wehler Way, and `TRILLIUM CT`→`SW TRILLIUM CT`.
- Duplicate addresses (one house on several tax lots, e.g. 8 on Wagner St) are merged.
- `EXCLUDE` set (owner asked to remove them): 28455 SW Boones Ferry Rd; 29995 SW Brown Rd,
  10665 and 10725 SW Wilsonville Rd (not single-family homes).
- Isolated homes (nearest other home over 250 ft away) are dropped (11 homes).

Neighborhood names live in `NAMES` in step 4, keyed by each neighborhood's most common
street. The owner may rename them.

## Checking quality

Run from `build/` after a build:

```bash
cd build
python ../tools/purity.py s3.pkl      # share of each home's 6 nearest neighbors in the same section (higher = more compact); prints the worst
python ../tools/frag2.py s3.pkl       # sections with detached patches (260 ft and 500 ft gaps)
python ../tools/blocksplit.py s3.pkl  # city blocks split between sections
python ../tools/viz.py X0 X1 Y0 Y1 out.png   # quick dot map for an area (EPSG:2913 feet)
```

Baseline for the current published sections: purity overall 0.934, worst about 0.74 (MC-04),
2 sections with a gap over 500 ft (MP-01 and AM-01, each genuinely two pockets of homes),
4 of 188 normal blocks split. Also eyeball the PDF pages for anything the numbers miss.

## Web map notes (`index.html`)

- Overview: all sections colored, with neighborhood chips. Clicking a section zooms in and
  shows homes, street labels, house numbers at high zoom, and the walk list split into odd
  and even sides.
- "Visited" checkmarks are stored in `localStorage` (per device only).
- "Copy link" builds the link from `location.origin + location.pathname`, so it works on any host.
- There are no map tiles: streets are drawn from `streets.json`. This keeps the page
  self-contained and lets the PDFs match it.
- Address search covers both street names and house numbers.
- The Willamette River is drawn from `water.json` (Metro's major-rivers layer; creeks and ponds
  aren't in the data). The PDFs draw it straight from the pipeline's river shape.
- Property lines come from `lots.json` (loaded after the page is up; the map works without it) and
  show from zoom 15.5 in. In a section view the neighbors' lot lines are fainter, and homes in
  nearby sections show as faded dots in that section's color. Both are drawn in a `back` pane
  under the sections that ignores the mouse, so taps still reach the section shapes.

## PDFs (`step6_pdfs.py`)

- Section pages draw property lines (darker for the section's own lots) and faded dots for homes
  in neighboring sections. The overview page has neither. Lots are matched to homes by the raw
  lot point (`lots` on each home, set in step 1); only lots of kept homes are drawn.

- `URL` at the top sets where QR codes and the footer point. It's currently the GitHub Pages site.
- `pdfs/Wilsonville_sections_all.pdf` is the overview plus all sections.
  `pdfs/Wilsonville_section_PDFs.zip` has one PDF per section, for emailing.

## Deploying

Commit the regenerated `sections.json` / `streets.json` / `lots.json` / `water.json` / `index.html` and push to `main`.
Pages republishes in a minute or two. When sections change, regenerate and redistribute the PDFs too.
