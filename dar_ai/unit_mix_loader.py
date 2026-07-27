"""
Dar.AI — Architectural Proposal Agent
Loads a city's unit-mix convention table from
data/unit_mix/morocco/<city>.json into a UnitMixConvention object.

Unlike zoning data (one CSV per city, many neighbourhood rows), unit-mix
data is one JSON file per city — the match is on filename, not an in-file
row lookup. Same discipline as config_loader.py: no fuzzy matching, exact
name match only, raise with the list of available cities on a miss.

This loader deliberately does NOT validate that typology_allocation/mix
shares sum to 1.0 — that would mean silently "fixing" the source data.
Shares are normalized at use time in massing.py instead, preserving
whatever the convention table actually says.

It DOES validate that every typology_id referenced anywhere in a file is
declared in that same file's own `typologies` list — that's a structural
integrity check (a typo/dangling reference is a bug in the data file
itself, not a legitimate "estimate"), not a judgment about the numbers.
"""

import json
import re
import unicodedata
from pathlib import Path

from .massing_schemas import (
    CirculationAllowance,
    LevelTypologyShare,
    LevelUseConvention,
    NetAreaRange,
    ParkingConvention,
    RatioTargetShare,
    Typology,
    UnitMixConvention,
    UnitMixRatioTarget,
)


class UnitMixConventionError(ValueError):
    """Raised when a city's unit-mix JSON is missing, malformed, or contains
    a typology_id reference not declared in that same file's typologies list."""


def _slugify(city: str) -> str:
    """Same normalization as scripts/generate_plot_report.py's slugify() --
    strips accents (e.g. "Salé" -> "sale") before collapsing to [a-z0-9_],
    so a city name pulled straight from plot/zoning data (which carries
    real accents) resolves to the same filename used on disk."""
    normalized = unicodedata.normalize("NFKD", city.strip())
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def load_unit_mix_convention(data_dir: str | Path, city: str) -> UnitMixConvention:
    """
    Loads data/unit_mix/morocco/<slugify(city)>.json.

    `city` must resolve (after slugify) to an exact filename match — e.g.
    "Casablanca" and "casablanca" both resolve to casablanca.json, but no
    fuzzy/partial matching is attempted beyond that normalization.
    """
    data_dir = Path(data_dir)
    path = data_dir / f"{_slugify(city)}.json"

    if not path.exists():
        available = ", ".join(sorted(p.stem for p in data_dir.glob("*.json")))
        raise UnitMixConventionError(
            f"{data_dir}: no unit-mix convention for city='{city}'. "
            f"Available: {available}"
        )

    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    typologies = [
        Typology(
            typology_id=t["typology_id"],
            label=t["label"],
            net_area_m2=NetAreaRange(**t["net_area_m2"]),
            efficiency_ratio=t["efficiency_ratio"],
            market_segment=t["market_segment"],
            readiness=t["readiness"],
            source=t["source"],
            last_updated=t["last_updated"],
            notes=t.get("notes"),
        )
        for t in raw["typologies"]
    ]
    known_typology_ids = {t.typology_id for t in typologies}

    def _check_typology_ref(typology_id: str, context: str) -> None:
        if typology_id not in known_typology_ids:
            raise UnitMixConventionError(
                f"{path}: {context} references unknown typology_id "
                f"'{typology_id}'. Declared typologies: "
                f"{', '.join(sorted(known_typology_ids))}"
            )

    level_use_conventions = []
    for l in raw["level_use_conventions"]:
        allocation = [
            LevelTypologyShare(
                typology_id=a["typology_id"],
                share_of_level_units=a["share_of_level_units"],
            )
            for a in l["typology_allocation"]
        ]
        for a in allocation:
            _check_typology_ref(
                a.typology_id, f"level_use_conventions[{l['level_role']}]"
            )
        level_use_conventions.append(
            LevelUseConvention(
                level_role=l["level_role"],
                default_use=l["default_use"],
                typology_allocation=allocation,
                gfa_m2=l.get("gfa_m2"),
                readiness=l["readiness"],
                source=l["source"],
                last_updated=l["last_updated"],
                notes=l.get("notes"),
            )
        )

    unit_mix_ratio_targets = []
    for r in raw["unit_mix_ratio_targets"]:
        mix = [
            RatioTargetShare(typology_id=m["typology_id"], target_share=m["target_share"])
            for m in r["mix"]
        ]
        for m in mix:
            _check_typology_ref(
                m.typology_id, f"unit_mix_ratio_targets[{r['project_intention']}]"
            )
        unit_mix_ratio_targets.append(
            UnitMixRatioTarget(
                project_intention=r["project_intention"],
                mix=mix,
                readiness=r["readiness"],
                source=r["source"],
                last_updated=r["last_updated"],
                notes=r.get("notes"),
            )
        )

    circulation_allowances = [
        CirculationAllowance(
            footprint_min_m2=c["building_footprint_size_m2"]["min"],
            footprint_max_m2=c["building_footprint_size_m2"]["max"],
            circulation_allowance_pct=c["circulation_allowance_pct"],
            readiness=c["readiness"],
            source=c["source"],
            last_updated=c["last_updated"],
            notes=c.get("notes"),
        )
        for c in raw["circulation_allowances"]
    ]

    p = raw["parking_convention"]
    parking_convention = ParkingConvention(
        parking_ratio_per_unit=p["parking_ratio_per_unit"],
        parking_gfa_per_space_m2=p["parking_gfa_per_space_m2"],
        underground_efficiency_ratio=p["underground_efficiency_ratio"],
        readiness=p["readiness"],
        source=p["source"],
        last_updated=p["last_updated"],
        notes=p.get("notes"),
    )

    return UnitMixConvention(
        city=city,
        schema_ref=raw.get("_schema_ref", ""),
        typologies=typologies,
        level_use_conventions=level_use_conventions,
        unit_mix_ratio_targets=unit_mix_ratio_targets,
        circulation_allowances=circulation_allowances,
        parking_convention=parking_convention,
    )
