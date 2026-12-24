from dataclasses import dataclass
import numpy as np
import pandas as pd

R_UNIVERSAL = 8.314


@dataclass(frozen=True)
class CompressorSpec:
    rated_speed_rpm: float = 10000.0
    bep_flow_am3h: float = 12000.0
    shutoff_head_kjkg: float = 100.0
    bep_head_kjkg: float = 80.0
    bep_efficiency: float = 0.80
    surge_flow_am3h: float = 8400.0
    gas_mw_kgkmol: float = 18.0
    gas_k: float = 1.28
    gas_z: float = 0.95
    suction_bar: float = 30.0
    suction_temp_c: float = 40.0
    baseline_vib_um: float = 20.0


class CompressorPhysicsBaseline:
    def __init__(self, spec: CompressorSpec = CompressorSpec()) -> None:
        self.spec = spec
        self._k_curve = (spec.shutoff_head_kjkg - spec.bep_head_kjkg) / (spec.bep_flow_am3h ** 2)
        self._r_gas = R_UNIVERSAL / (spec.gas_mw_kgkmol / 1000.0)

    def _speed_ratio(self, speed_rpm):
        return np.maximum(np.asarray(speed_rpm, dtype=float) / self.spec.rated_speed_rpm, 1e-6)

    def expected_head_kjkg(self, flow_am3h, speed_rpm):
        q = np.maximum(np.asarray(flow_am3h, dtype=float), 0.0)
        s = self._speed_ratio(speed_rpm)
        q_eq = q / s
        h_eq = np.maximum(self.spec.shutoff_head_kjkg - self._k_curve * (q_eq ** 2), 0.0)
        return h_eq * (s ** 2)

    def expected_efficiency(self, flow_am3h, speed_rpm):
        q = np.maximum(np.asarray(flow_am3h, dtype=float), 0.0)
        flow_ratio = q / (self.spec.bep_flow_am3h * self._speed_ratio(speed_rpm))
        eta = self.spec.bep_efficiency * (1.0 - 0.5 * ((flow_ratio - 1.0) ** 2))
        return np.clip(eta, 0.50, self.spec.bep_efficiency)

    def surge_margin_pct(self, flow_am3h, speed_rpm):
        q_surge = self.spec.surge_flow_am3h * self._speed_ratio(speed_rpm)
        return 100.0 * (np.asarray(flow_am3h, dtype=float) - q_surge) / q_surge

    def suction_density_kgm3(self, suction_bar, suction_temp_c):
        t1_k = np.asarray(suction_temp_c, dtype=float) + 273.15
        return np.asarray(suction_bar, dtype=float) * 1e5 / (self.spec.gas_z * self._r_gas * t1_k)

    def polytropic_exponent(self, efficiency):
        return (self.spec.gas_k - 1.0) / (self.spec.gas_k * np.maximum(efficiency, 1e-3))

    def expected_discharge(self, head_kjkg, efficiency, suction_bar, suction_temp_c):
        t1_k = np.asarray(suction_temp_c, dtype=float) + 273.15
        sigma = self.polytropic_exponent(efficiency)
        zrt1 = self.spec.gas_z * self._r_gas * t1_k
        temp_ratio = 1.0 + np.asarray(head_kjkg, dtype=float) * 1000.0 * sigma / zrt1
        pressure_ratio = temp_ratio ** (1.0 / sigma)
        return np.asarray(suction_bar, dtype=float) * pressure_ratio, t1_k * temp_ratio - 273.15

    def expected_temp_for_ratio(self, pressure_ratio, efficiency, suction_temp_c):
        t1_k = np.asarray(suction_temp_c, dtype=float) + 273.15
        return t1_k * np.asarray(pressure_ratio, dtype=float) ** self.polytropic_exponent(efficiency) - 273.15

    def expected_power_kw(self, flow_am3h, head_kjkg, efficiency, suction_bar, suction_temp_c):
        mass_kgs = self.suction_density_kgm3(suction_bar, suction_temp_c) * np.asarray(flow_am3h, dtype=float) / 3600.0
        return mass_kgs * np.asarray(head_kjkg, dtype=float) / np.maximum(efficiency, 1e-3)

    def measured_performance(self, suction_bar, discharge_bar, suction_temp_c, discharge_temp_c):
        t1_k = np.asarray(suction_temp_c, dtype=float) + 273.15
        t2_k = np.asarray(discharge_temp_c, dtype=float) + 273.15
        pressure_ratio = np.maximum(np.asarray(discharge_bar, dtype=float) / np.asarray(suction_bar, dtype=float), 1.0001)
        sigma = np.log(np.maximum(t2_k / t1_k, 1.0001)) / np.log(pressure_ratio)
        efficiency = (self.spec.gas_k - 1.0) / (self.spec.gas_k * sigma)
        head_kjkg = self.spec.gas_z * self._r_gas * t1_k * (pressure_ratio ** sigma - 1.0) / sigma / 1000.0
        return head_kjkg, efficiency

    def compute_baseline(self, df):
        out = df.copy()
        flow = out["flow_am3h"].to_numpy(dtype=float)
        speed = out["speed_rpm"].to_numpy(dtype=float)
        p1 = out["suction_bar"].to_numpy(dtype=float)
        t1 = out["suction_temp_c"].to_numpy(dtype=float)
        exp_head = self.expected_head_kjkg(flow, speed)
        exp_eta = self.expected_efficiency(flow, speed)
        exp_p2, _ = self.expected_discharge(exp_head, exp_eta, p1, t1)
        exp_t2 = self.expected_temp_for_ratio(out["discharge_bar"] / out["suction_bar"], exp_eta, t1)
        act_head, act_eta = self.measured_performance(p1, out["discharge_bar"], t1, out["discharge_temp_c"])
        out["exp_head_kjkg"] = exp_head
        out["exp_efficiency"] = exp_eta
        out["exp_discharge_bar"] = exp_p2
        out["exp_discharge_temp_c"] = exp_t2
        out["exp_shaft_kw"] = self.expected_power_kw(flow, exp_head, exp_eta, p1, t1)
        out["actual_head_kjkg"] = act_head
        out["actual_efficiency"] = act_eta
        out["surge_margin_pct"] = self.surge_margin_pct(flow, speed)
        out["head_residual_kjkg"] = act_head - exp_head
        out["efficiency_residual_pts"] = 100.0 * (act_eta - exp_eta)
        out["discharge_temp_residual_c"] = out["discharge_temp_c"] - exp_t2
        out["power_residual_kw"] = out["shaft_power_kw"] - out["exp_shaft_kw"]
        return out


