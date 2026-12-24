from pathlib import Path

import pandas as pd

from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures

INPUT_PATH = Path("data/pump_telemetry_30d.csv")

SMOOTH_WINDOW = "12h"
DRIFT_THRESHOLD_C = 1.5
PERSIST_WINDOW = "6h"
HEALTHY_UNTIL_DAY = 15.0


def held_for(flag: pd.Series, window: str) -> pd.Series:
    """True once `flag` has been True for every reading in the trailing `window`."""
    return flag.astype(float).rolling(window).min().astype(bool)


def add_bearing_early_warning(d: pd.DataFrame) -> pd.DataFrame:
    """Flags a slow bearing-temperature drift that holds above threshold for PERSIST_WINDOW."""
    out = d.set_index("timestamp")
    out["temp_drift_c"] = out["temp_residual_c"].rolling(SMOOTH_WINDOW).mean()
    out["bearing_early_warning"] = held_for(out["temp_drift_c"] > DRIFT_THRESHOLD_C, PERSIST_WINDOW)
    return out.reset_index()


def first_day(d: pd.DataFrame, mask: pd.Series) -> float:
    first_hit = d.loc[mask, "timestamp"].iloc[0]
    return (first_hit - d["timestamp"].iloc[0]).total_seconds() / 86400


def main() -> None:
    telemetry = pd.read_csv(INPUT_PATH, parse_dates=["timestamp"])
    d = evaluate_fault_signatures(PumpPhysicsBaseline().compute_baseline(telemetry))
    d = add_bearing_early_warning(d)

    original_alarm = held_for(
        (d["diagnostic_state"] == "bearing_degradation").set_axis(d["timestamp"]), PERSIST_WINDOW
    ).to_numpy()
    day_original = first_day(d, original_alarm)
    day_early = first_day(d, d["bearing_early_warning"])

    day_index = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400
    healthy = day_index < HEALTHY_UNTIL_DAY
    false_alarms = int((d["bearing_early_warning"] & healthy).sum())

    print(f"Bearing fault injected from:          day {HEALTHY_UNTIL_DAY:.1f}")
    print(f"Original twin, sustained alarm:       day {day_original:.1f}")
    print(f"Early warning (12h drift > {DRIFT_THRESHOLD_C} °C):   day {day_early:.1f}")
    print(f"Extra warning time gained:            {day_original - day_early:.1f} days")
    print(f"False early warnings, days 0-15:      {false_alarms} rows")


if __name__ == "__main__":
    main()
