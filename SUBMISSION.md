# Band Kamra — Winter Hacks submission

*Copy each section into the matching field of the submission form.*

---

## Project name

Band Kamra (बंद कमरा, "closed room")

## One-line pitch

Tells you, in Hindi, how many minutes a closed room with a burning angithi takes to become dangerous, and reminds you at bedtime on cold nights.

## Links

- **Demo video (under 3 min):** https://youtu.be/XGL8_s1Zgx4
- **Live web page:** http://band-kamra-web-anshul.s3-website.ap-south-1.amazonaws.com
- **Telegram bot:** https://t.me/Band_Kamra_bot
- **Repository:** https://github.com/AnshulModi007/band-kamra
- **Hear a voice note:** https://github.com/AnshulModi007/band-kamra/blob/main/docs/sample-voice-note.mp3
- **Live API:** https://qnwgagbfgwghk7sld5nxcaniq40geflk.lambda-url.ap-south-1.on.aws/

---

## The problem

Every winter in North India, families burn a coal angithi in a closed room to stay warm, shut the door and window against the cold, and go to sleep. Carbon monoxide builds up with no smell and no colour, and the early signs feel like ordinary sleepiness in a warm room. Every winter, deaths from this are reported in the news.

What people get wrong is how fast it happens. The usual belief is that it's only a problem "if you leave it burning all night". In an ordinary bedroom, the air passes 400 ppm in about 19 minutes.

## What it does

1. **Web page (Hinglish, with an English switch).** You enter your room size, how much coal, how open the window is and when the angithi was lit. It shows how many minutes until the air becomes dangerous, with a likely range, a graph of the whole night and a 3D view of the room filling up. It then shows the same room with the window open, so you can see what difference a window makes and where its limit is. It gives the clock time the air turns dangerous, a before-sleep checklist, and a WhatsApp share so the warning can reach family groups.
2. **Telegram bot.** Sign up with `/start` and three button taps; nothing to type. Location is optional, and it's rounded to about 1 km before it's stored. The **🔊 Abhi suno** button plays tonight's voice note straight away, so you can hear it without waiting for 22:30.
3. **Nightly Hindi voice note.** At 22:30 the bot sends a voice note in Hindi with the minutes for *your* room. If the forecast low is above 15 °C, nobody is lighting an angithi, so it stays quiet. A reminder that comes every night gets ignored.

For a 3.5 × 3 × 3 m bedroom with 1.2 kg of coal:

| Ventilation | Peak CO | Time to 400 ppm |
|---|---|---|
| Door and window closed | 1806 ppm | 19 min (likely 13–24) |
| Window ajar | 719 ppm | 24 min |
| Window fully open | 288 ppm | never reaches it |

## The engineering (why a chemical engineer built this)

I'm a third-year chemical engineering student. The room is a continuous stirred-tank reactor: the fire is the feed, air leaking through the room is the outflow, and CO is the species.

- **Mass balance:** `V dC/dt = E − ACH·V·C`, solved exactly: `C(t) = C_ss(1 − e^(−ACH·t))` while the coal burns, then exponential decay. The minutes are the exact inverse, `t = −ln(1 − C/C_ss)/ACH`, not a time-stepped guess.
- **Calibrated, not picked.** Published CO emission factors for charcoal span 35–600 g/kg. My first choice (200 g/kg) overpredicted a published chamber experiment (BAM/BfR: 800 g of charcoal in a 19 m³ chamber) by about two times, so I back-solved the factor from that experiment instead. That gives 108–151 g/kg; the model uses 130.
- **Honest about uncertainty.** A Monte Carlo run (150 draws) over the three inputs I'm least sure of gives every answer as a range, not a single number. A tornado chart shows which input matters most: the air-change rate and the burn rate, not the calibrated emission factor. Those are the two worth measuring next.
- **Run backwards as a design problem.** Bisection on the air-change rate finds how much ventilation would keep the room under the WHO 15-minute limit. The stack-effect equation (BS 5925) turns that into a window gap: about 80 cm on an 8 °C night, and more than a fully open window on a mild night. **A window cannot make a burning angithi safe**, so the advice is to put it out.
- **A fire that changes as it dies.** A two-phase (flaming, then smouldering) emission profile, solved exactly across both phases and releasing the same total CO. Result: a slightly lower peak, but the room stays above 400 ppm for 5.4 hours instead of 4.9.
- **Checked.** 46 unit tests. The closed-form solution is checked against an independent Runge-Kutta integration of the raw mass balance and agrees to within 0.1 ppm. Every constant is cited in `SOURCES.md`, and every assumption is labelled as one.

