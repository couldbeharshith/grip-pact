# A physical contract in six decisions

Consider the wafer profile. The receiver must establish vacuum before the source can release. One late packet could describe vacuum that no longer exists. A single successful command could leave a wafer attached to both fixtures. GripPact separates the two questions. Is there enough current support to allow release? Did release actually occur?

## Protocol

The supervisor serializes a single resource. `pact_begin` claims it only for an increasing nonzero fence while the source is the owner and the resource is idle. The coordinator submits one frame per grant. This table describes the nominal wafer path. Values are illustrative thresholds.

| Frame | Required observation | Authority after acceptance | Command |
|---|---|---|---|
| 1 | Grip 18–30 N, tilt 0–3° | Source | Reserve |
| 2 | Same plus vacuum magnitude 65–90 kPa | Both | Engage |
| 3 | All three within range | Both | None, count 1 |
| 4 | Fresh repeat | Both | None, count 2 |
| 5 | Fresh repeat | Pending | Attempt transfer once |
| 6 | Tilt and vacuum valid, residual grip 0–2 N | Destination | Commit ownership |

`BOTH` means joint responsibility during verification. Neither participant may independently exercise exclusive control. For an aisle it means a joint hold on admission. A positive count is consecutive observations from the same interface, never a vote across independent sensors. A bad reading aborts the transaction.

```mermaid
stateDiagram-v2
  [*] --> PREPARE
  PREPARE --> VERIFY: reserve
  VERIFY --> SHARED: engage
  SHARED --> SHARED: fresh sample
  SHARED --> CONFIRM: quorum reached
  CONFIRM --> COMMITTED: effect observed
  PREPARE --> RECOVER: fault
  VERIFY --> RECOVER: fault
  SHARED --> RECOVER: fault
  CONFIRM --> RECOVER: uncertain outcome
  RECOVER --> SAFE: complete feedback
  RECOVER --> LOCKED: limit or command failure
```

Any abort sets INTERLOCK before compensation. A failed transfer write counts as attempted because the mechanism could have moved. The first transfer attempt is irreversible in the model. Successful compensation also leaves the resource busy. A qualified external procedure must inspect the physical system, reconcile custody and explicitly re-arm, preserving the fence. A committed resource can become the source of another transaction only after remapping the participants.

## Adapter recipe

Include `grippact.h` and link `src/pact.c` with your QNX process. Use one event-loop writer per resource and stable storage for each pact, resource, context and immutable contract. All callbacks must return promptly. A hardware adapter would translate each command into a fenced request and obtain safety feedback from independent instrumentation. The built-in adapter is for simulation.

```c
static const Contract conveyor = {
    .name="tray", .resource="T02", .from="belt", .to="nest",
    .compensation="stop belt and engage stop",
    .pre={1,1}, .invariant={0,2}, .witness={12,20}, .post={1,1},
    .quorum=3, .freshness=150*MS, .watchdog=120*MS,
    .deadline=1200*MS, .recovery=250*MS
};
```

1. Define the four integer channels and units. For this example use tray present, absolute offset in mm, nest holding force in N and seated switch. Ranges are inclusive. Limits require application engineering.
2. Supply `Actuator.apply(ctx, tx, command)` and `safe_feedback(ctx, tx)`. Refuse old fences at the actuator too. Returning true from apply only indicates command acceptance. Return true from feedback only when the configured safe state has been observed.
3. Start with a zero-initialized Resource for an initially reconciled source. Call `pact_begin(&p, &conveyor, &resource, adapter, tx, now)` and check its boolean result. A rejected begin issues no command.
4. Populate Frame using the granted phase, sequence starting at 1, same transaction ID and acquisition timestamp. In a separate coordinator call `Sensor.read` before sending. Never refresh a cached sample by rewriting its timestamp. For real I/O set Actuator.clock_now to the same monotonic clock. The engine samples it after transfer and recovery feedback callbacks. Feedback returning at or beyond the recovery deadline leaves the resource LOCKED. A clock regression during recovery also locks it. A confirmation must be acquired strictly later. NULL selects logical time for instantaneous simulated writes.
5. Submit at supervisor receive time with `pact_submit`. Independently call `pact_tick` on timer pulses until `pact_done`. Use `pact_abort` for external faults and continue ticking through recovery. The reference loop is in `src/qnx.c`.
6. For a new lab profile also update CASES, the CLI help, simulation feedback mapping, console profiles, SVG shape and offline verifier. Extend the native tests for any new measurement meaning.

## Built-in contracts

All numbers are synthetic. A frame aggregates four channels into a single timestamp. The test fixture supplies phase-dependent readings, without dynamics, sensor noise or hardware calibration.

| Key | Source gate | Invariant | Receiver gate | Effect | Readings | Emergency feedback mask |
|---|---|---|---|---|---:|---|
| wafer | Grip 18–30 N | Tilt 0–3° | Vacuum magnitude 65–90 kPa | Residual 0–2 N | 3 | 1 clamp |
| lift | Support available 90–110% | Pitch −2…2° | Left share 45–55% of pair load | Pair carries 98–102% | 4 | 6 both stands |
| aisle | A stopped = 1 | Occupants = 0 | Clearance 120–500 cm | B enabled = 1 | 2 | 24 both brakes |
| sample | Latched = 1 | 20–80 tenths °C | Seal force 8–14 N | Docked = 1 | 3 | 96 lid and isolation |

