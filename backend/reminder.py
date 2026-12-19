"""
Band Kamra - the nightly bedtime reminder.

EventBridge Scheduler fires this once a day at 22:30 IST.  For every person
who has subscribed, it:

  1. reads their room from DynamoDB,
  2. runs the same CO model the web page uses, so the warning is about
     *their* room and not a generic safety slogan,
  3. turns the sentence into Hindi speech with Amazon Polly,
  4. sends it to their phone as a voice note.

If the subscriber shared a location, it first checks the night's forecast
minimum (Open-Meteo, free, no key) and stays quiet on warm nights - nobody
lights an angithi at 18 C, and a reminder that comes every night gets
ignored.  If the weather lookup fails it sends anyway: an outage should err
towards warning people, never towards silence.

Why a voice note and not a text message:
the people most at risk from an angithi are not reliably literate in Hindi
text on a phone screen, and a voice note plays in a room where several
people can hear it.  The whole point of the project is that the warning has
to arrive *before* someone falls asleep, in a form they will actually take in.

Nothing here re-implements the physics.  It imports the same model.py that
the API uses, so the number in the voice note and the number on the web page
can never drift apart.

Environment variables (set by template.yaml):
    REMINDERS_TABLE      DynamoDB table holding the subscriptions
    REMINDER_TIMEZONE    informational, used only in log lines
    TELEGRAM_SECRET_ID   optional.  Name of the Secrets Manager secret holding
                         {"bot_token": "..."}.  The token is never stored in
                         an environment variable or in this repository: it is
                         fetched at cold start and kept in memory only.  If the
                         secret is missing or still holds the placeholder, the
                         function does everything except the final send and
                         logs what it would have sent, which makes it safe to
                         invoke by hand.
"""

import json
import logging
import os
import urllib.request
import uuid

import boto3

from model import (
    Room,
    Fire,
    EMISSION_FACTORS,
    VENTILATION,
    assess,
)

logging.basicConfig()
log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

TABLE_NAME = os.environ.get("REMINDERS_TABLE", "band-kamra-reminders")
TIMEZONE = os.environ.get("REMINDER_TIMEZONE", "Asia/Kolkata")
TELEGRAM_SECRET_ID = os.environ.get("TELEGRAM_SECRET_ID", "")

# The threshold the reminder is built around.
# 400 ppm is the US NRC 60-minute emergency exposure level - see SOURCES.md.
# Below it a person has time to notice and react; above it they may not.
ALERT_PPM = 400

# Polly voices for Hindi.  Kajal is the neural hi-IN voice and sounds far
# more natural; Aditi is the older standard voice and is the fallback if
# neural is unavailable in the region.
PRIMARY_VOICE = ("Kajal", "neural")
FALLBACK_VOICE = ("Aditi", "standard")

_dynamodb = boto3.resource("dynamodb")
_polly = boto3.client("polly")
_secrets = boto3.client("secretsmanager")

# Cached across invocations on a warm container so we call Secrets Manager
# once per cold start rather than once per reminder.
_token_cache = None


def telegram_token():
    """The bot token, read from Secrets Manager and held in memory only.

    Returns "" when no secret is configured or it still holds the placeholder,
    which puts the function into dry-run mode instead of failing.
    """
    global _token_cache
    # Only a successful read is cached.  Caching a failure would mean a warm
    # container that started before the secret was filled in could never pick
    # the token up, which is exactly the trap this fell into once already.
    if _token_cache:
        return _token_cache

    if not TELEGRAM_SECRET_ID:
        log.info("no TELEGRAM_SECRET_ID set, running in dry-run mode")
        return ""

    try:
        raw = _secrets.get_secret_value(SecretId=TELEGRAM_SECRET_ID)["SecretString"]
        token = json.loads(raw).get("bot_token", "")
        if token and "PLACEHOLDER" not in token:
            _token_cache = token
            log.info("loaded telegram token from %s", TELEGRAM_SECRET_ID)
            return _token_cache
        log.info("secret %s still holds a placeholder, dry-run mode",
                 TELEGRAM_SECRET_ID)
    except Exception as exc:          # noqa: BLE001
        log.warning("could not read secret %s: %s", TELEGRAM_SECRET_ID, exc)

    return ""


