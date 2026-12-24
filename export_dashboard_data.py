import json
from pathlib import Path

import numpy as np
import pandas as pd

from early_warning import DRIFT_THRESHOLD_C, PERSIST_WINDOW, held_for
from plot_pipeline import run_pipeline
from plot_telemetry import ISO_VIB_ALARM_MMS
from pump_twin_physics import PumpSpec
from rul_estimate import FAILURE_DRIFT_C, MIN_HISTORY_DAYS, predict_failure_day
from sensor_validation import REFERENCE_DAYS

INPUT_PATH = Path("data/pump_telemetry_30d.csv")
OUTPUT_PATH = Path("dashboard/pump_data.js")
EVENT_MERGE_GAP_ROWS = 3


def rolling_rul(d: pd.DataFrame, warning_day: float) -> list[float | None]:
    """RUL forecast at every reading, using only the drift history available at that moment."""
    days = d["day"].to_numpy()
    drift = d["temp_drift_c"].to_numpy()
    rul: list[float | None] = []
    for i, now in enumerate(days):
        if now < warning_day + MIN_HISTORY_DAYS:
            rul.append(None)
        elif drift[i] >= FAILURE_DRIFT_C:
            rul.append(0.0)
        else:
            since_warning = days[: i + 1] >= warning_day
            predicted = predict_failure_day(days[: i + 1][since_warning], drift[: i + 1][since_warning], now)
            rul.append(None if predicted is None else round(predicted - now, 2))
    return rul


def state_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) row indices of True runs, merging runs separated by short gaps."""
    runs: list[tuple[int, int]] = []
    for i in np.flatnonzero(mask):
        if runs and i - runs[-1][1] <= EVENT_MERGE_GAP_ROWS:
            runs[-1] = (runs[-1][0], i)
        else:
            runs.append((i, i))
    return runs


def build_events(d: pd.DataFrame, flags: list[str]) -> list[dict]:
    ts = d["timestamp"].dt.strftime("%Y-%m-%d %H:%M")
    baseline_end = np.flatnonzero(d["day"].to_numpy() >= REFERENCE_DAYS)[0]
    events = [{
        "time": ts.iloc[baseline_end],
        "level": "warning" if flags else "info",
        "text": f"Sensor validation after {REFERENCE_DAYS:.0f}-day baseline: "
        + (", ".join(flags) if flags else "all instruments agree with the model"),
    }]
    for start, end in state_runs((d["diagnostic_state"] == "cavitation_risk").to_numpy()):
        events.append({"time": ts.iloc[start], "level": "critical", "text": "Cavitation risk detected"})
        confirmed = min(end + EVENT_MERGE_GAP_ROWS, len(d) - 1)
        events.append({"time": ts.iloc[confirmed], "level": "info", "text": "Cavitation cleared (confirmed after 30 min)"})

    first = {
        "Bearing early warning: temperature drift above "
        f"{DRIFT_THRESHOLD_C} °C for 6 h": d["bearing_early_warning"],
        "Original twin: sustained bearing degradation alarm": held_for(
            (d["diagnostic_state"] == "bearing_degradation").set_axis(d["timestamp"]), PERSIST_WINDOW
        ).to_numpy(),
        f"Bearing drift reached failure limit ({FAILURE_DRIFT_C:.0f} °C)": d["temp_drift_c"] >= FAILURE_DRIFT_C,
    }
    levels = ["warning", "serious", "critical"]
    for (text, mask), level in zip(first.items(), levels):
        hits = np.flatnonzero(np.asarray(mask))
        if hits.size:
            events.append({"time": ts.iloc[hits[0]], "level": level, "text": text})
    return sorted(events, key=lambda e: e["time"])


def main() -> None:
    d, flags = run_pipeline(pd.read_csv(INPUT_PATH, parse_dates=["timestamp"]))
    warning_day = d.loc[d["bearing_early_warning"], "day"].iloc[0]
    spec = PumpSpec()

    series = {
        "speed_rpm": d["speed_rpm"].round(1),
        "flow_m3h": d["flow_m3h"].round(1),
        "suction_bar": d["suction_bar"].round(2),
        "discharge_bar": d["discharge_bar"].round(2),
        "head_m": d["actual_head_m"].round(2),
        "exp_head_m": d["exp_head_m"].round(2),
        "shaft_power_kw": d["shaft_power_kw"].round(1),
        "bearing_temp_c": d["bearing_temp_c"].round(1),
        "exp_bearing_temp_c": d["exp_bearing_temp_c"].round(1),
        "vib_mms": d["vib_mms"].round(2),
        "ambient_temp_c": d["ambient_temp_c"].round(1),
        "health_index": d["health_index"].round(1),
        "temp_drift_c": d["temp_drift_c"].round(2),
    }
    payload = {
        "meta": {
            "start": d["timestamp"].iloc[0].strftime("%Y-%m-%d %H:%M"),
            "step_minutes": 10,
            "rows": len(d),
            "rated_speed_rpm": spec.rated_speed_rpm,
            "bep_flow_m3h": spec.bep_flow_m3h,
            "shutoff_head_m": spec.shutoff_head_m,
            "drift_threshold_c": DRIFT_THRESHOLD_C,
            "failure_drift_c": FAILURE_DRIFT_C,
            "iso_vib_alarm_mms": ISO_VIB_ALARM_MMS,
            "validation_flags": flags,
        },
        "series": {name: values.tolist() for name, values in series.items()},
        "diagnostic_state": d["diagnostic_state"].tolist(),
        "early_warning": d["bearing_early_warning"].astype(int).tolist(),
        "rul_days": rolling_rul(d, warning_day),
        "events": build_events(d, flags),
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("window.PUMP_DATA = " + json.dumps(payload) + ";\n", encoding="utf-8")

    print(f"Saved {len(d):,} readings to {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size / 1024:.0f} KB)\n")
    print("Event log:")
    for e in payload["events"]:
        print(f"  {e['time']}  [{e['level']:<8}] {e['text']}")


if __name__ == "__main__":
    main()
