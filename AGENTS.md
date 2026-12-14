# GripPact repository guide

GripPact simulates transactions whose physical effects may be irreversible. The two C runtimes exercise real QNX OS 8.0 processes, IPC, timers, and storage in a VMware guest. Sensor readings, actuator effects, and browser motion are simulated. When reporting results, distinguish configured deadlines, observed guest timings, and logical simulation time. Keep claims within the tested model and workload.

## Build and verify

Run commands from the repository root. Python 3.11+ and the standard library are sufficient for offline work.

| Command | What it checks or runs |
| --- | --- |
| `python testbed/verify.py` | Audits the transaction lab's bundled fault matrix, altered-stream rejection, source and trace manifest, scheduler totals, and pressure oracle. |
| `python tests/scale.py` | Audits the compressed benchmark traces and recomputes the timing summary. |
| `python tests/evidence.py` | Checks the original IPC recordings, source hashes, confirmation ordering, pressure grid, broker transcript, and timing batches. |
| `python testbed/server.py` | Starts the offline lab at `http://127.0.0.1:3000/arena/`. Use this server for replay because the UI calls its audit endpoints. |
| `node tests/lab.cjs` | Exercises the transaction lab against a running server. Requires `playwright-core` and Chrome. Set `CHROME_PATH` for a nondefault Chrome path. |
| `.\grippact.ps1 build` | Loads Windows QNX SDP 8.0 and runs both makefiles with `qcc -Vgcc_ntox86_64`. Produces `build/{grippact,pact-test,sweep,broker,load}` and `testbed/arena`. |
| `.\grippact.ps1 verify` | Rebuilds, deploys over SSH, and runs both live verification campaigns on the configured QNX guest. Keep the live demo idle because the arena device is exclusive to a batch. |
| `.\grippact.ps1 demo` | Serves the live lab using the latest complete original deployment and the current arena binary. Run `verify` before `demo` after a rebuild. |

Use the [Windows and VMware runbook](docs/QNX.md) for guest setup and SSH configuration. The C logic in `src/pact.c` and `src/scenarios.c` is portable, so `tests/native.c` can also run with a host C compiler using `-Iinclude -Isrc` and linking those two files. QNX IPC, resource-manager, scheduler, and crash-recovery checks require a guest.

## Transaction lab

- [`testbed/arena.c`](testbed/arena.c) reads the numeric batch, takes the guest-wide trial lock, forks the participants and broker, and supervises broker restart. [`testbed/service.c`](testbed/service.c) owns `/dev/grippact`, serializes `devctl` calls and 5 ms monotonic timer pulses, and writes the durable `ledger`. [`testbed/actors.c`](testbed/actors.c) supplies simulated observers and drivers. [`testbed/policy.c`](testbed/policy.c) holds the reservation and projection functions used by the broker and [`testbed/explore.c`](testbed/explore.c).
- [`testbed/engine.py`](testbed/engine.py) compiles JSON contracts to the numeric wire format, deploys the arena binary via SSH, and independently audits the resulting NDJSON. [`testbed/server.py`](testbed/server.py) serves both labs and adds `/trial` and `/audit-record` to the endpoints inherited from `tools/lab.py`. Keep guest operations on the loopback server and use the existing request checks and shared trial lock.
- [`console/arena/`](console/arena/) holds the browser UI. `plans.json` defines the wafer, bridge, fleet (`swarm`), and eclipse presets. `app.js` handles trials and replay, `editor.js` edits plans, `map.js` derives resource dependencies from masks, `proof.js` displays audited events, and `models.js` renders the 3D scenes. The console uses plain browser ES modules and vendored Three.js, with no build step.
- For wire changes, check `testbed/protocol.h`, the numeric parser in `testbed/arena.c`, and the field order and bounds in `testbed/engine.py::compile_plan`. For plan changes, also check `console/arena/editor.js` and `plans.json`. For event or state changes, check the independent auditor, fault matrix, and replay consumers. See [Transactions](docs/TRANSACTIONS.md) for the contract fields and recovery model.

### Transaction invariants

- Reserve a job's whole resource mask at once. Preserve order for conflicting waiters and allow disjoint jobs to proceed. Recovery, confirmed compensation (`SAFE`), and missing feedback (`LOCKED`) keep affected resources interlocked. Normal completion releases the mask after the watch period and a fresh quorum.
- Use monotonic nanoseconds for decisions. Preserve strict lease and action deadline boundaries, per-round observations from distinct admitted PIDs, fence checks, and causal ordering from dispatch through acknowledgment and post-action evidence. The dispatch projection subtracts the positive error allowance and rounded-up loss over sample age plus the action budget.
- Sync intent before issuing the one-shot grant and recheck the margin after persistence. On restart, treat an unconfirmed command as an unknown outcome and enter compensation without redispatch. Preserve fail-closed handling of invalid journal records and interrupted recovery. Keep the Python auditor independent of the C decision code.

## Original single-resource experiments

- [`include/grippact.h`](include/grippact.h) and [`src/pact.c`](src/pact.c) define the portable state machine and callback API. [`src/scenarios.c`](src/scenarios.c) supplies wafer, lift, aisle, and sample fixtures. [`src/qnx.c`](src/qnx.c) runs the supervisor and coordinator with synchronous IPC and 10 ms timer pulses. `src/broker.c` is a separate one-shot claim experiment. `src/sweep.c` runs the logical-time wafer grid.
- Preserve the increasing fence and frame sequence, timer checks before message acceptance, and confirmation acquired strictly after transfer completion. A failed transfer write still counts as attempted. Compensation retains the interlock even when feedback confirms recovery. See the [SDK](docs/SDK.md) and [QNX codelab](docs/CODELAB.md).
- For fixture or trace changes, check `tests/native.c`, `tools/audit.py`, `console/profiles.json`, and `console/lab.js` together. `tools/campaign.py` drives the guest runs. `tools/sweep.py` and `tools/timing.py` independently check the grid and timing batches. `/index.html` runs the wafer simulator and `/traces.html` displays the original IPC evidence. Film capture, rendering, and playback checks are documented in [submission/film/README.md](submission/film/README.md).

## Evidence and generated files

- Treat `console/arena/records/`, `console/evidence/`, `console/grid.json`, and the benchmark and film assets as bundled evidence with provenance. Keep the raw guest output. A source hash mismatch can mean the bundle describes an earlier revision. Report that distinction and refresh the affected evidence from a real guest run when updating the bundle. Preserve the manifests' LF normalization.
- `python testbed/verify.py <guest>` writes fresh arena results under `captures/arena-<UTC>/`. Adding `--publish` replaces the bundled arena records and source manifest locally. `python tests/scale.py <guest>` overwrites the bundled benchmark files and checks the arena binary hash against the exploration record. Keep the benchmark and exploration captures tied to the same binary.
- The original `python tools/campaign.py <guest>` writes a new `captures/<UTC>/` directory and preserves partial output on failure. Its `SHA256SUMS` also covers the five binaries in `build/`, so verify the manifest before rebuilding. Keep local build products, captures, and VMware guest files out of version control.
