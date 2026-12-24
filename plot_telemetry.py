from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from pump_twin_physics import PumpPhysicsBaseline, evaluate_fault_signatures

INPUT_PATH = Path("data/pump_telemetry_30d.csv")
OUTPUT_PATH = Path("plots/pump_twin_30d.png")

BLUE = "#257de0"
GREY = "#666666"
TEXT = "#191919"
GRID = "#e7e7e7"
STATE_COLORS = {"bearing_degradation": "#fbb315", "cavitation_risk": "#f18a59"}
STATE_LABELS = {"bearing_degradation": "Twin says: bearing degradation", "cavitation_risk": "Twin says: cavitation risk"}

HEALTH_ALARM_LINE = 100 * (1 - 0.85 * 0.45)
ISO_VIB_ALARM_MMS = 4.5


def shade_diagnostic_states(ax: plt.Axes, days: np.ndarray, states: np.ndarray) -> None:
    """Shades each continuous run of a non-normal diagnostic state."""
    step = days[1] - days[0]
    run_start = 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[run_start]:
            state = states[run_start]
            if state in STATE_COLORS:
                ax.axvspan(days[run_start], days[i - 1] + step, color=STATE_COLORS[state], alpha=0.35, lw=0)
            run_start = i


def style_axis(ax: plt.Axes, ylabel: str) -> None:
    ax.set_ylabel(ylabel, color=TEXT)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.tick_params(colors=GREY)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)


def main() -> None:
    telemetry = pd.read_csv(INPUT_PATH, parse_dates=["timestamp"])
    d = evaluate_fault_signatures(PumpPhysicsBaseline().compute_baseline(telemetry))

    days = ((d["timestamp"] - d["timestamp"].iloc[0]).dt.total_seconds() / 86400).to_numpy()
    states = d["diagnostic_state"].to_numpy()

    fig, (ax_h, ax_t, ax_v) = plt.subplots(3, 1, figsize=(13, 9), sharex=True)
    for ax in (ax_h, ax_t, ax_v):
        shade_diagnostic_states(ax, days, states)

    ax_h.plot(days, d["health_index"], color=BLUE, lw=1.0)
    ax_h.axhline(HEALTH_ALARM_LINE, color=GREY, lw=1, ls="--")
    ax_h.text(30.1, HEALTH_ALARM_LINE, f"alarm ≈ {HEALTH_ALARM_LINE:.0f}", va="center", color=GREY, fontsize=9)
    ax_h.set_ylim(0, 105)
    style_axis(ax_h, "Health index (0-100)")

    ax_t.plot(days, d["bearing_temp_c"], color=BLUE, lw=1.0, label="Measured")
    ax_t.plot(days, d["exp_bearing_temp_c"], color=GREY, lw=1.0, label="Twin expected")
    ax_t.legend(loc="upper left", frameon=False)
    style_axis(ax_t, "Bearing temp (°C)")

    ax_v.plot(days, d["vib_mms"], color=BLUE, lw=1.0)
    ax_v.axhline(ISO_VIB_ALARM_MMS, color=GREY, lw=1, ls="--")
    ax_v.text(30.1, ISO_VIB_ALARM_MMS, "ISO 10816-3\nzone C/D", va="center", color=GREY, fontsize=9)
    style_axis(ax_v, "Vibration (mm/s RMS)")
    ax_v.set_xlabel("Day", color=TEXT)
    ax_v.set_xlim(0, 30)

    fig.legend(
        handles=[Patch(color=c, alpha=0.35, label=STATE_LABELS[s]) for s, c in STATE_COLORS.items()],
        loc="upper right", ncol=2, frameon=False,
    )
    fig.suptitle("Centrifugal pump digital twin — 30 days of synthetic telemetry", x=0.01, ha="left", color=TEXT)
    fig.tight_layout(rect=(0, 0, 0.97, 0.95))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=130)
    print(f"Saved chart to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
