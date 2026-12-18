"""
Band Kamra - carbon monoxide build-up in a closed room.

PHYSICS
-------
Treat the room as a single well-mixed control volume (a CSTR). The CO mass
balance over the room is

    V dC/dt = E - Q*C,        with Q = ACH * V

    V    room volume                      [m3]
    C    CO concentration                 [mg/m3]
    E    CO emission rate from the fire   [mg/h]
    Q    volumetric ventilation rate      [m3/h]
    ACH  air changes per hour             [1/h]

For constant E and C(0) = C0 this integrates to

    C(t) = C_ss + (C0 - C_ss) * exp(-ACH * t),     C_ss = E / (ACH * V)

C_ss is the steady state the room settles at if the fire burns long enough.
Note that C_ss does NOT depend on how long you burn - only on how fast CO is
produced versus how fast the room exchanges air. A sealed room has a very
small ACH, so C_ss becomes very large.

When the fuel runs out, E drops to zero and the room decays towards zero with
the same time constant 1/ACH. So the peak is always at the moment the fire
dies, or at steady state, whichever comes first.

The well-mixed assumption is supported by the BAM/BfR chamber tests, which
found CO spread fairly evenly through the test room (SOURCES.md section 5).

Pure standard library on purpose: this file drops straight into a Lambda with
no packaging, no layers, no numpy.
"""

import math
import random
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------

MOLAR_VOLUME_L = 24.45   # L/mol, ideal gas at 25 C and 1 atm
M_CO = 28.01             # g/mol, molar mass of carbon monoxide


def mgm3_to_ppm(c_mgm3: float) -> float:
    """Convert mg/m3 to ppm by volume at 25 C, 1 atm."""
    return c_mgm3 * MOLAR_VOLUME_L / M_CO


def ppm_to_mgm3(ppm: float) -> float:
    """Convert ppm by volume to mg/m3 at 25 C, 1 atm."""
    return ppm * M_CO / MOLAR_VOLUME_L


# --------------------------------------------------------------------------
# Inputs: fuel, ventilation, thresholds.  Every number is cited in SOURCES.md
# --------------------------------------------------------------------------

# CO emission factor, grams of CO per kg of fuel burned.
# Published charcoal values span 35-600 g/kg because stove design and air
# supply change how completely the fuel burns. See SOURCES.md section 1.
# "charcoal_calibrated" is not taken from the literature range directly. It is
# back-solved from the BAM/BfR chamber experiment by validate() below, which is
# why it is the default: it is the one value tied to a measured result rather
# than to the midpoint of a wide range.
EMISSION_FACTORS = {
    "charcoal_low":        35.0,   # cleanest published stove
    "charcoal_calibrated": 130.0,  # fits the BAM/BfR chamber test  <- default
    "charcoal_high":       350.0,  # starved, smouldering fire
}

# Air changes per hour. SOURCES.md section 3.
# 0.7 is the measured figure for a bedroom with door and window closed.
VENTILATION = {
    "sealed":       0.3,   # old room, everything shut
    "closed":       0.7,   # door and window closed  <- default
    "window_ajar":  2.0,   # ASSUMPTION
    "window_open":  5.0,   # ASSUMPTION
}

# Alert thresholds in ppm. SOURCES.md section 4.
THRESHOLDS = [
    (30,   "CAUTION",  "Above the WHO 1-hour guideline. Open a window."),
    (87,   "DANGER",   "Above the WHO 15-minute guideline. Ventilate now."),
    (400,  "CRITICAL", "Emergency exposure level. Put the fire out."),
    (800,  "LETHAL",   "Unconsciousness risk within ~2 hours."),
    (1500, "LETHAL",   "Survivable for roughly 10 minutes."),
]


@dataclass
class Room:
    """A rectangular room."""
    length_m: float
    width_m: float
    height_m: float

    @property
    def volume_m3(self) -> float:
        return self.length_m * self.width_m * self.height_m