# --------------------------------------------------------------------------
# Reading the subscriptions
# --------------------------------------------------------------------------

def load_subscribers():
    """Every active subscription.

    A Scan reads the whole table, which is normally the wrong thing to do.
    It is right here for two reasons: the table holds one short item per
    subscriber, and this runs once a day.  A Query would need a partition
    key we do not have a natural value for.  If this ever grew past a few
    thousand subscribers, the fix is a GSI on a 'sendHour' attribute so each
    scheduled run only reads the people due at that hour.
    """
    table = _dynamodb.Table(TABLE_NAME)
    items, kwargs = [], {}

    # Scan is paginated.  Keep asking until DynamoDB stops handing back a
    # LastEvaluatedKey, otherwise we would silently reminder only page one.
    while True:
        response = table.scan(**kwargs)
        items.extend(response.get("Items", []))
        key = response.get("LastEvaluatedKey")
        if not key:
            break
        kwargs["ExclusiveStartKey"] = key

    active = [i for i in items if i.get("active", True)]
    log.info("loaded %d subscriptions, %d active", len(items), len(active))
    return active


def _number(item, key, default):
    """DynamoDB hands numbers back as Decimal.  The model wants floats."""
    value = item.get(key)
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------
# Working out what to say
# --------------------------------------------------------------------------

def minutes_to_danger(item):
    """How long this person's room takes to reach ALERT_PPM, or None.

    None means the room never gets there with this fuel load and this much
    ventilation, which is the good case.
    """
    room = Room(
        length_m=_number(item, "length_m", 3.5),
        width_m=_number(item, "width_m", 3.0),
        height_m=_number(item, "height_m", 3.0),
    )
    fire = Fire(
        fuel_mass_kg=_number(item, "fuel_mass_kg", 1.2),
        burn_rate_kg_h=_number(item, "burn_rate_kg_h", 0.4),
        emission_factor_g_kg=EMISSION_FACTORS["charcoal_calibrated"],
    )
    ventilation = str(item.get("ventilation", "closed"))
    ach = VENTILATION.get(ventilation, VENTILATION["closed"])

    result = assess(room, fire, ach)
    crossing = result["crossings"].get(ALERT_PPM)
    return (crossing or {}).get("minutes"), result


def _core_message(minutes):
    """The sentence Polly will read, in Devanagari.

    Devanagari rather than romanised Hinglish because Polly's hi-IN voices
    pronounce the script correctly and mangle romanisation.
    """
    if minutes is None:
        # Their room ventilates fast enough that it never reaches 400 ppm.
        # Still worth a nudge, because the model assumes the window stays
        # exactly as they described it.
        return (
            "नमस्ते। अगर आज रात अंगीठी जला रहे हैं, तो खिड़की थोड़ी खुली रखिए। "
            "सोने से पहले अंगीठी बुझा दीजिए।"
        )

    return (
        "नमस्ते। आज रात अंगीठी जलाकर मत सोइए। "
        f"आपके कमरे में अंगीठी जलाने के सिर्फ़ {minutes} मिनट बाद हवा ख़तरनाक हो जाती है। "
        "सोने से पहले अंगीठी बुझा दीजिए और खिड़की थोड़ी खोल दीजिए।"
    )


# --------------------------------------------------------------------------
# Tonight's weather
# --------------------------------------------------------------------------

# Above this forecast minimum, skip the reminder.  ASSUMPTION: angithi use
# starts well below this, so 15 C leaves a generous margin.
COLD_NIGHT_C = 15.0


def tonight_min_c(item):
    """Forecast minimum for tonight in deg C, or None if unknown.

    Tonight's low falls in the early hours of tomorrow, so we read tomorrow's
    daily minimum.  Any failure returns None, which means "send anyway".
    """
    lat, lon = item.get("lat"), item.get("lon")
    if lat is None or lon is None:
        return None
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={float(lat)}&longitude={float(lon)}"
           "&daily=temperature_2m_min&timezone=Asia%2FKolkata&forecast_days=2")
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            daily = json.loads(r.read().decode("utf-8"))["daily"]
        return float(daily["temperature_2m_min"][1])
    except Exception as exc:          # noqa: BLE001
        log.warning("weather lookup failed, sending anyway: %s", exc)
        return None


