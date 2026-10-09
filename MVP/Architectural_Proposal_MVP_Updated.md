# Architectural Proposal Generator — MVP: Updated Development-to-Design Pipeline

> Markdown transcription of `Architectural_Proposal_MVP_Updated.docx`
> (received 2026-10-09). The .docx is the original; this file exists so the
> content is readable/diffable in the repo. Wording is unchanged; only layout
> (headings, tables, callout boxes) was converted.
>
> Internal technical/product guidance — updated after Phase A/B implementation.

**Property + Zoning → Development Engine (BUILT) → Design Engine (NEXT) → Architectural Proposal**

**MVP objective.** Use the existing Dar.AI Development Engine to determine the
maximum zoning-compliant development envelope and residential unit program for
a property, then build the Design Engine that turns that structured program
into a preliminary architectural proposal: Level 1 and typical floor plans,
level details, section/elevation and isometric view.

**Focus:** one building typology first — affordable mid-rise residential.

Legend: **BUILT** = existing Phase A/B · **NEXT** = current MVP work · **LATER** = post-MVP

---

## 1. What We Are Building

*The MVP now starts from an already-working Development Engine.*

**The product in one sentence.** Given a real property and its applicable
zoning rules, Dar.AI determines the maximum zoning-compliant building envelope
and a structured residential unit program, then automatically turns that
program into a preliminary architectural design for an architect to review.

Plain-language MVP question: *"What is the biggest building we are allowed to
build under the encoded zoning rules, and how would that turn into actual
apartments?"*

### The core architecture

DEVELOPMENT ENGINE (ALREADY BUILT) → DESIGN ENGINE (NEXT)

| Engine | Question it answers | Current status |
|---|---|---|
| Development Engine | What can we build under the encoded zoning rules, and what apartment program can that capacity support? | Built: Phase A + Phase B |
| Design Engine | How should that program be spatially organized into a coherent building and drawings? | Next: Phase C + Phase D |

### What makes this different

- The system is not simply an AI floor-plan generator.
- Zoning calculations and the residential unit program come from a deterministic Python domain engine, not from an LLM.
- Grasshopper receives a structured design brief and generates geometry; it does not decide the legal envelope or invent the unit mix.
- All plans, sections, elevations and 3D views should come from one underlying parametric building model.
- The final result is a preliminary proposal for architect review, not an autonomous construction-ready design.

> **Important principle:** Calculate deterministically; generate parametrically; verify with QC; humans approve.

---

## 2. What Already Exists

*Do not rebuild Phase A or Phase B.*

### Phase A — Buildable Envelope

The existing Python package already turns a plot and its city/neighbourhood
zoning rules into the buildable envelope: ground coverage, total floor area,
floor count/height logic and the controlling constraints.

- Real zoning data digitized for 9 Moroccan cities into city-specific CSVs.
- Core calculation implemented in `compute_buildable_envelope`.
- Setback erosion, coverage and floor-area/height constraints are resolved deterministically.
- 3/3 real Casablanca benchmark plots reproduce the known floor count after correcting the narrow-plot setback/coverage interaction and deriving floor height from the zone data.

### Phase B — Massing + Residential Unit Program

The engine then translates the buildable capacity into a floor-by-floor
apartment program using a city unit-mix convention table.

- Unit-mix convention files exist for all 9 Moroccan cities.
- Salé uses real Dar Sala project data; the other 8 cities are explicitly labelled Daba.Dar company estimates.
- The massing engine computes units per floor from gross area using an efficiency ratio and selected unit-size conventions.
- Dar Sala unit distribution is reproduced exactly: typical-floor counts and the top-floor penthouse match the reference project.

### Current outputs and engineering discipline

| Capability | Status | Evidence / note |
|---|---|---|
| Zoning data ingestion | BUILT | 9 Moroccan cities |
| Buildable envelope | BUILT + VALIDATED | 3/3 Casablanca benchmark plots matched |
| Readable plot report | BUILT | One plot ID → envelope + explanation JSON |
| Unit-mix conventions | BUILT | 1 project-derived city + 8 company estimates |
| Massing + unit program | BUILT + VALIDATED | Dar Sala unit counts matched exactly |
| Combined report | BUILT | Envelope + unit program in one output |