@dataclass
class Fire:
    """A fuel load burning at a steady rate."""
    fuel_mass_kg: float          # how much charcoal was loaded
    burn_rate_kg_h: float        # how fast it burns.  ASSUMPTION: 0.4 kg/h
    emission_factor_g_kg: float  # g CO per kg fuel

    @property
    def emission_mg_h(self) -> float:
        """CO production rate E, in mg/h.

        g/kg * kg/h = g/h, then * 1000 to get mg/h.
        """
        return self.emission_factor_g_kg * self.burn_rate_kg_h * 1000.0

    @property
    def burn_duration_h(self) -> float:
        """How long the fuel lasts before it is spent."""
        return self.fuel_mass_kg / self.burn_rate_kg_h


# --------------------------------------------------------------------------
# Core model
# --------------------------------------------------------------------------

def steady_state_mgm3(emission_mg_h: float, volume_m3: float, ach: float) -> float:
    """C_ss = E / (ACH * V).  Infinite if there is no ventilation at all."""
    if ach <= 0:
        return float("inf")
    return emission_mg_h / (ach * volume_m3)


def concentration_mgm3(t_h: float, room: Room, fire: Fire, ach: float) -> float:
    """CO concentration at time t_h hours after the fire is lit.

    Two phases:
      1. while the fuel lasts, the room fills towards C_ss
      2. once the fuel is spent, E = 0 and the room decays towards zero
    """
    if t_h <= 0:
        return 0.0

    v = room.volume_m3
    burn_h = fire.burn_duration_h

    # --- phase 1: fire burning ---
    t_burn = min(t_h, burn_h)

    if ach <= 0:
        # No ventilation at all. Nothing leaves, so CO just piles up:
        #   V dC/dt = E  ->  C = E t / V
        c = fire.emission_mg_h * t_burn / v
    else:
        c_ss = steady_state_mgm3(fire.emission_mg_h, v, ach)
        c = c_ss * (1.0 - math.exp(-ach * t_burn))

    # --- phase 2: fuel spent, room clearing ---
    if t_h > burn_h:
        c *= math.exp(-ach * (t_h - burn_h))

    return c


def concentration_ppm(t_h: float, room: Room, fire: Fire, ach: float) -> float:
    return mgm3_to_ppm(concentration_mgm3(t_h, room, fire, ach))


def time_to_ppm(target_ppm: float, room: Room, fire: Fire, ach: float):
    """Hours until the room first reaches target_ppm, or None if it never does.

    Solved analytically rather than by stepping through time.  Inverting
        C(t) = C_ss (1 - exp(-ACH t))
    gives
        t = -ln(1 - C/C_ss) / ACH

    Returns None in two cases: the target is above the steady state the room
    can ever reach, or the fuel runs out before the room gets there.
    """
    c_target = ppm_to_mgm3(target_ppm)
    v = room.volume_m3

    if ach <= 0:
        t = c_target * v / fire.emission_mg_h
    else:
        c_ss = steady_state_mgm3(fire.emission_mg_h, v, ach)
        if c_target >= c_ss:
            return None          # room never gets that bad
        t = -math.log(1.0 - c_target / c_ss) / ach

    if t > fire.burn_duration_h:
        return None              # fire dies first
    return t


def peak_ppm(room: Room, fire: Fire, ach: float) -> float:
    """Highest concentration reached, which is always at burn-out."""
    return concentration_ppm(fire.burn_duration_h, room, fire, ach)


def curve(room: Room, fire: Fire, ach: float, hours: float = 8.0, points: int = 200):
    """Return (times_h, ppm) for plotting on the front end."""
    step = hours / (points - 1)
    times = [i * step for i in range(points)]
    return times, [concentration_ppm(t, room, fire, ach) for t in times]


