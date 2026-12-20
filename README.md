# Band Kamra

**Carbon monoxide safety for closed rooms heated by a coal angithi.**

Built for WeMakeDevs x AWS Winter Hacks, 17–20 December 2026.

> Band Kamra is not a substitute for a carbon monoxide detector. It is a
> teaching and warning tool built on a published physical model. If you can
> afford a CO alarm, buy one.

**Try it:** [web page](http://band-kamra-web-anshul.s3-website.ap-south-1.amazonaws.com) · [Telegram bot](https://t.me/Band_Kamra_bot) · [demo video (under 3 min)](https://youtu.be/XGL8_s1Zgx4)
· [🔊 listen to a real voice note](docs/sample-voice-note.mp3) (16 s, Hindi)

![The web page: the answer for a closed bedroom, and the same night in 3D](docs/screenshot.png)

The voice note above is what the bot sends at 22:30 on a cold night, for a
3.5 × 3 × 3 m room with 1.2 kg of coal: *"नमस्ते। आज रात तापमान 8 डिग्री तक
गिरेगा। … आपके कमरे में अंगीठी जलाने के सिर्फ़ 19 मिनट बाद हवा ख़तरनाक हो जाती
है। सोने से पहले अंगीठी बुझा दीजिए…"* On the bot, **🔊 Abhi suno** sends it
right away instead of waiting for the night.

**Live API** (AWS Lambda, ap-south-1):

```bash
curl -X POST https://qnwgagbfgwghk7sld5nxcaniq40geflk.lambda-url.ap-south-1.on.aws/ \
  -H "Content-Type: application/json" \
  -d '{"length_m":3.5,"width_m":3.0,"height_m":3.0,"ventilation":"closed"}'
```

---

## The problem

Every winter in North India, people burn a coal angithi in a closed room to
stay warm, shut the door and window against the cold, and go to sleep. Some
of them do not wake up. The deaths are reported each year as a seasonal
inevitability.

Carbon monoxide is why. It is colourless, odourless, and binds to haemoglobin
roughly 200 times more readily than oxygen does. There is no smell and no
warning. The symptoms — headache, drowsiness, confusion — are indistinguishable
from simply being sleepy in a warm room, which is the cruelty of it.

The piece most people get wrong is **how fast it happens**. Not "eventually",
not "if you leave it burning all night". The dangerous window is short enough
that going to sleep is the decision that kills you.

## What this does

You describe your room — length, width, height, how much coal, how open the
window is — and it tells you, in Hindi and English, how many minutes you have
before the air in **that** room becomes dangerous.

Then it does the thing that actually changes behaviour: it shows you the same
room with the window open.

| Ventilation | Peak CO | Time to 400 ppm |
|---|---|---|
| Sealed (0.3 ACH) | 2850 ppm | 17 min |
| Closed door and window (0.7 ACH) | **1806 ppm** | **19 min** |
| Window ajar (2.0 ACH) | 719 ppm | 24 min |
| Window open (5.0 ACH) | 288 ppm | never reaches it |

*A 3.5 × 3.0 × 3.0 m bedroom, 1.2 kg of charcoal.*

A factor of ten in peak concentration, from one open window. That is the whole
argument of the project, and it is the number the app is built to put in front
of someone before they go to bed.

## The model

This is a chemical engineering problem, so it is solved as one — a well-mixed
room mass balance, the CSTR from any transport course:

```
V dC/dt = E − Q·C          where Q = ACH · V
```

which integrates to

```
C(t) = C_ss + (C₀ − C_ss)·exp(−ACH·t)      C_ss = E / (ACH · V)
```

Two phases: the fire burns and the room fills toward steady state, then the
fuel is spent, `E = 0`, and the room decays. The peak is always at burn-out.

Threshold crossings are solved **analytically** rather than by time-stepping:

```
t = −ln(1 − C/C_ss) / ACH
```

`model/model.py` is pure Python standard library — no numpy, no dependencies.
That is a deliberate choice: the Lambda deployment package is a 7 KB zip with
no layers and no build step.

### Calibrating the emission factor

Published CO emission factors for charcoal span **35–600 g/kg** — an order of
magnitude. Picking the midpoint would have been arbitrary and would have made
every number downstream arbitrary too.

Instead the model is calibrated against a real experiment. The BAM/BfR chamber
test burned 800 g of charcoal in a 19 m³ chamber and measured over 3,000 ppm
after about two hours. Running the model against that geometry and inverting
for the emission factor — the model is linear in `E`, so this is exact, not a
fit — gives **108–151 g/kg** depending on the chamber's air change rate.

The model therefore uses **130 g/kg**, and `model.validate()` reproduces the
chamber result on every run. Full provenance for every number, including the
ones that are assumptions rather than measurements, is in
[SOURCES.md](SOURCES.md).

### What is assumed rather than measured

Stated plainly, because a model whose weaknesses are hidden is worse than one
that has none:

- **Burn rate, 0.4 kg/h.** No published value was found for a domestic
  angithi. This is the single largest source of error in the model.
- **Air change rates for "window ajar" and "window open"** (2.0 and 5.0 ACH)
  are assumptions. The sealed and closed figures come from a 390-bedroom
  study (Sekhar et al. 2020), which measured 0.67 ACH with door and window
  shut.
- **Well-mixed assumption.** Real rooms stratify. The chamber study found CO
  spread evenly, which supports it, but it remains an idealisation.

These are not just listed — they are propagated. See *Uncertainty* below.

### Uncertainty: a range, not a false-precision number

Every answer comes with a Monte Carlo band. The emission factor, burn rate and
air-change rate are each drawn from a triangular distribution (150 seeded
samples), the model is run for every draw, and the 10th–90th percentile is
reported and shaded on the graph.

For the default closed bedroom: **18 minutes to 400 ppm, likely 13–24.**
With the window fully open, only 15% of draws ever reach 400 ppm — the same
physics, now honest about how sure it is.

### A fire that changes as it dies

A real angithi doesn't burn at a constant rate. Late in the burn the bed is
starved of air and smoulders: slower, but turning more of its carbon into CO.
The model splits the burn into two constant-emission segments and chains the
exact CSTR solution across them, with no numerical integration. The split
conserves the total CO, so the chamber calibration still holds. With the last
30% of the fuel smouldering at half the rate and 3× the CO per kg, the two
phases come out at 81 and 244 g/kg, inside the published ranges for each.

The result was not what I expected. The peak gets slightly *lower* (1664 vs
1806 ppm), not higher. But it arrives at 3.9 h instead of 3.0 h, and the room
stays above 400 ppm for **5.4 hours instead of 4.9**. Smouldering doesn't make
the night worse at its worst moment. It makes it last longer, into deep sleep.

### Which assumption matters most

A one-at-a-time sensitivity run swings each uncertain input across its range.
For the default room, the order is air-change rate (±1216 ppm swing), burn rate
(1084), then emission factor (597). The emission factor, the one number
calibrated against an experiment, matters least. The two that matter most are
the ones worth measuring next.

### Ventilation design: the mass balance run backwards

The forward model answers *"how bad does it get with this window?"*. The
design question is the one a chemical engineer would actually ask: *"how much
ventilation would keep this room within the guideline?"*

1. **Invert the mass balance.** The peak at burn-out,
   `E/(V·ACH) · (1 − e^(−ACH·t_b))`, falls monotonically with ACH, so bisection
   finds the unique air-change rate that holds the peak at the WHO 15-minute
   limit of 87 ppm.
2. **Turn air changes into a window gap with the stack effect.** On a cold
   night warm room air leaves through the top of the window and cold air
   enters at the bottom. For one opening (BS 5925, CIBSE AM10):

   ```
   Q = (Cd · A / 3) · √( g · h · ΔT / T_mean )
   ```

   For a window of fixed height, Q is linear in the gap width, so this inverts
   exactly.

The result for the default bedroom: about **17 air changes per hour — an 80 cm
gap at 8 °C outside, and more than a fully open window on a mild 15 °C night.**
A window cannot make a burning angithi safe. That is the finding, and it is
why the advice is to put it out rather than to "keep a window open".

A side result worth noticing: **colder nights need a smaller gap**, because a
larger indoor–outdoor ΔT drives faster buoyant flow. The web page lets you
change the outdoor temperature and watch this happen.

### Thresholds

WHO indoor air quality guidelines and US NRC emergency exposure levels:

| ppm | Basis |
|---|---|
| 30 | WHO 1-hour guideline |
| 87 | WHO 15-minute guideline |
| 400 | NRC 60-minute emergency exposure level |
| 800 | Unconsciousness risk within ~2 hours |
| 1500 | Survivable for roughly 10 minutes |

## Architecture

![Band Kamra architecture](docs/architecture.png)

The same, as text:

```
  Web page ──POST──▶ Lambda  band-kamra-api ──▶ model.py
                     (Function URL)              curve · Monte Carlo band
                                                 · ventilation design

  Telegram ──webhook──▶ Lambda  band-kamra-telegram ──▶ DynamoDB
  /start, buttons       (secret header checked)         band-kamra-reminders

  EventBridge Scheduler ──▶ Lambda  band-kamra-reminder
  22:30 IST daily              │
                               ├─▶ DynamoDB         who subscribed, their room
                               ├─▶ Open-Meteo       tonight's low; skip warm nights
                               ├─▶ model.py         minutes to danger, this room
                               ├─▶ Amazon Polly     Hindi speech, Kajal neural
                               └─▶ Telegram         voice note on their phone

  CloudWatch alarms -> SNS email: reminder failed, API errors, traffic spike.
  Secrets Manager: bot token (entered by hand in the console) and the
  webhook secret (generated by CloudFormation; nobody ever sees it).
```

The whole architecture is one reviewable file: [`template.yaml`](template.yaml)
(AWS SAM).

**Why a voice note.** The people most at risk from an angithi are not reliably
literate in Hindi text on a phone screen, and a voice note plays out loud in a
room where more than one person can hear it. The warning has to arrive before
someone falls asleep, in a form they will actually take in.

**Why sign-up is all buttons.** Room size, coal and window state are chosen
from buttons, not typed, because nobody should have to type numbers on a phone
keyboard in a cold room at night. Location is optional, is used only to look
up the night's temperature, and is rounded to about 1 km before it is stored.

**Why skip warm nights.** A reminder that arrives every night gets ignored. If
the forecast low is above 15 °C, nobody is lighting an angithi, so the bot
stays quiet. If the weather lookup fails, it sends anyway — an outage should
err towards warning people, never towards silence.

**Why the reminder re-runs the model.** `reminder.py` imports the same
`model.py` the API uses rather than storing a cached number, so the figure
spoken in the voice note cannot drift from the figure shown on the web page.

## Running it

**Locally**, no AWS account needed:

```bash
python backend/local_server.py      # serves the real Lambda handler on :8787
open frontend/index.html
```

`local_server.py` imports `lambda_handler` directly — it does not reimplement
it — so local behaviour and deployed behaviour are the same code.

**The model on its own:**

```bash
python model/model.py               # validation against the chamber experiment
```

**Tests** — 46 of them, standard library only, no AWS needed:

```bash
python -m unittest discover -s tests -v
```

They test physics, not just that code runs: steady state matches `E/(ACH·V)`,
the room decays to 1/e one time-constant after burn-out, the analytic
threshold inversion lands exactly on its target, the bisection returns the
true boundary, the stack-effect gap inverts back to the same flow, colder
nights need smaller gaps, the Monte Carlo band is ordered and repeatable, and
the calibrated emission factor still sits inside the chamber-implied range.
The closed-form answers are also checked against a different method: a
Runge-Kutta (RK4) integration of the raw mass balance with 1-second steps,
which agrees to within 0.1 ppm and 0.05 minutes, including the smouldering
profile. The default room is worked by hand in a test as well (18.5 min).
The Telegram conversation is tested against an in-memory DynamoDB.

**Deploy:**

```bash
sam validate --lint
sam deploy --guided
```

Then set `API_URL` in `frontend/index.html` to the Function URL that
`sam deploy` prints.

The bot token lives in Secrets Manager (`band-kamra/telegram`), never in an
environment variable or this repository. Until it is set, the reminder runs in
dry-run mode — everything except the final send. To connect the sign-up bot,
invoke `band-kamra-telegram` once with
`{"action": "register_webhook", "url": "<TelegramWebhookUrl output>"}`.

## AI tools used

Required disclosure, stated accurately.

**Claude (Claude Code)** was used throughout, and wrote most of the code in
this repository: `model/model.py`, `backend/lambda_function.py`,
`backend/reminder.py`, `backend/telegram_webhook.py`,
`backend/local_server.py`, `frontend/index.html` (including the 3D room,
three.js), `template.yaml` and the tests.

The demo video's intro film was rendered from the same 3D room with the
open-source [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) render
and mix tools (MIT). Claude also recorded the page scenes of the demo
(automated with Playwright) and edited the video with ffmpeg. All the narration
is my own voice, and I recorded the Telegram scene myself.

What it did **not** do:

- The engineering approach — modelling this as a CSTR mass balance — came from
  my coursework, and I directed the implementation.
- Every physical constant was sourced and checked against published
  literature rather than generated. See [SOURCES.md](SOURCES.md).
- The calibration decision was mine: the first version used 200 g/kg, which
  overpredicted the chamber experiment by a factor of two. Back-solving the
  emission factor from the published data and revising to 130 g/kg is the
  reason the model now reproduces a real measurement.

## Repository

```
model/model.py              the physics, standard library only
backend/lambda_function.py  HTTP handler for the web page
backend/reminder.py         nightly Hindi voice reminder, skips warm nights
backend/telegram_webhook.py Telegram sign-up conversation
backend/local_server.py     local dev server wrapping the real handler
backend/build.py            builds the deployment zip
frontend/index.html         the web page, one file (includes the 3D room)
template.yaml               full architecture as AWS SAM
tests/                      46 tests: physics, inversions, Monte Carlo, bot
SOURCES.md                  every number, with citation
```

## Licence

MIT.