> **Known open question — keep it open.** Dar Sala is taller than the current
> model predicts. A TOD/density-bonus near Salé-Ville is a plausible but
> unconfirmed lead. Flag the discrepancy; do not force a match until source
> documentation is verified.

---

## 3. Updated Final MVP Pipeline

*Separate what is already built from what the team must build next.*

### End-to-end pipeline

1. INPUT — Property + city
2. PHASE A — Envelope
3. PHASE B — Unit program
4. PHASE C — Design brief
5. GENERATE — Grasshopper
6. 3D — Rhino
7. QC — Verify

### Detailed pipeline

1. Receive property dimensions, location/city and project identifier.
2. Load the applicable zoning configuration for the city/neighbourhood.
3. Run Phase A to calculate the maximum zoning-compliant buildable envelope.
4. Run Phase B to translate that capacity into a floor-by-floor residential unit program.
5. Package the Phase A/B output as the Development Program — the source of truth for what is to be designed.
6. Transform the Development Program plus architectural rule defaults into an Architectural Design Brief.
7. Send the Design Brief to Grasshopper using a stable named parameter schema.
8. Generate Level 1 and typical floor plans from the prescribed envelope, unit allocation, core and circulation rules.
9. Generate the building mass / 3D model from the same floor-plan logic.
10. Derive section, elevation and isometric outputs from the same model.
11. Run development-output, design-brief, geometric and proposal-consistency QC.
12. Assemble a simple architectural proposal for human review.

> **MVP boundary.** For this MVP, use the current Development Engine output as
> the design program. Do not add economic optimization, multi-agent
> orchestration, photorealistic rendering, structural engineering, MEP,
> construction documentation or multiple building typologies until the
> development-to-design loop works end-to-end.

> **Critical distinction.** Development Program = what is to be built.
> Architectural Design Brief = the spatial rules needed to design it.
> Grasshopper consumes the second; it does not recompute the first.

---

## 4. Phase C1 — Architectural Design Brief

*The missing bridge between the Python program and Grasshopper.*

Phase B already says how many floors and units are required. Grasshopper still
needs explicit rules for access, cores, circulation, room layout and facade
opportunities. Keep these in a stable Design Brief rather than hiding them
inside one Grasshopper file.

### Inputs inherited from the Development Program

| Group | Examples |
|---|---|
| Site + envelope | Plot width/length, buildable footprint, setbacks, maximum floors, floor heights |
| Building program | GFA/capacity, floor roles, typical-floor pattern, top-floor condition |
| Unit allocation | Studio / 1BR / 2BR / penthouse counts by floor and target unit areas |
| Provenance | Zone source, unit-mix source type, validation status / warnings |

### Architectural rules added before Grasshopper

| Rule family | What the brief must specify |
|---|---|
| Core | Number/type of stairs, elevator requirement, target core dimensions |
| Circulation | Corridor typology, minimum clear width, maximum travel assumptions where configured |
| Entrances | Primary building entrance and unit access logic |
| Unit placement | Adjacency / frontage preference, permissible rotations, unit depth constraints |
| Room rules | Minimum areas/dimensions for bedrooms, living, kitchen and bathrooms |
| Wet areas | Preferred stacking / adjacency of kitchens and bathrooms |
| Daylight / openings | Which occupied rooms require facade/window opportunity |
| Accessibility | Configured accessibility requirements for common areas and selected units |

> **Design Brief rule / next coding artifact.** Use verified Phase A/B outputs
> plus an explicit architectural rule library. Mark unknowns as
> missing/assumed and route them for architect review. Define one versioned
> JSON schema for Grasshopper, QC and the web application.

---

## 5. Phase C2 — Grasshopper Design Engine

*Grasshopper is the parametric geometry engine, not the development decision-maker.*

### What Grasshopper should do

- Receive the Architectural Design Brief as named inputs.
- Create the buildable footprint / envelope from the Phase A geometry parameters.
- Place the circulation core: stairs, elevator and vertical shafts as configured.
- Generate corridors / access based on the circulation rules.
- Place the prescribed unit modules according to the Phase B unit allocation.
- Generate internal room layouts for the selected unit types using the architectural rule library.
- Create walls with thickness, doors and basic window openings.
- Repeat the typical floor only where the Development Program says it repeats.
- Generate the 3D building model from the 2D plan logic.
- Produce consistent plan / section / elevation / isometric outputs from the same geometry.

