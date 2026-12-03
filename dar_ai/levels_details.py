"""
Dar.AI — Architectural Proposal Agent
LEVELS DETAILS table: the per-level program table shown on page 3
("Architectural Proposal") of the reference deck
(MVP/DAR SALA - Residential Green Building - July 2026.pdf).

PRESENTATION ONLY -- NOTHING IS RECOMPUTED HERE. Every number is read from a
DevelopmentProgram (dar_ai/development_program.py). The only arithmetic is
the multiplication the reference table itself shows: "Total" = units per
level x average surface x number of identical levels (page 3: Apart.A
"1x4", 72.80 -> 291.20).

Layout reproduced from the reference table (user decision 2026-11-11: the
table must come out "just as page 3 does it"):

    Levels | Space Typology | Units | Average Surface / Unit | Total |
    Total Gross Floor Area (m2)

  * One row group per level; one line per unit type inside it.
  * Consecutive levels with an identical program are merged into one group
    labelled "(Level 1)x4", with units "1x4" and gross area "(440.50)x4".
    Levels are merged on CONTENT (use, units, areas), not on level_role --
    a top floor identical to the typical floors merges with them.
  * The parking level shows only its gross floor area.
  * No grand-total row (the reference has none).

Not on the reference page, decided with the user 2026-11-11:
  * A fully commercial ground floor is one line "Commercial" with no unit
    count; Total = the commercial gross area (the whole floor).
  * Unit names are the `label` of each city's unit-mix table, not renamed.

"Total Gross Floor Area" is ProgramLevel.gross_floor_area_m2, i.e. Phase B's
single footprint value per above-ground level and the rule-based parking
area. The architect's reference table has a different floor size per level
(411.02 / 440.50 / 336.20) and a drawn basement (538.40); this model does
not, so that column is not expected to match the reference for Dar Sala.
"""

from dataclasses import asdict, dataclass, field
from html import escape
from typing import Sequence

from .development_program import DevelopmentProgram, ProgramLevel

LEVELS_DETAILS_SCHEMA_VERSION = "1.0"

COLUMN_HEADERS = (
    "Levels",
    "Space Typology",
    "Units",
    "Average Surface / Unit",
    "Total",
    "Total Gross Floor Area (m²)",
)


@dataclass(frozen=True)
class LevelsDetailsLine:
    """One line inside a level group: a unit type, or Parking / Commercial."""
    space_typology: str                 # display label
    typology_id: str | None             # None for Parking / Commercial / empty level
    units_per_level: int | None         # None for Parking / Commercial
    average_area_m2: float | None       # average surface per unit
    total_area_m2: float | None         # units x average x repeat (or commercial area x repeat)
    units_text: str                     # as printed: "", "2" or "2x4"


@dataclass(frozen=True)
class LevelsDetailsRow:
    """One level, or several consecutive levels with an identical program."""
    levels: list[int]                   # the level numbers merged in this row
    repeat: int                         # len(levels)
    level_label: str                    # "Level -1", "Level 0", "(Level 1)x4"
    use: str
    lines: list[LevelsDetailsLine]
    gross_floor_area_per_level_m2: float
    gross_floor_area_text: str          # "538.40" or "(440.50)x4"


@dataclass(frozen=True)
class LevelsDetails:
    schema_version: str
    plot_id: str
    rows: list[LevelsDetailsRow]
    total_units: int
    notes: list[str] = field(default_factory=list)


def _fmt(value: float) -> str:
    return f"{value:.2f}"


def _signature(level: ProgramLevel) -> tuple:
    """What must be equal for two levels to be merged into one row."""
    return (
        level.use,
        round(level.gross_floor_area_m2, 2),
        None if level.commercial_gross_area_m2 is None else round(level.commercial_gross_area_m2, 2),
        tuple((u.typology, u.count, round(u.avg_area_m2, 2)) for u in level.units),
    )


