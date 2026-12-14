# A transaction you cannot roll back

A robot can cancel a queued command. Once a gripper has opened, sending the same command again may be the worst possible recovery. GripPact tests where that distinction changes the decision. The [VMware setup](QNX.md) runs the process experiments. Offline review needs Windows and Python 3.11+.

## Reproduce three failures

Run `python testbed/server.py` and open [Transaction lab](http://127.0.0.1:3000/arena/). Recorded runs pass through the Windows auditor. For new inputs, start the live server with `.\grippact.ps1 demo` after verification. Guided replay pauses on consequential events. The timestamps remain guest measurements.

1. **Bridge → Kill broker after dispatch.** Select SIGKILL, Restart and Interlock under the timeline. In [the saved run](../console/arena/records/bridge-kill.json) PID 141803545 dies after the driver acts. PID 141807641 sees a durable intent without proof. The simulated plant records one application. Interlocked resources stay unavailable even after recovery feedback.
2. **Fleet → Block recovery feedback.** R1 locks its two zones. R2 is denied, so R3 can continue. R4 can move independently. Click **Resource map** to compare requests with ownership. Dashed links are inactive. Select a job to see its evidence.
3. **Eclipse → Lose support after commit.** Folding the array needs two battery packs to supply at least 285 W together. The optics heater needs the same power bus. The image relay uses neither resource. Compare which requests survive a local failure and which survive a broker death.

For a custom live test open **Bridge → Edit limits** and set the combined minimum to 113. Both supports exceed 35 N yet their sum is only 112 N before losses. Expect zero dispatches. Restore the default, then choose **Test these readings on QNX**. The lab finds a loss rate beyond the declared bound and sends the resulting readings as post-action observations. That test can fail *after* a command. It does not reproduce a measured physical leak.

## Process and time boundaries

- [Harness](../testbed/arena.c) reads a bounded numeric batch, takes an exclusive advisory lock on the guest, forks one observer per rule and one driver per transaction, then forks the broker with a PID allowlist. A separate endpoint process handles driver mailboxes and timestamps simulated effects and feedback. A shared mapping records simulated plant activity across broker restarts.
- [Resource manager](../testbed/service.c) publishes `/dev/grippact` while a trial is active. A serialized dispatch loop handles `devctl` and 5 ms monotonic timer pulses. It requests FIFO priority 15. The participants use QNX send/reply timeouts. An absent observer cannot prevent lease expiry. Storage stalls and scheduling can delay processing.
- [Reservation policy](../testbed/policy.c) grants the whole mask or none. Conflicting waiters preserve input order. A disjoint request can bypass them. Recovery, confirmed compensation and missing feedback all retain the interlock. No job holds a partial set while waiting.
- Each round requires fresh observations from distinct admitted PIDs after the round starts. At dispatch the lower bound is the reading minus the overstatement allowance minus the rounded-up product of loss rate and (reading age + action budget). Weighted lower bounds must meet the combined minimum. The upper limit applies to the observed reading. The model bounds deterioration in one direction.
- The broker appends and synchronizes intent before granting authority. It repeats the margin check after persistence. A grant has a deadline. The driver checks the reply and a separate simulated endpoint checks the grant token, expiry and prior command state before accepting the event. The broker requires a timely reply followed by a new observation round. During the configured watch period it checks on requests and pulses. A final fresh quorum releases the resources.
- A binary journal stores sequence, token, mask, plan fingerprint, state and checksum. Startup refuses reuse. Explicit recovery never reissues a command. Unknown outcomes enter compensation. Interrupted recovery locks. A partial record or mismatched contract aborts recovery. This covers a single broker crash inside a simulation, with surviving harness and drivers. The journal is local to one trial. New trials deliberately create separate simulated worlds. There is no hardware fencing across trials, host power-loss proof or distributed consensus.

## Author a contract

Use **Edit limits → Export plan**. Import the edited JSON through the same dialog. The [four presets](../console/arena/plans.json) use the same [wire compiler](../testbed/engine.py), [protocol](../testbed/protocol.h) and executable. The generic map follows the names and masks in an imported plan.

| Field | Meaning |
|---|---|
| resources, mask | Up to 16 names. Bit 0 requests the first resource. A mask of 5 reserves the first and third together. |
| jobs, peers | 1–6 jobs in priority order with 2–5 observer processes each. |
| rounds, lease, budget | 1–5 preparation quorums, 80–500 ms freshness lease and 5–100 ms command budget. |
| monitor, recovery | Watch for 80–1200 ms. Require recovery feedback within 80–500 ms. |
| before, after | Synthetic inputs. The post-action adapter checks the shared application count before returning its configured observation. |
| minimum, post, maximum | Preparation minimum, confirmation/watch minimum and common upper limit. |
| loss, error | Maximum decay per second and positive reading error, in the participant's integer units. |
| weight, capacity | A weight of 1 includes that observation in the sum. The host compiler rejects unequal unit labels among contributors and a positive minimum without contributors. Unit labels are declarations. The numeric guest protocol trusts the compiler. |

A new device requires replacing [the simulation adapters](../testbed/actors.c) with validated actuator and sensor integrations. In particular, the plant feedback here is a shared-memory model. The processes are independent, the sensors are synthetic and the browser interpolates motion. The demo does not measure physical stiffness, collision avoidance or battery capability.

## Inspect the evidence

See the [matched ledger experiment](ISOLATION.md) for the opt-in worker mode. The [commissioning checks](COMMISSIONING.md) cover the additional persistence and driver stall experiments from the command line. Each arena event now includes an exact monotonic log time. For timed decisions, compare `decision_ns` with the applicable deadline before persistence. For durable transitions, `stamp_ns` records entry after synchronization. Sample stamps record acquisition. Plant rows record the simulated endpoint event time in `applied_ns` or zero when absent. All times are relative to trial start. Older exports without these fields lack evidence for the new auditor and require their original checker.

Open **Replay a full batch** for the maximum workload. Six modules each need two interfaces, five observers and one driver. Ten pairs alternate the order of shared and independent assignments. Only masks change. Timing starts at the first queued event and ends at the final release. The batches include configured 120 ms watch periods. Across the 20 guest runs, all 120 jobs finished. Median batch times were 1,575.4 ms shared and 321.0 ms disjoint. The longest observed gap between nominal 5 ms pulse callbacks was 7.676 ms. These measurements illustrate overlap in this simulation. They cannot establish a worst-case execution time or a speed advantage over another platform.

Use `python tests/scale.py` to audit the compressed records and recompute the statistics offline. With the same arena binary built, `python tests/scale.py gp-local` reruns the benchmark and replaces the two local scale files. The script checks the executable fingerprint against the exploration run.

`python testbed/verify.py` rechecks the shipped files, their normalized source hashes, all recorded decisions and the independent pressure calculation. `python testbed/verify.py gp-local` runs the built binary on VMware and saves fresh results under captures. Only the extra `--publish` flag replaces the bundled records locally. Nothing is uploaded publicly. Verify with the demo idle because the broker device is exclusive to a batch.

The [guest explorer](../testbed/explore.c) uses the actual reservation function. Four jobs choose any nonempty subset of three resources. At each step every active job can finish, recover or lock in any order. A separate pairwise rule checks each decision. Across 2,401 inputs the search visited 137,863 nodes and 97,059 terminal paths. This bound assumes active jobs eventually reach one of those outcomes. The search does not enumerate arbitrary IPC timings.

The [pressure experiment](../console/arena/records/exploration.json) varies 320 leak onsets, 80 sensor delays, 3 actual loss rates, 2 positive bias levels and 3 actuator durations. A separate oracle in pascals checks support at completion. [Windows verification](../testbed/experiments.py) recomputes every row and replays copies of all six durable prefixes of a clean transaction on QNX.

| Policy | Unsupported grants | Supported transfers withheld |
|---|---:|---:|
| Assume 250 kPa/s and zero bias | 3,207 | 79,141 |
| Allow 260 kPa/s and 2 kPa including rounding | 0 | 104,638 |
| Same bound and one fresh observation 5 ms later after refusal | 0 | 12,912 |

The third row is a modeled alternative that checks the later completion time. The live driver does not retry dispatched commands. These synthetic inputs are equally enumerated, with no claim about real-world frequencies. A sensor bias or physical loss outside the specified bounds can defeat the prediction.

Save a run, change one observation in its JSON, and use **Open run**. The server checks the SHA-256 digest and independently reconstructs quorum, timestamps, reservations, command counts and terminal outcomes. A digest detects changes but cannot authenticate a hostile producer. The browser automation in [tests/lab.cjs](../tests/lab.cjs) uses optional Playwright Core and Chrome. With the server running and playwright-core on the Node module path, run `node tests/lab.cjs`.
