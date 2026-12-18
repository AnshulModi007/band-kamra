"""
Tests for the Band Kamra model.

These check physics, not just that code runs: mass-balance identities,
that the analytic inversions really are inverses, monotonicity the design
calculation relies on, and that the calibrated emission factor still sits
inside the range the chamber experiment implies.

    python -m unittest discover -s tests -v
"""

import json
import math
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "backend"))

import model.model as m                              # noqa: E402
from model import (                                   # noqa: E402
    Room, Fire, EMISSION_FACTORS, VENTILATION,
    mgm3_to_ppm, ppm_to_mgm3, steady_state_mgm3, concentration_mgm3,
    concentration_ppm, time_to_ppm, peak_ppm, required_ach,
    stack_flow_m3s, window_gap_for_ach, ventilation_design, uncertainty,
    emission_factor_for_observed_peak,
)

EF = EMISSION_FACTORS["charcoal_calibrated"]
BEDROOM = Room(3.5, 3.0, 3.0)                 # 31.5 m3
ANGITHI = Fire(1.2, 0.4, EF)                  # burns 3 h


class UnitConversion(unittest.TestCase):

    def test_round_trip(self):
        for ppm in (1, 87, 400, 3000):
            self.assertAlmostEqual(mgm3_to_ppm(ppm_to_mgm3(ppm)), ppm, places=9)

    def test_known_value(self):
        # WHO quotes 100 mg/m3 as about 87 ppm at 25 C.
        self.assertAlmostEqual(mgm3_to_ppm(100), 87.3, delta=0.1)


class MassBalance(unittest.TestCase):

    def test_steady_state_formula(self):
        ach = 0.7
        expected = ANGITHI.emission_mg_h / (ach * BEDROOM.volume_m3)
        self.assertAlmostEqual(
            steady_state_mgm3(ANGITHI.emission_mg_h, BEDROOM.volume_m3, ach),
            expected)

    def test_long_burn_approaches_steady_state(self):
        # Enough fuel to burn for days: the room must settle at C_ss.
        big = Fire(100.0, 0.4, EF)
        ach = 2.0
        c_ss = steady_state_mgm3(big.emission_mg_h, BEDROOM.volume_m3, ach)
        self.assertAlmostEqual(concentration_mgm3(20.0, BEDROOM, big, ach),
                               c_ss, delta=c_ss * 1e-6)

    def test_starts_at_zero(self):
        self.assertEqual(concentration_mgm3(0.0, BEDROOM, ANGITHI, 0.7), 0.0)

    def test_decays_after_burnout(self):
        ach = 0.7
        t_b = ANGITHI.burn_duration_h
        at_burnout = concentration_ppm(t_b, BEDROOM, ANGITHI, ach)
        one_tau_later = concentration_ppm(t_b + 1 / ach, BEDROOM, ANGITHI, ach)
        # One time constant after the fire dies, the room is down to 1/e.
        self.assertAlmostEqual(one_tau_later / at_burnout, math.exp(-1),
                               places=6)


class AnalyticInversion(unittest.TestCase):

    def test_time_to_ppm_is_exact(self):
        for ach in VENTILATION.values():
            for target in (30, 87, 400):
                t = time_to_ppm(target, BEDROOM, ANGITHI, ach)
                if t is None:
                    continue
                self.assertAlmostEqual(
                    concentration_ppm(t, BEDROOM, ANGITHI, ach), target,
                    delta=1e-6 * target)

    def test_unreachable_target_returns_none(self):
        self.assertIsNone(time_to_ppm(1e6, BEDROOM, ANGITHI, 0.7))