### What Grasshopper should NOT do

- Recalculate zoning, FAR/COS/CES, setbacks or legal floor count.
- Choose a different unit mix because a layout is easier.
- Silently reduce or increase the Phase B unit count.
- Invent regulatory or economic assumptions.
- Generate independent drawings that do not correspond to the 3D model.

### Think of Grasshopper as a building grammar

ENVELOPE (from Phase A) → CORE (stairs + lift) → CIRCULATION (corridor) →
UNITS (prescribed mix) → ROOMS (internal layout) → MODEL (plan + 3D)

> **Key learning goal.** Do not manually draw every apartment. Build reusable
> parametric components — Studio, 1BR, 2BR, Penthouse, Core, Corridor and
> Stair — and let the definition assemble them according to the Design Brief.

---

## 6. Grasshopper Definition Architecture

*Keep the definition modular and traceable to the Design Brief.*

| Group | Responsibility | Main inputs |
|---|---|---|
| 01 INPUTS | Receive Design Brief | Envelope, floors, unit allocation, rule set |
| 02 ENVELOPE | Buildable geometry | Footprint, setbacks / limits from Phase A |
| 03 CORE | Stairs + elevator + shafts | Configured core requirements |
| 04 CIRCULATION | Corridors / access | Corridor type and width |
| 05 UNIT ALLOCATION | Receive required unit counts | Studio / 1BR / 2BR / penthouse by floor |
| 06 UNIT PLACEMENT | Place unit footprints | Target areas, frontage and adjacency |
| 07 ROOMS | Generate internal layouts | Room areas / dimensions / wet-zone rules |
| 08 OPENINGS | Doors + windows | Opening and daylight rules |
| 09 FLOORS | Assemble level types | Typical / ground / top floor definitions |
| 10 MODEL + DRAWINGS | 3D + plan/section/elevation | Generated geometry |
| 11 QC | Check constraints | Program + geometry + traceability |
| 12 EXPORT | Return outputs | Images / geometry / metrics / warnings |

### The important architectural logic

- Development Program first; do not reinterpret it in Grasshopper.
- Building envelope before layout.
- Core before apartments; circulation before room layouts.
- Unit placement before individual room details.
- Repeated floors should reuse the same parametric definition where possible.
- Every generated object should remain traceable to the Design Brief field that caused it.

---

## 7. API + System Architecture

*Preserve the Development Engine as a separate source of truth.*

NEXT.JS (user interface) → NESTJS (orchestration) → PYTHON (Phase A/B built) →
PROGRAM (development JSON) → DESIGN BRIEF (architectural JSON) →
GRASSHOPPER (generation) → RHINO (3D/drawings)

### Recommended MVP responsibilities

| Component | Responsibility |
|---|---|
| Next.js | Property form, project status, Phase A/B results, generated proposal viewer |
| NestJS | Request orchestration, validation, job status, storage and service boundaries |
| Python Development Engine | Existing Phase A buildable-envelope + Phase B massing/unit-program calculations |
| Development Program | Stable machine-readable output of the Development Engine; source of truth for what is to be designed |
| Architectural Design Brief | Stable contract that adds core/circulation/unit-placement/room rules for geometry generation |
| Grasshopper | Parametric floor-plan and building generation from the Design Brief |
| Rhino.Compute | Optional server-side execution after the local definition is stable |
| PostgreSQL | Projects, inputs, engine outputs, brief versions, jobs, QC and metadata |
| Object storage | Generated PDFs, PNGs, model files and other proposal assets |

> **Architecture rule.** Do not make Rhino or Grasshopper the source of truth
> for zoning or unit-program decisions. Property, zoning inputs, Phase A/B
> outputs and the Design Brief must exist independently of the geometry engine.

---

## 8. Rhino / Rhino.Compute Strategy

*Use Rhino where it adds real value.*

### MVP approach

1. Develop and debug one Grasshopper definition locally in Rhino.
2. Make the definition accept clean named inputs from the Architectural Design Brief — no hard-coded project geometry.
3. Test the same definition with several valid Phase A/B output sets from the chosen MVP city/use case.
4. Confirm that unit count, level count and buildable envelope remain consistent when the inputs change.
5. When stable, expose execution through Rhino.Compute if automated server-side generation is required.
6. Return generated geometry, metrics and drawing/export artifacts to the application.

