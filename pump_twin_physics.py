from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PumpSpec:
    """Reference parameters for a centrifugal pump at rated speed N0."""
    rated_speed_rpm: float = 1480.0
    bep_flow_m3h: float = 250.0        # Best Efficiency Point flow rate (m^3/h)
    shutoff_head_m: float = 68.0       # Head at zero flow and rated speed (m)
    bep_head_m: float = 52.0           # Head at BEP and rated speed (m)
    bep_efficiency: float = 0.80       # Hydraulic/pump efficiency at BEP (0-1)
    fluid_density_kgm3: float = 840.0  # e.g., stabilized crude / process liquid
    gravity_ms2: float = 9.81
    ambient_temp_c: float = 35.0
    baseline_temp_rise_c: float = 22.0 # Bearing temp rise above ambient at BEP & N0
    baseline_vib_mms: float = 1.8      # Nominal RMS vibration velocity (mm/s)


class PumpPhysicsBaseline:
    """Computes expected mechanical/hydraulic behavior for a centrifugal pump."""

    def __init__(self, spec: PumpSpec = PumpSpec()) -> None:
        self.spec = spec
        # Parabolic head-flow curve at rated speed N0:
        # H0(Q) = H_shutoff - k * Q^2, where k = (H_shutoff - H_bep) / Q_bep^2
        self._k_curve = (spec.shutoff_head_m - spec.bep_head_m) / (spec.bep_flow_m3h ** 2)

    def expected_head_m(self, flow_m3h: np.ndarray | float, speed_rpm: np.ndarray | float) -> np.ndarray:
        """Expected head (m) scaled by speed ratio s = N / N0 using affinity laws."""
        q = np.maximum(np.asarray(flow_m3h, dtype=float), 0.0)
        s = np.maximum(np.asarray(speed_rpm, dtype=float) / self.spec.rated_speed_rpm, 1e-6)

        # Equivalent flow at rated speed: Q_eq = Q / s
        q_eq = q / s
        h0_eq = np.maximum(self.spec.shutoff_head_m - self._k_curve * (q_eq ** 2), 0.0)

        # Head scales with s^2
        return h0_eq * (s ** 2)

    def expected_efficiency(self, flow_m3h: np.ndarray | float, speed_rpm: np.ndarray | float) -> np.ndarray:
        """Smooth efficiency curve peaking at BEP (scaled by speed), bounded safely."""
        q = np.maximum(np.asarray(flow_m3h, dtype=float), 0.0)
        s = np.maximum(np.asarray(speed_rpm, dtype=float) / self.spec.rated_speed_rpm, 1e-6)

        q_bep_s = self.spec.bep_flow_m3h * s
        flow_ratio = np.where(q_bep_s > 0, q / q_bep_s, 0.0)

        # Smooth drop-off away from BEP flow ratio = 1.0
        eta = self.spec.bep_efficiency * (1.0 - 0.35 * ((flow_ratio - 1.0) ** 2))
        return np.clip(eta, 0.25, self.spec.bep_efficiency)

    def expected_powers_kw(
        self,
        flow_m3h: np.ndarray | float,
        head_m: np.ndarray | float,
        speed_rpm: np.ndarray | float,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Returns (hydraulic_power_kw, shaft_power_kw).
        P_hyd = rho * g * Q * H, where Q is converted from m^3/h to m^3/s.
        """
        q_m3s = np.maximum(np.asarray(flow_m3h, dtype=float), 0.0) / 3600.0
        h = np.maximum(np.asarray(head_m, dtype=float), 0.0)
        eta = self.expected_efficiency(flow_m3h, speed_rpm)

        p_hyd_kw = (self.spec.fluid_density_kgm3 * self.spec.gravity_ms2 * q_m3s * h) / 1000.0
        p_shaft_kw = p_hyd_kw / np.maximum(eta, 1e-3)
        return p_hyd_kw, p_shaft_kw

    def expected_bearing_temp_c(
        self,
        shaft_power_kw: np.ndarray | float,
        speed_rpm: np.ndarray | float,
        ambient_temp_c: np.ndarray | float | None = None,
    ) -> np.ndarray:
        """
        Expected bearing temperature (°C) using ambient + thermal load from speed and power.
        Higher shaft power and rotational speed increase bearing/seal frictional heat generation.
        """
        amb = self.spec.ambient_temp_c if ambient_temp_c is None else np.asarray(ambient_temp_c, dtype=float)
        s = np.maximum(np.asarray(speed_rpm, dtype=float) / self.spec.rated_speed_rpm, 1e-6)
        p_kw = np.maximum(np.asarray(shaft_power_kw, dtype=float), 0.0)

        # Reference shaft power at BEP and rated speed
        q_bep_s = self.spec.bep_flow_m3h / 3600.0
        p_ref_kw = (
            self.spec.fluid_density_kgm3 * self.spec.gravity_ms2 * q_bep_s * self.spec.bep_head_m
        ) / (1000.0 * self.spec.bep_efficiency)

        power_factor = np.clip(p_kw / max(p_ref_kw, 1e-3), 0.2, 2.0)
        # Bearing friction rises with speed (~s^1.4) and load/power
        temp_rise = self.spec.baseline_temp_rise_c * (0.55 * (s ** 1.4) + 0.45 * power_factor)
        return amb + temp_rise

    def compute_baseline(self, df: pd.DataFrame) -> pd.DataFrame:
        """Appends expected physics columns and residuals to a telemetry DataFrame."""
        out = df.copy()
        speed = out["speed_rpm"].to_numpy(dtype=float)
        flow = out["flow_m3h"].to_numpy(dtype=float)
        amb = out["ambient_temp_c"].to_numpy(dtype=float) if "ambient_temp_c" in out else None

        # Differential head from suction/discharge pressures if present, else use head_m
        if {"suction_bar", "discharge_bar"}.issubset(out.columns):
            dp_pa = np.maximum((out["discharge_bar"] - out["suction_bar"]).to_numpy(dtype=float), 0.0) * 1e5
            actual_head_m = dp_pa / (self.spec.fluid_density_kgm3 * self.spec.gravity_ms2)
            out["actual_head_m"] = actual_head_m
        elif "head_m" in out.columns:
            actual_head_m = out["head_m"].to_numpy(dtype=float)
            out["actual_head_m"] = actual_head_m
        else:
            raise ValueError("DataFrame must include either ('suction_bar', 'discharge_bar') or 'head_m'.")

        exp_head_m = self.expected_head_m(flow, speed)
        _, exp_shaft_kw = self.expected_powers_kw(flow, exp_head_m, speed)
        exp_temp_c = self.expected_bearing_temp_c(exp_shaft_kw, speed, amb)

        out["exp_head_m"] = exp_head_m
        out["exp_shaft_kw"] = exp_shaft_kw
        out["exp_bearing_temp_c"] = exp_temp_c

        # Residuals: Actual - Expected
        out["head_residual_m"] = out["actual_head_m"] - out["exp_head_m"]
        out["power_residual_kw"] = out["shaft_power_kw"] - out["exp_shaft_kw"]
        out["temp_residual_c"] = out["bearing_temp_c"] - out["exp_bearing_temp_c"]
        return out


def evaluate_fault_signatures(df_with_baseline: pd.DataFrame) -> pd.DataFrame:
    """
    Computes normalized fault scores (0.0 to ~1.0+) and dominant diagnostic state
    from physics residuals and vibration velocity (mm/s RMS).

    Fault signatures modeled:
    1. Cavitation: head drop (negative head_residual_m) + elevated high-frequency/turbulent
       vibration (vib_mms) + suction pressure margin drop (if suction_bar available).
    2. Bearing Degradation: elevated bearing temperature residual (temp_residual_c) +
       rising vibration (vib_mms) without a sharp head collapse.
    3. Hydraulic Restriction / Partial Blockage: head drops below expected curve while flow
       is suppressed relative to speed/curve and shaft power shifts off-curve.
    """
    d = df_with_baseline.copy()

    # 1. Cavitation score: head drop (> 3 m) and vibration rise (> 3.0 mm/s)
    head_drop_score = np.clip((-d["head_residual_m"] - 2.0) / 8.0, 0.0, 1.2)
    vib_cav_score = np.clip((d["vib_mms"] - 3.0) / 4.0, 0.0, 1.2)
    if "suction_bar" in d.columns:
        # Low suction pressure increases vapor-lock / cavitation likelihood
        suction_low_score = np.clip((1.8 - d["suction_bar"]) / 1.2, 0.0, 1.0)
        d["cavitation_score"] = np.clip(0.45 * head_drop_score + 0.35 * vib_cav_score + 0.20 * suction_low_score, 0.0, 1.0)
    else:
        d["cavitation_score"] = np.clip(0.55 * head_drop_score + 0.45 * vib_cav_score, 0.0, 1.0)

    # 2. Bearing degradation score: bearing temp rise (> +5 C) + vibration rise (> +1.5 mm/s above ~1.8)
    temp_score = np.clip((d["temp_residual_c"] - 4.0) / 12.0, 0.0, 1.2)
    vib_brg_score = np.clip((d["vib_mms"] - 2.6) / 3.5, 0.0, 1.2)
    d["bearing_wear_score"] = np.clip(0.55 * temp_score + 0.45 * vib_brg_score, 0.0, 1.0)

    # 3. Hydraulic restriction / blockage score: head loss + power deviation without severe bearing heating
    power_dev_score = np.clip((np.abs(d["power_residual_kw"]) - 5.0) / 20.0, 0.0, 1.0)
    low_temp_penalty = np.clip(1.0 - np.maximum(d["temp_residual_c"] - 3.0, 0.0) / 10.0, 0.2, 1.0)
    d["restriction_score"] = np.clip((0.60 * head_drop_score + 0.40 * power_dev_score) * low_temp_penalty, 0.0, 1.0)

    # Overall Health Index (0-100): penalizes worst active fault signature
    max_fault = np.maximum.reduce([
        d["cavitation_score"].to_numpy(),
        d["bearing_wear_score"].to_numpy(),
        d["restriction_score"].to_numpy(),
    ])
    d["health_index"] = np.round(np.clip(100.0 * (1.0 - 0.85 * max_fault), 0.0, 100.0), 1)

    # Assign primary diagnostic label when threshold (>= 0.45) is crossed
    scores_matrix = np.column_stack([
        d["cavitation_score"].to_numpy(),
        d["bearing_wear_score"].to_numpy(),
        d["restriction_score"].to_numpy(),
    ])
    best_idx = np.argmax(scores_matrix, axis=1)
    best_val = np.max(scores_matrix, axis=1)
    labels = ["cavitation_risk", "bearing_degradation", "hydraulic_restriction"]

    d["diagnostic_state"] = np.where(
        best_val >= 0.45,
        [labels[i] for i in best_idx],
        "normal",
    )
    return d


if __name__ == "__main__":
    # Quick smoke test with 4 representative operating points
    sample = pd.DataFrame({
        "speed_rpm": [1480.0, 1480.0, 1480.0, 1480.0],
        "flow_m3h": [250.0, 240.0, 250.0, 160.0],
        "suction_bar": [2.5, 1.1, 2.5, 2.4],
        "discharge_bar": [7.7, 6.2, 7.7, 6.1],  # dP ~ 5.2 bar -> ~63 m at 840 kg/m3
        "shaft_power_kw": [42.5, 38.0, 54.0, 29.0],
        "bearing_temp_c": [57.0, 59.0, 74.0, 56.0],
        "vib_mms": [1.7, 6.4, 5.2, 2.3],
        "ambient_temp_c": [35.0, 35.0, 35.0, 35.0],
    })

    twin = PumpPhysicsBaseline(PumpSpec())
    evaluated = evaluate_fault_signatures(twin.compute_baseline(sample))
    cols = ["flow_m3h", "actual_head_m", "exp_head_m", "health_index", "diagnostic_state"]
    print(evaluated[cols].to_string(index=False))