def build_message(minutes, t_out=None):
    """The full voice note: tonight's temperature if known, then the warning."""
    core = _core_message(minutes)
    if t_out is None:
        return core
    # greeting first, then tonight's temperature, then the warning
    greeting = "नमस्ते। "
    return greeting + f"आज रात तापमान {round(t_out)} डिग्री तक गिरेगा। " + core.removeprefix(greeting)


# --------------------------------------------------------------------------
# Speaking it
# --------------------------------------------------------------------------

def speak(text):
    """Hindi speech as MP3 bytes.

    Tries the neural voice first and falls back to the standard one, because
    neural Polly is not available in every region and a worse voice is much
    better than no reminder.
    """
    for voice, engine in (PRIMARY_VOICE, FALLBACK_VOICE):
        try:
            response = _polly.synthesize_speech(
                Text=text,
                VoiceId=voice,
                Engine=engine,
                LanguageCode="hi-IN",
                OutputFormat="mp3",
            )
            audio = response["AudioStream"].read()
            log.info("synthesised %d bytes with %s/%s", len(audio), voice, engine)
            return audio
        except Exception as exc:          # noqa: BLE001 - fall through to backup
            log.warning("polly %s/%s failed: %s", voice, engine, exc)

    return None


# --------------------------------------------------------------------------
# Sending it
# --------------------------------------------------------------------------

def _multipart(fields, filename, payload):
    """Build a multipart/form-data body by hand.

    Lambda's Python runtime ships boto3 but not requests, and this is the
    only HTTP call in the project, so adding a dependency layer just for it
    is not worth it.
    """
    boundary = uuid.uuid4().hex
    parts = []

    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )

    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="voice"; filename="{filename}"\r\n'
        f"Content-Type: audio/mpeg\r\n\r\n".encode("utf-8")
    )
    parts.append(payload)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def deliver(chat_id, text, audio):
    """Send the voice note, plus the text as a caption so it is readable too.

    With no bot token configured this logs instead of sending, which is what
    makes the function safe to invoke by hand while testing.
    """
    token = telegram_token()
    if not token:
        log.info("DRY RUN, no bot token. chat=%s text=%s audio=%s bytes",
                 chat_id, text, len(audio) if audio else 0)
        return "dry-run"

    if audio is None:
        log.warning("no audio for chat %s, skipping", chat_id)
        return "no-audio"

    body, content_type = _multipart(
        {"chat_id": str(chat_id), "caption": text},
        "band-kamra.mp3",
        audio,
    )

    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendVoice",
        data=body,
        headers={"Content-Type": content_type},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))

    return "sent" if payload.get("ok") else f"telegram-error:{payload}"


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def lambda_handler(event, context):
    """Called once a night by EventBridge Scheduler."""
    log.info("nightly reminder run, timezone %s", TIMEZONE)

    results = []
    for item in load_subscribers():
        user_id = item.get("userId", "unknown")
        chat_id = item.get("chatId") or user_id

        try:
            t_out = tonight_min_c(item)
            if t_out is not None and t_out > COLD_NIGHT_C:
                log.info("warm night (%.1f C) for %s, skipping", t_out, user_id)
                results.append({"userId": user_id, "tonight_min_c": t_out,
                                "status": "warm-night"})
                continue

            minutes, detail = minutes_to_danger(item)
            text = build_message(minutes, t_out)
            audio = speak(text)
            status = deliver(chat_id, text, audio)

            results.append({
                "userId": user_id,
                "tonight_min_c": t_out,
                "minutes_to_400ppm": minutes,
                "peak_ppm": detail["peak_ppm"],
                "status": status,
            })

        except Exception as exc:          # noqa: BLE001
            # One person's bad data must not stop everybody else's reminder.
            log.exception("reminder failed for %s", user_id)
            results.append({"userId": user_id, "status": f"error:{exc}"})

    sent = sum(1 for r in results if r["status"] in ("sent", "dry-run"))
    log.info("done: %d/%d reminders", sent, len(results))

    return {"sent": sent, "total": len(results), "results": results}


if __name__ == "__main__":
    # Local smoke test, no AWS needed for the model part:
    #   python backend/reminder.py
    for mins in (19, None):
        print(f"\n--- {mins} minutes ---")
        print(build_message(mins))