### Do not start with cloud infrastructure

- Local Rhino + Grasshopper is enough for the first working prototype.
- Rhino.Compute becomes valuable when the application needs automated server-side generation.
- The first success criterion is design logic, not deployment architecture.

> **Practical first milestone: One Development Program → one architect-reviewable typical floor.**
> The first Grasshopper milestone is not a full proposal. It is a single,
> understandable typical residential floor generated from the Design Brief,
> with the prescribed unit count, core, corridor, rooms, doors and
> facade/window opportunities all traceable to the inputs.

> **Then expand from the same model.** After the typical floor is stable:
> generate Level 1 / special floor logic, stack the levels into 3D, then
> derive section, elevation and isometric views. Do not build these as
> separate disconnected workflows.

---

## 9. Final MVP Architectural Proposal

*What the Team-Supervisor should see after the Design Engine is connected.*

### Minimum proposal package

| Output | MVP status | Purpose |
|---|---|---|
| Project / development summary | YES | Property, zone, envelope, floors, GFA/capacity and units |
| Development Engine provenance / warnings | YES | Show source type, validation status and open exceptions |
| Site / buildable envelope diagram | YES | Show how zoning shaped the allowed footprint / mass |
| Level 1 floor plan | YES | Primary architectural output |
| Typical floor plan | YES | Show the repeatable unit arrangement |
| Level details | YES | Units, typologies and area per level |
| Section | YES | Show vertical organization and level heights |
| 1–2 elevations | YES | Show basic architectural massing and openings |
| Isometric view | YES | Quick 3D understanding |
| Narrative | YES, simple | Explain only verified/computed facts and design rules |
| Photorealistic rendering | LATER | Client-facing visualization after the core loop works |

> **Reference target.** The DAR SALA proposal remains a useful reference for
> the output package because it includes site/context, level details, floor
> plan, section, isometric, views and a design/sustainability narrative. Use
> it as a presentation and unit-program reference, but not as a legal-envelope
> benchmark until the height/zoning discrepancy is resolved.

> **One model, many views.** Level plans, section, elevations and isometric
> views must be derived from the same parametric building model so that
> changing the Development Program changes the full proposal consistently.

---

## 10. Quality Control

*Never let geometry silently violate the Development Program.*

### QC Layer 0 — Development Engine output (existing)

- Run the existing automated Phase A tests for known zoning benchmark cases.
- Run the Phase B tests confirming unit-program logic against the known Dar Sala floor counts.
- Carry forward provenance and warnings, including unresolved special-zone / TOD questions.
- Do not present a known exception as a confirmed legal result.

### QC Layer 1 — Design Brief

- Required fields are present and versioned.
- Floor count, level roles and unit counts match the Development Program.
- Architectural rule values are explicit: verified, configured, estimated or requiring review.

### QC Layer 2 — Floor-plan geometry

- No major room/unit overlaps; all units connect to circulation.
- Stairs/elevator/shafts fit inside the core and corridors meet configured minimum width.
- Generated unit count and unit types match the prescribed floor allocation.
- Required rooms exist; bedrooms and major occupied rooms have facade/window opportunity where required.
- Doors connect to usable circulation/rooms and wet areas respect configured adjacency/stacking rules.

### QC Layer 3 — Proposal consistency

- Numbers in the proposal equal the Phase A/B output.
- Floor-plan unit counts equal the Development Program.
- Floor count in drawings equals the 3D model.
- Narrative never invents a metric, regulation or performance claim not present in verified project data.

> **Human review.** If a rule fails, a source is estimated, or confidence is
> low, flag the proposal for architect review instead of pretending the
> result is valid.

---

## 11. Where AI Belongs

*Add AI after the deterministic development-to-design pipeline works.*

### MVP / near-term AI role

- Interpret a natural-language project request into structured preferences.
- Select which existing deterministic services to call.
- Explain the Phase A/B result, its data provenance and any warnings.
- Explain why a generated design follows the Development Program and selected architectural rules.
- Generate a concise proposal narrative from verified project data.

### AI should NOT own

