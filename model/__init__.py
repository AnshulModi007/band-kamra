"""Makes `model` importable the same way in both deployment layouts.

backend/build.py flattens model.py to the root of the zip, so `from model
import Room` finds a module.  AWS SAM keeps the directory structure, so the
same line finds this package instead.  Re-exporting here means the handlers
import identically either way, and nothing breaks between a local test and
a deployed function.
"""

from .model import (
    MOLAR_VOLUME_L,
    M_CO,
    EMISSION_FACTORS,
    VENTILATION,
    THRESHOLDS,
    Room,
    Fire,
    mgm3_to_ppm,
    ppm_to_mgm3,
    steady_state_mgm3,
    concentration_mgm3,
    concentration_ppm,
    time_to_ppm,
    peak_ppm,
    curve,
    assess,
    emission_factor_for_observed_peak,
    validate,
    demo,
    required_ach,
    stack_flow_m3s,
    window_gap_for_ach,
    ventilation_design,
    uncertainty,
    UNCERTAINTY,
    concentration_segments_ppm,
    peak_segments,
    time_to_ppm_segments,
    smouldering_segments,
    SMOULDER,
    sensitivity,
)
