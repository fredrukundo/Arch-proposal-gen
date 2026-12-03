"""
Dar.AI — Architectural Proposal Agent
Phase C1 schemas: the architectural rule library (input) and the
Architectural Design Brief (output) -- see
MVP/Architectural_Proposal_MVP_Updated.md §4.

Development Program = WHAT is to be built (Phase A/B, never recomputed here).
Design Brief = the Development Program + the explicit spatial rules
Grasshopper needs to design it (core, circulation, entrances, unit
placement, rooms, wet areas, daylight/openings, accessibility, walls).

Every rule value carries a RuleStatus so regulatory facts, configured
design choices, estimates and still-unknown values stay distinguishable
(the doc's data-provenance rule). A value nobody has supplied yet is
`status: "requires_review"` with `value: null` -- never a guessed number.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from .massing_schemas import LevelRole, NetAreaRange
from .schemas import DataReadiness

# 1.1 (2026-11-10): site gains explicit street-frontage / front-to-back
# fields; core_width_m / core_depth_m are resolved for lift vs. no lift; two
# new core rules (core_*_no_elevator_m).
# 1.2 (2026-11-10): BriefLevel.commercial_gross_area_m2 (fully commercial ground floors).
# 1.3 (2026-11-11): BriefUnitModule.room_program (which rooms a unit type contains).
# 1.4 (2026-11-11): new rule walls.unit_separating_wall_thickness_m.
# 1.5 (2026-11-11): room-layout rules (hall, toilet, bathroom/kitchen widths,
# studio main room, internal door width, window height).
# 1.6 (2026-11-13): new rule daylight_openings.window_sill_height_m (3D model).
# 1.7 (2026-11-23): BriefSite.plate_* (the floor plate the design uses, incl. a
# proposed shape for CES-governed footprints); new rules
# unit_placement.ces_footprint_shape and circulation.max_units_per_landing;
# corridor_typology / unit_access resolved per building.
# 1.8 (2026-11-23): new rule daylight_openings.light_well_min_width_m.
DESIGN_BRIEF_SCHEMA_VERSION = "1.9"

RuleStatus = Literal["verified", "configured", "estimated", "requires_review"]
RULE_STATUSES: tuple[str, ...] = ("verified", "configured", "estimated", "requires_review")

# Rule families, the rule names each must define, and the kind of value each
# accepts (checked by load_arch_rules whenever a value is present). Families
# 1-8 are the doc's §4 table; "walls" comes from §5 ("Create walls with
# thickness..."). Value kinds:
#   positive_number / positive_int -- > 0 (booleans rejected)
#   ratio        -- number in [0, 1]
#   boolean      -- true / false
#   string       -- non-empty text
#   string_list  -- non-empty list of non-empty text
#   angle_list   -- non-empty list of numbers in [0, 360)
#   ("choice", options) -- one of the listed strings
#
# Any rule's value may instead be a height schedule, for rules a regulation
# ties to building height (e.g. stair count):
#   {"by_above_ground_levels": [{"max_levels": 5, "value": 1},
#                               {"max_levels": null, "value": 2}]}
# Entries ascend by max_levels (a count of above-ground levels, ground floor
# included -- not an "R+N" label); the last is open-ended (null). Each value
# is checked against the rule's kind. build_design_brief resolves the
# schedule against the building's above_ground_levels, so a brief always
# carries a plain value.
RuleKind = str | tuple[str, tuple[str, ...]]
HEIGHT_SCHEDULE_KEY = "by_above_ground_levels"

RULE_SPECS: dict[str, dict[str, RuleKind]] = {
    "core": {
        "stair_count": "positive_int",
        "stair_type": "string",
        "elevator_required": "boolean",
        "core_width_m": "positive_number",
        "core_depth_m": "positive_number",
        # Stair-only core, used when elevator_required resolves to false. In a
        # BRIEF, core_width_m / core_depth_m always hold the size for THIS
        # building (build_design_brief swaps these in when there is no lift).
        "core_width_no_elevator_m": "positive_number",
        "core_depth_no_elevator_m": "positive_number",
    },
    "circulation": {
        "corridor_typology": ("choice", ("point_access", "single_loaded", "double_loaded")),
        "corridor_min_clear_width_m": "positive_number",
        "max_travel_distance_m": "positive_number",
        # More units than this on a residential floor -> the brief resolves
        # corridor_typology to double_loaded and unit_access to from_corridor.
        "max_units_per_landing": "positive_int",
    },
    "entrances": {
        "primary_entrance_side": ("choice", ("front", "side", "rear")),
        "unit_access": ("choice", ("from_corridor", "from_landing")),
    },
    "unit_placement": {
        "frontage_preference": "string_list",
        "permissible_rotations_deg": "angle_list",
        "unit_min_depth_m": "positive_number",
        "unit_max_depth_m": "positive_number",
        # How a CES-governed footprint (an area without a shape) is turned
        # into a floor plate. One option for now.
        "ces_footprint_shape": ("choice", ("full_frontage_reduced_depth",)),
    },
    "room_rules": {
        "bedroom_min_area_m2": "positive_number",
        "bedroom_min_width_m": "positive_number",
        "living_min_area_m2": "positive_number",
        "living_min_width_m": "positive_number",
        "kitchen_min_area_m2": "positive_number",
        "bathroom_min_area_m2": "positive_number",
        # Added for the room layout (Bucket 11). kitchen_* apply to a separate
        # (enclosed) kitchen; main_room_* to a studio's living + sleeping room.
        "kitchen_min_width_m": "positive_number",
        "bathroom_min_width_m": "positive_number",
        "toilet_min_area_m2": "positive_number",
        "toilet_min_width_m": "positive_number",
        "main_room_min_area_m2": "positive_number",
        "main_room_min_width_m": "positive_number",
        "hall_min_width_m": "positive_number",
        "internal_door_width_m": "positive_number",
        # Added 2026-11-23 (Bucket 16) from Casablanca's Arrete Municipal
        # Permanent, art. 63 / 73.
        "studio_kitchen_min_area_m2": "positive_number",
        "habitable_room_max_depth_ratio": "positive_number",
        "toilet_door_forbidden_into": "string_list",
    },
    "wet_areas": {
        "stack_wet_areas_vertically": "boolean",
        "kitchen_bathroom_adjacent": "boolean",
    },
    "daylight_openings": {
        "rooms_requiring_facade_opening": "string_list",
        "min_window_to_floor_area_ratio": "ratio",
        # Glazed height assumed when a window is sized to the ratio above.
        "window_height_m": "positive_number",
        # Height of the window sill above the floor, for the 3D model.
        "window_sill_height_m": "positive_number",
        # Smallest clear dimension of a light well (open to the sky) that
        # kitchens / bathrooms / WCs may take a window onto.
        "light_well_min_width_m": "positive_number",
        # Added 2026-11-23 (Bucket 16), Arrete Municipal Permanent arts. 31-33, 63.
        "kitchen_min_window_area_m2": "positive_number",
        "court_min_width_m": "positive_number",
        "ventilation_shaft_min_width_m": "positive_number",
        "ventilation_shaft_min_depth_m": "positive_number",
        "wet_rooms_require_ventilation": "boolean",
    },
    "accessibility": {
        "accessible_common_areas": "boolean",
        "accessible_unit_share": "ratio",
    },
    "walls": {
        "exterior_wall_thickness_m": "positive_number",
        "interior_wall_thickness_m": "positive_number",
        # Wall between two dwellings, and between a dwelling and the common
        # parts (stair core, landing). interior_wall_thickness_m is for
        # partitions INSIDE a dwelling only.
        "unit_separating_wall_thickness_m": "positive_number",
    },
}

REQUIRED_RULES: dict[str, tuple[str, ...]] = {
    family: tuple(specs) for family, specs in RULE_SPECS.items()
}


# Room kinds a unit room program may list. "main_room" is a studio's single
# living + sleeping room. "toilet" is a separate WC without shower. The
# existing room_rules minimums cover bedroom, living, kitchen (as a separate
# room) and bathroom only -- main_room, toilet and an open kitchen counter
# have NO minimum in the rule library, and none is invented here.
ROOM_TYPES: tuple[str, ...] = ("main_room", "living", "bedroom", "kitchen", "bathroom", "toilet")
ROOM_PROGRAM_STATUSES: tuple[str, ...] = ("verified", "configured", "estimated")


# --- Rule library (input side) -----------------------------------------------


@dataclass(frozen=True)
class RuleValue:
    value: Any                  # JSON scalar/list or height schedule; None only when status == "requires_review"
    status: RuleStatus
    source: str                 # citation (regulation, architect, company standard); required unless requires_review
    unit: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class RoomRequirement:
    """One kind of room a unit type contains, and how many."""
    room_type: str              # one of ROOM_TYPES
    count: int                  # >= 1
    # Kitchen only: True = its own enclosed room; False = an open counter
    # inside the living/main room (not a separate room); None = not decided.
    enclosed: bool | None = None
    notes: str | None = None


@dataclass(frozen=True)
class UnitRoomProgram:
    """Which rooms one unit typology contains (NOT their sizes -- only the
    room_rules minimums apply to sizes). Keyed by typology_id in the rule
    library's `unit_room_programs`. `open_points` are things the source left
    unclear; each one routes a brief using this typology to architect review."""
    typology_id: str
    rooms: list[RoomRequirement]
    status: RuleStatus          # verified / configured / estimated (never requires_review)
    source: str
    notes: str | None = None
    open_points: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ArchRuleLibrary:
    """Loaded contents of one data/arch_rules/<rule_set>.json file."""

    rule_set_id: str
    version: str
    typology: str
    applies_to_project_intentions: list[str]
    rules: dict[str, dict[str, RuleValue]]
    source_file: str
    unit_room_programs: dict[str, UnitRoomProgram] = field(default_factory=dict)


# --- Design Brief (output side) ----------------------------------------------


@dataclass(frozen=True)
class BriefSite:
    plot_id: str
    width_m: float
    depth_m: float
    area_m2: float
    front_setback_m: float
    rear_setback_m: float
    side_setback_m: float
    buildable_width_m: float     # setback-eroded rectangle (Phase A)
    buildable_depth_m: float
    footprint_area_m2: float     # GOVERNING footprint (Phase A) -- may be smaller than the rectangle
    footprint_source: Literal["ces", "setback"]
    # ORIENTATION, stated explicitly (schema 1.1). Phase A subtracts the
    # front and rear setbacks from `width_m` and the side setbacks from
    # `depth_m` (envelope.py), so in this model `width_m` is the dimension
    # PERPENDICULAR to the street (front to back) and `depth_m` runs ALONG
    # the street. These four fields restate the same numbers under
    # unambiguous names -- nothing is recomputed. Use these, not width/depth,
    # to orient the plan.
    street_frontage_m: float = 0.0              # = depth_m
    front_to_back_m: float = 0.0                # = width_m
    buildable_street_frontage_m: float = 0.0    # = buildable_depth_m
    buildable_front_to_back_m: float = 0.0      # = buildable_width_m
    # THE FLOOR PLATE THE DESIGN USES (schema 1.7). For a setback-governed
    # footprint it IS the buildable rectangle. For a CES-governed footprint
    # (an area smaller than the rectangle, no shape) it is a PROPOSED shape
    # from rules.unit_placement.ces_footprint_shape: the full buildable street
    # frontage, depth reduced so frontage x depth = footprint_area_m2. A
    # design assumption (estimated), not a zoning fact.
    plate_street_frontage_m: float = 0.0
    plate_front_to_back_m: float = 0.0
    plate_source: str = ""      # "setback_rectangle" or "ces_full_frontage_reduced_depth"


@dataclass(frozen=True)
class BriefBuilding:
    above_ground_levels: int
    floor_to_floor_m: float
    realized_height_m: float
    has_underground: bool
    typical_levels: list[int]
    typical_floor_repeat_count: int
    top_floor_condition: str


@dataclass(frozen=True)
class BriefUnitRequirement:
    typology_id: str
    count: int
    target_net_area_m2: float    # Phase B avg_area_m2 (= typology's typical net area)
    net_area_range_m2: NetAreaRange


@dataclass(frozen=True)
class BriefLevel:
    level: int
    level_role: LevelRole
    use: str
    gross_floor_area_m2: float
    repeats_typical_floor: bool
    units: list[BriefUnitRequirement] = field(default_factory=list)
    # Fully commercial ground floor only (no units): the whole floor area,
    # GROSS -- the stair core and the entrance to the flats above must still
    # be placed inside it.
    commercial_gross_area_m2: float | None = None


@dataclass(frozen=True)
class BriefUnitModule:
    """One reusable parametric unit component (doc §5: Studio, 1BR, 2BR, ...)."""
    typology_id: str
    label: str
    net_area_range_m2: NetAreaRange
    readiness: DataReadiness
    # The rooms this unit type contains, copied from the rule library. None
    # when the rule set has no room list for this typology_id (the brief is
    # then flagged for review; rooms cannot be drawn for it).
    room_program: UnitRoomProgram | None = None


@dataclass(frozen=True)
class BriefProvenance:
    development_program_schema_version: str
    rule_set_id: str
    rule_set_version: str
    rule_set_source: str
    phase_a_validation: str
    unit_mix_readiness: DataReadiness
    program_warnings: list[str] = field(default_factory=list)
    rules_requiring_review: list[str] = field(default_factory=list)  # "family.rule" paths


@dataclass(frozen=True)
class BriefReview:
    requires_architect_review: bool
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DesignBrief:
    schema_version: str
    brief_id: str
    site: BriefSite
    building: BriefBuilding
    levels: list[BriefLevel]
    unit_modules: list[BriefUnitModule]
    total_units: int
    rules: dict[str, dict[str, RuleValue]]
    provenance: BriefProvenance
    review: BriefReview
