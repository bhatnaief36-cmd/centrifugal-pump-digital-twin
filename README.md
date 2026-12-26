# Centrifugal Pump Digital Twin

A learning project: a physics-based **asset health twin** of an oil & gas centrifugal process pump, written in Python, with a 3D web dashboard.

It watches the pump's sensors, compares each reading with what the physics says the pump *should* be doing, and uses the gap (the residual) to detect faults, warn early, and forecast remaining useful life.

> Built step by step as a career-switch portfolio project. The plant data is **simulated**: see [Limitations](#limitations).

**▶ [Open the live 3D dashboard](https://bhatnaief36-cmd.github.io/centrifugal-pump-digital-twin/dashboard/)**: press Play, switch to *Live simulation* for random faults, or *Training* to diagnose a hidden fault yourself.

![Dashboard on day 26.5: bearing degradation active, with a remaining-life forecast](images/dashboard.png)

## What it does

| Stage | File | What it does |
|---|---|---|
| Physics baseline | `pump_twin_physics.py` | Pump curve + affinity laws give the expected head, power and bearing temperature for any flow and speed |
| Simulated plant | `generate_telemetry.py` | 30 days of 10-minute sensor data from an **as-built** pump that deviates from its datasheet (2% less head, 2 points less efficiency, bearing 1 °C warmer), with injected faults (cavitation events, a bearing that slowly wears out) |
| Fault scoring | `pump_twin_physics.py` | Scores cavitation, bearing degradation and hydraulic restriction; health index 0–100 |
| Early warning | `early_warning.py` | Flags bearing wear when the temperature residual stays above 1.5 °C for 6 hours |
| Remaining useful life | `rul_estimate.py` | Fits the drift trend (past data only) and forecasts when it reaches the failure limit |
| Calibration + sensor validation | `sensor_validation.py` | Learns the pump's own commissioning fingerprint (first 3 healthy days), calibrates it out, and flags only *changes* from it as instrument problems |
| Robustness test | `robustness_test.py` | Re-runs the twin under 10 scenarios: noise, sensor drift and bias, missing data, a fresh random seed |
| Charts | `plot_telemetry.py`, `plot_pipeline.py` | Telemetry and full-pipeline charts |
| Dashboard | `export_dashboard_data.py`, `dashboard/` | 3D pump (three.js) with gauges, status tiles, trends, event log, synthesised pump sound, and a live random-fault simulation |
| Training mode | `dashboard/` (*Training* button) | Instructor-led or self-study fault scenarios (cavitation, bearing wear, faulty instrument, no fault). The twin's verdicts are hidden; the trainee diagnoses from raw readings, sound and the 3D pump, then picks the fault and the action, and gets feedback |
| Competency matrix | [`docs/competency_matrix.md`](docs/competency_matrix.md) | Framework for an LNG control room operator: 10 areas, 26 competencies with performance criteria, assessment methods and 4 proficiency levels; shows which rows the simulator evidences |
| Competency records | `dashboard/` (*Competency records* in training mode) | Each attempt is saved as evidence: trainee, assessor, mode, scenario, answers, result, hours from fault to diagnosis, and what the twin itself said. Stored in the browser; downloadable as CSV |

## Results on the 30-day dataset

Full calibrated pipeline (`plot_pipeline.py`), on a plant that does **not** match the twin's datasheet:

- **Bearing wear caught 7.4 days earlier** than instant fault scoring alone (early warning on day 18.8 vs day 26.2), with **0 false alarms** in the healthy period.
- **RUL forecast** settles on day 28.6 from day 24 onwards, against an actual failure on day 28.7, using no future data.
- **Calibration** absorbs the pump's +1.0 °C / −1.0 m offset from its datasheet, so the twin no longer blames healthy instruments for the pump's own difference.
- **Sensor validation** removed **2,160 false alarms** caused by a biased ambient-temperature sensor, and restored cavitation detection with a biased speed sensor (cavitation readings caught: 56 → 70).

![Full pipeline: sensor validation, early warning and RUL over 30 days](images/pump_twin_pipeline.png)

## How to run

```bash
pip install -r requirements.txt
python generate_telemetry.py        # creates data/pump_telemetry_30d.csv
python plot_telemetry.py            # plots/pump_twin_30d.png
python early_warning.py
python rul_estimate.py
python robustness_test.py
python sensor_validation.py
python plot_pipeline.py             # plots/pump_twin_pipeline.png
python export_dashboard_data.py     # creates dashboard/pump_data.js
```

`early_warning.py` and `rul_estimate.py` show their stage on the raw, uncalibrated twin; the results above come from the calibrated pipeline.

Then open `dashboard/index.html` in a browser (it loads three.js from a CDN, so it needs internet access). The repository already includes a generated `dashboard/pump_data.js`, so the dashboard also works without running the scripts.

## Limitations

Stated honestly, because they matter:

1. **The data is simulated.** The simulated pump deliberately differs from the datasheet the twin uses, and the twin calibrates for it, but the fault shapes are still my own model. Next: test on public bearing datasets.
2. **Simplified physics**: constant fluid properties, no process dynamics or control loops.
3. **Thresholds are hand-tuned** for this dataset, not derived from plant history.
4. **The dashboard's live mode is a JavaScript copy of the Python twin.** It was checked to give identical results, but the Python code is the reference.

In a real plant, sensor data would come from a historian (e.g. via OPC UA) instead of CSV files.

## Roadmap

- [x] Model mismatch in the simulated plant, with commissioning calibration
- [ ] Test on public bearing datasets
- [x] **Training mode**: an instructor picks a fault (or self-study picks one at random), a trainee diagnoses it from the dashboard
- [x] **Competency assessment**: diagnosis, action and time to detect recorded as evidence, downloadable as CSV
- [x] [Competency matrix](docs/competency_matrix.md) for an LNG control room operator (10 areas, 26 competencies), linking simulator scenarios to the competencies they evidence
- [ ] More scenarios, e.g. compressor surge (`compressor_twin_physics.py`, in progress)

## Built with

Python (NumPy, pandas, Matplotlib) · three.js · Web Audio API
