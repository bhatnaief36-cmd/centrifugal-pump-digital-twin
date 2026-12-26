(function (root) {
  const SPEC = {
    ratedSpeed: 1480, bepFlow: 250, shutoffHead: 68, bepHead: 52, bepEff: 0.8,
    rho: 840, g: 9.81, baseTempRise: 22, baseVib: 1.8,
  };
  const K_CURVE = (SPEC.shutoffHead - SPEC.bepHead) / SPEC.bepFlow ** 2;
  const P_REF_KW = (SPEC.rho * SPEC.g * (SPEC.bepFlow / 3600) * SPEC.bepHead) / (1000 * SPEC.bepEff);

  const STEP_MIN = 10;
  const PER_DAY = (24 * 60) / STEP_MIN;
  const REFERENCE_DAYS = 3;
  const TEMP_OFFSET_LIMIT_C = 1.0;
  const HEAD_OFFSET_LIMIT_M = 1.0;
  const SMOOTH_ROWS = 12 * 6;
  const PERSIST_ROWS = 6 * 6;
  const DRIFT_THRESHOLD_C = 1.5;
  const FAILURE_DRIFT_C = 15.0;
  const MIN_HISTORY_DAYS = 0.5;
  const CONFIRM_ROWS = 3;

  const clip = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  function expectedHead(q, n) {
    const s = Math.max(n / SPEC.ratedSpeed, 1e-6);
    const qEq = Math.max(q, 0) / s;
    return Math.max(SPEC.shutoffHead - K_CURVE * qEq ** 2, 0) * s ** 2;
  }

  function efficiency(q, n) {
    const s = Math.max(n / SPEC.ratedSpeed, 1e-6);
    const ratio = Math.max(q, 0) / (SPEC.bepFlow * s);
    return clip(SPEC.bepEff * (1 - 0.35 * (ratio - 1) ** 2), 0.25, SPEC.bepEff);
  }

  function shaftPower(q, h, n) {
    const hydKw = (SPEC.rho * SPEC.g * (Math.max(q, 0) / 3600) * Math.max(h, 0)) / 1000;
    return hydKw / Math.max(efficiency(q, n), 1e-3);
  }

  function bearingTemp(pKw, n, ambient) {
    const s = Math.max(n / SPEC.ratedSpeed, 1e-6);
    const powerFactor = clip(Math.max(pKw, 0) / P_REF_KW, 0.2, 2.0);
    return ambient + SPEC.baseTempRise * (0.55 * s ** 1.4 + 0.45 * powerFactor);
  }

  function faultScores(headRes, tempRes, powerRes, vib, suction) {
    const headDrop = clip((-headRes - 2) / 8, 0, 1.2);
    const vibCav = clip((vib - 3) / 4, 0, 1.2);
    const suctionLow = clip((1.8 - suction) / 1.2, 0, 1);
    const cav = clip(0.45 * headDrop + 0.35 * vibCav + 0.2 * suctionLow, 0, 1);
    const brg = clip(0.55 * clip((tempRes - 4) / 12, 0, 1.2) + 0.45 * clip((vib - 2.6) / 3.5, 0, 1.2), 0, 1);
    const powerDev = clip((Math.abs(powerRes) - 5) / 20, 0, 1);
    const lowTemp = clip(1 - Math.max(tempRes - 3, 0) / 10, 0.2, 1);
    const restr = clip((0.6 * headDrop + 0.4 * powerDev) * lowTemp, 0, 1);
    const scores = [cav, brg, restr];
    const worst = Math.max(...scores);
    const states = ["cavitation_risk", "bearing_degradation", "hydraulic_restriction"];
    return {
      health: Math.round(clip(100 * (1 - 0.85 * worst), 0, 100) * 10) / 10,
      state: worst >= 0.45 ? states[scores.indexOf(worst)] : "normal",
    };
  }

  function predictFailureDay(days, drift, now) {
    const n = days.length;
    const mean = days.reduce((a, b) => a + b, 0) / n;
    let s1 = 0, s2 = 0, s3 = 0, s4 = 0, y0 = 0, y1 = 0, y2 = 0;
    for (let k = 0; k < n; k++) {
      const t = days[k] - mean, t2 = t * t;
      s1 += t; s2 += t2; s3 += t2 * t; s4 += t2 * t2;
      y0 += drift[k]; y1 += drift[k] * t; y2 += drift[k] * t2;
    }
    const det = (m) => m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
      - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
      + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
    const A = [[s4, s3, s2], [s3, s2, s1], [s2, s1, n]];
    const D = det(A);
    const col = (j) => A.map((row, r) => row.map((v, c) => (c === j ? [y2, y1, y0][r] : v)));
    const a = det(col(0)) / D, b = det(col(1)) / D, c = det(col(2)) / D - FAILURE_DRIFT_C;
    const tNow = now - mean;
    let roots;
    if (Math.abs(a) < 1e-12) roots = Math.abs(b) < 1e-12 ? [] : [-c / b];
    else {
      const disc = b * b - 4 * a * c;
      if (disc < 0) return null;
      roots = [(-b - Math.sqrt(disc)) / (2 * a), (-b + Math.sqrt(disc)) / (2 * a)];
    }
    const future = roots.filter((r) => r > tNow);
    return future.length ? Math.min(...future) + mean : null;
  }

  class LiveTwin {
    constructor() {
      this.rows = 0;
      this.refTemp = []; this.refHead = [];
      this.tempOffset = 0; this.headOffset = 0;
      this.flags = null;
      this.tempRes = [];
      this.aboveThreshold = [];
      this.bearingState = [];
      this.warningStart = null;
      this.warnDays = []; this.warnDrift = [];
      this.cavRun = null;
      this.events = [];
      this.limitReached = false;
      this.originalAlarmRaised = false;
    }

    event(level, text) {
      this.events.push({ row: this.rows, level, text });
    }

    push(r) {
      const day = this.rows / PER_DAY;
      const expHead = expectedHead(r.flow_m3h, r.speed_rpm);
      const expShaft = shaftPower(r.flow_m3h, expHead, r.speed_rpm);
      const expTemp = bearingTemp(expShaft, r.speed_rpm, r.ambient_temp_c);
      const head = (Math.max(r.discharge_bar - r.suction_bar, 0) * 1e5) / (SPEC.rho * SPEC.g);

      let tempRes = r.bearing_temp_c - expTemp;
      let headRes = head - expHead;
      if (day < REFERENCE_DAYS) {
        this.refTemp.push(tempRes);
        this.refHead.push(headRes);
      } else if (this.flags === null) {
        const avg = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
        this.tempOffset = avg(this.refTemp);
        this.headOffset = avg(this.refHead);
        this.flags = [];
        if (Math.abs(this.tempOffset) > TEMP_OFFSET_LIMIT_C) this.flags.push(`TEMP ${this.tempOffset >= 0 ? "+" : ""}${this.tempOffset.toFixed(1)}°C`);
        if (Math.abs(this.headOffset) > HEAD_OFFSET_LIMIT_M) this.flags.push(`HEAD ${this.headOffset >= 0 ? "+" : ""}${this.headOffset.toFixed(1)}m`);
        this.event(this.flags.length ? "warning" : "info", `Sensor validation after ${REFERENCE_DAYS}-day baseline: `
          + (this.flags.length ? this.flags.join(", ") : "all instruments agree with the model"));
      }
      tempRes -= this.tempOffset;
      headRes -= this.headOffset;

      const { health, state } = faultScores(headRes, tempRes, r.shaft_power_kw - expShaft, r.vib_mms, r.suction_bar);

      this.tempRes.push(tempRes);
      const window = this.tempRes.slice(-SMOOTH_ROWS);
      const drift = window.reduce((a, b) => a + b, 0) / window.length;
      this.aboveThreshold.push(drift > DRIFT_THRESHOLD_C);
      const earlyWarning = this.aboveThreshold.slice(-PERSIST_ROWS).every(Boolean);

      if (earlyWarning && this.warningStart === null) {
        this.warningStart = day;
        this.warnDays = []; this.warnDrift = [];
        this.event("warning", `Bearing early warning: temperature drift above ${DRIFT_THRESHOLD_C} °C for 6 h`);
      } else if (!earlyWarning && this.warningStart !== null) {
        this.warningStart = null;
        this.limitReached = false;
        this.originalAlarmRaised = false;
      }

      let rul = null;
      if (this.warningStart !== null) {
        this.warnDays.push(day);
        this.warnDrift.push(drift);
        if (drift >= FAILURE_DRIFT_C) rul = 0;
        else if (day >= this.warningStart + MIN_HISTORY_DAYS) {
          const predicted = predictFailureDay(this.warnDays, this.warnDrift, day);
          rul = predicted === null ? null : Math.round((predicted - day) * 100) / 100;
        }
      }
      if (drift >= FAILURE_DRIFT_C && !this.limitReached) {
        this.limitReached = true;
        this.event("critical", `Bearing drift reached failure limit (${FAILURE_DRIFT_C} °C)`);
      }

      this.bearingState.push(state === "bearing_degradation");
      if (!this.originalAlarmRaised && this.bearingState.slice(-PERSIST_ROWS).every(Boolean)) {
        this.originalAlarmRaised = true;
        this.event("serious", "Original twin: sustained bearing degradation alarm");
      }

      if (state === "cavitation_risk") {
        if (this.cavRun === null) this.event("critical", "Cavitation risk detected");
        this.cavRun = 0;
      } else if (this.cavRun !== null && ++this.cavRun > CONFIRM_ROWS - 1) {
        this.cavRun = null;
        this.event("info", "Cavitation cleared (confirmed after 30 min)");
      }

      this.rows++;
      return {
        head_m: head, exp_head_m: expHead, exp_bearing_temp_c: expTemp,
        health_index: health, diagnostic_state: state,
        temp_drift_c: drift, early_warning: earlyWarning ? 1 : 0, rul_days: rul,
      };
    }
  }

  function gaussian() {
    let u = 0, v = 0;
    while (u === 0) u = Math.random();
    while (v === 0) v = Math.random();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
  const uniform = (lo, hi) => lo + Math.random() * (hi - lo);

  const TRAINING_SCENARIOS = {
    cavitation: { cavitation: { startDay: 4, rampHours: 2 }, answer: { fault: "cavitation", action: "restore_suction" } },
    bearing: { wear: { startDay: 3.5, days: 3 }, answer: { fault: "bearing", action: "plan_bearing" } },
    instrument: { sensorBias: { startDay: 4, tempC: 6 }, answer: { fault: "instrument", action: "check_instrument" } },
    none: { answer: { fault: "none", action: "continue" } },
  };

  class LivePlant {
    constructor(scenario = null) {
      this.row = 0;
      this.holdLeft = 0;
      this.speedSet = SPEC.ratedSpeed;
      this.flowFraction = 1;
      this.scenario = scenario;
      if (scenario) {
        this.wearStart = scenario.wear ? scenario.wear.startDay : Infinity;
        this.wearDays = scenario.wear ? scenario.wear.days : 1;
      } else this.scheduleBearingWear(0);
      this.cav = null;
      this.replaceAt = null;
    }

    scheduleBearingWear(fromDay) {
      this.wearStart = fromDay + uniform(6, 14);
      this.wearDays = uniform(10, 16);
    }

    replaceBearing() {
      if (this.replaceAt === null && this.row / PER_DAY > this.wearStart) this.replaceAt = this.row + PER_DAY / 2;
    }

    next() {
      const day = this.row / PER_DAY;
      const events = [];
      if (this.replaceAt !== null && this.row >= this.replaceAt) {
        this.replaceAt = null;
        this.scheduleBearingWear(day);
        events.push({ level: "info", text: "Bearing replaced (simulated maintenance); twin re-arms" });
      }
      if (this.holdLeft-- <= 0) {
        this.holdLeft = 36 + Math.floor(Math.random() * 37);
        this.speedSet = pick([1380, 1430, 1480]);
        this.flowFraction = pick([0.8, 0.92, 1.0, 1.08]);
      }
      const scripted = this.scenario && this.scenario.cavitation;
      if (scripted && this.row === Math.round(scripted.startDay * PER_DAY)) {
        this.cav = { start: this.row, rows: Math.round(scripted.rampHours * 6), persists: true };
      } else if (!this.scenario && this.cav === null && day >= REFERENCE_DAYS && Math.random() < 1 / (8 * PER_DAY)) {
        this.cav = { start: this.row, rows: Math.round(uniform(8, 14) * 6) };
      }
      let cav = 0;
      if (this.cav) {
        const phase = (this.row - this.cav.start) / this.cav.rows;
        if (this.cav.persists) cav = Math.min(1, phase);
        else {
          cav = phase <= 1 ? Math.sin(Math.PI * phase) : 0;
          if (phase > 1) this.cav = null;
        }
      }
      const wear = clip((day - this.wearStart) / this.wearDays, 0, 1) ** 1.6;

      const speed = this.speedSet + gaussian() * 3;
      const flow = this.flowFraction * SPEC.bepFlow * (this.speedSet / SPEC.ratedSpeed) * (1 + gaussian() * 0.015);
      const hour = (day % 1) * 24;
      const ambient = 35 + 7 * Math.sin((2 * Math.PI * (hour - 9)) / 24) + gaussian() * 0.4;

      let head = expectedHead(flow, speed);
      let shaft = shaftPower(flow, head, speed);
      let temp = bearingTemp(shaft, speed, ambient) + 18 * wear;
      let vib = SPEC.baseVib * (speed / SPEC.ratedSpeed) ** 2 + 4.5 * wear + 3.5 * cav;
      shaft += 2 * wear - 3 * cav;
      let suction = 2.4 - 1.5 * cav;
      head -= 10 * cav;

      head += gaussian() * 0.6;
      suction += gaussian() * 0.03;
      shaft += gaussian() * 0.8;
      temp += gaussian() * 0.6;
      vib = Math.max(vib + gaussian() * 0.12, 0);
      const bias = this.scenario && this.scenario.sensorBias;
      if (bias && day >= bias.startDay) temp += bias.tempC;

      this.row++;
      return {
        reading: {
          speed_rpm: speed, flow_m3h: flow, suction_bar: suction,
          discharge_bar: suction + (SPEC.rho * SPEC.g * head) / 1e5,
          shaft_power_kw: shaft, bearing_temp_c: temp, vib_mms: vib, ambient_temp_c: ambient,
        },
        events,
      };
    }
  }

  root.PumpTwin = { LiveTwin, LivePlant, TRAINING_SCENARIOS };
})(typeof window !== "undefined" ? window : globalThis);
