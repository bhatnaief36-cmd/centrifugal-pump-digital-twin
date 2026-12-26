from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from pump_twin_physics import PumpPhysicsBaseline, PumpSpec, evaluate_fault_signatures

OUTPUT_PATH = Path("data/pump_telemetry_30d.csv")
START = "2026-11-01 00:00"
DAYS = 30
STEP_MIN = 10
SEED = 42

BEARING_START_DAY = 15.0
CAVITATION_WINDOWS_DAYS = [(7.25, 7.75), (22.0, 22.4)]


def as_built_spec(datasheet: PumpSpec) -> PumpSpec:
    return replace(
        datasheet,
        shutoff_head_m=66.6,
        bep_head_m=51.0,
        bep_efficiency=0.78,
        baseline_temp_rise_c=23.0,
    )


def build_operating_regimes(n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-constant speed and BEP-flow-fraction setpoints, held for 6-12 hours each."""
    speed_options = np.array([1380.0, 1430.0, 1480.0])
    flow_fraction_options = np.array([0.80, 0.92, 1.00, 1.08])
    speed = np.empty(n)
    flow_fraction = np.empty(n)
    i = 0
    while i < n:
        hold = int(rng.integers(36, 73))
        speed[i:i + hold] = rng.choice(speed_options)
        flow_fraction[i:i + hold] = rng.choice(flow_fraction_options)
        i += hold
    return speed, flow_fraction


def window_shape(t_days: np.ndarray, start: float, end: float) -> np.ndarray:
    """0 outside the window, smooth sine rise to 1 at the window centre and back to 0."""
    inside = (t_days >= start) & (t_days <= end)
    phase = np.clip((t_days - start) / (end - start), 0.0, 1.0)
    return np.where(inside, np.sin(np.pi * phase), 0.0)


def generate() -> pd.DataFrame:
    spec = PumpSpec()
    rng = np.random.default_rng(SEED)
    plant = PumpPhysicsBaseline(as_built_spec(spec))

    n = DAYS * 24 * 60 // STEP_MIN
    timestamps = pd.date_range(START, periods=n, freq=f"{STEP_MIN}min")
    t_days = np.arange(n) * STEP_MIN / (24 * 60)

    speed_set, flow_fraction = build_operating_regimes(n, rng)
    speed = speed_set + rng.normal(0, 3.0, n)
    flow = flow_fraction * spec.bep_flow_m3h * (speed_set / spec.rated_speed_rpm)
    flow = flow * (1 + rng.normal(0, 0.015, n))

    hour = (t_days % 1) * 24
    ambient = 35.0 + 7.0 * np.sin(2 * np.pi * (hour - 9) / 24) + rng.normal(0, 0.4, n)

    head = plant.expected_head_m(flow, speed)
    _, shaft_kw = plant.expected_powers_kw(flow, head, speed)
    bearing_temp = plant.expected_bearing_temp_c(shaft_kw, speed, ambient)
    vib = spec.baseline_vib_mms * (speed / spec.rated_speed_rpm) ** 2
    suction = np.full(n, 2.4)

    bearing_progress = np.clip((t_days - BEARING_START_DAY) / (DAYS - BEARING_START_DAY), 0.0, 1.0) ** 1.6
    bearing_temp = bearing_temp + 18.0 * bearing_progress
    vib = vib + 4.5 * bearing_progress
    shaft_kw = shaft_kw + 2.0 * bearing_progress

    cavitation = np.zeros(n)
    for start, end in CAVITATION_WINDOWS_DAYS:
        cavitation = np.maximum(cavitation, window_shape(t_days, start, end))
    suction = suction - 1.5 * cavitation
    head = head - 10.0 * cavitation
    vib = vib + 3.5 * cavitation
    shaft_kw = shaft_kw - 3.0 * cavitation

    head = head + rng.normal(0, 0.6, n)
    suction = suction + rng.normal(0, 0.03, n)
    shaft_kw = shaft_kw + rng.normal(0, 0.8, n)
    bearing_temp = bearing_temp + rng.normal(0, 0.6, n)
    vib = np.maximum(vib + rng.normal(0, 0.12, n), 0.0)

    discharge = suction + spec.fluid_density_kgm3 * spec.gravity_ms2 * head / 1e5

    injected_fault = np.select(
        [cavitation > 0.3, bearing_progress > 0.3],
        ["cavitation_risk", "bearing_degradation"],
        default="normal",
    )

    return pd.DataFrame({
        "timestamp": timestamps,
        "speed_rpm": speed.round(1),
        "flow_m3h": flow.round(2),
        "suction_bar": suction.round(3),
        "discharge_bar": discharge.round(3),
        "shaft_power_kw": shaft_kw.round(2),
        "bearing_temp_c": bearing_temp.round(2),
        "vib_mms": vib.round(3),
        "ambient_temp_c": ambient.round(2),
        "injected_fault": injected_fault,
    })


def main() -> None:
    telemetry = generate()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    telemetry.to_csv(OUTPUT_PATH, index=False)
    print(f"Saved {len(telemetry):,} rows to {OUTPUT_PATH}")

    evaluated = evaluate_fault_signatures(PumpPhysicsBaseline().compute_baseline(telemetry))

    print("\nDiagnostic state counts:")
    print(evaluated["diagnostic_state"].value_counts().to_string())
    print(f"\nAverage health_index: {evaluated['health_index'].mean():.1f}")

    print("\nDetected vs injected (rows):")
    print(pd.crosstab(evaluated["injected_fault"], evaluated["diagnostic_state"]).to_string())


if __name__ == "__main__":
    main()