def assess(room: Room, fire: Fire, ach: float) -> dict:
    """The whole answer for one scenario, ready to return as JSON."""
    crossings = {}
    for ppm, level, message in THRESHOLDS:
        t = time_to_ppm(ppm, room, fire, ach)
        if t is not None:
            crossings[ppm] = {
                "level": level,
                "message": message,
                "minutes": round(t * 60),
            }

    peak = peak_ppm(room, fire, ach)
    worst = "SAFE"
    for ppm, level, _ in THRESHOLDS:
        if peak >= ppm:
            worst = level

    return {
        "room_volume_m3": round(room.volume_m3, 1),
        "emission_mg_h": round(fire.emission_mg_h),
        "burn_duration_h": round(fire.burn_duration_h, 2),
        "ach": ach,
        "peak_ppm": round(peak),
        "worst_level": worst,
        "crossings": crossings,
    }


# --------------------------------------------------------------------------
# Ventilation design: run the mass balance backwards
# --------------------------------------------------------------------------
#
# The forward model answers "how bad does it get with this window?".
# The design question runs the other way: "how much ventilation keeps the
# peak under a target?".
#
# Peak (at burn-out, time t_b) is
#
#     C_peak = E / (V * ACH) * (1 - exp(-ACH * t_b))
#
# and f(x) = (1 - exp(-x t_b)) / x is strictly decreasing for x > 0, so the
# peak falls monotonically as ACH rises.  That makes bisection on ACH safe:
# there is exactly one crossing and it always converges.

def required_ach(room: Room, fire: Fire, target_ppm: float,
                 ach_max: float = 200.0, tol: float = 1e-3):
    """Smallest ACH that keeps the peak at or below target_ppm, or None."""
    if peak_ppm(room, fire, ach_max) > target_ppm:
        return None
    lo, hi = 0.0, ach_max
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if peak_ppm(room, fire, mid) > target_ppm:
            lo = mid
        else:
            hi = mid
    return hi


# --------------------------------------------------------------------------
# Turning an air-change rate into a window gap: the stack effect
# --------------------------------------------------------------------------
#
# On a cold night the room is warmer than outside.  Warm air is less dense,
# so it leaves through the top of an open window while cold air enters at the
# bottom.  For a single opening this buoyancy-driven flow is (BS 5925:1991,
# CIBSE AM10 - see SOURCES.md section 7):
#
#     Q = (Cd * A / 3) * sqrt( g * h * dT / T_mean )
#
#     Q       volumetric flow            [m3/s]
#     Cd      discharge coefficient      ~0.61 for a sharp-edged opening
#     A       opening area = w * h       [m2]
#     h       height of the opening      [m]
#     dT      T_in - T_out               [K]
#     T_mean  mean absolute temperature  [K]
#
# For a window of fixed height opened by a gap of width w, Q is linear in w,
# so the inversion is exact.  Colder outside -> larger dT -> more flow per
# centimetre of gap.  Winter makes ventilation easier, not harder.

G = 9.81            # m/s2
CD_OPENING = 0.61   # sharp-edged opening


def stack_flow_m3s(gap_width_m: float, opening_height_m: float,
                   t_in_c: float, t_out_c: float, cd: float = CD_OPENING) -> float:
    """Buoyancy-driven flow through one opening, m3/s.  Zero if no dT."""
    dt = t_in_c - t_out_c
    if dt <= 0 or gap_width_m <= 0 or opening_height_m <= 0:
        return 0.0
    t_mean = 0.5 * (t_in_c + t_out_c) + 273.15
    area = gap_width_m * opening_height_m
    return cd * area / 3.0 * math.sqrt(G * opening_height_m * dt / t_mean)


def window_gap_for_ach(room: Room, ach: float, window_height_m: float,
                       t_in_c: float, t_out_c: float, cd: float = CD_OPENING):
    """Window gap width (m) whose stack-effect flow alone gives `ach`.

    None if the room is not warmer than outside: no buoyancy, no flow.
    """
    dt = t_in_c - t_out_c
    if dt <= 0:
        return None
    q = ach * room.volume_m3 / 3600.0                       # m3/h -> m3/s
    t_mean = 0.5 * (t_in_c + t_out_c) + 273.15
    per_metre = cd * window_height_m / 3.0 * math.sqrt(
        G * window_height_m * dt / t_mean)                  # m3/s per m of gap
    return q / per_metre


