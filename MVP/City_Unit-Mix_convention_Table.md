# Dar.AI — City Unit-Mix Convention Table
## Data structure specification (companion to the Architectural Proposal Agent spec)

> **Status (2026-07-27): populated.** `data/unit_mix/morocco/<city>.json`
> now has one file per city (9 total), following the schema below.
> `sale.json` is real data extracted from the Dar Sala benchmark project
> per this doc's own governance section (§5); every other city is an
> explicitly-labeled Daba.Dar company estimate (`readiness: "estimated"`
> throughout), not real market data. This document remains the
> schema/spec — see the JSON files for actual values, and
> `dar_ai/massing_schemas.py` / `dar_ai/unit_mix_loader.py` for the
> Python types that load them.

## 1. Purpose

This table is city-level internal data (same tier as `ZoningConfig`) that captures how a market conventionally divides buildable floor area into real, sellable units. It is the input that lets the deterministic massing engine (step 3 of the Architectural Proposal pipeline) turn a `BuildableEnvelope` into a concrete `MassingProgram` — without it, there is no principled way to decide unit sizes, unit counts, or level programming for a given city.

It is consumed exclusively by step 3. Grasshopper never sees it directly; the LLM narrative step never sees it directly either — it only sees the resulting `MassingProgram`.

## 2. The five parts of the table

### 2.1 Typology definitions
The set of unit types recognized in this market, with realistic size ranges.

```json
{
  "typology_id": "studio",
  "label": "Studio",
  "net_area_m2": { "min": 38, "typical": 44.15, "max": 50 },
  "efficiency_ratio": 0.82,
  "market_segment": "affordable | mid | premium",
  "readiness": "available_structured | estimated"
}
```
- `net_area_m2` — the sellable/livable area range for this typology.
- `efficiency_ratio` — net area ÷ gross area allocated (the rest is internal walls, shared circulation share, shafts). This is what lets step 3 go from "this level has 250 m² of GFA" to "how many net-sellable m² is that."
- `market_segment` — matters directly for Daba.Dar's stated focus on Durable Affordable Residences; lets the engine bias toward affordable typologies when that's the project intention.

### 2.2 Level-use conventions
What a level typically contains, keyed by its position in the building (not a specific floor number, so it generalizes across buildings of different heights).

```json
{
  "level_role": "ground_floor",
  "default_use": "commercial_plus_residential",
  "typology_allocation": [
    { "typology_id": "apartment_A", "share_of_level_units": 0.3 },
    { "typology_id": "studio", "share_of_level_units": 0.7 }
  ],
  "notes": "Ground floor typically carries a smaller unit share to accommodate commercial frontage."
}
```
Other `level_role` values: `underground`(parking), `typical_floor`, `top_floor`(penthouse/roof strategy). This is what encodes conventions like "the top level becomes a single penthouse with a green roof and PV panels" — the exact strategy visible in the Dar Sala concept narrative — as reusable city data rather than something the LLM has to invent per report.

### 2.3 Unit-mix ratio targets
Default typology proportions for a given project intention, used when step 3 has to allocate a typical (non-ground, non-top) floor.

```json
{
  "project_intention": "residential_mid_market",
  "mix": [
    { "typology_id": "studio", "target_share": 0.4 },
    { "typology_id": "apartment_A", "target_share": 0.35 },
    { "typology_id": "apartment_B", "target_share": 0.25 }
  ]
}
```
This is the piece most likely to need real market input (comparable listings, absorption data) rather than being derivable from planning documents — flag it accordingly with the `readiness` field.

### 2.4 Circulation & common-area allowances
Percentage of a level's GFA that never becomes sellable area — corridors, stairs, elevator shafts, risers.

```json
{
  "building_footprint_size_m2": { "min": 300, "max": 600 },
  "circulation_allowance_pct": 0.16
}
```
Keyed by footprint size bands because circulation overhead scales with floor-plate size and corridor typology (single-loaded vs. double-loaded), not by city alone — worth capturing as a small lookup table rather than one flat percentage.

### 2.5 Parking convention
```json
{
  "parking_ratio_per_unit": 1.0,
  "parking_gfa_per_space_m2": 25,
  "underground_efficiency_ratio": 0.88
}
```

## 3. Metadata every entry carries

Every record in every section above carries:
```json
{
  "readiness": "available_structured | available_unstructured | estimated | missing",
  "source": "string — e.g. 'Dar Sala benchmark project', 'market survey Q3 2026', 'internal estimate'",
  "last_updated": "date"
}
```
This mirrors the data-readiness framework already defined in the Functional Spec, Section 10.3 — it's the same discipline, just applied to a new dataset. It matters concretely: if a typology's `readiness` is `estimated`, that fact should propagate all the way to the final report's assumptions/limitations section (Functional Spec, Section 18), not get silently absorbed into a confident-looking unit table.

## 4. How step 3 actually uses it (logic outline)

1. Take `BuildableEnvelope.max_levels` and assign each level a `level_role` (underground / ground_floor / typical_floor / top_floor).
2. For each level, look up its GFA allocation, apply the circulation allowance for that footprint size band → net sellable area for the level.
3. For ground_floor and top_floor, apply their specific `typology_allocation`. For typical_floor levels, apply the `unit-mix ratio targets` for the given `project_intention`.
4. Within each level, divide net sellable area across the assigned typologies, respecting each typology's `net_area_m2` bounds, rounding to a sensible whole-unit count.
5. Aggregate across levels → `MassingProgram.levels`, `total_units`, `total_gfa_m2`.
6. Tag `MassingProgram.typology_mix_source` with whichever convention entries were used, and roll up their `readiness` values — if any input was `estimated`, the whole scenario gets flagged for the assumptions section, and potentially routed to human review per the existing QC rules.

## 5. Governance

- **Owner**: same team/workstream as the zoning and market-price internal data (Alanda's track in the PO Specification) — this table sits at the same tier and should be maintained alongside it, not separately.
- **Initial population**: seed it from the Dar Sala benchmark project (a real, already-designed comparable) rather than starting from zero — the typology sizes above are a legitimate starting point precisely because they came from an actual delivered design, not a guess.
- **Evolution**: this is exactly the kind of data the Analytics/Feedback epic (Epic 12 in the backlog) should feed — every internal-reviewer correction to a generated unit mix is a signal that a ratio or size range in this table needs adjusting. Track corrections against specific table entries, not just "the report was wrong."

## 6. Open decisions

- Whether `market_segment` tiers should be citywide or vary by neighborhood/zone within a city (Rabat's waterfront vs. inland zones likely have different realistic unit-mix conventions) — worth deciding before this scales past one pilot city.
- Whether unit-mix ratio targets should differ by `property_type` (empty land vs. existing building renovation) — renovations often inherit a structural grid that constrains achievable mixes more than new-build does.
