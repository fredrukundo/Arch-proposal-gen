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
]