# GripPact

**A transaction engine for robots that cannot undo a physical action.**

Kill the broker just after a driver acts. Should the replacement send the command again? GripPact runs the experiment on QNX OS 8.0. The new process finds the saved intent, requests compensation and keeps the resources interlocked. Inspect the two broker PIDs and the one simulated actuation in the [raw recording](console/arena/records/bridge-kill.json).

[**Watch the 2:32 demo**](https://raw.githubusercontent.com/couldbeharshith/grip-pact/main/console/GripPact.mp4) · [Chapter guide](submission/DEVPOST.md#demo-guide) · [QNX setup](docs/QNX.md) · [SDK](docs/SDK.md)

[![Play GripPact, a simulated wafer handoff and QNX fault experiments](console/film/cover.jpg)](https://raw.githubusercontent.com/couldbeharshith/grip-pact/main/console/GripPact.mp4)

### Replay the crash

From the repository root with Python 3.11 or later, run the following command. The bundled recordings work offline.

~~~sh
python testbed/server.py
~~~

Open the [broker crash replay](http://127.0.0.1:3000/arena/?case=kill). Watch the broker PID change. The simulated robot moves once and the replacement keeps the resources held. Compare a [late driver](http://127.0.0.1:3000/arena/?case=driver_stall) with a [late reply](http://127.0.0.1:3000/arena/?case=slow), or [watch the film with chapter controls](http://127.0.0.1:3000/demo.html).

The QNX OS 8.0 processes, IPC and timers ran on a VMware guest. Motion, sensors and actuator effects are simulated.

Run `python tests/check_all.py` from the checkout with Python 3.11+ to audit all bundled engineering evidence offline. It also checks that the deliberately failing commissioning cases are rejected for the expected reasons.

## One timeout, two clocks, two outcomes

Run `python commission/link.py` and `python commission/test_decision.py` alongside the main suite. Six live QNX SDK transfers reached a separate Windows controller simulation over SSH. All six callbacks exceeded 40 ms and ended LOCKED after missing recovery feedback. Three delayed acknowledgments left durable simulated effects in SQLite. Three delayed receipts left none. [Inspect the two-clock experiment](commission/LINK.md).

## Review a commissioning decision

Run `python commission/decision.py`. The projected floor was 22.1 but the recorded signal fell to 19.9, below the example minimum of 20. The command reconstructs this crossing, checks the QNX grant and verifies the endpoint history. **REJECT** applies to the loss model. **REGRESSION PASS** means the lab reproduced the failure and kept both resources held. [Read the decision record](commission/README.md).

### Test your own measurements

Run `python commission/decision.py --contract commission/example.json --require-fit` to see the negative example exit 1. Run `python commission/test_decision.py` for a passing profile, missing coverage, interrupted evidence, wrong binary and clock uncertainty tests. [Adapt the manifest](commission/README.md#bring-a-controller-export).

## A commissioning test for robotics integrators

A 40 ms command timeout occurred twice. In [one run](console/arena/records/bridge-driver_stall.json) the driver woke too late to act. In [the other](console/arena/records/bridge-slow.json) the device had already acted. Retrying every timeout would issue a second command in the latter case. The broker compensates in both. Run `python commission/reconcile.py` to compare the broker evidence with five separately exported [endpoint histories](commission/history). An expired grant and a completed action need different reconciliation, even when both finish interlocked.

```mermaid
flowchart LR
  O[Observer processes] -->|devctl| B["QNX /dev/grippact"]
  T[5 ms timer pulses] --> B
  B -->|sync intent| L[(Ledger)]
  B -->|one grant| D[Driver process]
  D -->|token and expiry| E[Simulated endpoint process]
  E -->|effect and recovery feedback| D
  D -->|acknowledgment| B
  H[Supervisor] -->|replace dead broker| B
  L -->|restore| B
```

Run `python commission/check.py commission/assumptions.json` to see three deliberately wrong expectations fail. Run `python commission/check.py commission/acceptance.json` for thirteen passing regression cases. [Read the diagnosis and adapt the checks to another batch](docs/COMMISSIONING.md).

To test an editable requirement, copy [acceptance.json](commission/acceptance.json), set the bridge-clean `max_gap_us` to 5000 and run the checker on your copy. The bundled 5 ms timer period did not guarantee a 5 ms callback gap. The checker compares nanoseconds before rounding.

## Does a stalled writer stop an unrelated robot?

In ten matched QNX pairs, South completed **0/10** times when West stalled the broker during intent synchronization and **10/10** with bounded ledger workers. West never received a grant in either condition. The median longest callback gap dropped from 265.846 to 8.235 ms. Ledger appends and non-intent syncs remain serialized. [Inspect the mechanism, evidence and limits](docs/ISOLATION.md).

## Can the loss model survive a new surface?

We replayed **62,685 windows from ten independently recorded suction traces** through the same C projection on QNX. A bound fitted to nine surfaces overestimated the signal five times on the tenth, even though every predicted grant met the illustrative threshold at the observed endpoint. Then we froze the fitted rate and checked ten more traces with faster motion. Three predicted grants ended below the example threshold. The commissioning decision is to reject that rate for the faster profile. Run `python commission/study.py` offline. [See the measured signals, attribution and limits](commission/README.md).

## Explore the transaction lab

![Transaction lab with a modular bridge and editable support rules](docs/transaction-lab.png)

Open [the lab](http://127.0.0.1:3000/arena/). Choose **Bridge → Kill broker after dispatch** and step through SIGKILL and Restart. Try **Fleet → Block recovery feedback** to see why one stalled robot blocks a neighbor while two other robots finish. The offline server audits the recorded runs. Follow the [VMware runbook](docs/QNX.md) for live fault injection and edited contracts.

| One executable, four contracts | What the experiment asks |
|---|---|
| Wafer | Can the seal support the wafer after sensor error, delay and actuation? |
| Bridge | Can a modular robot retract a leg while its remaining supports carry the combined load? |
| Fleet | Can four vehicles reserve shared routes without partial ownership or cyclic waits? |
| Eclipse | Can a rover fold its solar array while preserving battery capacity and letting an independent radio job run? |

### Transaction lab results

QNX 8.0.0 x86_64 on VMware Workstation, built with the Windows SDP 8.0 toolchain. The sensors and actuators are simulated. The QNX processes, resource manager, timer pulses, files, process deaths and restarts run in the guest.

- **60 trials, 135 jobs** across 15 conditions per contract. The [matrix records](console/arena/records) contain 46 completed jobs, 56 confirmed recoveries, 29 denials and 4 locks without recovery proof. The [independent audit](testbed/engine.py) rejects 36 altered streams in the verification suite. Eight extra trials cross broker death with ledger synchronization and recovery. The offline suite also rejects all 5,461 single-row deletions from these 68 trials.
- **36-worker benchmark.** Six jobs finished in a median 1,575.4 ms sharing the same interfaces and 321.0 ms using independent interfaces. Only the requested resource masks changed. Replay either batch in the lab or check [all 20 guest measurements](console/arena/scale.json) against [the raw traces](console/arena/scale.json.gz).
- **97,059 bounded scheduler paths** covering all 2,401 four-job requests over three resources. The [explorer](testbed/explore.c) calls the same [reservation policy](testbed/policy.c) as the live device.
- **460,800 synthetic pressure schedules** with sensor bias and variable loss. A nominal rule allowed 3,207 unsupported releases. The bounded rule allowed zero in this grid and blocked 104,638 supported transfers. Against the best fixed pressure and age limits tuned separately per action, the bounded rule admitted **11,808 more supported transfers (+21.5%)** at zero unsupported grants for both. [Compare policies and retry delays](docs/COMMISSIONING.md#the-cost-of-refusal).

[Architecture, assumptions and reproduction](docs/TRANSACTIONS.md) · [QNX device](testbed/service.c) · [Contract examples](console/arena/plans.json) · [Source hashes](console/arena/sources.sha256)

## Original wafer simulator and IPC experiments

Run `python tests/evidence.py` to check the original evidence. Watch [the annotated wafer film](console/GripPact.mp4) or open [the simulator](http://127.0.0.1:3000/index.html). Replay the default handoff. The sensor reports 68.75 kPa, but the fixture has only 57.5 kPa when the gripper would open. Move leak onset to 470 ms, then increase delay to 79 ms. The second refusal costs throughput even though the seal is holding.

Open **QNX traces → Load 52 VMware runs**. Compare **Frozen controller** and **Exit after release** at the recovery step. Check the transfer flag before deciding how to reconcile the cell. For a live guest, follow the [Windows and VMware runbook](docs/QNX.md).

### Original QNX results

Windows 11, QNX SDP 8.0, qcc GCC 12.2.0, x86_64 QNX 8.0.0 on VMware Workstation, two vCPUs, 1 GiB. Captured 14 December 2026 IST. The [source fingerprints](console/evidence/sources.sha256) identify the exact C and Python files used, with LF normalization.

| Experiment | Result | Inspect |
|---|---|---|
| Native assertions | 52 paths, 240 edge mutations, 22 confirmation times and timing boundaries | [Test code](tests/native.c) · [Output](console/evidence/native.txt) |
| Live synchronous IPC | 52 audited traces across wafer, lift, aisle and cold sample. 4 committed, 44 compensated, 4 locked | [Runtime](src/qnx.c) · [Recordings](console/evidence) |
| Controller freeze | Recovery 246.88 ms after last accepted decision in the example | [Raw trace](console/evidence/wafer-stall.json) |
| Supervisor SIGKILL | Separate broker recorded one transfer intent, confirmed simulated clamp, rejected second launch | [Broker](src/broker.c) · [Transcript](console/evidence/broker.txt) |
| Scheduling | Median time from last decision to recovery was 247.58 ms at baseline and 247.35 ms with two CPU workers | [Baseline](console/evidence/baseline.jsonl) · [Loaded](console/evidence/loaded.jsonl) · [Worker code](tests/load.c) |

Ten runs per timing condition. Maximum observed gaps between watchdog checks including startup were 11.52 and 12.62 ms respectively. The 240 ms watchdog is a threshold checked on messages and 10 ms pulses. Guest scheduling and host jitter affect delivery. These observations establish neither a guaranteed bound nor a performance improvement under load.

## A falsifiable model

[QNX sweep](src/sweep.c) · [Decision grid](console/grid.json) · [Independent checker](tools/sweep.py) · [Equations and assumptions](docs/SDK.md)

| Policy | Unsupported releases | Supported releases withheld |
|---|---:|---:|
| Trust the acknowledgment at 160 ms | 14,320 | 0 |
| Check recent readings and fixed thresholds | 3,160 | 0 |
| Add a bound on vacuum loss | 0 | 2,679 |

All three policies face the same 25,600 synthetic schedules. Counts refer to support at 400 ms only. The grid uses logical time and the browser illustrates the outcome. The separate IPC experiments use real QNX timers. No physical equipment was tested.

## Original single-coordinator architecture

```mermaid
flowchart LR
  C[Sensor coordinator] -->|MsgSend frame| S[FIFO supervisor]
  S -->|MsgReply grant| C
  T[Monotonic timer] -->|10 ms pulses| S
  S --> P[Contract engine]
  P --> A[Simulated actuator]
  A -->|Independent feedback bits| P
  S -->|Decision journal| V[Windows verifier]
  V --> B[Trace viewer]
```

[Public API](include/grippact.h) · [Decision engine](src/pact.c) · [QNX codelab](docs/CODELAB.md) · [Devpost draft](submission/DEVPOST.md)

The normal simulator assumes a healthy supervisor. The broker is a separate process-death experiment with a persistent single-use claim per directory. Neither protects against simultaneous failures, corrupt storage or power loss. Simulation only. No certification or clinical claims.

[MIT license](LICENSE) for GripPact code. [Suction data and attribution](commission/README.md) under CC BY 4.0. The local 3D renderer uses Three.js 0.187.0 under its [MIT license](console/vendor/LICENSE). QNX and VMware are obtained separately.
