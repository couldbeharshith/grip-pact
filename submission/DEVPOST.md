# GripPact

**What should a robot do if its controller dies just after it acts?**

Robotics & Medical | QNX OS 8.0.0 x86_64 | VMware Workstation | Windows 11 | SDP 8.0 qcc

## Inspiration

A database can undo an incomplete transfer. An industrial gripper cannot undo a release. We wanted to know what evidence would justify opening the gripper, and who could still act if its controller stopped responding.

## What it does

GripPact lets a robotics integrator test commands that cannot simply be undone. Edit a contract, run it on QNX, kill a process, then inspect the recovery one decision at a time. A robot releasing a wafer, a modular bridge retracting a support, four warehouse vehicles reserving routes and a rover folding its solar array all run on the same guest executable.

Try the bridge. Kill the broker after the actuator moves. The replacement finds a saved command intent and cannot tell whether the action succeeded. It requests compensation and keeps the resources interlocked. Two broker PIDs, one simulated actuation. The [trace](../console/arena/records/bridge-kill.json) includes both.

## What makes it different

A fresh measurement can already be too old for the load. In our wafer model, 66 kPa clears the 65 kPa minimum. But that one kPa of margin can disappear in four milliseconds. Our QNX supervisor accounts for both sensor delay and expected actuation time.

We tested 460,800 synthetic schedules. We tuned fixed pressure and age limits separately for each action duration. At zero unsupported grants in this model, GripPact admitted 66,722 supported transfers against 54,914 for the best fixed rules. That is 21.5% more, while still withholding 61.1% of supported transfers. [Reproduce the comparison](../docs/COMMISSIONING.md).

We also ran the QNX projection on [independent suction measurements](../commission/README.md) from ten surfaces. A bound fitted to nine surfaces overstated the signal five times on the held-out surface. None of those errors crossed the example acceptance threshold. Testing the prediction itself caught a problem the final outcome would have hidden.

## How we built and tested it

The [QNX resource manager](../testbed/service.c) serializes devctl requests and monotonic timer pulses. It checks the entire resource set, synchronizes intent, rechecks the margin and grants once. When a broker dies the harness starts a replacement. We tested all six complete journal prefixes of a clean bridge job on QNX.

In a [paired fleet test](../docs/ISOLATION.md), one delayed intent write stopped a robot on a separate route. Moving the ledger intent sync to a bounded worker let that robot finish in all ten trials, up from zero in ten. The stalled job got no grant in either condition. Synchronous journal appends and recovery syncs can still stall the broker.

Our [60 recorded matrix trials](../console/arena/records) include two 40 ms command timeouts. One driver woke too late to act. The other had acted before its reply was delayed. An automatic retry policy would repeat an already applied command in the second case. Our [commissioning checks](../commission/check.py) let an integrator catch the mistake offline or test a new guest batch.

AI assisted implementation, tests, review and writing. Runtime decisions are explicit, inspectable inequalities. The most valuable lesson was that knowing a command was attempted changes what recovery is allowed to assume.

## Impact and limits

A warehouse integrator can test whether a failed vehicle blocks only the resources that remain uncertain. A robotics engineer can measure the throughput cost of more conservative rules before commissioning a cell. The QNX processes and crashes are real. Sensors and actuators are simulated. The next validation step is to compare the predictions with measured device behavior and independently instrumented feedback. No safety certification or hardware performance claim is made.

[Build instructions](../docs/QNX.md) · [Tutorial](../docs/CODELAB.md) · [SDK](../docs/SDK.md) · [MIT](../LICENSE)

---

## Demo guide

[Watch the 2:32 video](../console/GripPact.mp4) · [Cover](../console/film/cover.jpg) · [Guest traces used in the film](../console/film/runs.json)

| Time | What to watch |
|---|---|
| 00:00 | A simulated wafer falls after a vacuum acknowledgment. |
| 00:11 | Pressure falls below 65 kPa during a 45 ms delay. |
| 00:28 | Same leak and timing, two different release decisions. |
| 00:40 | A real QNX coordinator freezes before release. |
| 00:55 | QNX pulses wake the supervisor. Recovery begins 246.56 ms after the last accepted frame. |
| 01:07 | A second controller exits after release, before the effect is confirmed. |
| 01:18 | Separate broker test with SIGKILL and restart refusal. |
| 01:31 | The native sweep shows the cost of blocking unsafe releases in a model. |
| 01:46 | A successful handoff and the role of confirmation. |
| 01:56 | Six callbacks exceed their budget. The Windows controller records three effects. |
| 02:09 | South completes ten of ten paired worker trials during a stall on another route. |
| 02:22 | A faster motion profile exposes three threshold crossings. Reject the proposed loss rate. |
