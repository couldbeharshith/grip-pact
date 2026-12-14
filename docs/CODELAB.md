# Build a watchdog that survives a frozen QNX client

**Goal.** Use one QNX channel to receive sensor frames and timer pulses. Measure recovery, then test why release and confirmation need separate timestamps. Allow 15 minutes after setting up PowerShell 7.4+, Python 3.11+, OpenSSH and a running [development guest](QNX.md) with a completed verify deployment. For the offline path, use only PowerShell and Python from the repository root.

### 1. Find the two wake-up paths

Open [src/qnx.c](../src/qnx.c). Locate ChannelCreate, SIGEV_PULSE_INIT and MsgReceive. The parent attaches a side-channel connection to its own channel, arms a 10 ms periodic CLOCK_MONOTONIC timer and forks. The child attaches its own connection. MsgReceive returns a positive receive ID for a request and zero for a pulse. Only the request needs a reply.

The supervisor uses FIFO priority 15 with fixed channel priority. The child installs a send and reply timeout immediately before MsgSend. That timeout cannot wake the supervisor if the child freezes before sending. The timer can.

### 2. Freeze the sender

Start offline with the bundled trace. Select the reason so extra diagnostics cannot change which interval you measure.

~~~powershell
$events = (Get-Content -Raw console/evidence/wafer-stall.json | ConvertFrom-Json).events
$stop = $events | Where-Object reason -EQ silence | Select-Object -First 1
$last = $events | Where-Object { $_.reason -eq 'accept' -and $_.ns -lt $stop.ns } | Select-Object -Last 1
($stop.ns - $last.ns) / 1e6
~~~

| Guest time (ms) | Reason | Owner | Transfer attempted |
|---:|---|---|---|
| 243.834 | accept | both | false |
| 490.710 | silence | interlock | false |
| 510.750 | compensated | interlock | false |

The observed interval is 246.875668 ms. For an offline comparison, substitute wafer-lost.json and wafer-decay.json in the first line and inspect the events directly. Skip to step 4.

After running verify, use this PowerShell snippet. The deployment name comes from your own machine.

```powershell
$run = Get-ChildItem captures -Directory | Where-Object { Test-Path "$($_.FullName)\broker.txt" } | Sort-Object Name -Descending | Select-Object -First 1
function Get-WaferEvents([string]$Fault) {
    $json = ssh -F "$HOME\GripPactVM\ssh.conf" gp-local "./gp-$($run.Name)/grippact wafer $Fault"
    if ($LASTEXITCODE) { throw "Guest run failed" }
    ($json | ConvertFrom-Json).events
}
$events = Get-WaferEvents stall
$events | Format-Table ns,state,owner,reason,attempted,action
$stop = $events | Where-Object reason -EQ silence | Select-Object -First 1
$last = $events | Where-Object { $_.reason -eq 'accept' -and $_.ns -lt $stop.ns } | Select-Object -Last 1
($stop.ns - $last.ns) / 1e6
```

Expect a silence decision at least 240 ms after the last accepted frame. Inspect the pause loop in coordinate. The supervisor continues receiving pulses, compensates, flushes the trace and bounds its wait for the child. A finite watchdog threshold does not bound delivery latency.

### 3. Change only the point of failure

```powershell
Get-WaferEvents lost | Format-Table ns,state,owner,reason,attempted,action
Get-WaferEvents decay | Format-Table ns,state,owner,reason,attempted,action
```

In lost, find the pending owner followed by interlock. The source may already have opened. In decay the receiver reports 66 kPa, one unit above the minimum. The sensor delay plus command budget exceeds the four milliseconds of support margin. Locate supports in [pact.c](../src/pact.c). Both faults can finish with clamp feedback. Only one permits a release attempt.

### 4. Try to fool the verifier

Predict which of 409, 410 and 411 ms may confirm a transfer that returned at 410 ms. Run the native causal confirmation test with the guest build or a host GCC.

~~~powershell
New-Item -ItemType Directory -Force build | Out-Null
gcc -std=c11 -Iinclude -Isrc tests/native.c src/pact.c src/scenarios.c -o build/native.exe
./build/native.exe
~~~

Only 411 ms qualifies in this fixture. The test gives that callback an 11 ms budget. A separate test with the default 2 ms budget rejects return at 402 ms after dispatch at 400 ms.

Open [tests/evidence.py](../tests/evidence.py) and inspect test_causal_order. It moves acquisition to the release instant, then a millisecond earlier. Both copies have increasing sequence numbers and young readings. Run the test.

```powershell
python tests/evidence.py -v
```

Both copies must be rejected. Inspect the corresponding native boundary loop in [tests/native.c](../tests/native.c). The first permitted acquisition is strictly after the actuator callback finishes. As an extension, calculate the maximum valid age for a 68 kPa observation under a 2 ms command budget. Check your answer against the integer inequality in supports. It is 10 ms, inclusive.
