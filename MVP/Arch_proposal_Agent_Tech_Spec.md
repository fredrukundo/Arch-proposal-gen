# Dar.AI — Architectural Proposal Agent
## Technical Architecture Specification (MVP)

Scope: Epic 7 (Architectural Scenario Generation) from the MVP Backlog, expanded to target the full fidelity of page 3 of the Dar Sala reference deck — dimensioned floor plans, section, isometric/elevation views, unit-mix table, and grounded concept narrative.

Prepared as a companion to the existing PO Specification, Functional Specification, and MVP Backlog. This document does not replace them — it is the implementation-level design for one epic, written so an engineering team can start building.

---

## 1. Decisions locked before this design

| Decision | Choice |
|---|---|
| Output fidelity | Full precision — real dimensioned plans/sections via a CAD-style generative tool, not sketch/placeholder diagrams |
| Massing logic | Deterministic rules engine (setbacks, FAR, height, unit mix). LLM is used only for narrative — it never invents geometry or numbers |
| Orchestration | Python, LangGraph-style agent graph, built by an in-house/contracted engineering team |
| Zoning data | Already digitized into structured rules for the pilot city (numeric setbacks, FAR, height caps) |
| Deployment | Local prototyping now; architecture chosen to be cloud-ready without rework later |

## 2. CAD engine decision: Rhino + Grasshopper via Rhino.Compute

| Criterion | Rhino/Grasshopper (Rhino.Compute) | Revit (APS Design Automation) |
|---|---|---|
| Headless/API execution | Native — Rhino.Compute is a REST server designed for this | Revit is Windows-desktop-bound; cloud automation via AppBundles is slow and costly per credit |
| Parametric generative control | Excellent — this is the engine behind comparable PropTech feasibility tools (TestFit, Digital Blue Foam, Autodesk Forma) | Dynamo exists, not built for fast generative massing iteration |
| Export formats needed (SVG/DXF/PDF plans+sections, glTF/PNG 3D) | Native | Possible, heavier pipeline |
| Fit with "preliminary, not construction-doc" scope (explicitly stated in the Functional Spec) | Exact fit | Overkill — Revit's value (schedules, IFC, construction docs) isn't needed yet |
| MVP cost/complexity | Light | Heavy |

**Decision: Rhino/Grasshopper for MVP.** Revisit Revit/APS only if Daba.Dar later wants BIM-grade, permit-adjacent deliverables — that is out of scope per the Functional Specification (Section 3.3) and shouldn't be pulled into MVP.

## 3. Pipeline overview

Seven-stage LangGraph state machine (see diagram above). Color coding: gray = input/output, teal = deterministic, purple = CAD generation, coral = LLM, amber = QC/review.

1. **Property + zoning input** — context loader
2. **Zoning envelope calculator** — deterministic
3. **Massing & unit-mix engine** — deterministic (the "brain")
4. **Grasshopper generation** — CAD tool call via Rhino.Compute
5. **Narrative generation (LLM)** — grounded strictly in the outputs of steps 2–4
6. **Consistency QC validator** — automated check; routes to human review if flagged
7. **Assembled architectural proposal** — packaged output, handed to Epic 9 (Report Generation)

Loop-back: if QC flags an issue, or a human reviewer adjusts parameters (unit mix, level count, program), the graph re-enters at step 3 and regenerates steps 3–6.

## 4. Data contracts

These are the JSON shapes passed between nodes. Treat them as the contract your team codes against — Grasshopper only ever receives `BuildableEnvelope` + `MassingProgram`, never raw user text.