def evaluate_fault_signatures(df_with_baseline):
    d = df_with_baseline.copy()
    margin_score = np.clip((10.0 - d["surge_margin_pct"]) / 10.0, 0.0, 1.2)
    vib_surge_score = np.clip((d["vib_um"] - 30.0) / 30.0, 0.0, 1.2)
    d["surge_score"] = np.clip(0.65 * margin_score + 0.35 * vib_surge_score, 0.0, 1.0)
    eta_loss_score = np.clip((-d["efficiency_residual_pts"] - 1.5) / 5.0, 0.0, 1.2)
    hot_discharge_score = np.clip((d["discharge_temp_residual_c"] - 2.0) / 8.0, 0.0, 1.2)
    d["fouling_score"] = np.clip(0.6 * eta_loss_score + 0.4 * hot_discharge_score, 0.0, 1.0)
    max_fault = np.maximum(d["surge_score"].to_numpy(), d["fouling_score"].to_numpy())
    d["health_index"] = np.round(np.clip(100.0 * (1.0 - 0.85 * max_fault), 0.0, 100.0), 1)
    scores_matrix = np.column_stack([d["surge_score"].to_numpy(), d["fouling_score"].to_numpy()])
    labels = np.array(["surge_risk", "fouling"])
    d["diagnostic_state"] = np.where(scores_matrix.max(axis=1) >= 0.45, labels[scores_matrix.argmax(axis=1)], "normal")
    return d


def _demo_reading(model, flow, speed, efficiency_loss=0.0, vib_um=None):
    spec = model.spec
    head = model.expected_head_kjkg(flow, speed)
    eta = model.expected_efficiency(flow, speed) - efficiency_loss
    head_delivered = head * eta / (eta + efficiency_loss)
    p2, t2 = model.expected_discharge(head_delivered, eta, spec.suction_bar, spec.suction_temp_c)
    return {
        "speed_rpm": speed, "flow_am3h": flow,
        "suction_bar": spec.suction_bar, "suction_temp_c": spec.suction_temp_c,
        "discharge_bar": float(p2), "discharge_temp_c": float(t2),
        "shaft_power_kw": float(model.expected_power_kw(flow, head_delivered, eta, spec.suction_bar, spec.suction_temp_c)),
        "vib_um": spec.baseline_vib_um if vib_um is None else vib_um,
    }


if __name__ == "__main__":
    model = CompressorPhysicsBaseline()
    cases = {
        "healthy at BEP": _demo_reading(model, 12000, 10000),
        "healthy, 90% speed": _demo_reading(model, 10800, 9000),
        "near surge": _demo_reading(model, 8800, 10000, vib_um=55),
        "fouled (-5 pts eff.)": _demo_reading(model, 12000, 10000, efficiency_loss=0.05),
    }
    df = pd.DataFrame(cases.values(), index=cases.keys())
    result = evaluate_fault_signatures(model.compute_baseline(df))
    cols = ["discharge_bar", "discharge_temp_c", "shaft_power_kw", "actual_efficiency",
            "surge_margin_pct", "discharge_temp_residual_c", "health_index", "diagnostic_state"]
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    print(result[cols].round(2))