def ventilation_design(room: Room, fire: Fire, target_ppm: float = 87,
                       window_height_m: float = 1.2, window_width_m: float = 1.0,
                       t_in_c: float = 20.0, t_out_c: float = 8.0,
                       baseline_ach: float = None) -> dict:
    """How wide a window gap keeps this room under target_ppm?

    The closed room already leaks some air (baseline_ach, default the
    'closed' setting).  The window only has to supply the rest.

    t_in_c = 20 C is an ASSUMPTION for a room heated by an angithi;
    t_out_c should come from the night's forecast minimum when known.
    """
    if baseline_ach is None:
        baseline_ach = VENTILATION["closed"]

    total = required_ach(room, fire, target_ppm)
    from_window = None if total is None else max(0.0, total - baseline_ach)
    gap = (None if from_window is None
           else window_gap_for_ach(room, from_window, window_height_m,
                                   t_in_c, t_out_c))

    return {
        "target_ppm": target_ppm,
        "required_ach": None if total is None else round(total, 1),
        "window_ach": None if from_window is None else round(from_window, 1),
        "window_gap_cm": None if gap is None else round(gap * 100),
        "window_width_cm": round(window_width_m * 100),
        "window_height_cm": round(window_height_m * 100),
        "achievable": gap is not None and gap <= window_width_m,
        "t_in_c": t_in_c,
        "t_out_c": t_out_c,
    }


# --------------------------------------------------------------------------
# Uncertainty: Monte Carlo over the inputs we are least sure of
# --------------------------------------------------------------------------
#
# A single number hides how much we do not know.  Each input below is drawn
# from a triangular distribution (low, most likely, high), the model is run
# for every draw, and the spread of answers is reported.  Seeded, so the same
# room always gives the same band.

UNCERTAINTY = {
    # Back-solved range from the BAM/BfR chamber test (SOURCES.md section 5).
    "emission_factor_g_kg": (108.0, 130.0, 151.0),
    # ASSUMPTION - no published angithi burn rate.  The widest band.
    "burn_rate_kg_h":       (0.25, 0.40, 0.60),
    # ASSUMPTION - real rooms leak more or less than the nominal setting.
    "ach_multiplier":       (0.6, 1.0, 1.6),
}


def _percentile(sorted_values, p):
    """Linear-interpolated percentile of an already sorted list."""
    if not sorted_values:
        return None
    k = (len(sorted_values) - 1) * p
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return sorted_values[int(k)]
    a, b = sorted_values[lo], sorted_values[hi]
    if math.isinf(a) or math.isinf(b):
        return math.inf
    return a + (b - a) * (k - lo)