### 4.1 `PropertyInput` (from Epic 2/3, already validated)
```json
{
  "property_id": "string",
  "country": "MA",
  "city": "rabat",
  "property_type": "empty_land | existing_building",
  "parcel": {
    "surface_area_m2": 509.0,
    "boundary_geometry": "GeoJSON polygon | null",
    "dimensions_fallback": { "length_m": 25.4, "width_m": 20.0 },
    "geometry_source": "extracted | user_provided | estimated_rectangle"
  },
  "project_intention": "residential | mixed_use | commercial | null",
  "budget_estimate": "number | null"
}
```
If `boundary_geometry` is missing (it's optional per the Functional Spec, Section 8.2), the envelope calculator falls back to a rectangular approximation from `dimensions_fallback`, or from `surface_area_m2` with a default aspect ratio if even that is missing — and the output is flagged `geometry_source: estimated_rectangle` so the report can disclose it as an assumption, per the traceability rules in Section 18 of the Functional Spec.

### 4.2 `ZoningConfig` (from Epic 4, city-level configuration)
```json
{
  "city": "rabat",
  "zone_category": "string",
  "setbacks_m": { "front": 3.0, "rear": 3.0, "side": 2.0 },
  "max_far": 3.6,
  "max_height_m": 21.0,
  "max_levels": 6,
  "allowed_uses": ["residential", "mixed_use_ground_commercial"],
  "parking_requirement": "underground_allowed | required_ratio | none",
  "data_readiness": "available_structured"
}
```

### 4.3 `BuildableEnvelope` (output of step 2, deterministic)
```json
{
  "footprint_polygon": "GeoJSON polygon",
  "footprint_area_m2": 420.5,
  "max_gfa_m2": 1833.6,
  "max_levels": 6,
  "max_height_m": 21.0,
  "constraints_applied": ["front_setback_3m", "far_3.6", "height_21m"],
  "confidence": "high | estimated"
}
```

### 4.4 `MassingProgram` (output of step 3, deterministic — this is the core scenario)
```json
{
  "levels": [
    {
      "level": -1,
      "use": "parking",
      "gfa_m2": 538.4
    },
    {
      "level": 0,
      "use": "residential_commercial_mix",
      "units": [
        { "typology": "apartment_A", "count": 1, "avg_area_m2": 72.8 },
        { "typology": "studio", "count": 2, "avg_area_m2": 44.15 }
      ],
      "gfa_m2": 161.1
    }
  ],
  "total_units": 24,
  "total_gfa_m2": 1833.6,
  "typology_mix_source": "city_unit_mix_conventions | project_intention_adjusted",
  "penthouse_strategy": "roof_terrace_green_pv | none"
}
```

### 4.5 `ArchitecturalProposalOutput` (final assembled section, handed to Epic 9)
```json
{
  "narrative": { "concept": "string", "rationale": "string", "sustainability_notes": "string" },
  "drawings": {
    "isometric_png": "url",
    "elevations": { "north_png": "url", "south_png": "url" },
    "floor_plans": [{ "level": 1, "svg_url": "url", "dxf_url": "url" }],
    "section": { "svg_url": "url" }
  },
  "levels_table": "MassingProgram.levels (rendered for report)",
  "assumptions": ["list of strings"],
  "limitations": ["list of strings"],
  "review_status": "auto_approved | needs_review | approved_by_reviewer"
}
```

## 5. Node-by-node specification

### Step 2 — Zoning envelope calculator (deterministic, pure Python)
Input: `PropertyInput.parcel` + `ZoningConfig`. Logic: offset the parcel polygon inward by the setback values → footprint polygon; multiply footprint area × permitted levels (bounded by `max_far` and `max_height_m`) → `max_gfa_m2`. No LLM involved. This should be unit-testable in isolation — feed it the Dar Sala parcel (L=25.4m × l=20m, ≈509 m²) and confirm the derived footprint and GFA ceiling are plausible against the reference example before any AI is wired in.

### Step 3 — Massing & unit-mix engine (deterministic, the scenario "brain")
Input: `BuildableEnvelope` + `PropertyInput.project_intention` + a **city-level unit-mix convention table** (average studio/1BR/2BR sizes, typical net-to-gross efficiency ratio, penthouse conventions) — this table is new internal data you'll need to define per city, alongside the zoning data you already have. For MVP, a heuristic allocation (e.g., ground floor commercial + parking below + typical floors repeated × N + penthouse) is sufficient; a true optimizer (constraint solver / simple genetic algorithm balancing GFA utilization vs. unit-mix targets) is a natural post-MVP upgrade, not a blocker now.

### Step 4 — Grasshopper generation (CAD tool call)
A single, pre-built parametric Grasshopper definition (`.gh` file) that accepts `BuildableEnvelope.footprint_polygon` and `MassingProgram` as inputs and outputs: extruded massing per level, a simple space-planning subdivision per level (grid or slab-based partitioning into the unit typologies specified), and section geometry. This definition is invoked from Python via a Rhino.Compute REST call (`POST /grasshopper`), which returns geometry data. See Section 6 for the definition spec.

### Step 5 — Narrative generation (LLM)
The LLM receives only the *structured outputs* of steps 2–4 (never raw user text, never asked to invent numbers) plus the Site Analysis text from Epic 6, and produces the concept/rationale/sustainability copy. Prompt constraints: reference only the given `total_units`, `total_gfa_m2`, constraints list, and site analysis facts; explicitly forbidden from stating unlisted specs (no invented certifications, no invented dimensions). This satisfies the Functional Spec's Section 11 processing rule: "never silently invent unavailable... facts."

### Step 6 — Consistency QC validator
Two checks, both cheap: (a) rule-based — does the narrative's language quantities match the `MassingProgram` numbers; (b) rule-based — does the Grasshopper output respect every constraint in `BuildableEnvelope.constraints_applied` (no geometry outside setbacks, no GFA over the FAR cap). Either failing routes to `needs_review`, mirroring the review triggers already defined in the Functional Spec Section 16.1.

## 6. Grasshopper definition spec (what your GH/computational designer builds)

Inputs: footprint polygon (points list), levels array (use, target GFA per level), max height, floor-to-floor height convention (e.g. 3.3m per the Dar Sala reference section). Outputs: (1) 3D massing brep per level, (2) per-level 2D floor subdivision polylines tagged with typology, (3) building section polyline with dimension annotations, (4) camera-ready isometric view export. This is one reusable definition parameterized by the JSON contracts above — not a bespoke script per property.

## 7. Human-in-the-loop

Matches Epic 10 of the backlog exactly: reviewer can view the submission, override `MassingProgram` fields (unit mix, level count, penthouse strategy) directly, and re-trigger the graph from step 3. All corrections are logged for the learning loop described in Epic 12.

## 8. Phased build plan (mapped to Backlog Epic 7 tasks)

| Phase | Deliverable | Backlog reference |
|---|---|---|
| A | Zoning envelope calculator + massing/unit-mix engine, pure Python, unit-tested against the Dar Sala parcel numbers. No CAD, no LLM yet. | T-7.1 (template), groundwork for T-7.3 |
| B | Grasshopper definition + Rhino.Compute integration; produce dimensioned SVG/DXF plans and section for a test property | T-7.3 |
| C | Isometric + elevation export (Rhino viewport capture or render pipeline); optional AI-assisted photoreal touch-up pass, clearly labeled illustrative, geometry stays authoritative from step 4 | T-7.5 |
| D | Narrative LLM agent + consistency QC | T-7.2, T-7.4 |
| E | LangGraph wiring end-to-end, human review hooks, integration with Epic 6 (Site Analysis) input and Epic 9 (Report Generation) output | Cross-epic integration |

This sequencing lets your team validate the deterministic core — the part that actually has to be correct — before spending effort on the harder CAD/rendering plumbing.

## 9. Validation strategy

Use the Dar Sala reference deck as your ground-truth test case throughout Phase A–D: known parcel (509 m², L=25.4m × l=20m), known output (Gross Development Value $2,154,400, 24 sellable units, mixed-use Underground+G+4+Penthouse). Note: the per-level GFA breakdown in the reference PDF's table was OCR-extracted and has some internal inconsistency — verify against the original source file (not this PDF) before treating individual level numbers as exact test targets. The clean, unambiguous figures (parcel dimensions, total unit count, GDV) are safe to use as regression-test anchors immediately.

## 10. Risks & open decisions

- **Unit-mix convention table** doesn't exist yet for the pilot city — needs to be built alongside your already-digitized zoning data (owner: whoever owns Alanda's internal-data workstream in the PO Spec).
- **Rendering realism**: pure Grasshopper/Rhino output will look CAD-schematic, not photoreal like the Dar Sala renders. Decide whether MVP ships schematic-quality visuals (fast, fully geometry-accurate) or adds an AI image-to-image realism pass over the base render (slower, must be clearly labeled illustrative so it's never mistaken for the authoritative geometry).
- **Space-planning subdivision logic** (how a footprint splits into specific unit shapes) is the least "deterministic-rules-friendly" part of step 3/4 — expect this to be the most iterative piece of the build, and the one most likely to eventually benefit from the custom/fine-tuned model your team mentioned targeting after this MVP.

## 11. Immediate next steps

1. Confirm/build the unit-mix convention table for the pilot city.
2. Stand up Rhino.Compute locally and validate the round-trip (Python → GH definition → geometry back) with a trivial test shape before building the real definition.
3. Build and unit-test the zoning envelope calculator against the Dar Sala parcel as Phase A's first deliverable.
