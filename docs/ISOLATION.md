# Can South keep working while West waits for storage?

The fleet permits West and South to run at once. Their zones do not overlap. In the original serialized design, one slow intent write prevents the broker from serving both the other jobs and its own 5 ms pulses. We tested whether moving that work to bounded threads would let South finish without authorizing West on expired evidence.

Run **python commission/isolation.py** for the paired comparison and **python commission/latency.py** for the component intervals. Both use the bundled QNX x86_64 guest records. The [summary](../commission/isolation.json) includes the executable and [compressed raw recordings](../commission/isolation.json.gz) hashes. Each pair uses the same binary, four-job plan, process model and 260 ms injected delay. Pair order reverses on alternating pairs.

| Guest observation | Serialized sync | Worker sync |
|---|---:|---:|
| South jobs completed | 0 / 10 | 10 / 10 |
| West dispatches | 0 / 10 | 0 / 10 |
| Median measured delay | 261.109 ms | 260.918 ms |
| Median callback count during delay | 0 | 52 |
| Median of per-run maximum callback gaps | 265.846 ms | 8.235 ms |
| Largest observed callback gap | 268.092 ms | 9.332 ms |
| Median West recovery entry to feedback decision | 29.060 ms | 24.962 ms |

West retained West and Crossing, North was denied and East finished in both groups. South completed while using its own mask in the worker runs. The decision for this test cell is to keep the slow intent sync off the dispatch thread and retain an independent acceptance limit for the remaining synchronous work. The [acceptance suite](../commission/acceptance.json) specifies a 40 ms observed gap limit for the worker examples. A configured 5 ms pulse does not guarantee delivery by 5 ms.

## What changed

The broker is the sole writer of the authoritative ledger in both modes. It appends a checksummed ARMED record with the next serial number. The serialized variant calls [sync_intent](../testbed/service.c) inline. The worker variant reserves one synchronization slot per job, at most six. It emits sync_pending after the append. Each thread calls fsync on the same ledger and signals completion with an atomic flag. The injected sleep occurs between the append and the designated fsync. Another job may flush the file sooner. That never substitutes for this job's completion notification.

The broker collects the completion on a pulse or request, joins the thread, then rechecks the original observations. Only the broker can transition a job or grant authority. The WAL counter tracks appends. The intent_synced event marks admission after the job's sync completes. If the lease expires first, recovery retains the mask. A late completion cannot rearm a recovering job. In [the worker example](../console/arena/records/swarm-worker_stall.json), West already had secure feedback at 331.583 ms before its injected delay ended at 344.270 ms. Compare the [serialized trace](../console/arena/records/swarm-sync_stall.json) and [clean worker control](../console/arena/records/swarm-worker_clean.json).

A crash can leave an appended intent whose sync status is unknown. A valid intent found during restart leads to compensation without redispatch. A torn record terminates recovery. The experiment isolates waiting for the authoritative intent sync. Ledger appends, all other syncs, logging and dispatch still share the broker thread. Global filesystem stalls, CPU starvation, a hung worker or failure of the whole guest can still stop progress. Storage latency is injected by a sleep. This is neither a disk benchmark nor a worst-case bound.

## Kill the broker across the same write

| Injection | Evidence on restart | Outcome |
|---|---|---|
| [While West awaits its worker](../console/arena/records/swarm-kill_pending.json) | South received a sync completion on the same file. West’s append exists without its own completion. | West and South compensate. West never dispatches. |
| [After worker completion before grant](../console/arena/records/swarm-kill_worker_armed.json) | Both jobs have durable intent. | Both compensate without a grant. |
| [While recovering from the delay](../console/arena/records/swarm-kill_worker_recover.json) | West’s last entry is recovery. | West locks and South compensates. |

In the pending case the last original pulse arrived at 149.738 ms and the replacement's first at 182.781 ms. The resulting 33.043 ms gap includes controlled fault logging, supervisor detection, process startup, restoration and timer setup. It cannot be inferred from the replacement broker’s local maximum of 6.202 ms. The auditor checks both histories, matches each initial timestamp to its timer setup event and checks every per-process event index.

Recovery rejects malformed data and checksum failures. A ledger truncated exactly at a previously valid complete record is indistinguishable from that shorter prefix. The six-prefix experiment verifies no redispatch from those states. It cannot establish detection of whole-record loss or persistence through host power failure.

## Other intervals

Across the separate six-module benchmark, the median time from decision to synchronized intent was 2.005 ms for shared masks and 1.755 ms for disjoint masks. Median intent-to-grant time rose from 0.503 to 6.669 ms with disjoint masks, even though the overall batch finished sooner. Each group contributed 60 jobs. The intervals include scheduling and logging. They do not isolate syscall cost. In the individual bridge recordings, decision-to-intent took 1.914 ms clean and 262.888 ms with injected sync delay.

## Repeat on QNX

After the [guest setup](QNX.md), use the same arena executable for the matrix, scale, isolation and signal challenge. These commands replace local evidence. Save earlier runs before changing binaries. The measured signal study has a [separate build](../commission/README.md).

~~~powershell
.\grippact.ps1 build
python testbed/verify.py gp-local --publish
python tests/scale.py gp-local
python commission/isolation.py gp-local
python commission/challenge.py gp-local
~~~

The offline checker reconstructs ownership, deadlines, callback gaps and grant counts for every run. Counts and timing are observations from a specific guest workload. Repeated trials can produce different timings.