def uncertainty(room: Room, fire: Fire, ach: float, target_ppm: float = 400,
                hours: float = 8.0, points: int = 200,
                samples: int = 150, seed: int = 42) -> dict:
    """P10 / P50 / P90 of time-to-target, and a P10-P90 band for the curve."""
    rng = random.Random(seed)
    ef_lo, ef_mode, ef_hi = UNCERTAINTY["emission_factor_g_kg"]
    br_lo, br_mode, br_hi = UNCERTAINTY["burn_rate_kg_h"]
    am_lo, am_mode, am_hi = UNCERTAINTY["ach_multiplier"]

    step = hours / (points - 1)
    times = [i * step for i in range(points)]
    columns = [[] for _ in times]
    minutes = []

    for _ in range(samples):
        # random.triangular takes (low, high, mode) - note the order.
        f = Fire(fire.fuel_mass_kg,
                 rng.triangular(br_lo, br_hi, br_mode),
                 rng.triangular(ef_lo, ef_hi, ef_mode))
        a = ach * rng.triangular(am_lo, am_hi, am_mode)
        for i, t in enumerate(times):
            columns[i].append(concentration_ppm(t, room, f, a))
        t_hit = time_to_ppm(target_ppm, room, f, a)
        minutes.append(math.inf if t_hit is None else t_hit * 60)

    minutes.sort()
    low, high = [], []
    for col in columns:
        col.sort()
        low.append(_percentile(col, 0.10))
        high.append(_percentile(col, 0.90))

    def _clean(m):
        return None if m is None or math.isinf(m) else round(m)

    return {
        "target_ppm": target_ppm,
        "samples": samples,
        "minutes_p10": _clean(_percentile(minutes, 0.10)),
        "minutes_p50": _clean(_percentile(minutes, 0.50)),
        "minutes_p90": _clean(_percentile(minutes, 0.90)),
        "share_reaching_target": round(
            sum(1 for m in minutes if not math.isinf(m)) / samples, 2),
        "band_hours": times,
        "band_low_ppm": low,
        "band_high_ppm": high,
    }


# --------------------------------------------------------------------------
# Time-varying emission: a fire that changes character as it dies
# --------------------------------------------------------------------------
#
# The core model holds E constant until the fuel is gone.  A real angithi
# does not burn like that: late in the burn the glowing bed is starved of
# air and smoulders, burning more slowly but turning a larger share of its
# carbon into CO instead of CO2.
#
# For any emission profile made of constant-E segments the CSTR solution is
# still exact.  Each segment simply starts from where the last one ended:
#
#     C(t) = C_ss,i + (C_start,i - C_ss,i) * exp(-ACH * (t - t_i))
#
# so no numerical integration (and no step-size error) is needed.

def _cstr_step(c0, emission_mg_h, volume_m3, ach, dt_h):
    """Advance the well-mixed room by dt_h at constant emission."""
    if ach <= 0:
        return c0 + emission_mg_h / volume_m3 * dt_h
    c_ss = emission_mg_h / (ach * volume_m3)
    return c_ss + (c0 - c_ss) * math.exp(-ach * dt_h)


def concentration_segments_ppm(t_h, room, segments, ach):
    """CO at time t_h for an emission profile [(duration_h, E_mg_h), ...]."""
    c, t0 = 0.0, 0.0
    for duration, emission in segments:
        if t_h <= t0:
            break
        c = _cstr_step(c, emission, room.volume_m3, ach,
                       min(t_h - t0, duration))
        t0 += duration
    if t_h > t0:
        c = _cstr_step(c, 0.0, room.volume_m3, ach, t_h - t0)
    return mgm3_to_ppm(c)


def peak_segments(room, segments, ach):
    """(peak ppm, hour of peak).

    Within a segment C moves monotonically towards that segment's steady
    state, so the maximum can only sit at a segment boundary.
    """
    best, best_t, t = 0.0, 0.0, 0.0
    for duration, _ in segments:
        t += duration
        c = concentration_segments_ppm(t, room, segments, ach)
        if c > best:
            best, best_t = c, t
    return best, best_t


def time_to_ppm_segments(target_ppm, room, segments, ach):
    """First time the room reaches target_ppm, solved exactly per segment."""
    target = ppm_to_mgm3(target_ppm)
    c, t0 = 0.0, 0.0
    for duration, emission in segments:
        c_end = _cstr_step(c, emission, room.volume_m3, ach, duration)
        if c < target <= c_end:
            if ach <= 0:
                return t0 + (target - c) * room.volume_m3 / emission
            c_ss = emission / (ach * room.volume_m3)
            return t0 - math.log((c_ss - target) / (c_ss - c)) / ach
        c, t0 = c_end, t0 + duration
    return None