- Zoning calculations or legal floor count.
- FAR/COS/CES, coverage, height or setback calculations.
- The Phase B unit program unless a future scenario engine explicitly asks AI to compare deterministic alternatives.
- Exact room dimensions without configured architectural rules.
- Final compliance decisions.
- Unverified project numbers or special-zone assumptions.

### Recommended control flow

USER (request) → AI (understand) → DEV ENGINE (calculate) → DESIGN ENGINE
(generate) → QC (verify) → AI (explain) → HUMAN (approve)

> **Do not start with the AI agent.** The intelligence of the MVP comes first
> from reliable zoning/development logic plus a transparent parametric design
> grammar. The agent is an orchestration and explanation layer, not a
> substitute for those systems.

---

## 12. Updated Step-by-Step Development Plan

*Build from the completed Phase A/B foundation.*

### Completed foundation

| Milestone | Status | Result |
|---|---|---|
| A1 — Zoning data | BUILT | 9 Moroccan city datasets digitized |
| A2 — Buildable envelope | BUILT + VALIDATED | Core envelope engine; 3/3 Casablanca benchmark plots matched |
| B1 — Unit-mix conventions | BUILT | Salé project-derived; 8 city estimates explicitly labelled |
| B2 — Massing + unit program | BUILT + VALIDATED | Dar Sala unit counts reproduced |
| B3 — Combined report | BUILT | One command returns envelope + unit program |

### Next implementation milestones

| Priority | Milestone | Deliverable |
|---|---|---|
| 1 | C1 — Architectural Design Brief | Versioned JSON schema combining Development Program + architectural rules |
| 2 | C2 — Grasshopper typical floor | One affordable residential typical floor generated from the brief |
| 3 | C3 — Level variants | Ground / Level 1 and top-floor logic without manual redrawing |
| 4 | D1 — 3D building | Stacked parametric model from the same floor logic |
| 5 | D2 — Drawings | Plan, section, elevation and isometric from the model |
| 6 | E — Design QC | Program, geometry and proposal consistency checks |
| 7 | F — Application integration | One property form + Generate Proposal workflow |
| 8 | G — AI layer | Natural-language request + explanation after deterministic pipeline is stable |

---

## 13. The Supervisor Demo

*The smallest demo that proves Dar.AI can go from development rules to design.*

### Demo scenario

1. Enter one real or representative property: width + length + city/neighbourhood.
2. Load the city zoning configuration and show the Phase A buildable envelope.
3. Show the Phase B floor-by-floor unit program and its source/provenance.
4. Show the Architectural Design Brief generated for that program.
5. Click Generate Proposal.
6. Open the generated Level 1 and typical floor plans.
7. Show the 3D/isometric building and one section/elevation.
8. Show a concise proposal summary containing only verified numbers and clearly labelled assumptions/warnings.

> **Recommended demo discipline.** Use a zoning benchmark whose Phase A result
> is already verified for the first end-to-end demonstration. Dar Sala can
> remain the unit-program and output-package reference, but its unresolved
> height discrepancy should stay visible rather than be used as proof of
> legal-envelope accuracy.

> **The demo story.** We start with the property and its local zoning data.
> Dar.AI Phase A calculates the zoning-compliant development envelope; Phase B
> converts that capacity into a residential unit program. The Design Brief
> adds explicit architectural rules, Grasshopper generates the floor plan and
> building geometry, QC verifies that the design still matches the program,
> and the application assembles a preliminary architectural proposal for an
> architect to review.

### Success criteria

- One property travels through the entire pipeline without manual redrawing.
- Generated geometry reflects the Phase A envelope and Phase B unit program.
- The floor plan is understandable and architect-reviewable.
- Changing valid property/zoning inputs changes the generated result consistently.
- Every displayed number is traceable to the Development Program or Design Brief.
- Warnings and unconfirmed rules remain visible.

---

## 14. What Comes After the MVP

*Expand only once the core development-to-design loop works.*