## How it uses AWS

All of it is one AWS SAM template (`template.yaml`), deployed in ap-south-1 (Mumbai). See `docs/architecture.png`.

| Service | What it does here |
|---|---|
| **AWS Lambda** (3 functions, Python 3.12) | `band-kamra-api` runs the model for the web page; `band-kamra-telegram` handles bot sign-up; `band-kamra-reminder` sends the nightly voice notes. All three import the same `model.py`, so the bot and the page always give the same number. |
| **Lambda Function URLs** | Public HTTPS endpoints for the API and the Telegram webhook, with no API Gateway needed. |
| **Amazon DynamoDB** | Each subscriber's room, coal, window setting and rounded location. |
| **Amazon EventBridge Scheduler** | Runs the reminder at 17:00 UTC (22:30 IST) every night. |
| **Amazon Polly** | Turns the warning into Hindi speech (voice Kajal) for the voice note. |
| **AWS Secrets Manager** | The Telegram bot token (never in code, environment variables or the repo) and a generated webhook secret that every Telegram request must carry. |
| **Amazon CloudWatch + Amazon SNS** | Three alarms (reminder failed, API errors, traffic spike) that email me. |
| **Amazon S3** | Hosts the web page as a static website. |

## Challenges

- **The emission factor.** The first number I tried didn't match a real experiment. Calibrating against the chamber test, and then carrying the remaining uncertainty through Monte Carlo, made the model something I can defend.
- **"Just open a window" turned out to be wrong.** Running the model backwards showed a window can't supply enough air on a mild night. That changed the app's main advice.
- **Getting the warning to people.** SMS to Indian numbers needs DLT registration, and the people most at risk won't open a website at bedtime. A Telegram voice note in Hindi, sign-up by buttons only, and silence on warm nights were the answer.
- **Account limits.** My account's Lambda concurrency limit is 10, so I couldn't reserve concurrency to protect the public API. I added a CloudWatch traffic-spike alarm instead.

## What's next

- Measure a real angithi's burn rate and a real room's air leakage with a low-cost CO sensor. The sensitivity analysis says these two inputs matter most.
- Make the closed-room leak rate depend on the indoor–outdoor temperature difference.
- Validate against a second published experiment.
- A WhatsApp share button, since that's how safety messages actually travel in families.

> Band Kamra is a warning and teaching tool, not a substitute for a CO detector. If you can afford a CO alarm, buy one.

## AI tools used

- **Claude (Claude Code, by Anthropic)** wrote most of the code: the model, the three Lambda handlers, the web page including the 3D room, the SAM template, the tests and the architecture diagram. It also helped me plan and debug.
  - The modelling approach (CSTR mass balance), the calibration decision, and the choice of what to warn about and how were mine. I directed the work and checked the physics.
- **Lemo-Opuscar** (open-source film tools, MIT licence) was used, driven by Claude, to render the 3D intro film. Claude also recorded the screen scenes of the demo (automated with Playwright) and edited the video with ffmpeg. **All the narration is my own voice**, and I recorded the Telegram scene myself.
- **Amazon Polly** generates the Hindi voice notes inside the product.

## Team

Solo: Anshul Modi, B.Tech Chemical Engineering, IIT Dharwad.
