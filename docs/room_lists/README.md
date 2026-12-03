# Room lists per unit type — reading of the Dar Sala plan

**Status: reviewed by the user 2026-11-11 (Bucket 9). The decisions at the
end of this file are recorded in
`data/arch_rules/affordable_midrise.json` (`unit_room_programs`, rule
library v0.5) and carried into every Design Brief (`unit_modules[].room_program`).
This file is the record of the reading; the JSON file is the data.**

Source: `MVP/DAR SALA - Residential Green Building - July 2026.pdf`, page 3,
"Floor Plan (Level 1)". The images here are crops of that page.

## How to read this

The architect's plan has **no room names**. Each room below is inferred
from the furniture and fixture symbols drawn in it (bed, sofa, dining
table, hob, sink, toilet, basin, shower). "Clear" means the symbols leave
little doubt; "unsure" means the drawing is faint or ambiguous at this
resolution and the user or an architect should confirm.

Room sizes are deliberately not listed: the plan gives overall dimensions,
not room areas, and none are measured here.

## Studio A — 44.15 m² (two on the floor, mirrored)

![Studio A, upper](dar_sala_studio_top.png)
![Studio A, lower](dar_sala_studio_bottom.png)

| Room | Evidence | Confidence |
|---|---|---|
| One main room used for living, dining and sleeping | bed, sofa and dining table drawn in one undivided space | clear |
| Kitchen counter, open to the main room (not a separate room) | hob and double sink on a counter along one wall, no enclosing walls | clear |
| One bathroom | toilet, basin and shower in one enclosed room | clear |
| Balcony | none drawn; windows only | clear |

## Appart Type A — 72.80 m²

![Appart Type A](dar_sala_type_a.png)

| Room | Evidence | Confidence |
|---|---|---|
| Living room | corner sofa, coffee table, TV unit | clear |
| One bedroom | double bed | clear |
| Two small wet rooms, back to back | each shows a toilet and a basin; a shower symbol next to each | unsure whether these are two full bathrooms or one bathroom plus a separate toilet |
| Kitchen | a faint L-shaped outline at the inner end of the living room may be a counter; no hob or sink can be made out | **unsure** |
| Balcony | door swing and railing on the façade side | clear |

## Appart Type B — 100.60 m² (left wing) and 105.80 m² (right wing)

![Appart Type B, left wing](dar_sala_type_b_left.png)
![Appart Type B, right wing](dar_sala_type_b_right.png)

| Room | Evidence | Confidence |
|---|---|---|
| Living and dining room | corner sofa, dining table for six (left) / four (right) | clear |
| Two bedrooms | a double bed in each | clear |
| A bathroom attached to each bedroom (two in total) | toilet, basin and shower beside each bedroom | clear |
| A third small wet room near the entrance | left wing: toilet, basin and shower; right wing: toilet and basin only | clear that it exists; its contents differ between the two units |
| Kitchen | right wing: a separate room with hob and double sink (clear). Left wing: a faint counter outline at the end of the living room, no hob/sink readable | clear for the right wing, unsure for the left |
| Balcony | door swing and railing on the façade side | clear |

## Penthouse (Level 5)

Not on this plan. Page 3 shows only a rendered image of the penthouse, not
a drawing; no room list is read from it.

## Why these lists cannot simply be copied to the Casablanca units

Dar Sala is a mid-market product; the Casablanca unit table is an
affordable product with smaller units:

| | Dar Sala | Casablanca table (`data/unit_mix/morocco/casablanca.json`) |
|---|---|---|
| Studio | 44.15 m² | 35–48 m² |
| One-bedroom | 72.80 m² (Type A) | 50–65 m² |
| Two-bedroom | 100.60–110 m² (Type B) | 65–85 m² |

The studio list transfers directly. The one- and two-bedroom lists need a
decision from the user (number of wet rooms, open or separate kitchen,
balcony), recorded with status `estimated`.

## Decisions (user, 2026-11-11)

These are the room lists for the affordable rule set's unit types
(`studio`, `apartment_1BR`, `apartment_2BR`). All are recorded with status
`estimated`.

| Unit type | Rooms | Basis |
|---|---|---|
| `studio` (35–48 m²) | 1 main room (living + sleeping), open kitchen counter inside it, 1 bathroom | Dar Sala Studio A, adopted as read |
| `apartment_1BR` (50–65 m²) | living room, 1 bedroom, separate kitchen, 1 bathroom, 1 separate WC | Dar Sala Appart Type A (the user's choice). Its two unclear points were decided by Dar.AI at the user's request on 2026-11-11: closed kitchen; the two wet rooms read as bathroom + WC |
| `apartment_2BR` (65–85 m²) | living room, 2 bedrooms, separate kitchen, 1 bathroom, 1 separate toilet | The user's decision on a Dar.AI suggestion — NOT read from a drawing. Dar Sala Type B's list was judged too large for this size |

- **Balconies: none for now.** No balcony rule or size exists; they are
  added once a size and an area-counting rule are supplied.

### Settled on 2026-11-11 (previously open)

The user asked Dar.AI to decide design questions "as an expert architect
designer in Morocco". Both one-bedroom points were settled on that basis and
are still `estimated`, awaiting an architect's confirmation:

1. **One-bedroom kitchen:** a separate closed kitchen (the usual preference
   in Moroccan homes; the existing kitchen minimum assumes one).
2. **One-bedroom wet rooms:** one bathroom plus one separate WC (two full
   bathrooms are excessive at 50–65 m²).

### Not covered

- **Room sizes.** These lists say which rooms and how many. Only the
  existing minimums in `rules.room_rules` apply (bedroom, living, separate
  kitchen, bathroom). The main room, the toilet and an open kitchen counter
  have no minimum in the rule library, and none was invented.
- **Sale's unit types** (decision 2026-11-23, Bucket 16, `estimated`):
  `apartment_A` takes the Type A list above (same as `apartment_1BR`);
  `apartment_B` takes the Type B list (living room, 2 bedrooms, 2
  bathrooms, 1 WC for the third small wet room, closed kitchen; the
  bathrooms are grouped on a shaft, not drawn en-suite). `penthouse` has no
  drawing and no room list; its briefs are flagged.
