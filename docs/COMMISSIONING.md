# Commissioning a one-shot command

A robot integrator deciding whether to enable automatic retry can test the retry assumption before connecting a machine. The records below use QNX OS 8.0 processes with a simulated plant. A separate QNX endpoint process owns the simulated application counter and feedback mask. The driver requests operations over a per-job shared mailbox. The harness records the counter as an after-the-fact reference. The simulated observers also consult it before reporting post-action readings. The restarted broker must decide from the journal.

## Run an acceptance review

From the repository root with Python 3.11 or later, run these commands separately.

~~~powershell
python commission/check.py commission/assumptions.json
python commission/check.py commission/acceptance.json
python tests/contract.py
python tests/comparison.py
~~~

The first command should exit 1 with three failing cases. These are deliberately seeded assumptions. The second should exit 0 on thirteen cases. Copy a suite to define your own requirements. Keys are recording stems. Lists of states, grants and applications follow plan order. Held names follow resource order and include only masks retained at the end. Pin target, victim, plan_sha256, binary or the per-job reason list to reject input drift. The example suite pins plan digests and allows a rebuilt executable. Set max_gap_us to an integer upper limit for the observed gap between pulse callbacks. Append --json for machine-readable results or --records followed by your fresh verification directory. The checker verifies digests, reconstructs the events and rejects mixed executables. Use the source manifest separately to check the bundled files. The timer setup row anchors the first sample of each broker history. Each controlled crash exports the outgoing callback history before SIGKILL. Acceptance computes the largest interval across both histories, including the gap from the last callback to the replacement’s first callback. The raw completion row covers the completing broker alone. Nine example checks require a gap of at most 40 ms outside the persistence fault. A passing regression describes this workload. If an availability requirement fails, keep it as a deployment blocker until the architecture or requirement changes.

### 1. A timeout cannot authorize retry

| Bridge injection | Grant | Applications | Evidence and action |
|---|---:|---:|---|
| [Persistence stall](../console/arena/records/bridge-sync_stall.json) | 0 | 0 | Insert 260 ms between the intent append and its fsync. The 250 ms lease expires. Rechecking after sync prevents dispatch. |
| [Driver scheduled late](../console/arena/records/bridge-driver_stall.json) | 1 | 0 | Sleep 50 ms after the reply check. The endpoint refuses the expired 40 ms grant. |
| [Reply delayed](../console/arena/records/bridge-slow.json) | 1 | 1 | Sleep 70 ms after applying. The broker observes the same timeout as above. |
| [Broker killed](../console/arena/records/bridge-kill.json) | 1 | 1 | The replacement sees unconfirmed intent. All three resources stay held. |

In the two timeout cases, a rule that reissues once on timeout would request a duplicate in one case. This is a counterfactual over two deliberately selected cases. GripPact issued zero retries. Commissioning decision — require reconciliation before rearming. Even successful compensation leaves the interlock in place.

The guest recorded dispatch at 78.601 ms, application at 80.976 ms and the timeout decision at 119.966 ms for the delayed reply. The broker persisted the recovery transition at 122.097 ms. Using that last timestamp to infer the decision would add about 2 ms. Endpoint PID 142028819 recorded simulated secure feedback at 176.590 ms. The driver then replayed the original grant. The endpoint rejected it at 178.795 ms with code 3. In the stalled-driver case, code 2 at 130.645 ms denotes expiry. In the [jam](../console/arena/records/bridge-jam.json) no secure feedback arrives and the mask stays locked.

The endpoint samples the model event time when it evaluates the broker-issued token and expiry. A valid event publishes its timestamp and count. No instruction makes a physical write and a clock read atomic. The endpoint, observers and driver are software processes sharing a simulation, without a hardware feedback channel. PIDs and times are relative to these recordings only.

Death [before the append](../console/arena/records/bridge-kill_before_write.json) restores PREPARE with no grant. The [pre-dispatch death](../console/arena/records/bridge-kill_armed.json) and [post-application death](../console/arena/records/bridge-kill.json) leave the same last durable phase, ARMED. The simulated application counts are zero and one. In both cases the replacement compensates and holds the mask. If death interrupts [recovery itself](../console/arena/records/bridge-kill_recovery.json), the replacement locks immediately. The guest also rejects a truncated final record and a bit flip in a complete record.

### 2. Resource independence does not guarantee timing isolation

A fleet [jam](../console/arena/records/swarm-jam.json) held West and Crossing. Two jobs finished. During a [persistence stall](../console/arena/records/swarm-sync_stall.json) the same broker stopped serving even the disjoint South job. The longest observed interval between callbacks was 264.896 ms with a configured 5 ms period. South missed its 250 ms lease. Only East finished. After [broker death](../console/arena/records/swarm-kill.json) no job finished normally in this recording.

