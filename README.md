# Centrifugal Pump Digital Twin

A learning project: a physics-based **asset health twin** of an oil & gas centrifugal process pump, written in Python, with a 3D web dashboard.

It watches the pump's sensors, compares each reading with what the physics says the pump *should* be doing, and uses the gap (the residual) to detect faults, warn early, and forecast remaining useful life.

> Built step by step as a career-switch portfolio project. The plant data is **simulated**: see [Limitations](#limitations).

**▶ [Open the live 3D dashboard](https://bhatnaief36-cmd.github.io/centrifugal-pump-digital-twin/dashboard/)**: press Play, or switch to *Live simulation* for random faults.

![Dashboard on day 26.5: bearing degradation active, 2.2 days of remaining life forecast](images/dashboard.png)

## What it does

| Stage | File | What it does |
|---|---|---|
| Physics baseline | `pump_twin_physics.py` | Pump curve + affinity laws give the expected head, power and bearing temperature for any flow and speed |
| Simulated plant | `generate_telemetry.py` | 30 days of 10-minute sensor data with injected faults (cavitation events, a bearing that slowly wears out) |
| Fault scoring | `pump_twin_physics.py` | Scores cavitation, bearing degradation and hydraulic restriction; health index 0–100 |
| Early warning | `early_warning.py` | Flags bearing wear when the temperature residual stays above 1.5 °C for 6 hours |
| Remaining useful life | `rul_estimate.py` | Fits the drift trend (past data only) and forecasts when it reaches the failure limit |
| Sensor validation | `sensor_validation.py` | Learns a 3-day baseline and detects biased instruments before they cause false alarms |
| Robustness test | `robustness_test.py` | Re-runs the twin under 10 scenarios: noise, sensor drift and bias, missing data, a fresh random seed |
| Charts | `plot_telemetry.py`, `plot_pipeline.py` | Telemetry and full-pipeline charts |
| Dashboard | `export_dashboard_data.py`, `dashboard/` | 3D pump (three.js) with gauges, status tiles, trends, event log, synthesised pump sound, and a live random-fault simulation |

## Results on the 30-day dataset

- **Bearing wear caught 7.2 days earlier** than instant fault scoring alone (early warning on day 18.7 vs day 25.9), with **0 false alarms** in the healthy period.
- **RUL forecast** settles on the actual failure day (28.6) from day 24 onwards, using no future data.
- **Sensor validation** removed **2,160 false alarms** caused by a biased ambient-temperature sensor, and restored cavitation detection with a biased speed sensor (cavitation readings caught: 52 → 70, the same as with a healthy sensor).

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

Then open `dashboard/index.html` in a browser (it loads three.js from a CDN, so it needs internet access). The repository already includes a generated `dashboard/pump_data.js`, so the dashboard also works without running the scripts.

## Limitations

Stated honestly, because they matter:

1. **The data is simulated, and the simulator uses the same physics as the twin.** Healthy data therefore fits the model perfectly. A real pump differs from its datasheet curve; next step is to add model mismatch to the simulated plant and to test on public bearing datasets.
2. **Simplified physics**: constant fluid properties, no process dynamics or control loops.
3. **Thresholds are hand-tuned** for this dataset, not derived from plant history.
4. **The dashboard's live mode is a JavaScript copy of the Python twin.** It was checked to give identical results, but the Python code is the reference.

In a real plant, sensor data would come from a historian (e.g. via OPC UA) instead of CSV files.

## Roadmap

- [ ] Model mismatch in the simulated plant; re-run robustness tests
- [ ] **Training mode**: an instructor triggers a fault, a trainee diagnoses it from the dashboard
- [ ] **Competency assessment**: score diagnosis, time to detect and action; record it as evidence
- [ ] Competency matrix linking scenarios to operator competencies
- [ ] More scenarios, e.g. compressor surge (`compressor_twin_physics.py`, in progress)

## Built with

Python (NumPy, pandas, Matplotlib) · three.js · Web Audio API
