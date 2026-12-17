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
