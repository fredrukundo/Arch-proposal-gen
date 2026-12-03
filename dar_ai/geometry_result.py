"""
Dar.AI — Architectural Proposal Agent
Geometry Result: the RETURN contract of the Design Engine -- the one JSON
file Grasshopper sends back after generating floor geometry from a Design
Brief (MVP/Architectural_Proposal_MVP_Updated.md §6 group 12 EXPORT, §8
step 6 "Return generated geometry, metrics ...").

    Design Brief  --(Grasshopper)-->  Geometry Result  --(Python)-->  QC Layer 2

SCOPE OF THIS MODULE: the data shapes and a STRUCTURAL loader only. The
loader answers "is this a well-formed result for THIS brief?" (schema
version, brief id, required fields, types, levels that exist in the brief).
It deliberately does NOT judge the design -- whether unit counts match the
program, corridors are wide enough, travel distances are legal, etc. is QC
Layer 2 (doc §10), a separate step that READS a loaded GeometryResult.

Every field exists because a QC Layer 2 check needs it:

    footprint            -> geometry stays inside the Phase A envelope
    core                 -> stairs/elevator/shafts fit inside the core;
                            stair count / elevator match the brief's rules
    circulation          -> corridors meet the configured minimum width
    units[]              -> generated unit count and types match the
                            prescribed allocation; all units connect to
                            circulation; travel distance; unit depth
    units[].rooms[]      -> required rooms exist; minimum areas/widths;
                            facade/window opportunity where required
    overlaps             -> no major room/unit overlaps
    unplaced_units       -> units are never dropped silently (doc §5)
    warnings             -> anything else the definition wants a human to see

Grasshopper reports MEASUREMENTS of what it drew. It never reports a
pass/fail verdict -- Python decides that, against the brief.

`outline` fields (closed polygons as [[x, y], ...] in metres, last point not
repeated) are OPTIONAL in schema 1.0. They let Python re-measure areas and
overlaps independently later; a result without them is still valid. Axes:
x along the street, y from front to back (the brief's street_frontage_m /
front_to_back_m, schema 1.1); footprint.width_m is the size along the
street and depth_m the size front to back. The origin corner is not fixed
yet.

Top-level/nested keys starting with "_" are free-form comments and ignored.
Any other unknown key is rejected, so a misspelt field fails loudly instead
of being silently dropped.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .design_brief_schemas import DesignBrief

GEOMETRY_RESULT_SCHEMA_VERSION = "1.1"

Point = tuple[float, float]


class GeometryResultError(ValueError):
    """Raised when a Geometry Result file is malformed or does not belong to the brief."""


@dataclass(frozen=True)
class ResultGenerator:
    name: str                    # e.g. the .gh definition's file name
    version: str                 # the definition's own version label


@dataclass(frozen=True)
class ResultFootprint:
    width_m: float               # bounding width of the drawn floor plate
    depth_m: float
    area_m2: float               # area of the drawn floor plate
    outline: list[Point] | None = None


@dataclass(frozen=True)
class ResultCore:
    stair_count: int             # stairs actually drawn
    elevator_present: bool       # whether an elevator was drawn
    width_m: float               # overall core dimensions as drawn
    depth_m: float
    components_fit_inside_core: bool   # stairs + elevator + shafts all inside the core outline
    outline: list[Point] | None = None


@dataclass(frozen=True)
class ResultCirculation:
    corridor_typology: str       # typology actually used (brief: rules.circulation.corridor_typology)
    min_clear_width_m: float     # narrowest clear width measured anywhere on the common circulation


@dataclass(frozen=True)
class ResultRoom:
    room_type: str               # e.g. "bedroom", "living", "kitchen", "bathroom" (names as in the brief's rules)
    area_m2: float               # clear area, excluding walls
    min_width_m: float           # smallest clear dimension
    has_facade_opening: bool     # room has a window on a FACADE (since 1.1 a light-well window is not one)
    window_area_m2: float        # area of its window (facade or light well); 0 when it has none
    outline: list[Point] | None = None
    # Since 1.1 (optional): how the room gets light / air -- "facade",
    # "light_well", "shaft" or "none"; and, for a room with a facade window,
    # its depth measured from that window wall.
    opens_onto: str | None = None
    depth_from_window_m: float | None = None


@dataclass(frozen=True)
class ResultUnit:
    unit_id: str                 # unique within the level, e.g. "L1-U01"
    typology_id: str             # must be a typology_id from the brief (checked in QC Layer 2)
    net_area_m2: float           # net internal area as drawn
    connected_to_circulation: bool          # entry door opens onto corridor/landing
    travel_distance_to_stair_m: float       # unit entry door -> nearest stair door, along the travel path
    depth_from_facade_m: float              # deepest point of the unit measured from its daylit facade
    rooms: list[ResultRoom] = field(default_factory=list)
    outline: list[Point] | None = None
    # Since 1.1 (optional): the unit has an entrance door from the common
    # circulation; ventilation shafts inside the unit (width x depth, metres).
    has_entrance_door: bool | None = None
    ventilation_shafts: list[tuple[float, float]] = field(default_factory=list)


OPENS_ONTO = ("facade", "light_well", "shaft", "none")


@dataclass(frozen=True)
class ResultOverlap:
    a: str                       # unit_id, or "core" / "circulation"
    b: str
    area_m2: float


@dataclass(frozen=True)
class ResultUnplacedUnits:
    typology_id: str
    count: int
    reason: str


@dataclass(frozen=True)
class ResultLevel:
    level: int                   # must be a level in the brief
    level_role: str              # must equal that brief level's level_role
    footprint: ResultFootprint
    core: ResultCore
    circulation: ResultCirculation
    units: list[ResultUnit] = field(default_factory=list)
    overlaps: list[ResultOverlap] = field(default_factory=list)
    unplaced_units: list[ResultUnplacedUnits] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GeometryResult:
    schema_version: str
    brief_id: str                # must equal the brief's brief_id
    brief_schema_version: str    # the Design Brief schema version the definition read
    generator: ResultGenerator
    generated_at: str            # ISO-8601 timestamp, as text
    levels: list[ResultLevel]
    # True for hand-made example files (never real generator output). QC must
    # not treat an illustrative sample as evidence about a design.
    is_illustrative_sample: bool = False
    source_file: str = ""


# --- Structural loader --------------------------------------------------------


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class _Reader:
    """Reads one JSON object strictly: typed getters, then rejects leftovers."""

    def __init__(self, obj, where: str):
        if not isinstance(obj, dict):
            raise GeometryResultError(f"{where}: expected an object, got {type(obj).__name__}")
        self.obj, self.where, self.seen = obj, where, set()

    def _get(self, key: str, required: bool = True):
        self.seen.add(key)
        if key not in self.obj or self.obj[key] is None:
            if required:
                raise GeometryResultError(f"{self.where}: missing required field '{key}'")
            return None
        return self.obj[key]

    def _bad(self, key: str, expected: str):
        return GeometryResultError(
            f"{self.where}.{key}: expected {expected}, got {self.obj[key]!r}"
        )

    def text(self, key: str) -> str:
        v = self._get(key)
        if not isinstance(v, str) or not v.strip():
            raise self._bad(key, "non-empty text")
        return v

    def boolean(self, key: str, required: bool = True) -> bool | None:
        v = self._get(key, required)
        if v is not None and not isinstance(v, bool):
            raise self._bad(key, "true/false")
        return v

    def optional_number(self, key: str) -> float | None:
        v = self._get(key, required=False)
        if v is None:
            return None
        if not _is_number(v) or v < 0:
            raise self._bad(key, "a number >= 0 or null")
        return float(v)

    def optional_choice(self, key: str, choices: tuple[str, ...]) -> str | None:
        v = self._get(key, required=False)
        if v is not None and v not in choices:
            raise self._bad(key, f"one of {list(choices)} or null")
        return v

    def integer(self, key: str) -> int:
        v = self._get(key)
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise self._bad(key, "a whole number >= 0")
        return v

    def any_integer(self, key: str) -> int:
        v = self._get(key)
        if not isinstance(v, int) or isinstance(v, bool):
            raise self._bad(key, "a whole number")
        return v

    def number(self, key: str) -> float:
        v = self._get(key)
        if not _is_number(v) or v < 0:
            raise self._bad(key, "a number >= 0 (metres or m2, not text)")
        return float(v)

    def array(self, key: str, required: bool = True) -> list:
        v = self._get(key, required)
        if v is None:
            return []
        if not isinstance(v, list):
            raise self._bad(key, "a list")
        return v

    def outline(self, key: str = "outline") -> list[Point] | None:
        v = self._get(key, required=False)
        if v is None:
            return None
        ok = isinstance(v, list) and len(v) >= 3 and all(
            isinstance(p, list) and len(p) == 2 and all(_is_number(c) for c in p) for p in v
        )
        if not ok:
            raise self._bad(key, "a list of at least 3 [x, y] points in metres")
        return [(float(p[0]), float(p[1])) for p in v]

    def done(self) -> None:
        extra = [k for k in self.obj if k not in self.seen and not k.startswith("_")]
        if extra:
            raise GeometryResultError(
                f"{self.where}: unknown field(s) {sorted(extra)} "
                f"(prefix a key with '_' to add a comment)"
            )


def _room(obj, where: str) -> ResultRoom:
    r = _Reader(obj, where)
    room = ResultRoom(
        room_type=r.text("room_type"), area_m2=r.number("area_m2"),
        min_width_m=r.number("min_width_m"), has_facade_opening=r.boolean("has_facade_opening"),
        window_area_m2=r.number("window_area_m2"), outline=r.outline(),
        opens_onto=r.optional_choice("opens_onto", OPENS_ONTO),
        depth_from_window_m=r.optional_number("depth_from_window_m"),
    )
    r.done()
    return room


def _shaft(obj, where: str) -> tuple[float, float]:
    r = _Reader(obj, where)
    out = (r.number("width_m"), r.number("depth_m"))
    r.done()
    return out


def _unit(obj, where: str) -> ResultUnit:
    r = _Reader(obj, where)
    unit = ResultUnit(
        unit_id=r.text("unit_id"), typology_id=r.text("typology_id"),
        net_area_m2=r.number("net_area_m2"),
        connected_to_circulation=r.boolean("connected_to_circulation"),
        travel_distance_to_stair_m=r.number("travel_distance_to_stair_m"),
        depth_from_facade_m=r.number("depth_from_facade_m"),
        rooms=[_room(x, f"{where}.rooms[{i}]") for i, x in enumerate(r.array("rooms"))],
        outline=r.outline(),
        has_entrance_door=r.boolean("has_entrance_door", required=False),
        ventilation_shafts=[_shaft(x, f"{where}.ventilation_shafts[{i}]")
                            for i, x in enumerate(r.array("ventilation_shafts", required=False))],
    )
    r.done()
    return unit


def _level(obj, where: str) -> ResultLevel:
    r = _Reader(obj, where)
    level = r.any_integer("level")
    role = r.text("level_role")

    f = _Reader(r._get("footprint"), f"{where}.footprint")
    footprint = ResultFootprint(f.number("width_m"), f.number("depth_m"), f.number("area_m2"), f.outline())
    f.done()

    c = _Reader(r._get("core"), f"{where}.core")
    core = ResultCore(
        stair_count=c.integer("stair_count"), elevator_present=c.boolean("elevator_present"),
        width_m=c.number("width_m"), depth_m=c.number("depth_m"),
        components_fit_inside_core=c.boolean("components_fit_inside_core"), outline=c.outline(),
    )
    c.done()

    k = _Reader(r._get("circulation"), f"{where}.circulation")
    circulation = ResultCirculation(k.text("corridor_typology"), k.number("min_clear_width_m"))
    k.done()

    units = [_unit(x, f"{where}.units[{i}]") for i, x in enumerate(r.array("units"))]
    ids = [u.unit_id for u in units]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise GeometryResultError(f"{where}.units: duplicate unit_id(s) {dupes}")

    overlaps = []
    for i, x in enumerate(r.array("overlaps")):
        o = _Reader(x, f"{where}.overlaps[{i}]")
        overlaps.append(ResultOverlap(o.text("a"), o.text("b"), o.number("area_m2")))
        o.done()

    unplaced = []
    for i, x in enumerate(r.array("unplaced_units")):
        u = _Reader(x, f"{where}.unplaced_units[{i}]")
        unplaced.append(ResultUnplacedUnits(u.text("typology_id"), u.integer("count"), u.text("reason")))
        u.done()

    warnings = r.array("warnings")
    if not all(isinstance(w, str) and w.strip() for w in warnings):
        raise GeometryResultError(f"{where}.warnings: every warning must be non-empty text")

    r.done()
    return ResultLevel(level, role, footprint, core, circulation, units, overlaps, unplaced, warnings)


def parse_geometry_result(data: dict, brief: DesignBrief, source: str = "<dict>") -> GeometryResult:
    """Structurally validate `data` as a Geometry Result for `brief`.

    Raises GeometryResultError on the first problem. Does not judge the
    design itself -- see the module docstring.
    """
    r = _Reader(data, source)

    version = r.text("schema_version")
    if version != GEOMETRY_RESULT_SCHEMA_VERSION:
        raise GeometryResultError(
            f"{source}: schema_version is '{version}', this code reads "
            f"'{GEOMETRY_RESULT_SCHEMA_VERSION}'"
        )
    brief_id = r.text("brief_id")
    if brief_id != brief.brief_id:
        raise GeometryResultError(
            f"{source}: result is for brief '{brief_id}', but was loaded against "
            f"brief '{brief.brief_id}'"
        )
    brief_version = r.text("brief_schema_version")
    if brief_version != brief.schema_version:
        raise GeometryResultError(
            f"{source}: result was generated from Design Brief schema '{brief_version}', "
            f"but the brief is schema '{brief.schema_version}'"
        )

    g = _Reader(r._get("generator"), f"{source}.generator")
    generator = ResultGenerator(g.text("name"), g.text("version"))
    g.done()

    generated_at = r.text("generated_at")
    is_sample = bool(r.boolean("is_illustrative_sample", required=False))

    raw_levels = r.array("levels")
    if not raw_levels:
        raise GeometryResultError(f"{source}: 'levels' must contain at least one level")
    levels = [_level(x, f"{source}.levels[{i}]") for i, x in enumerate(raw_levels)]

    brief_roles = {lvl.level: lvl.level_role for lvl in brief.levels}
    seen_levels: set[int] = set()
    for lvl in levels:
        if lvl.level in seen_levels:
            raise GeometryResultError(f"{source}: level {lvl.level} appears more than once")
        seen_levels.add(lvl.level)
        if lvl.level not in brief_roles:
            raise GeometryResultError(
                f"{source}: level {lvl.level} does not exist in brief '{brief.brief_id}' "
                f"(brief levels: {sorted(brief_roles)})"
            )
        if lvl.level_role != brief_roles[lvl.level]:
            raise GeometryResultError(
                f"{source}: level {lvl.level} has level_role '{lvl.level_role}', the brief "
                f"says '{brief_roles[lvl.level]}'"
            )

    r.done()
    return GeometryResult(
        schema_version=version, brief_id=brief_id, brief_schema_version=brief_version,
        generator=generator, generated_at=generated_at, levels=levels,
        is_illustrative_sample=is_sample, source_file=source,
    )


def load_geometry_result(path: str | Path, brief: DesignBrief) -> GeometryResult:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise GeometryResultError(f"{path.name}: not valid JSON ({e})") from e
    return parse_geometry_result(data, brief, source=path.name)


def geometry_result_to_dict(result: GeometryResult) -> dict:
    return asdict(result)
