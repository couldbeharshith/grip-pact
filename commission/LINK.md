# Would retry duplicate a command?

The QNX [SDK adapter](link.c) uses pact_submit and an actual blocking TRANSFER callback. A separate [Windows process](link.py) receives the token over SSH. It records an eligible simulated effect at receipt and commits a unique SQLite row before acknowledging. Read the [exchanges and reopened database rows](link.json) with python commission/link.py. It also checks rejection of a changed session, a 100 ms clock discontinuity and a missing effect row.

Each trial brackets eight host monotonic timestamps between QNX send and receive. Intersect the eight offset intervals under a constant offset assumption. The host checks the entire receipt interval against the grant timestamp plus 40 ms. The auditor checks the stricter SDK decision time plus 40 ms. Receipt was within 0.152–2.085 ms of the decision across three delayed acknowledgments and 75.490–77.045 ms for three delayed receipts. The injected sleep was 75 ms in either path. No secure feedback was supplied during the 50 ms recovery window.

Keep interlocked in both cases. Timeout alone cannot distinguish these outcomes. Clock drift after calibration, VM suspension, authentication, independent physical feedback and power loss remain outside this experiment. A session identifier ties even absent operations to a controller run. This separate SDK probe does not replace the arena endpoint.

From the repository root in an SDP shell with the configured guest and build directory, repeat with these commands. Raw host databases stay under captures. A successful repeat replaces link.json.

~~~powershell
qcc -Vgcc_ntox86_64 -std=gnu11 -Wall -Wextra -Werror -Iinclude commission/link.c src/pact.c -o build/link
python commission/link.py gp-local
~~~
