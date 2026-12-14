# GripPact

A QNX 8.0 transaction engine for robotic handoffs. It checks whether a gripper can release, grants the action once and keeps resources interlocked when the outcome is uncertain.

[Run the handoff](https://grip-pact.vercel.app/) · [Replay a broker crash](https://grip-pact.vercel.app/arena/?case=kill) · [Build on QNX](docs/QNX.md)

## Try it locally

Use Python 3.11 or later from the repository root. No Python packages are required.

~~~sh
python testbed/server.py
~~~

Open [the handoff](http://127.0.0.1:3000/handoff.html), click **Run handoff**, then switch to **Stable seal**. Both simulations use the same 45 ms sensor delay. One policy trusts the earlier acknowledgment. GripPact checks how much suction could remain at release.

In [the transaction lab](http://127.0.0.1:3000/arena/?case=kill), step through the broker crash. Two broker PIDs appear in the recording. The simulated endpoint applied the command once. The replacement found the saved intent and requested compensation without issuing another grant.

## Build and run on QNX

Tested with QNX OS 8.0.0 x86_64 in VMware Workstation on Windows 11. QNX SDP 8.0 supplies make, qcc with the gcc_ntox86_64 target and mkqnximage. Follow [first-time setup](docs/QNX.md#first-setup-on-another-pc) for the isolated guest, SSH keys and local paths. With that guest configured, run these commands in PowerShell 7.4+.

~~~powershell
.\grippact.ps1 start
.\grippact.ps1 verify
.\grippact.ps1 demo
~~~

Verify builds, deploys and tests both C runtimes. Open [the local lab](http://127.0.0.1:3000/arena/) and choose **Run on QNX**. The public site uses recorded trials. Only the local server connects to the guest.

## Inspect the implementation

| Component | Entry points |
| --- | --- |
| QNX resource manager | [run_service and control](testbed/service.c) attach /dev/grippact and handle devctl requests and timer pulses. |
| Crash recovery | [Supervisor](testbed/arena.c), [simulated endpoint](testbed/actors.c) and [recorded restart](console/arena/records/bridge-kill.json) |
| Single-resource SDK | [State machine](src/pact.c), [synchronous IPC](src/qnx.c), [adapter guide](docs/SDK.md) and [watchdog tutorial](docs/CODELAB.md) |
| Verification | [Independent auditor](testbed/engine.py), [contract model](docs/TRANSACTIONS.md) and [commissioning workflow](docs/COMMISSIONING.md) |

## Verify the evidence

~~~sh
python tests/check_all.py
python commission/test_decision.py
python commission/link.py
~~~

These offline checks cover the recorded fault matrix, timing comparisons, deliberate rejections and [two-clock experiment](commission/LINK.md). Run [the paired fleet comparison](docs/ISOLATION.md) or [inspect the measured suction study](commission/README.md) for the underlying assumptions. The optional static site build uses Node.js 22+ and Python. Run `node console-build.cjs` and serve `build/grip-pact-public` over HTTPS or localhost.

QNX scheduling, IPC, storage and process failures ran in a guest. Actuators, sensor channels and browser motion are simulated. Timing observations apply to the recorded workloads. The system provides no physical safety certification.

[MIT license](LICENSE) · [Three.js license](console/vendor/LICENSE) · [Signal data attribution and CC BY 4.0 terms](commission/README.md#data-credit-and-reconstruction)
