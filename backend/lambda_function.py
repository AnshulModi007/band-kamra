"""
Band Kamra - AWS Lambda handler.

Takes a room description from the web page, runs the CO model, and returns
everything the front end needs to draw the graph and show the warning.

Request (POST, JSON body):
    {
      "length_m": 3.5,
      "width_m": 3.0,
      "height_m": 3.0,
      "fuel_mass_kg": 1.2,          optional, default 1.2
      "burn_rate_kg_h": 0.4,        optional, default 0.4
      "ventilation": "closed",      sealed | closed | window_ajar | window_open
      "hours": 8                    optional, how far ahead to plot
    }

Response:
    {
      "ok": true,
      "room_volume_m3": 31.5,
      "peak_ppm": 1806,
      "worst_level": "LETHAL",
      "crossings": { "400": {"minutes": 19, ...}, ... },
      "headline": { "hi": "...", "en": "..." },
      "curve": { "hours": [...], "ppm": [...] },
      "thresholds": [...],
      "comparison": { "sealed": 2850, "closed": 1806, ... },
      "disclaimer": "..."
    }

Deploy: zip this file together with model.py at the root of the archive.
        python backend/build.py   does that for you.
"""

import json

from model import (
    Room,
    Fire,
    EMISSION_FACTORS,
    VENTILATION,
    THRESHOLDS,
    assess,
    curve,
    peak_ppm,
    ventilation_design,
    uncertainty,
    concentration_segments_ppm,
    peak_segments,
    time_to_ppm_segments,
    smouldering_segments,
    sensitivity,
)


def _hours_above(times, ppm, level):
    """Time spent above a level, from the curve grid (trapezoid-free count)."""
    step = times[1] - times[0] if len(times) > 1 else 0.0
    return round(sum(step for p in ppm if p >= level), 2)

DISCLAIMER = (
    "Band Kamra estimates risk from published averages. "
    "It is not a substitute for a carbon monoxide detector."
)

# Sanity limits. Anything outside these is a typo or someone poking the API.
LIMITS = {
    "length_m":       (0.5, 20.0),
    "width_m":        (0.5, 20.0),
    "height_m":       (1.5, 10.0),
    "fuel_mass_kg":   (0.05, 20.0),
    "burn_rate_kg_h": (0.05, 5.0),
    "hours":          (1.0, 24.0),
    "t_out_c":        (-30.0, 35.0),
}

# The design target: WHO 15-minute guideline.  Deliberately strict - the
# question is "what would it take to keep this room genuinely within
# guidelines", and the usual answer is "more than a window can give".
DESIGN_TARGET_PPM = 87

# ASSUMPTION: a room heated by an angithi sits around 20 C.
ROOM_TEMP_C = 20.0

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
    "Content-Type": "application/json",
}


# --------------------------------------------------------------------------
# Input handling
# --------------------------------------------------------------------------

def _number(payload: dict, key: str, default=None) -> float:
    """Pull one number out of the request and check it is sane."""
    raw = payload.get(key, default)
    if raw is None:
        raise ValueError(f"'{key}' is required")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must be a number, got {raw!r}")

    low, high = LIMITS[key]
    if not (low <= value <= high):
        raise ValueError(f"'{key}' must be between {low} and {high}, got {value}")
    return value


def parse_request(payload: dict):
    """Turn the JSON body into a Room, a Fire, and a ventilation setting."""
    room = Room(
        length_m=_number(payload, "length_m"),
        width_m=_number(payload, "width_m"),
        height_m=_number(payload, "height_m"),
    )

    fire = Fire(
        fuel_mass_kg=_number(payload, "fuel_mass_kg", 1.2),
        burn_rate_kg_h=_number(payload, "burn_rate_kg_h", 0.4),
        emission_factor_g_kg=EMISSION_FACTORS["charcoal_calibrated"],
    )

    setting = payload.get("ventilation", "closed")
    if setting not in VENTILATION:
        raise ValueError(
            f"'ventilation' must be one of {sorted(VENTILATION)}, got {setting!r}"
        )

    hours = _number(payload, "hours", 8.0)
    return room, fire, setting, hours


# --------------------------------------------------------------------------
# The human-readable warning
# --------------------------------------------------------------------------

def build_headline(result: dict) -> dict:
    """One sentence a worried person can act on, in Hindi and English.

    Keyed off the first time the room crosses 400 ppm, the emergency exposure
    level, because that is the point where this stops being a comfort issue.
    """
    crossings = result["crossings"]
    critical = crossings.get(400) or crossings.get(800)

    if critical:
        mins = critical["minutes"]
        return {
            "hi": f"{mins} minute baad is kamre ki hawa khatarnak ho jayegi. "
                  f"Sone se pehle angithi bujha dein.",
            "en": f"The air in this room becomes dangerous after {mins} minutes. "
                  f"Put the angithi out before you sleep.",
            "severity": "critical",
        }

    danger = crossings.get(87)
    if danger:
        mins = danger["minutes"]
        return {
            "hi": f"{mins} minute baad hawa kharab ho jayegi. "
                  f"Khidki thodi aur kholein.",
            "en": f"The air gets unhealthy after {mins} minutes. "
                  f"Open the window wider.",
            "severity": "warning",
        }

    return {
        "hi": "Is ventilation ke saath hawa theek rehti hai. "
              "Phir bhi khidki thodi khuli rakhein.",
        "en": "With this much ventilation the air stays within guidelines. "
              "Still keep a window open.",
        "severity": "ok",
    }


