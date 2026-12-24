from pathlib import Path

import numpy as np
import pandas as pd

from early_warning import add_bearing_early_warning
from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures

INPUT_PATH = Path("data/pump_telemetry_30d.csv")

FAILURE_DRIFT_C = 15.0
MIN_HISTORY_DAYS = 0.5


def predict_failure_day(days: np.ndarray, drift: np.ndarray, now: float) -> float | None:
    """Fits drift = a*t^2 + b*t + c and returns the first day after `now` it reaches FAILURE_DRIFT_C."""
    a, b, c = np.polyfit(days, drift, 2)
    roots = np.roots([a, b, c - FAILURE_DRIFT_C])
    future = [r.real for r in roots if abs(r.imag) < 1e-9 and r.real > now]
    return min(future) if future else None


def main() -> None:
    telemetry = pd.read_csv(INPUT_PATH, parse_dates=["timestamp"])
    d = add_bearing_early_warning(evaluate_fault_signatures(PumpPhysicsBaseline().compute_baseline(telemetry)))
    d["day"] = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400

    warning_day = d.loc[d["bearing_early_warning"], "day"].iloc[0]
    actual_failure_day = d.loc[d["temp_drift_c"] >= FAILURE_DRIFT_C, "day"].iloc[0]

    print(f"Early warning from day {warning_day:.1f}; drift reaches {FAILURE_DRIFT_C:.0f} °C on day {actual_failure_day:.1f}\n")
    print(f"{'Check day':>9} {'Drift °C':>9} {'Predicted fail':>15} {'RUL est.':>9} {'RUL actual':>11}")

    for check_day in np.arange(np.ceil(warning_day + MIN_HISTORY_DAYS), np.floor(actual_failure_day) + 1):
        history = d[(d["day"] >= warning_day) & (d["day"] <= check_day)]
        now_drift = history["temp_drift_c"].iloc[-1]
        predicted = predict_failure_day(history["day"].to_numpy(), history["temp_drift_c"].to_numpy(), check_day)
        actual_rul = actual_failure_day - check_day
        if predicted is None:
            print(f"{check_day:>9.0f} {now_drift:>9.1f} {'no crossing':>15} {'-':>9} {actual_rul:>10.1f}d")
        else:
            print(f"{check_day:>9.0f} {now_drift:>9.1f} {predicted:>15.1f} {predicted - check_day:>8.1f}d {actual_rul:>10.1f}d")


if __name__ == "__main__":
    main()