| Future capability | Why it matters |
|---|---|
| Economic feasibility + scenario optimization | Move from "maximum zoning-compliant capacity" to "best affordable development for this property" by comparing costs, revenues, affordability and development alternatives. |
| Special zoning provisions / overlays | Handle TOD bonuses, special plans, exceptions and other verified local provisions beyond base zoning. |
| Multiple building typologies | Extend from affordable residential to mixed-use, commercial and other products. |
| Multiple validated city use cases | Broaden coverage while keeping city-specific rules, provenance and benchmark tests. |
| Climate / site intelligence | Sun, wind, orientation, passive design and environmental performance. |
| Agentic iteration | Generate → evaluate → modify → regenerate across deterministic tools. |
| Architect feedback loop | Convert human edits into reusable design constraints / preferred rules. |
| Higher-quality rendering | Client-facing visualization after geometry and proposal consistency are reliable. |
| Advanced proposal generation | Move toward professional design packages while retaining human approval. |

> **Long-term vision.** The mature Dar.AI system can become a
> Development-to-Design Agent: it reasons over property, zoning, economics and
> architectural rules; orchestrates deterministic tools; compares several
> development/design scenarios; evaluates them; and prepares architectural
> proposals for human decision-making.

> **MVP sequencing rule.** Economics is intentionally later. For the current
> MVP, the existing Phase A/B program is accepted as the design target so the
> team can prove the harder missing bridge: Program → Architecture.

---

## Final MVP Definition

*One clear target for the team.*

### Build this first

PROPERTY + ZONING (input) → PHASE A (envelope) → PHASE B (unit program) →
DESIGN BRIEF (Phase C1) → GRASSHOPPER (Phase C2) → RHINO (Phase D) →
QC + PROPOSAL (output)

### The three systems to focus on

| System | Question it answers |
|---|---|
| Dar.AI Development Engine — BUILT | What is the maximum zoning-compliant development envelope under the encoded rules, and what residential unit program can that capacity support? |
| Architectural Design Engine — NEXT | How can that fixed Development Program be organized into a coherent, rule-based floor plan and 3D building? |
| Application + AI — AFTER CORE LOOP | How can users request, run, understand and review the proposal without allowing AI to override deterministic calculations? |

> **First coding task — start here.** Define the Architectural Design Brief
> JSON, then build one Grasshopper definition that consumes it and generates a
> single typical affordable-residential floor plan from a real Phase A/B
> Development Program.

> **MVP = one complete proof.** One affordable mid-rise residential typology +
> one verified Moroccan city/use case + the existing Development Engine + one
> Architectural Design Brief + one Grasshopper/Rhino design pipeline + QC +
> one coherent preliminary proposal.

**Development Engine: built. Design Engine: next.**

---

## Appendix A — Current Phase A/B Implementation Map

*Reference for developers integrating the existing Python engine.*

| File / area | Role |
|---|---|
| `dar_ai/schemas.py` | Data shapes for zoning rules, rectangular plots and Phase A calculation results. |
| `dar_ai/envelope.py` | Phase A core logic: buildable envelope under zoning constraints. |
| `dar_ai/config_loader.py` | Loads a city zoning CSV and selects rules for a neighbourhood. |
| `dar_ai/massing_schemas.py` | Data shapes for unit-mix conventions and the Phase B unit program. |
| `dar_ai/unit_mix_loader.py` | Loads a city unit-mix convention file. |
| `dar_ai/massing.py` | Phase B core logic: turns buildable capacity into floor-by-floor unit program. |
| `data/zones/morocco/*.csv` | Digitized zoning rules for 9 Moroccan cities. |
| `data/plots/morocco/*/*.csv` | Real / illustrative test plots used for validation. |
| `data/unit_mix/morocco/*.json` | Unit-mix conventions: Salé project-derived; 8 company estimates. |
| `tests/test_envelope.py` | Automated checks against known Phase A benchmark cases. |
| `tests/test_massing.py` | Automated checks against Dar Sala unit counts. |
| `scripts/generate_plot_report.py` | Runs Phase A + B for one plot and writes a readable JSON report. |

> **Integration rule.** Treat these modules as the existing Development
> Engine. The next work should consume their outputs through stable
> contracts; it should not duplicate their zoning or unit-program
> calculations inside Grasshopper, Rhino, the web application or an AI agent.

> **Data-provenance rule.** Keep regulatory data, project-derived
> conventions, company estimates, inferred values and architect overrides
> distinguishable in the system. Proposal outputs should surface important
> warnings or assumptions where they affect confidence or compliance.
