# Band Kamra

**Carbon monoxide safety for closed rooms heated by a coal angithi.**

Built for WeMakeDevs x AWS Winter Hacks, 17–20 December 2026.

> Band Kamra is not a substitute for a carbon monoxide detector. It is a
> teaching and warning tool built on a published physical model. If you can
> afford a CO alarm, buy one.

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

```
                    ┌─────────────────────────┐
  Web page  ───────▶│  Lambda Function URL    │
  (static)   POST   │  band-kamra-api         │
                    │  runs model.py          │
                    └─────────────────────────┘

                    ┌─────────────────────────┐
  EventBridge  ────▶│  Lambda                 │
  Scheduler         │  band-kamra-reminder    │
  22:30 IST daily   └───────────┬─────────────┘
                                │
                    ┌───────────▼─────────────┐
                    │  DynamoDB               │  who subscribed,
                    │  band-kamra-reminders   │  and their room
                    └───────────┬─────────────┘
                                │
                    ┌───────────▼─────────────┐
                    │  Amazon Polly  hi-IN    │  Hindi speech
                    └───────────┬─────────────┘
                                │
                           Telegram voice note
```

The whole architecture is one reviewable file: [`template.yaml`](template.yaml)
(AWS SAM).

**Why a voice note.** The people most at risk from an angithi are not reliably
literate in Hindi text on a phone screen, and a voice note plays out loud in a
room where more than one person can hear it. The warning has to arrive before
someone falls asleep, in a form they will actually take in.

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

**Deploy:**

```bash
sam validate --lint
sam deploy --guided
```

Then set `API_URL` in `frontend/index.html` to the Function URL that
`sam deploy` prints.

The nightly reminder runs in dry-run mode unless `TELEGRAM_BOT_TOKEN` is set —
it does everything except the final send, and logs what it would have sent.

## AI tools used

Required disclosure, stated accurately.

**Claude (Claude Code)** was used throughout, and wrote most of the code in
this repository: `model/model.py`, `backend/lambda_function.py`,
`backend/reminder.py`, `backend/local_server.py`, `frontend/index.html` and
`template.yaml`.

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
backend/reminder.py         nightly Hindi voice reminder
backend/local_server.py     local dev server wrapping the real handler
backend/build.py            builds the deployment zip
frontend/index.html         the web page, self-contained
template.yaml               full architecture as AWS SAM
SOURCES.md                  every number, with citation
```

## Licence

MIT.
