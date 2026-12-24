import numpy as np
import pandas as pd

from early_warning import HEALTHY_UNTIL_DAY, add_bearing_early_warning
from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures
from robustness_test import INPUT_PATH, SCENARIOS, SEED

REFERENCE_DAYS = 3.0
TEMP_OFFSET_LIMIT_C = 1.0
HEAD_OFFSET_LIMIT_M = 1.0


def validate_and_correct(d: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """
    Compares residuals over the first REFERENCE_DAYS (assumed healthy, e.g. after commissioning
    or overhaul) against zero. A steady offset means an instrument disagrees with the physics model:
    it is flagged and removed from the residuals before fault scoring.
    """
    day = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400
    reference = d[day < REFERENCE_DAYS]
    temp_offset = reference["temp_residual_c"].mean()
    head_offset = reference["head_residual_m"].mean()

    flags = []
    if abs(temp_offset) > TEMP_OFFSET_LIMIT_C:
        flags.append(f"TEMP {temp_offset:+.1f}°C")
    if abs(head_offset) > HEAD_OFFSET_LIMIT_M:
        flags.append(f"HEAD {head_offset:+.1f}m")

    corrected = d.assign(
        temp_residual_c=d["temp_residual_c"] - temp_offset,
        head_residual_m=d["head_residual_m"] - head_offset,
    )
    return corrected, flags


def summarise(d: pd.DataFrame) -> tuple[int, str, int]:
    """False bearing warnings on healthy days, first bearing warning day, cavitation rows caught."""
    d = add_bearing_early_warning(evaluate_fault_signatures(d))
    day = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400
    false_brg = int((d["bearing_early_warning"] & (day < HEALTHY_UNTIL_DAY)).sum())
    warnings = day[d["bearing_early_warning"]]
    first_brg = "never" if warnings.empty else f"day {warnings.iloc[0]:.1f}"
    cav_caught = int(((d["injected_fault"] == "cavitation_risk") & (d["diagnostic_state"] == "cavitation_risk")).sum())
    return false_brg, first_brg, cav_caught


def main() -> None:
    clean = pd.read_csv(INPUT_PATH, parse_dates=["timestamp"])
    rng = np.random.default_rng(SEED)
    twin = PumpPhysicsBaseline()

    print(f"Reference window: days 0-{REFERENCE_DAYS:.0f}.  Flag limits: ±{TEMP_OFFSET_LIMIT_C} °C, ±{HEAD_OFFSET_LIMIT_M} m\n")
    print(f"{'Scenario':<31} {'Validation flags':<22} {'False brg':>13} {'First brg warn':>18} {'Cav caught':>12}")
    print(f"{'':<31} {'':<22} {'before→after':>13} {'before → after':>18} {'before→after':>12}")
    for name, corrupt in SCENARIOS.items():
        d = twin.compute_baseline(corrupt(clean, rng))
        corrected, flags = validate_and_correct(d)
        fb0, first0, cav0 = summarise(d)
        fb1, first1, cav1 = summarise(corrected)
        flag_text = ", ".join(flags) or "OK"
        print(f"{name:<31} {flag_text:<22} {f'{fb0}→{fb1}':>13} {f'{first0} → {first1}':>18} {f'{cav0}→{cav1}':>12}")


if __name__ == "__main__":
    main()