# ASSUMPTIONS for the smouldering scenario - see SOURCES.md section 10.
# With these values the two phases' emission factors come out at about
# 81 g/kg (flaming) and 244 g/kg (smouldering): the first inside the
# published range for Asian charcoal stoves (35-198), the second inside the
# published range for smouldering char (98-495).
SMOULDER = {
    "mass_fraction": 0.3,   # the last 30% of the charcoal smoulders
    "rate_ratio": 0.5,      # at half the flaming burn rate
    "ef_ratio": 3.0,        # making three times the CO per kg
}


def smouldering_segments(fire: Fire, mass_fraction: float = None,
                         rate_ratio: float = None, ef_ratio: float = None):
    """Two-phase emission profile that conserves the total CO released.

    The mass-weighted mean emission factor is held at the calibrated value,
    so exactly as much CO comes off as in the constant model and the chamber
    calibration still holds.  Only *when* the CO is released changes.

        (1 - phi) * EF_f + phi * EF_s = EF,   EF_s = k * EF_f
        =>  EF_f = EF / ((1 - phi) + phi * k)
    """
    phi = SMOULDER["mass_fraction"] if mass_fraction is None else mass_fraction
    rho = SMOULDER["rate_ratio"] if rate_ratio is None else rate_ratio
    k = SMOULDER["ef_ratio"] if ef_ratio is None else ef_ratio

    ef_flaming = fire.emission_factor_g_kg / ((1 - phi) + phi * k)
    ef_smoulder = ef_flaming * k
    rate_flaming = fire.burn_rate_kg_h
    rate_smoulder = rate_flaming * rho

    return [
        (fire.fuel_mass_kg * (1 - phi) / rate_flaming,
         ef_flaming * rate_flaming * 1000.0),
        (fire.fuel_mass_kg * phi / rate_smoulder,
         ef_smoulder * rate_smoulder * 1000.0),
    ]


# --------------------------------------------------------------------------
# Sensitivity: which assumption moves the answer most?
# --------------------------------------------------------------------------
#
# One-at-a-time: swing each uncertain input to its low and high value while
# holding the others at their most likely value, and record the peak.  The
# input with the widest swing is the one most worth measuring - which is how
# this analysis decides where effort should go next.

def sensitivity(room: Room, fire: Fire, ach: float) -> dict:
    """Peak-ppm swing for each uncertain input, widest first (tornado data)."""
    ef_lo, _, ef_hi = UNCERTAINTY["emission_factor_g_kg"]
    br_lo, _, br_hi = UNCERTAINTY["burn_rate_kg_h"]
    am_lo, _, am_hi = UNCERTAINTY["ach_multiplier"]

    def peak(ef=None, br=None, mult=1.0):
        f = Fire(fire.fuel_mass_kg,
                 br if br is not None else fire.burn_rate_kg_h,
                 ef if ef is not None else fire.emission_factor_g_kg)
        return round(peak_ppm(room, f, ach * mult))

    rows = [
        {"input": "emission_factor_g_kg", "low": ef_lo, "high": ef_hi,
         "peak_at_low": peak(ef=ef_lo), "peak_at_high": peak(ef=ef_hi)},
        {"input": "burn_rate_kg_h", "low": br_lo, "high": br_hi,
         "peak_at_low": peak(br=br_lo), "peak_at_high": peak(br=br_hi)},
        {"input": "ach_multiplier", "low": am_lo, "high": am_hi,
         "peak_at_low": peak(mult=am_lo), "peak_at_high": peak(mult=am_hi)},
    ]
    for r in rows:
        r["swing_ppm"] = abs(r["peak_at_high"] - r["peak_at_low"])
    rows.sort(key=lambda r: r["swing_ppm"], reverse=True)

    return {"baseline_peak_ppm": round(peak_ppm(room, fire, ach)), "rows": rows}


# --------------------------------------------------------------------------
# Calibration and validation against the published chamber experiment
# --------------------------------------------------------------------------