def ventilation_comparison(room: Room, fire: Fire) -> dict:
    """Peak ppm for every ventilation setting.

    This is the point of the whole app: show that one open window changes
    the answer by a factor of ten.
    """
    return {
        name: round(peak_ppm(room, fire, ach))
        for name, ach in VENTILATION.items()
    }


# --------------------------------------------------------------------------
# Lambda entry point
# --------------------------------------------------------------------------

def _reply(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": CORS, "body": json.dumps(body)}


def lambda_handler(event, context):
    # Browsers send a preflight OPTIONS request before a cross-origin POST.
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
    )
    if method == "OPTIONS":
        return _reply(200, {"ok": True})

    # The body arrives as a JSON string from API Gateway, but as a plain dict
    # when you hit Test in the Lambda console. Accept both.
    body = event.get("body", event)
    if isinstance(body, str):
        try:
            body = json.loads(body or "{}")
        except json.JSONDecodeError:
            return _reply(400, {"ok": False, "error": "body is not valid JSON"})
    if not isinstance(body, dict):
        return _reply(400, {"ok": False, "error": "body must be a JSON object"})

    try:
        room, fire, setting, hours = parse_request(body)
    except ValueError as exc:
        return _reply(400, {"ok": False, "error": str(exc)})

    try:
        t_out_c = _number(body, "t_out_c", 8.0)
    except ValueError as exc:
        return _reply(400, {"ok": False, "error": str(exc)})

    ach = VENTILATION[setting]
    result = assess(room, fire, ach)
    times, ppm = curve(room, fire, ach, hours=hours)
    spread = uncertainty(room, fire, ach, hours=hours)

    # Same total CO, released as flaming then smouldering (model.SMOULDER).
    segs = smouldering_segments(fire)
    s_ppm = [concentration_segments_ppm(t, room, segs, ach) for t in times]
    s_peak, s_peak_h = peak_segments(room, segs, ach)
    s_t400 = time_to_ppm_segments(400, room, segs, ach)

    result.update({
        "ok": True,
        "ventilation": setting,
        "emission_factor_g_kg": fire.emission_factor_g_kg,
        "headline": build_headline(result),
        "comparison": ventilation_comparison(room, fire),
        "curve": {
            "hours": [round(t, 3) for t in times],
            "ppm": [round(p, 1) for p in ppm],
        },
        # P10-P90 band from the Monte Carlo run, on the same time grid.
        "uncertainty": {
            "target_ppm": spread["target_ppm"],
            "samples": spread["samples"],
            "minutes_p10": spread["minutes_p10"],
            "minutes_p50": spread["minutes_p50"],
            "minutes_p90": spread["minutes_p90"],
            "share_reaching_target": spread["share_reaching_target"],
            "band_low_ppm": [round(p, 1) for p in spread["band_low_ppm"]],
            "band_high_ppm": [round(p, 1) for p in spread["band_high_ppm"]],
        },
        "smouldering": {
            "ppm": [round(p, 1) for p in s_ppm],
            "peak_ppm": round(s_peak),
            "peak_hour": round(s_peak_h, 2),
            "minutes_to_400": None if s_t400 is None else round(s_t400 * 60),
            "hours_above_400": _hours_above(times, s_ppm, 400),
            "constant_hours_above_400": _hours_above(times, ppm, 400),
        },
        "sensitivity": sensitivity(room, fire, ach),
        # The mass balance run backwards, then the stack effect inverted.
        "design": ventilation_design(room, fire, target_ppm=DESIGN_TARGET_PPM,
                                     t_in_c=ROOM_TEMP_C, t_out_c=t_out_c),
        "thresholds": [
            {"ppm": p, "level": lvl, "message": msg} for p, lvl, msg in THRESHOLDS
        ],
        "disclaimer": DISCLAIMER,
    })

    # crossings is keyed by int, which is fine in Python but becomes a string
    # key in JSON. Make that explicit so the front end knows what to expect.
    result["crossings"] = {str(k): v for k, v in result["crossings"].items()}

    return _reply(200, result)


# --------------------------------------------------------------------------
# Run locally:  python backend/lambda_function.py
# --------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    import os

    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))

    sample = {
        "length_m": 3.5,
        "width_m": 3.0,
        "height_m": 3.0,
        "fuel_mass_kg": 1.2,
        "ventilation": "closed",
    }
    response = lambda_handler({"body": json.dumps(sample)}, None)
    parsed = json.loads(response["body"])

    print(f"status            : {response['statusCode']}")
    print(f"room              : {parsed['room_volume_m3']} m3")
    print(f"peak              : {parsed['peak_ppm']} ppm  [{parsed['worst_level']}]")
    print(f"headline (hi)     : {parsed['headline']['hi']}")
    print(f"headline (en)     : {parsed['headline']['en']}")
    print(f"curve points      : {len(parsed['curve']['ppm'])}")
    print("comparison        :")
    for name, value in parsed["comparison"].items():
        print(f"    {name:>12} -> {value:>5} ppm")

    print("\nbad input check:")
    bad = lambda_handler({"body": json.dumps({"length_m": 500})}, None)
    print(f"    status {bad['statusCode']}: {json.loads(bad['body'])['error']}")
