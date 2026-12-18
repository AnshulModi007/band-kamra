# Sources

Every number used in the Band Kamra CO model, with where it came from.
Values marked **ASSUMPTION** are our own estimates, not measurements. They are
exposed as adjustable inputs in the app so a user can correct them.

---

## 1. CO emission factor, EF (g CO per kg fuel burned)

Measured factors for charcoal vary by more than a factor of ten, because stove
design, air supply and how completely the fuel burns all change the result.
A *smouldering* angithi in a closed room sits at the bad end of this range,
because poor air supply is exactly what produces CO instead of CO2.

| Fuel / stove | EF (g CO per kg) | Source |
|---|---|---|
| Charcoal, "angethi"-type stove (China + India, carbon balance, 56 fuel/stove combinations) | up to ~280 | Zhang et al., *Atmospheric Environment* — [Carbon monoxide from cookstoves in developing countries: 1. Emission factors](https://www.sciencedirect.com/science/article/abs/pii/S1465997299000045) |
| Charcoal, Asian biomass stoves (>30 stoves) | 35–198 | [Emission factors of wood and charcoal-fired cookstoves](https://www.osti.gov/etdeweb/biblio/20327718) (Bhattacharya et al.) |
| Charcoal, improved "mbaula" stove, unvented | 343 (mean); ~601 at high air-inlet setting | Same cookstove emission literature, reported in [Emission factors of wood and charcoal-fired cookstoves](https://www.researchgate.net/publication/223040081_Emission_factors_of_wood_and_charcoal-fired_cookstoves) |
| Charcoal, barbecue grills (retort-kiln charcoal) | 157 ± 64, and 219 ± 45 in a second test | [Particulate and gaseous emissions from charcoal combustion in barbecue grills](https://www.researchgate.net/publication/324831017_Particulate_and_gaseous_emissions_from_charcoal_combustion_in_barbecue_grills) |
| Charcoal, smouldering combustion | 98–495 mg/g, i.e. 98–495 g/kg | [Toxic emissions from smouldering combustion of woody biomass and derived char](https://www.researchgate.net/publication/333496285_Toxic_emissions_from_smouldering_combustion_of_woody_biomass_and_derived_char_with_a_case_study_of_CO_build-up_in_an_ISO_container) |

**Value used in the model:** `EF_charcoal = 130 g/kg`, with a low case of 35 and
a high case of 350 shown as an uncertainty band on the graph.

This is **not** the midpoint of the published range. It is back-solved from the
BAM/BfR chamber experiment in section 5: burning 800 g of charcoal in a 19 m³
chamber produced over 3,000 ppm in about two hours, which implies an emission
factor of **108–151 g/kg** depending on the chamber's air-change rate. We take
130 g/kg, the middle of that calibrated window, which also sits comfortably
inside the independently published 35–198 g/kg range for Asian charcoal stoves.

Calibrating against a measured result is more defensible than picking a number
out of a range that spans more than a factor of ten. `validate()` in
`model/model.py` prints this calculation every time it runs.

---

## 2. Burn rate, m (kg fuel per hour)

No published burn rate for a domestic Indian angithi was found.

**ASSUMPTION:** `m = 0.4 kg/h`.
Reasoning: a household angithi is typically loaded with roughly 1–1.5 kg of
charcoal and stays glowing for about 3–4 hours. The app lets the user pick a
loaded mass instead, and derives the rate from it.

This assumption is the single biggest source of error in the model and is
labelled as such in the UI.

---

## 3. Air changes per hour, ACH (1/h)

| Condition | ACH | Source |
|---|---|---|
| Bedroom, measured across 390 bedrooms | mean 0.81, median 0.43 | Sekhar et al. 2020, *Building and Environment*, [Bedroom ventilation: review of existing evidence and current standards](https://www.scribd.com/document/1062049164/Sekhar-et-al-2020-B-E-Bedroom-ventilation-Review-of-existing-evidence-and-current-standards) |
| Bedroom, **door and window closed** | 0.67 | Same review |
| Living rooms and bedrooms, Indian design *requirement* (NBC) | 3 (minimum) | Cited in the same review. This is a design target for new construction, **not** what an old sealed room actually achieves. |

**Values used in the model** (ACH rises as the room is opened up):

| Setting | ACH | Basis |
|---|---|---|
| Everything shut, old sealed room | 0.3 | low end of the measured bedroom spread |
| Door and window closed (default) | 0.7 | the measured 0.67 figure, rounded |
| Window slightly open | 2.0 | **ASSUMPTION**, interpolated towards the NBC design figure |
| Window fully open | 5.0 | **ASSUMPTION** |

---

## 4. Danger thresholds

### WHO indoor air guidelines (2010)

| Averaging time | Limit | In ppm |
|---|---|---|
| 15 minutes | 100 mg/m³ | 87 ppm |
| 1 hour | 35 mg/m³ | 30 ppm |
| 8 hours | 10 mg/m³ | 8.7 ppm |
| 24 hours | 7 mg/m³ | 6.1 ppm |

Source: WHO, *Guidelines for Indoor Air Quality: Selected Pollutants* (2010) —
[WHO Regional Office for Europe PDF](https://www.afro.who.int/sites/default/files/2017-06/e94535.pdf),
also mirrored at [NCBI Bookshelf](https://www.ncbi.nlm.nih.gov/books/NBK138710/).
The same three short-term values are listed by the German Environment Agency,
[Guide values for carbon monoxide (2021)](https://www.umweltbundesamt.de/sites/default/files/medien/4031/dokumente/guide_values_for_carbon_monoxide_2021.pdf).

### Short-term emergency exposure levels (US National Research Council, 1987)

| Concentration | Time |
|---|---|
| 1,500 ppm | 10 minutes |
| 800 ppm | 30 minutes |
| 400 ppm | 60 minutes |
| 50 ppm | 24 hours |

Source: quoted in [NIOSH, Documentation for IDLH values: Carbon monoxide](https://www.cdc.gov/niosh/idlh/630080.html).

### Alert levels used in the app

| Level | Threshold | Message |
|---|---|---|
| Safe | < 30 ppm | within the WHO 1-hour guideline |
| Caution | 30–87 ppm | above the WHO 1-hour guideline; ventilate |
| Danger | 87–400 ppm | above the WHO 15-minute guideline |
| Critical | > 400 ppm | NRC 60-minute emergency level; put the fire out now |

---

## 5. Validation: does the model match a real experiment?

Germany's BAM / BfR burned **800 g of charcoal in a 19 m³ chamber**, used as a
model of a small garage or living room, and reported:

- **750–1,100 ppm** expected in a closed garage from 800 g of charcoal
- **over 3,000 ppm** after about 2 hours with the charcoal burning openly
- CO spread fairly evenly through the room, which supports the well-mixed assumption

Source: BfR press release, [Grilling with charcoal is definitely not an indoor pursuit!](https://www.bfr.bund.de/en/press-release/grilling-with-charcoal-is-definitely-not-an-indoor-pursuit/)

A separate test in a closed ISO container measured a **time-weighted average of
497 ppm over 2 h 20 min**, with CO alarms sounding at **15–20 minutes** at
820–900 ppm — see the smouldering-combustion paper linked in section 1.

**The model must reproduce the 750–1,100 ppm figure for 800 g of charcoal in
19 m³ at low ACH.** If it does not, the inputs are wrong.

---

## 6. Unit conversion

At 25 °C and 1 atm:

```
ppm = (mg/m³) × 24.45 / 28.01
mg/m³ = ppm × 28.01 / 24.45
```

24.45 L/mol is the molar volume of an ideal gas at 25 °C and 1 atm;
28.01 g/mol is the molar mass of CO.

---

## 7. Stack-effect ventilation through a window

Used to turn a required air-change rate into a window gap in centimetres.

For buoyancy-driven, single-sided ventilation through one opening (warm air
out at the top, cold air in at the bottom):

    Q = (Cd * A / 3) * sqrt( g * h * dT / T_mean )

This is the standard single-opening relation given in **BS 5925:1991**
*Code of practice for ventilation principles and designing for natural
ventilation*, and in **CIBSE AM10** *Natural ventilation in non-domestic
buildings*.

| Symbol | Value used | Note |
|---|---|---|
| Cd | 0.61 | Discharge coefficient of a sharp-edged opening, the usual textbook value |
| h | 1.2 m | Window height. ASSUMPTION for a typical bedroom window |
| window width | 1.0 m | ASSUMPTION |
| T_in | 20 °C | ASSUMPTION for a room heated by an angithi |
| T_out | user input, or the night's forecast minimum | |

What the formula leaves out, stated plainly:

- **Wind.** Wind can add or subtract flow. Ignoring it is conservative on a
  still winter night, which is when the risk is highest.
- **One opening only.** Cross-ventilation through a door and a window gives
  far more flow; this calculation does not take credit for it.
- **Background leakage** of a closed room is subtracted first (the "closed"
  ACH of 0.7), so the window only has to supply the remainder.

The required air-change rate itself comes from inverting the mass balance:
the peak at burn-out, `E/(V*ACH) * (1 - exp(-ACH*t_b))`, falls monotonically
with ACH, so a bisection finds the unique ACH that meets the target.

The design target is the **WHO 15-minute guideline, 87 ppm** (section 4).
For the default bedroom this needs about 17 air changes per hour - roughly
an 80 cm gap at 8 °C outside, and more than a fully open 1 m window on a
mild 15 °C night. The honest conclusion is that a window cannot make a
burning angithi safe; putting it out can.

## 8. Uncertainty band (Monte Carlo)

Each run draws 150 samples from triangular (low, most likely, high)
distributions and reports the 10th, 50th and 90th percentiles:

| Input | Low | Most likely | High | Basis |
|---|---|---|---|---|
| Emission factor (g/kg) | 108 | 130 | 151 | Back-solved range from the BAM/BfR chamber test, section 5 |
| Burn rate (kg/h) | 0.25 | 0.40 | 0.60 | ASSUMPTION, no published value (section 2) |
| ACH multiplier | 0.6 | 1.0 | 1.6 | ASSUMPTION; real rooms leak more or less than nominal |

The generator is seeded, so the same room always gives the same band.
Triangular distributions are a deliberate choice for inputs where only a
plausible range is known - they do not pretend to more knowledge than that.

## 9. Weather

Nightly minimum temperature from **Open-Meteo** (open-meteo.com), a free
forecast API that needs no key. Used to skip reminders on nights warmer than
15 °C (ASSUMPTION) and as T_out in section 7. If the lookup fails, the
reminder is sent anyway.

## 10. Smouldering phase (scenario, not measured)

| Parameter | Value | Status |
|---|---|---|
| Fraction of fuel that smoulders | 0.3 | ASSUMPTION |
| Smouldering burn rate / flaming burn rate | 0.5 | ASSUMPTION |
| Smouldering EF / flaming EF | 3.0 | ASSUMPTION |

The mean emission factor is held at the calibrated 130 g/kg, so the total CO
released is unchanged. The implied phase factors, 81 g/kg flaming and
244 g/kg smouldering, fall inside the published ranges in section 1 (35-198
for charcoal stoves, 98-495 for smouldering char). This is a sanity check,
not a validation.

## 11. Disclaimer

This model estimates risk from published averages. Real emission rates depend on
the fuel, the stove and how it is burning. **Band Kamra is not a substitute for a
carbon monoxide detector.** Nobody should use it to decide that burning fuel
indoors is safe.