def _group_levels(levels: Sequence[ProgramLevel]) -> list[list[ProgramLevel]]:
    groups: list[list[ProgramLevel]] = []
    for level in sorted(levels, key=lambda l: l.level):
        last = groups[-1] if groups else None
        if (
            last is not None
            and level.level_role != "underground"
            and last[-1].level_role != "underground"
            and level.level == last[-1].level + 1
            and _signature(level) == _signature(last[-1])
        ):
            last.append(level)
        else:
            groups.append([level])
    return groups


def _row_from_group(group: list[ProgramLevel], labels: dict[str, str]) -> LevelsDetailsRow:
    first = group[0]
    repeat = len(group)
    suffix = f"x{repeat}" if repeat > 1 else ""
    level_label = f"(Level {first.level}){suffix}" if repeat > 1 else f"Level {first.level}"

    lines: list[LevelsDetailsLine] = []
    if first.level_role == "underground":
        lines.append(LevelsDetailsLine(
            space_typology=first.use.capitalize(), typology_id=None, units_per_level=None,
            average_area_m2=None, total_area_m2=None, units_text="",
        ))
    elif first.commercial_gross_area_m2 is not None:
        lines.append(LevelsDetailsLine(
            space_typology="Commercial", typology_id=None, units_per_level=None,
            average_area_m2=None,
            total_area_m2=round(first.commercial_gross_area_m2 * repeat, 2),
            units_text="",
        ))
    elif not first.units:
        # A residential level on which no unit of the mix fits (e.g. some
        # Sale top floors). Shown, not hidden.
        lines.append(LevelsDetailsLine(
            space_typology="No unit placed", typology_id=None, units_per_level=0,
            average_area_m2=None, total_area_m2=None, units_text=f"0{suffix}",
        ))
    else:
        for u in first.units:
            lines.append(LevelsDetailsLine(
                space_typology=labels.get(u.typology, u.typology),
                typology_id=u.typology,
                units_per_level=u.count,
                average_area_m2=round(u.avg_area_m2, 2),
                total_area_m2=round(u.count * u.avg_area_m2 * repeat, 2),
                units_text=f"{u.count}{suffix}",
            ))

    gross = round(first.gross_floor_area_m2, 2)
    return LevelsDetailsRow(
        levels=[l.level for l in group],
        repeat=repeat,
        level_label=level_label,
        use=first.use,
        lines=lines,
        gross_floor_area_per_level_m2=gross,
        gross_floor_area_text=f"({_fmt(gross)}){suffix}" if repeat > 1 else _fmt(gross),
    )


def _notes(program: DevelopmentProgram) -> list[str]:
    notes: list[str] = []
    prov = program.provenance
    if prov.phase_a_validation == "known_open_discrepancy":
        notes.append(
            "The legal envelope for this zone is an open question (Phase A Known "
            "Discrepancy #2); the number of levels is not a confirmed legal result."
        )
    elif prov.phase_a_validation == "not_benchmarked":
        notes.append("The legal envelope for this plot is not checked against a real benchmark.")
    if prov.unit_mix_readiness != "available_structured":
        notes.append(
            f"Unit sizes and unit mix are '{prov.unit_mix_readiness}' inputs; unit counts are indicative."
        )
    notes.append(
        "Total Gross Floor Area uses one floor size for every above-ground level "
        "(the buildable footprint) and a rule-based parking area."
    )
    for w in prov.warnings:
        if w.startswith("Plan-adjusted:"):
            notes.append(w)
    if any(l.commercial_gross_area_m2 is not None for l in program.levels):
        notes.append(
            "The commercial area is the whole ground floor, gross: it includes the "
            "stair core and entrance serving the flats above."
        )
    return notes


