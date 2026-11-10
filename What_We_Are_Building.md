# Dar.AI — What We Are Building and the Expected Final Output

*Written 2026-11-10. Plain-language overview; for the detailed history see
`Summary.md`, for the master specification see
`MVP/Architectural_Proposal_MVP_Updated.md`.*

## In one sentence

We are building the part of Dar.AI that turns one property into a
preliminary architectural proposal that Daba.Dar can use for a go/no-go
decision, before paying an architect for a manual study.

## The final output

For one property (plot dimensions, city and neighbourhood), the finished
tool produces a proposal package like page 3 of the Dar Sala reference deck:

| Output | What it shows | State today |
|---|---|---|
| Development summary | Plot, zoning rules applied, allowed footprint, floors, floor area | Built |
| Unit program | Flats per floor by type and size, commercial area, parking | Built |
| Warnings and sources | Which numbers are regulation, company default or estimate | Built |
| Buildable envelope diagram | How setbacks and coverage shape the allowed building | Not built |
| Floor plans | Ground floor and typical floor, with rooms, core and corridors | Not built (Grasshopper) |
| Section and elevations | Floor heights and façades | Not built (Grasshopper) |
| Isometric view | Quick 3D view of the building | Not built (Grasshopper) |
| Short narrative | Plain-language explanation using only computed facts | Not built (AI layer, last) |

Every drawing comes from one 3D model, and every number in the package
traces back to the program. A human architect reviews it; it is not a permit
or construction document.

## What it will not contain

- **Financials** (current value, projected value, costs): another team
  builds that section. This repository hands them the unit and area figures.
- **Site analysis** (maps, climate, surroundings) and **photorealistic
  renders**: these appear in the Dar Sala deck but are outside this MVP.

## How the pieces fit

1. **Python engine (this repository, built):** zoning rules → allowed
   building → unit program → Design Brief.
2. **Grasshopper (the computational designer, not started):** reads the
   brief and draws the plans and the 3D model.
3. **Python checks (this repository, next):** confirm the drawings match the
   program — for example no dropped flats and no corridor that is too narrow.
4. **Assembly (this repository, later):** combine numbers, drawings and
   warnings into one proposal.
5. **Web application and AI narrative:** last.

## Where we are today

The tool delivers step 1 in full. For plot CASA-MAA-002 it says: R+2 (three
levels), a commercial ground floor of 336 m², 8 flats above, 4 parking
spaces — with sources and warnings attached. That is already usable for a
rough go/no-go on capacity.

It does not yet produce any drawing. The drawings depend on the Grasshopper
definition, which is why the first work packages were the designer's
hand-off pack (`handoff/c2_grasshopper/`) and the definition of the file
Grasshopper must send back: they let the designer start and let the
software check the result.

## Rules the project follows

- Calculate deterministically; generate parametrically; verify with checks;
  humans approve.
- Never invent a zoning, area, unit or design-rule number. Every value comes
  from digitized data, a cited regulation, or a clearly labelled assumption.
- Keep uncertainty visible: estimates and open questions stay flagged in
  every output until they are confirmed.
