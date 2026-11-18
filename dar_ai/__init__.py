from .schemas import BuildableEnvelope, RectangularParcel, Setbacks, ZoningConfig
from .envelope import InfeasibleZoningError, compute_buildable_envelope

# --- Stage 3: massing & unit-mix engine ---
from .massing_schemas import (
    CirculationAllowance,
    LevelProgram,
    LevelTypologyShare,
    LevelUseConvention,
    MassingProgram,
    NetAreaRange,
    ParkingConvention,
    RatioTargetShare,
    Typology,
    UnitAllocation,
    UnitMixConvention,
    UnitMixRatioTarget,
)
from .unit_mix_loader import UnitMixConventionError, load_unit_mix_convention
from .massing import MassingInfeasibleError, compute_massing_program

# --- Development Program (Phase A/B contract) + Phase C1 Design Brief ---
from .development_program import (
    DevelopmentProgram,
    PlotInfo,
    build_development_program,
    development_program_to_dict,
)
from .design_brief_schemas import ArchRuleLibrary, DesignBrief, RuleValue
from .design_brief import (
    ArchRulesError,
    build_design_brief,
    design_brief_to_dict,
    load_arch_rules,
    validate_design_brief,
)

# --- Geometry Result (Grasshopper -> Python return contract) ---
from .geometry_result import (
    GEOMETRY_RESULT_SCHEMA_VERSION,
    GeometryResult,
    GeometryResultError,
    geometry_result_to_dict,
    load_geometry_result,
    parse_geometry_result,
)

# --- QC Layer 2 (floor-plan checks on a Geometry Result) ---
from .floorplan_qc import (
    FLOORPLAN_QC_SCHEMA_VERSION,
    QCFinding,
    QCReport,
    qc_report_to_dict,
    run_floorplan_qc,
)

# --- LEVELS DETAILS table (page 3 of the reference deck; presentation only) ---
from .levels_details import (
    LEVELS_DETAILS_SCHEMA_VERSION,
    LevelsDetails,
    build_levels_details,
    levels_details_to_dict,
    render_levels_details_html,
    render_levels_details_text,
)

# --- Floor-plan generator, step 1: block plan from a Design Brief ---
from .floorplan_generator import (
    FloorLayout,
    generate_floor_layout,
    generate_geometry_result,
)
from .floorplan_drawing import build_rhino_job, render_floor_plan_svg

# --- 3D massing model + isometric view ---
from .building_model import BuildingModel, build_building_model, render_isometric_svg

# --- Architectural Proposal sheet (page 3 of the reference deck) ---
from .proposal_sheet import render_proposal_sheet_svg

__all__ = [
    # Stage 2
    "BuildableEnvelope",
    "RectangularParcel",
    "Setbacks",
    "ZoningConfig",
    "InfeasibleZoningError",
    "compute_buildable_envelope",
    # Stage 3
    "CirculationAllowance",
    "LevelProgram",
    "LevelTypologyShare",
    "LevelUseConvention",
    "MassingProgram",
    "NetAreaRange",
    "ParkingConvention",
    "RatioTargetShare",
    "Typology",
    "UnitAllocation",
    "UnitMixConvention",
    "UnitMixRatioTarget",
    "UnitMixConventionError",
    "load_unit_mix_convention",
    "MassingInfeasibleError",
    "compute_massing_program",
    # Development Program
    "DevelopmentProgram",
    "PlotInfo",
    "build_development_program",
    "development_program_to_dict",
    # Phase C1
    "ArchRuleLibrary",
    "DesignBrief",
    "RuleValue",
    "ArchRulesError",
    "build_design_brief",
    "design_brief_to_dict",
    "load_arch_rules",
    "validate_design_brief",
    # Geometry Result (return contract)
    "GEOMETRY_RESULT_SCHEMA_VERSION",
    "GeometryResult",
    "GeometryResultError",
    "geometry_result_to_dict",
    "load_geometry_result",
    "parse_geometry_result",
    # QC Layer 2
    "FLOORPLAN_QC_SCHEMA_VERSION",
    "QCFinding",
    "QCReport",
    "qc_report_to_dict",
    "run_floorplan_qc",
    # Levels Details table
    "LEVELS_DETAILS_SCHEMA_VERSION",
    "LevelsDetails",
    "build_levels_details",
    "levels_details_to_dict",
    "render_levels_details_html",
    "render_levels_details_text",
    # Floor-plan generator
    "FloorLayout",
    "generate_floor_layout",
    "generate_geometry_result",
    "build_rhino_job",
    "render_floor_plan_svg",
    # 3D massing model
    "BuildingModel",
    "build_building_model",
    "render_isometric_svg",
    # Proposal sheet
    "render_proposal_sheet_svg",
]