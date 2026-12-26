# Competency matrix: LNG control room operator

A competency framework for a control room operator on an LNG plant. It covers the whole job; the
[pump training simulator](https://bhatnaief36-cmd.github.io/centrifugal-pump-digital-twin/dashboard/)
provides assessment evidence for the rows marked **SIM**.

Area 3 written by Naief; other areas drafted with Claude and reviewed by Naief (rows 2.3, 3.4 and 4.1 tightened in review). Illustrative portfolio framework, not a
company standard: a real plant would tailor every row to its own units, procedures and risks.

## Proficiency levels

| Level | Name | Meaning |
|---|---|---|
| 1 | Awareness | Knows what the task is and why it matters; does not perform it |
| 2 | Competent under supervision | Performs the task with a competent person present |
| 3 | Competent | Performs the task alone, safely and consistently |
| 4 | Can coach | Teaches and assesses others on the task |

## Assessment methods

| Code | Method |
|---|---|
| Q | Written or oral questioning |
| OBS | Observation on the job by a qualified assessor |
| SIM | Simulator scenario (this project's training mode, or a plant operator training simulator) |
| REC | Review of records (logs, permits, handover notes) |

Target level for a fully qualified control room operator: **3** on every row. Rows marked ⚠ are
safety-critical: level 3 must be signed off by a named assessor (OBS or SIM), never by self-study.

## 1. Process operation within the operating envelope

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 1.1 ⚠ | Keep the process within its safe operating limits | Keeps pressures, temperatures, levels and flows inside the operating envelope through a full shift; when a variable approaches a limit, takes corrective action before the alarm | OBS, SIM |
| 1.2 | Adjust the process to production targets | Changes throughput or setpoints as instructed, in steps that keep the unit stable, and records the change in the log | OBS, REC |
| 1.3 | Explain the main process and control loops of the unit | Describes the flow path, key equipment and the purpose of each main control loop without notes | Q |

## 2. Unit start-up and shutdown

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 2.1 ⚠ | Carry out a planned unit start-up | Completes the start-up procedure step by step, confirms each hold point with the field operator, and reaches stable operation without a trip | OBS, SIM |
| 2.2 ⚠ | Carry out a planned unit shutdown | Completes the shutdown procedure in sequence and leaves the unit in the specified safe state | OBS, SIM |
| 2.3 | Restart equipment after a trip | Confirms the cause of the trip is identified and cleared, gets supervisor approval to restart, and records the trip time, cause, actions taken and who authorised the restart in the shift log | OBS, REC |

## 3. Equipment monitoring and fault recognition

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 3.1 | Recognise pump cavitation and respond | Identifies cavitation from at least two related symptoms (suction pressure, head, vibration) within 1 h of onset, and selects the correct response (restore suction pressure / reduce flow) | **SIM** (cavitation scenario) |
| 3.2 | Recognise early bearing degradation and initiate a maintenance response | Identifies a sustained rise in both bearing temperature and vibration before the high-temperature alarm, and raises a maintenance notification describing the trend; does not treat a temperature rise alone as bearing wear | **SIM** (bearing scenario), OBS |
| 3.3 | Identify a suspect instrument reading | Before acting on an abnormal reading, checks at least one physically related reading; when they disagree, reports the instrument and does not shut down equipment on that reading alone | **SIM** (faulty-instrument scenario), OBS |
| 3.4 | Confirm normal operation without over-reacting | Recognises normal variation (flow and head changing with load setpoints, bearing temperature following the daily ambient cycle, vibration steady below the alarm limit) and takes no unnecessary action | **SIM** (no-fault scenario) |

## 4. Alarm response and prioritisation

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 4.1 ⚠ | Respond to alarms in priority order | During an alarm flood, acts on alarms in the priority order defined in the plant's alarm philosophy (highest consequence and shortest response time first), and states the consequence of each if ignored | SIM, OBS |
| 4.2 | Report nuisance and standing alarms | Logs alarms that are repeatedly false or permanently active and reports them for review; never silences or bypasses them without authorisation | REC, Q |

## 5. Emergency response and ESD

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 5.1 ⚠ | Recognise an emergency and initiate the emergency shutdown | Identifies the conditions that require an ESD and activates it without hesitation when they occur | SIM, Q |
| 5.2 ⚠ | Respond to a fire or gas detection | Follows the plant emergency response procedure: confirms the alarm, alerts the field team and supervisor, and initiates the required isolations | SIM, OBS (drill) |
| 5.3 | Bring the plant to a safe state after a trip | Confirms all safety actions completed after an ESD and records the event | SIM, REC |

## 6. Permit to work and isolations

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 6.1 ⚠ | Confirm equipment is safely isolated before work starts | Checks that the isolation listed on the permit is in place and shown on the control system before authorising work | OBS, REC |
| 6.2 ⚠ | Keep track of equipment under permit | Can state at any time which equipment is isolated or under work, and never restarts equipment under an open permit | OBS, Q |

## 7. Communication and coordination

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 7.1 | Give clear instructions to field operators | Uses clear radio protocol and confirms that the instruction was understood (read-back) | OBS |
| 7.2 | Report equipment problems to maintenance | Raises notifications with the equipment tag, symptom, time and urgency | REC |
| 7.3 | Escalate to the shift supervisor | Escalates abnormal situations outside their authority promptly and states the facts clearly | OBS, SIM |

## 8. Shift handover and logkeeping

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 8.1 ⚠ | Hand over the shift | Covers running status, abnormal conditions, open permits, isolations and bypasses; the incoming operator confirms understanding | OBS, REC |
| 8.2 | Keep an accurate shift log | Records changes, events and actions with times, legible to the next shift | REC |

## 9. Use of process data and the historian

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 9.1 | Use the historian to review trends | Retrieves and compares trends over the right time window to understand an event | OBS, SIM |
| 9.2 | Interpret trends correctly | Distinguishes a step change, a slow drift and noise, and explains what each may indicate | Q, SIM |

## 10. Operating procedures and management of change

| ID | Competency | Performance criterion | Assessed by |
|---|---|---|---|
| 10.1 | Follow operating procedures | Uses the current approved procedure for each task and stops when a step cannot be done as written | OBS |
| 10.2 | Recognise a change that needs management of change | Identifies when a requested change (setpoint limit, bypass, equipment) needs a formal change review and does not make it without approval | Q |

## Simulator coverage

| Simulator scenario | Rows evidenced |
|---|---|
| Cavitation | 3.1, 9.2 |
| Bearing wear | 3.2, 7.2, 9.2 |
| Faulty instrument | 3.3, 9.2 |
| No fault | 3.4 |

The simulator records trainee, assessor, scenario, result and time to diagnosis for each attempt
(*Competency records*), which is the evidence an auditor reviews for these rows.