class VentilationDesign(unittest.TestCase):

    def test_peak_falls_as_ventilation_rises(self):
        peaks = [peak_ppm(BEDROOM, ANGITHI, a) for a in (0.1, 0.3, 0.7, 2, 5, 20)]
        self.assertEqual(peaks, sorted(peaks, reverse=True))

    def test_required_ach_is_the_boundary(self):
        for target in (87, 400, 800):
            ach = required_ach(BEDROOM, ANGITHI, target)
            self.assertLessEqual(peak_ppm(BEDROOM, ANGITHI, ach), target)
            self.assertGreater(peak_ppm(BEDROOM, ANGITHI, ach - 0.01), target)

    def test_stack_flow_needs_a_temperature_difference(self):
        self.assertEqual(stack_flow_m3s(0.1, 1.2, 20, 20), 0.0)
        self.assertEqual(stack_flow_m3s(0.1, 1.2, 15, 20), 0.0)

    def test_stack_flow_grows_with_cold(self):
        warm = stack_flow_m3s(0.1, 1.2, 20, 15)
        cold = stack_flow_m3s(0.1, 1.2, 20, 0)
        self.assertGreater(cold, warm)

    def test_gap_inverts_stack_flow(self):
        ach = 3.0
        gap = window_gap_for_ach(BEDROOM, ach, 1.2, 20, 8)
        flow = stack_flow_m3s(gap, 1.2, 20, 8)
        self.assertAlmostEqual(flow * 3600 / BEDROOM.volume_m3, ach, places=9)

    def test_colder_night_needs_smaller_gap(self):
        mild = ventilation_design(BEDROOM, ANGITHI, t_out_c=15)
        cold = ventilation_design(BEDROOM, ANGITHI, t_out_c=2)
        self.assertLess(cold["window_gap_cm"], mild["window_gap_cm"])

    def test_no_buoyancy_no_gap(self):
        d = ventilation_design(BEDROOM, ANGITHI, t_in_c=20, t_out_c=25)
        self.assertIsNone(d["window_gap_cm"])
        self.assertFalse(d["achievable"])


class Uncertainty(unittest.TestCase):

    def test_percentiles_are_ordered(self):
        u = uncertainty(BEDROOM, ANGITHI, 0.7)
        self.assertLessEqual(u["minutes_p10"], u["minutes_p50"])
        self.assertLessEqual(u["minutes_p50"], u["minutes_p90"])

    def test_band_low_never_above_high(self):
        u = uncertainty(BEDROOM, ANGITHI, 0.7)
        for lo, hi in zip(u["band_low_ppm"], u["band_high_ppm"]):
            self.assertLessEqual(lo, hi)

    def test_seeded_and_repeatable(self):
        a = uncertainty(BEDROOM, ANGITHI, 0.7)
        b = uncertainty(BEDROOM, ANGITHI, 0.7)
        self.assertEqual(a["minutes_p50"], b["minutes_p50"])

    def test_central_estimate_brackets_point_estimate(self):
        u = uncertainty(BEDROOM, ANGITHI, 0.7)
        point = time_to_ppm(400, BEDROOM, ANGITHI, 0.7) * 60
        self.assertLessEqual(u["minutes_p10"], point)
        self.assertGreaterEqual(u["minutes_p90"], point)


class Calibration(unittest.TestCase):

    def test_calibrated_ef_inside_backsolved_range(self):
        # BAM/BfR: 800 g charcoal, 19 m3 chamber, >3000 ppm after ~2 h.
        chamber = Room(3.0, 2.5, 2.53)
        implied = [emission_factor_for_observed_peak(3000, chamber, 0.8, 0.4, a)
                   for a in (0.3, 0.7)]
        self.assertLessEqual(min(implied), EF)
        self.assertGreaterEqual(max(implied), EF)