def build_levels_details(program: DevelopmentProgram) -> LevelsDetails:
    """Arrange a Development Program into the page-3 LEVELS DETAILS table."""
    labels = {t.typology_id: t.label for t in program.typologies}
    rows = [_row_from_group(g, labels) for g in _group_levels(program.levels)]
    return LevelsDetails(
        schema_version=LEVELS_DETAILS_SCHEMA_VERSION,
        plot_id=program.plot.plot_id,
        rows=rows,
        total_units=program.total_units,
        notes=_notes(program),
    )


def levels_details_to_dict(table: LevelsDetails) -> dict:
    data = asdict(table)
    data["column_headers"] = list(COLUMN_HEADERS)
    return data


def render_levels_details_text(table: LevelsDetails) -> str:
    """Plain-text version of the table (console / reports)."""
    out = [" | ".join(COLUMN_HEADERS)]
    for row in table.rows:
        for i, line in enumerate(row.lines):
            out.append(" | ".join([
                row.level_label if i == 0 else "",
                line.space_typology,
                line.units_text,
                "" if line.average_area_m2 is None else _fmt(line.average_area_m2),
                "" if line.total_area_m2 is None else _fmt(line.total_area_m2),
                row.gross_floor_area_text if i == 0 else "",
            ]))
    return "\n".join(out)


_CSS = """
body { font-family: Arial, Helvetica, sans-serif; color: #1f2a24; background: #ffffff;
       margin: 24px; }
h1 { font-size: 16px; font-weight: normal; margin: 0 0 12px 0; color: #0c4a2c; }
table { border-collapse: collapse; width: 100%; max-width: 900px; font-size: 14px; }
caption { background: #0c4a2c; color: #ffffff; padding: 6px 0; font-size: 15px;
          letter-spacing: 0.3px; caption-side: top; }
th { background: #c9d9cd; font-weight: normal; padding: 6px 10px;
     border-left: 2px solid #ffffff; }
th:first-child { border-left: none; }
td { padding: 4px 10px; text-align: center; white-space: nowrap; }
td.typology { text-align: left; padding-left: 36px; }
td.gross { font-size: 16px; }
tr.group-start td { border-top: 8px solid #eef2ef; padding-top: 10px; }
tbody tr:first-child td { border-top: none; }
ul.notes { max-width: 900px; font-size: 12px; color: #55635b; padding-left: 18px; }
"""


def render_levels_details_html(table: LevelsDetails, title: str | None = None) -> str:
    """Standalone HTML page with the table styled after the reference deck."""
    head = "".join(f"<th>{escape(h)}</th>" for h in COLUMN_HEADERS)
    body: list[str] = []
    for row in table.rows:
        span = len(row.lines)
        for i, line in enumerate(row.lines):
            cells: list[str] = []
            if i == 0:
                cells.append(f'<td rowspan="{span}">{escape(row.level_label)}</td>')
            cells.append(f'<td class="typology">{escape(line.space_typology)}</td>')
            cells.append(f"<td>{escape(line.units_text)}</td>")
            cells.append(f"<td>{'' if line.average_area_m2 is None else _fmt(line.average_area_m2)}</td>")
            cells.append(f"<td>{'' if line.total_area_m2 is None else _fmt(line.total_area_m2)}</td>")
            if i == 0:
                cells.append(f'<td class="gross" rowspan="{span}">{escape(row.gross_floor_area_text)}</td>')
            cls = ' class="group-start"' if i == 0 else ""
            body.append(f"<tr{cls}>{''.join(cells)}</tr>")
    notes = "".join(f"<li>{escape(n)}</li>" for n in table.notes)
    heading = escape(title if title is not None else f"{table.plot_id} — Architectural Proposal")
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(table.plot_id)} — Levels Details</title>"
        f"<style>{_CSS}</style></head><body>\n"
        f"<h1>{heading}</h1>\n"
        "<table><caption>LEVELS DETAILS</caption>\n"
        f"<thead><tr>{head}</tr></thead>\n"
        "<tbody>\n" + "\n".join(body) + "\n</tbody></table>\n"
        f'<ul class="notes">{notes}</ul>\n'
        "</body></html>\n"
    )