The serialized variant fails a requirement that South continue through a West intent sync stall. [Compare a bounded worker variant](ISOLATION.md) on the same workload. The broker deliberately serializes timers, storage and messages. Actual QNX guest scheduling, IPC and filesystem delays enter this test. Simulated motion supplies no evidence about physical stopping distances.

### 3. Decide when to rearm

A compensated job keeps its full mask for the life of the trial. There is deliberately no reset RPC. Export the recording, identify every held interface and reconcile each attempted action with independent device history before designing any new admission. A fresh simulation starts a separate world. It cannot clear equipment, authenticate a new fence on hardware or establish that a prior operation succeeded.

### 4. Test the supplied loss assumption

[Run the independent signal study](../commission/README.md). A threshold-only acceptance test passes for all grants under leave-one-surface-out fitting. A test of the predicted lower bound itself fails on five windows. A developer using just a final pass/fail signal would miss that discrepancy.

## Reconcile a separate device history

~~~powershell
python commission/reconcile.py
python commission/reconcile.py console/arena/records/bridge-slow.json commission/history/bridge-slow.csv --json
~~~

The [endpoint process](../testbed/actors.c) writes its own CSV in the guest trial directory. The broker never writes this file. The harness independently collects the shared-memory counters. These are two accounts of one simulation. The endpoint log is flushed at normal shutdown and cannot survive every failure. A missing log cannot prove that nothing moved.

The [read-only adapter](../commission/reconcile.py) accepts a controller export normalized to the [example schema](../commission/history/bridge-slow.csv). Sequence numbers start at 1. Use the endpoint identifier, zero-based job, decimal fence token, event name, trial-relative monotonic nanoseconds and resource mask. Preserve every applied, secured, expired and revoked event in order and close with an end row. Independent hardware would need an identity and clock mapping before comparison. The adapter requires exact agreement. A missing tail, repeated operation, wrong fence, wrong mask or incompatible timestamp returns exit 2 and leaves the case unresolved. Neither outcome releases a mask.

| Trace | Controller history | Decision |
|---|---|---|
| Delayed driver | expired, secured | No simulated application. Keep the mask while reconciling the expired grant. |
| Delayed acknowledgment | applied, secured, revoked | The action happened. The replay after feedback was rejected. |
| Broker death after action | applied, secured | The replacement recovered from intent without a second grant. |
| Jam | No operation before end | No recovery proof. Keep locked. |
| Fleet death during sync | West secured, South applied then secured | Hold both active jobs’ masks. Inspect South separately. |

## The cost of refusal

[Recompute](../tests/comparison.py) the comparison against the [guest grid](../console/arena/records/exploration.json). At each action duration, tune every integer minimum from 65 to 81 kPa and maximum age from 0 to 79 ms on the evaluation set itself. Keep the fixed pair admitting the most supported transfers subject to zero unsupported transfers. Compare at the same constraint. The baseline has access to action duration. Neither rule sees true leak onset.

| Action | Best fixed minimum and age | Fixed grants | Projected grants |
|---|---|---:|---:|
| 5 ms | 80 kPa, 45 ms | 30,038 | 37,148 |
| 20 ms | 80 kPa, 30 ms | 18,848 | 22,439 |
| 40 ms | 80 kPa, 10 ms | 6,028 | 7,135 |
| Total | | 54,914 | 66,722 |

Of 171,360 supported cases among 460,800 logical schedules, projection withheld 104,638 (61.1%). Its gain over this fixed family was 11,808 grants (21.5%). A second reading at logical 405 ms after an initial refusal reclaimed 91,726 with immediate delivery, 84,646 with 10 ms lag and 16,622 with 40 ms lag. The checker includes delivery lag in both the predicted bound and actual completion. This is an offline alternative before dispatch. The live driver never retries a granted command. These counts describe the [model and limits](TRANSACTIONS.md), with no inference about field frequencies, factory output or independent user performance.

## Integration boundary

[QNX High Availability](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/process_High_Availability.html) addresses process availability. [ROS 2 actions](https://design.ros2.org/articles/actions.html) define goals, feedback and results. [Open-RMF traffic](https://github.com/open-rmf/rmf_traffic) supports traffic coordination. GripPact tests an application decision spanning those concerns. Which observations still justify a grant, which later measurements confirm its effect, and what resources must remain held when the controller loses the outcome? These are adjacent technologies. No integration or head-to-head benchmark with them is claimed.
