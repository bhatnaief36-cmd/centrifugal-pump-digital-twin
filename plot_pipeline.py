from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from early_warning import DRIFT_THRESHOLD_C, PERSIST_WINDOW, add_bearing_early_warning, held_for
from plot_telemetry import BLUE, GREY, STATE_COLORS, STATE_LABELS, TEXT, shade_diagnostic_states, style_axis
from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures
from rul_estimate import FAILURE_DRIFT_C, predict_failure_day
from sensor_validation import validate_and_correct

INPUT_PATH = Path("data/pump_telemetry_30d.csv")
OUTPUT_PATH = Path("plots/pump_twin_pipeline.png")


def run_pipeline(telemetry: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    d, flags = validate_and_correct(PumpPhysicsBaseline().compute_baseline(telemetry))
    d = add_bearing_early_warning(evaluate_fault_signatures(d))
    d["day"] = (d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400
    return d, flags


def daily_rul(d: pd.DataFrame, warning_day: float, failure_day: float) -> tuple[list[float], list[float]]:
    check_days, estimates = [], []
    for check_day in np.arange(np.ceil(warning_day + 0.5), np.floor(failure_day) + 1):
        history = d[(d["day"] >= warning_day) & (d["day"] <= check_day)]
        predicted = predict_failure_day(history["day"].to_numpy(), history["temp_drift_c"].to_numpy(), check_day)
        if predicted is not None:
            check_days.append(check_day)
            estimates.append(predicted - check_day)
    return check_days, estimates


def mark_day(axes, day: float, label: str, style: str) -> None:
    for ax in axes:
        ax.axvline(day, color=TEXT, lw=1, ls=style)
    axes[0].text(day, 104, f" {label}\n day {day:.1f}", color=TEXT, fontsize=9, va="bottom")


def main() -> None:
    d, flags = run_pipeline(pd.read_csv(INPUT_PATH, parse_dates=["timestamp"]))

    original_alarm = held_for((d["diagnostic_state"] == "bearing_degradation").set_axis(d["timestamp"]), PERSIST_WINDOW)
    original_day = d.loc[original_alarm.to_numpy(), "day"].iloc[0]
    warning_day = d.loc[d["bearing_early_warning"], "day"].iloc[0]
    failure_day = d.loc[d["temp_drift_c"] >= FAILURE_DRIFT_C, "day"].iloc[0]
    check_days, rul_estimates = daily_rul(d, warning_day, failure_day)

    fig, (ax_h, ax_d, ax_r) = plt.subplots(3, 1, figsize=(13, 9.5), sharex=True)
    shade_diagnostic_states(ax_h, d["day"].to_numpy(), d["diagnostic_state"].to_numpy())

    ax_h.plot(d["day"], d["health_index"], color=BLUE, lw=1.0)
    ax_h.set_ylim(0, 103)
    style_axis(ax_h, "Health index (0-100)")

    ax_d.plot(d["day"], d["temp_drift_c"], color=BLUE, lw=1.5)
    ax_d.axhline(DRIFT_THRESHOLD_C, color=GREY, lw=1, ls="--")
    ax_d.axhline(FAILURE_DRIFT_C, color=GREY, lw=1, ls="--")
    ax_d.text(30.1, DRIFT_THRESHOLD_C, "early\nwarning", va="center", color=GREY, fontsize=9)
    ax_d.text(30.1, FAILURE_DRIFT_C, "failure\nlimit", va="center", color=GREY, fontsize=9)
    style_axis(ax_d, "Bearing temp drift (°C,\n12h avg above expected)")

    ax_r.plot([warning_day, failure_day], [failure_day - warning_day, 0], color=GREY, lw=1.5, label="Actual RUL")
    ax_r.plot(check_days, rul_estimates, "o", color=BLUE, ms=7, label="Twin estimate (daily)")
    ax_r.legend(loc="upper left", frameon=False)
    style_axis(ax_r, "Remaining useful\nlife (days)")
    ax_r.set_xlabel("Day", color=TEXT)
    ax_r.set_xlim(0, 30)

    mark_day((ax_h, ax_d, ax_r), warning_day, "Early warning", "-")
    mark_day((ax_h, ax_d, ax_r), original_day, "Original alarm", ":")

    fig.legend(
        handles=[plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.35, label=STATE_LABELS[s]) for s, c in STATE_COLORS.items()],
        loc="upper right", ncol=2, frameon=False,
    )
    validation = "sensor validation: OK" if not flags else "sensor validation: " + ", ".join(flags)
    fig.suptitle(
        f"Pump digital twin pipeline — {original_day - warning_day:.1f} extra days of warning ({validation})",
        x=0.01, ha="left", color=TEXT,
    )
    fig.tight_layout(rect=(0, 0, 0.96, 0.95))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=130)
    print(f"Saved chart to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