## Projecting support through actuation

The wafer contract sets `witness_step_ns = 4 * MS` and `actuation_ns = 2 * MS`. A drop of one kPa can take as little as 4 ms in this synthetic model. The supervisor requires headroom above the minimum of at least `ceil((age + actuation_ns) / witness_step_ns)` units. It rejects overflow and checks the upper bound independently. Projection assumes a bounded decline and conservative sensor values. A zero step disables it and requires a zero budget. With a monotonic clock callback the runtime measures elapsed time from the decision to transfer return. Reaching or exceeding a positive budget causes ACTION_OVERRUN and compensation with the attempted flag set. This check cannot preempt a blocked callback or undo an action. With no clock callback the simulation assumes an instantaneous transfer. The configured budget supplies no worst-case execution guarantee.

The sweep uses quarter-kPa units, a 1 ms step and instantaneous actuation. Only the final observation is delayed. Each onset L from 161 to 480 ms and delay D from 0 to 79 ms occurs once. Vacuum magnitude at t is max(0, 80 − max(0,t − L)/4) kPa. The acknowledgment policy accepts at 160 ms. For release at 400 ms, actual support requires L ≥ 340. The fresh-only policy sees a good final sample when L ≥ 340 − D. The projected policy also requires D ≤ 60 and L ≥ 340. The Python oracle checks all 25,600 points independently against these inequalities. The C runner checks each row is monotone before emitting its first accepted onset (481 means none). No claim is made about leaks after release, sensor bias or faster pressure loss.

## Timing and failure assumptions

One monotonic clock supplies nanoseconds within a guest boot. The coordinator sleeps 80 ms between requests. A pulse is requested every 10 ms. The supervisor requests SCHED_FIFO priority 15 after fork. The channel uses _NTO_CHF_FIXED_PRIORITY and the coordinator keeps its inherited scheduling. The supervisor checks elapsed time on each pulse and **before each frame**, including when pulses are delayed. A new message cannot revive an expired lease. Exact limits fail closed. The transaction deadline is 1800 ms, silence limit 240 ms, evidence lifetime 320 ms and recovery window 300 ms. After one simulated feedback poll of latency, each poll can assert one emergency feedback bit. A jam prevents all bits.

For each accepted event the console computes the smallest remaining time among overall deadline, silence, new evidence expiry and prior evidence expiry where present. It holds earlier decisions and acquisition times fixed. This sensitivity calculation describes one decision. It cannot predict a new schedule or measure worst-case latency.

- The supervisor must remain scheduled, receive pulses and retain authority. Actual reaction time includes pulse alignment, delivery, scheduling and callback cost. The simulation sets no guaranteed real-time bound or safety integrity level. VMware adds host jitter.
- The model covers a fail-stop coordinator, lost or delayed evidence, partial completion and a stuck compensation mechanism. On supervisor failure, kernel failure, power loss, dishonest sensors, simultaneous hardware faults, or a blocking actuator, it offers no independent protection. Production equipment needs a separate physical interlock.
- The fixed-priority public channel checks kernel-reported PID and request length. The design assumes a trusted local guest. There is no network authentication, Byzantine tolerance, admission control against flooding or distributed consensus.
- In the main simulator fences and the journal are volatile. The separate broker experiment stores a one-shot claim on disk. Each CLI run represents an isolated cell. Do not launch two instances for the same physical resource. Restart safety would require persistent fences, an exclusive actuator broker and physical reconciliation. No automatic rollback, retry or restart recovery is claimed.

## Test and trace reference

| Fault argument | Injection | Expected reason and outcome |
|---|---|---|
| clean | None | Accept, committed |
| stale | Acquisition time zero | Stale, safe |
| replay | Repeat sequence | Order, safe |
| foreign | Wrong fence | Identity, safe |
| slip | Receiver below minimum | Witness, safe |
| hazard | Invariant above maximum | Invariant, safe |
| decay | 20 ms old low-margin wafer reading, or inadequate support on other profiles | Witness, safe |
| stall | Frozen coordinator before frame four | Silence, safe, bounded cleanup |
| lost | Coordinator exits after release | Silence, safe after attempt |
| crash | Coordinator exits before frame four | Silence, safe |
| post | Final effect exceeds limit | Postcondition, safe after attempt |
| jam | Lost support plus no safety feedback | Witness, locked after escalation |
| write | Transfer callback reports failure | I/O, safe after attempt |

The native suite uses injected time. The campaign separately exercises the real QNX IPC and timer path. Its checker expects the intended single-fault path. A different protective abort fails that experiment and deserves investigation.

Each JSON document identifies the contract, fault, FIFO priority, received pulse count, maximum pulse gap including startup, decimal-string transaction ID and budgets. Events record relative nanoseconds, resulting phase, owner, reason, vote count, attempted flag, last command in this decision, and requested and observed emergency masks. Input carries fence, sequence, prior phase (0 prepare, 1 verify, 2 shared, 3 confirm), age in ns and the four channels in table order. A failed transfer followed by compensation in one decision records attempted=true and action=compensate. The 64-entry journal records decisions and phase changes, excluding idle pulses. It flushes after the run. A crash of the supervisor can lose the log.

The independent checker verifies decision consistency under these fixtures. It cannot authenticate provenance. Preserve original guest output, compiler log and checksums. For a negative test, change the owner in a copy of a nominal JSON event and run `python tools/audit.py changed.json`. Expect rejection.