class Handler(unittest.TestCase):

    def call(self, body):
        from lambda_function import lambda_handler
        r = lambda_handler({"body": json.dumps(body)}, None)
        return r["statusCode"], json.loads(r["body"])

    def test_happy_path_has_new_sections(self):
        status, data = self.call({"length_m": 3.5, "width_m": 3, "height_m": 3,
                                  "ventilation": "closed", "t_out_c": 8})
        self.assertEqual(status, 200)
        self.assertEqual(data["peak_ppm"], 1806)
        self.assertIn("uncertainty", data)
        self.assertIn("design", data)
        self.assertEqual(len(data["uncertainty"]["band_low_ppm"]),
                         len(data["curve"]["ppm"]))

    def test_bad_input_is_rejected(self):
        status, data = self.call({"length_m": 500, "width_m": 3, "height_m": 3})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])

    def test_preflight(self):
        from lambda_function import lambda_handler
        r = lambda_handler({"requestContext": {"http": {"method": "OPTIONS"}}}, None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(r["headers"]["Access-Control-Allow-Origin"], "*")


class Smouldering(unittest.TestCase):
    """Piecewise emission: still exact, and conserves the total CO."""

    def setUp(self):
        self.room = m.Room(3.5, 3.0, 3.0)
        self.fire = m.Fire(1.2, 0.4, 130.0)

    def test_one_segment_equals_constant_model(self):
        burn = self.fire.fuel_mass_kg / self.fire.burn_rate_kg_h
        segs = [(burn, self.fire.emission_factor_g_kg * self.fire.burn_rate_kg_h * 1000)]
        for t in (0.5, 2.0, 3.0, 5.0):
            self.assertAlmostEqual(m.concentration_segments_ppm(t, self.room, segs, 0.7),
                                   m.concentration_ppm(t, self.room, self.fire, 0.7), places=6)

    def test_total_co_is_conserved(self):
        total = sum(d * e for d, e in m.smouldering_segments(self.fire))
        expected = self.fire.fuel_mass_kg * self.fire.emission_factor_g_kg * 1000
        self.assertAlmostEqual(total, expected, places=3)

    def test_phase_factors_inside_published_ranges(self):
        (d1, e1), (d2, e2) = m.smouldering_segments(self.fire)
        ef_flaming = e1 / (self.fire.burn_rate_kg_h * 1000)
        ef_smoulder = e2 / (self.fire.burn_rate_kg_h * m.SMOULDER["rate_ratio"] * 1000)
        self.assertTrue(35 <= ef_flaming <= 198)
        self.assertTrue(98 <= ef_smoulder <= 495)

    def test_threshold_time_lands_on_target(self):
        segs = m.smouldering_segments(self.fire)
        t = m.time_to_ppm_segments(400, self.room, segs, 0.7)
        self.assertAlmostEqual(m.concentration_segments_ppm(t, self.room, segs, 0.7), 400, places=6)

    def test_peak_is_the_maximum(self):
        segs = m.smouldering_segments(self.fire)
        peak, _ = m.peak_segments(self.room, segs, 0.7)
        grid = max(m.concentration_segments_ppm(i / 100, self.room, segs, 0.7) for i in range(800))
        self.assertGreaterEqual(peak + 1e-6, grid)


class Sensitivity(unittest.TestCase):

    def test_rows_sorted_and_bracket_baseline(self):
        out = m.sensitivity(m.Room(3.5, 3.0, 3.0), m.Fire(1.2, 0.4, 130.0), 0.7)
        swings = [r["swing_ppm"] for r in out["rows"]]
        self.assertEqual(swings, sorted(swings, reverse=True))
        for r in out["rows"]:
            lo, hi = sorted((r["peak_at_low"], r["peak_at_high"]))
            self.assertTrue(lo <= out["baseline_peak_ppm"] <= hi)



class IndependentCheck(unittest.TestCase):
    """The closed-form answers, checked against a different method.

    A 4th-order Runge-Kutta integration of the raw mass balance,
    V dC/dt = E(t) - ACH*V*C, with 1-second steps.  It shares no formula with
    the analytic solution, so agreement means the algebra is right, not just
    self-consistent.  Plus the default room worked by hand.
    """

    @staticmethod
    def _rk4(volume, ach, segments, t_end, dt=1 / 3600):
        def emission(t):
            t0 = 0.0
            for duration, e in segments:
                if t < t0 + duration:
                    return e
                t0 += duration
            return 0.0
        f = lambda t, c: (emission(t) - ach * volume * c) / volume
        c, t, out = 0.0, 0.0, []
        while t < t_end - 1e-12:
            k1 = f(t, c); k2 = f(t + dt / 2, c + dt / 2 * k1)
            k3 = f(t + dt / 2, c + dt / 2 * k2); k4 = f(t + dt, c + dt * k3)
            c += dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4); t += dt
            out.append((t, c))
        return out

    def setUp(self):
        self.room = m.Room(3.5, 3.0, 3.0)
        self.fire = m.Fire(1.2, 0.4, 130.0)

    def test_constant_fire_matches_numerical_integration(self):
        for ach in m.VENTILATION.values():
            num = self._rk4(self.room.volume_m3, ach,
                            [(self.fire.burn_duration_h, self.fire.emission_mg_h)], 8.0)
            for t, c in num[::120]:
                self.assertAlmostEqual(m.mgm3_to_ppm(c),
                                       m.concentration_ppm(t, self.room, self.fire, ach),
                                       delta=0.5)

    def test_crossing_time_matches_numerical_integration(self):
        num = self._rk4(self.room.volume_m3, 0.7,
                        [(self.fire.burn_duration_h, self.fire.emission_mg_h)], 1.0)
        t_num = next(t for t, c in num if m.mgm3_to_ppm(c) >= 400)
        self.assertAlmostEqual(m.time_to_ppm(400, self.room, self.fire, 0.7) * 60,
                               t_num * 60, delta=0.05)

    def test_smouldering_profile_matches_numerical_integration(self):
        segs = m.smouldering_segments(self.fire)
        num = self._rk4(self.room.volume_m3, 0.7, segs, 8.0)
        for t, c in num[::120]:
            self.assertAlmostEqual(m.mgm3_to_ppm(c),
                                   m.concentration_segments_ppm(t, self.room, segs, 0.7),
                                   delta=0.5)
        t_num = next(t for t, c in num if m.mgm3_to_ppm(c) >= 400)
        self.assertAlmostEqual(m.time_to_ppm_segments(400, self.room, segs, 0.7) * 60,
                               t_num * 60, delta=0.05)

    def test_default_room_by_hand(self):
        # E = 130 g/kg x 0.4 kg/h = 52 g/h; C_ss = 52000 / (0.7 x 31.5) = 2358 mg/m3
        # = 2358 x 24.45 / 28.01 = 2059 ppm; t = -ln(1 - 400/2059) / 0.7 h = 18.5 min
        c_ss_ppm = 52000 / (0.7 * 31.5) * 24.45 / 28.01
        self.assertAlmostEqual(c_ss_ppm, 2058.6, delta=0.5)
        self.assertAlmostEqual(-math.log(1 - 400 / c_ss_ppm) / 0.7 * 60, 18.5, delta=0.05)
        self.assertEqual(m.assess(self.room, self.fire, 0.7)["crossings"][400]["minutes"], 19)
        self.assertAlmostEqual(c_ss_ppm * (1 - math.exp(-0.7 * 3.0)),
                               m.peak_ppm(self.room, self.fire, 0.7), delta=0.5)

    def test_molar_volume_is_ideal_gas_at_25C(self):
        self.assertAlmostEqual(8.314462 * 298.15 / 101325 * 1000, m.MOLAR_VOLUME_L, delta=0.03)

    def test_stack_effect_by_hand(self):
        # BS 5925: Q = Cd A / 3 sqrt(g h dT / T_mean), 0.81 m x 1.2 m gap, 20 C in, 8 C out
        q = 0.61 * 0.81 * 1.2 / 3 * math.sqrt(9.81 * 1.2 * 12 / 287.15)
        self.assertAlmostEqual(m.stack_flow_m3s(0.81, 1.2, 20, 8), q, places=9)


if __name__ == "__main__":
    unittest.main()