def emission_factor_for_observed_peak(observed_ppm: float, room: Room,
                                      fuel_mass_kg: float,
                                      burn_rate_kg_h: float,
                                      ach: float) -> float:
    """Back-solve the emission factor that reproduces a measured peak.

    The model is linear in E, so run it once with EF = 1 g/kg and scale.
    This is how we check our emission factor against a real experiment
    instead of just picking a number from a range.
    """
    probe = Fire(fuel_mass_kg, burn_rate_kg_h, 1.0)
    unit_peak = peak_ppm(room, probe, ach)
    return observed_ppm / unit_peak


def validate() -> None:
    """Compare the model against the BAM / BfR chamber test.

    They burned 800 g of charcoal in a 19 m3 chamber and reported
    over 3000 ppm after about two hours of open burning, and 750-1100 ppm
    for the closed-garage case.  SOURCES.md section 5.

    We do not have their burn rate, so we report the emission factor each
    observation implies and check it lands inside the published range.
    """
    chamber = Room(3.0, 2.5, 2.53)      # 19.0 m3
    fuel_kg = 0.8
    burn_rate = 0.4                     # kg/h -> 800 g lasts 2 hours

    print("=" * 66)
    print("VALIDATION against BAM / BfR chamber test")
    print("=" * 66)
    print(f"chamber volume   : {chamber.volume_m3:.1f} m3")
    print(f"charcoal         : {fuel_kg} kg over {fuel_kg/burn_rate:.1f} h")
    print()

    print("Emission factor implied by each reported observation:")
    print(f"{'observed':>12}  {'ACH':>5}  {'implied EF':>12}   published 35-600 g/kg")
    print("-" * 66)
    for observed, ach in [(3000, 0.3), (3000, 0.7), (1100, 0.7), (750, 0.7)]:
        ef = emission_factor_for_observed_peak(observed, chamber, fuel_kg,
                                               burn_rate, ach)
        ok = "yes" if 35 <= ef <= 600 else "NO"
        print(f"{observed:>9} ppm  {ach:>5}  {ef:>9.0f} g/kg   in range: {ok}")

    print()
    ef = EMISSION_FACTORS["charcoal_calibrated"]
    print(f"Forward check with our calibrated EF = {ef:.0f} g/kg:")
    print(f"(BAM reported over 3000 ppm in this chamber after ~2 h)")
    print("-" * 66)
    for name, ach in VENTILATION.items():
        fire = Fire(fuel_kg, burn_rate, ef)
        print(f"{name:>12} (ACH {ach:>3}) -> peak {peak_ppm(chamber, fire, ach):>6.0f} ppm")
    print()


def demo() -> None:
    """A realistic Indian bedroom with an angithi left burning overnight."""
    room = Room(3.5, 3.0, 3.0)                       # 31.5 m3
    fire = Fire(fuel_mass_kg=1.2,
                burn_rate_kg_h=0.4,
                emission_factor_g_kg=EMISSION_FACTORS["charcoal_calibrated"])

    print("=" * 66)
    print("SCENARIO: angithi in a closed bedroom")
    print("=" * 66)
    print(f"room    : 3.5 x 3.0 x 3.0 m = {room.volume_m3:.1f} m3")
    print(f"angithi : {fire.fuel_mass_kg} kg charcoal, burns {fire.burn_duration_h:.1f} h")
    print(f"CO rate : {fire.emission_mg_h/1000:.0f} g/h")
    print()

    for name, ach in VENTILATION.items():
        result = assess(room, fire, ach)
        print(f"--- {name}  (ACH = {ach}) ---")
        print(f"    peak {result['peak_ppm']} ppm  [{result['worst_level']}]")
        for ppm, info in result["crossings"].items():
            print(f"    {ppm:>4} ppm after {info['minutes']:>3} min  {info['level']}")
        if not result["crossings"]:
            print("    stays below every alert threshold")
        print()


if __name__ == "__main__":
    validate()
    demo()
    print("Band Kamra estimates risk. It is NOT a substitute for a CO detector.")
