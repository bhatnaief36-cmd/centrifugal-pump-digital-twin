from pathlib import Path

import numpy as np
import pandas as pd

import generate_telemetry
from early_warning import HEALTHY_UNTIL_DAY, add_bearing_early_warning
from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures
from rul_estimate import predict_failure_day

INPUT_PATH = Path("data/pump_telemetry_30d.csv")
SEED = 7
FRESH_DATA_SEED = 99
RUL_CHECK_DAY = 24.0
TRUE_FAILURE_DAY = 28.6


def noisy_temperature(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Bearing RTD noise roughly 3x the clean data."""
    return df.assign(bearing_temp_c=df["bearing_temp_c"] + rng.normal(0, 1.7, len(df)))


def drifting_temperature_sensor(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Bearing RTD slowly reads high, +2 °C by day 30."""
    return df.assign(bearing_temp_c=df["bearing_temp_c"] + np.linspace(0, 2.0, len(df)))


def biased_ambient_sensor(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Ambient transmitter reads 3 °C low, e.g. installed in a shaded spot."""
    return df.assign(ambient_temp_c=df["ambient_temp_c"] - 3.0)


def bad_reading_spikes(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """2% of bearing readings are +10 °C glitches from loose wiring."""
    spikes = (rng.random(len(df)) < 0.02) * 10.0
    return df.assign(bearing_temp_c=df["bearing_temp_c"] + spikes)


def flow_meter_reads_high(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Flow meter over-reads by 5%, e.g. a worn orifice plate or wrong density setting."""
    return df.assign(flow_m3h=df["flow_m3h"] * 1.05)


def speed_sensor_reads_low(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Speed pickup under-reads by 2% (about 30 rpm)."""
    return df.assign(speed_rpm=df["speed_rpm"] * 0.98)


def missing_data(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """5% of readings lost at random, plus a 12-hour communications outage on day 20."""
    day = (df["timestamp"] - df["timestamp"].iloc[0]).dt.total_seconds() / 86400
    keep = (rng.random(len(df)) > 0.05) & ~day.between(20.0, 20.5)
    return df[keep].reset_index(drop=True)


def fresh_data(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """A new 30-day dataset from a different random seed: same faults, different regimes and noise."""
    generate_telemetry.SEED = FRESH_DATA_SEED
    return generate_telemetry.generate()


def fresh_data_noisy(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    return noisy_temperature(fresh_data(df, rng), rng)


SCENARIOS = {
    "Clean data": lambda df, rng: df,
    "3x temperature noise": noisy_temperature,
    "Bearing sensor drifts +2 °C": drifting_temperature_sensor,
    "Ambient sensor reads 3 °C low": biased_ambient_sensor,
    "2% bad-reading spikes": bad_reading_spikes,
    "Flow meter reads 5% high": flow_meter_reads_high,
    "Speed sensor reads 2% low": speed_sensor_reads_low,
    "Missing data + 12h outage": missing_data,
    "Fresh data (new seed)": fresh_data,
    "Fresh data + 3x noise": fresh_data_noisy,
}


def evaluate_scenario(telemetry: pd.DataFrame) -> dict[str, str | int]:
    d = add_bearing_early_warning(evaluate_fault_signatures(PumpPhysicsBaseline().compute_baseline(telemetry)))
    d["day"] = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400

    injected_cav = d["injected_fault"] == "cavitation_risk"
    flagged_cav = d["diagnostic_state"] == "cavitation_risk"
    result = {
        "false_brg": int((d["bearing_early_warning"] & (d["day"] < HEALTHY_UNTIL_DAY)).sum()),
        "first_brg": "never",
        "rul": "-",
        "cav_caught": f"{int((injected_cav & flagged_cav).sum())}/{int(injected_cav.sum())}",
        "false_cav": int((flagged_cav & ~injected_cav).sum()),
    }

    warnings = d.loc[d["bearing_early_warning"], "day"]
    if warnings.empty:
        return result

    warning_day = warnings.iloc[0]
    history = d[(d["day"] >= warning_day) & (d["day"] <= RUL_CHECK_DAY)]
    predicted = predict_failure_day(history["day"].to_numpy(), history["temp_drift_c"].to_numpy(), RUL_CHECK_DAY)
    result["first_brg"] = f"day {warning_day:.1f}"
    result["rul"] = "no crossing" if predicted is None else f"{predicted - RUL_CHECK_DAY:.1f}d"
    return result


def main() -> None:
    clean = pd.read_csv(INPUT_PATH, parse_dates=["timestamp"])
    rng = np.random.default_rng(SEED)

    print(f"RUL checked on day {RUL_CHECK_DAY:.0f}; true RUL is {TRUE_FAILURE_DAY - RUL_CHECK_DAY:.1f}d\n")
    print(f"{'Scenario':<31} {'False brg':>9} {'First brg warn':>14} {'RUL est.':>9} {'Cav caught':>10} {'False cav':>9}")
    for name, corrupt in SCENARIOS.items():
        r = evaluate_scenario(corrupt(clean, rng))
        print(f"{name:<31} {r['false_brg']:>9} {r['first_brg']:>14} {r['rul']:>9} {r['cav_caught']:>10} {r['false_cav']:>9}")


if __name__ == "__main__":
    main()
