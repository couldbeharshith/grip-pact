# Windows 11 to QNX 8.0 on VMware

Use PowerShell 7.4+, Python 3.11+, Git, Windows OpenSSH client, VMware Workstation with vmrun, and a licensed [QNX SDP 8.0](https://qnx.software/en/developers/get-started/qnx-everywhere) installation including x86_64, host tools and virtual machine components. Run from the repository root. The project uses the SDP make and qcc. No WSL, npm or external Python packages are required.

## Existing installation

```powershell
.\grippact.ps1 start
.\grippact.ps1 verify
.\grippact.ps1 demo
```

Open [the transaction lab](http://127.0.0.1:3000/arena/). Each scene starts with an audited recording. **Run on QNX** sends a numeric contract to a fresh guest process, streams events and replays the checked result. **Edit limits** changes the contract without rebuilding. See [three experiments and the wire format](TRANSACTIONS.md). For offline replay, run `.\grippact.ps1 offline`. Stop the lab with Ctrl+C. Suspend only this VM with `.\grippact.ps1 suspend`.

The original wafer simulator and QNX traces remain available from the navigation bar. **Recompute on QNX** in that simulator runs the original 25,600-schedule experiment. The transaction lab adds a separate bias and delay experiment.

## First setup on another PC

1. Install the Windows SDP to C:\qnx800 or pass `-Sdp` to create, build and verify. Check VMware's host-only subnet with the command below. Pick a free IPv4 address on VMnet1 outside its DHCP pool. The tested network was 192.168.23.0/24. Do not reuse the example address if occupied.
2. Use an account with a simple home path. The script creates a new dedicated directory under your home and refuses to overwrite it. Supply `-Vmrun` for a nonstandard Workstation installation. Use the same path for start and suspend.
3. Verify guest identity on the isolated network. The first connection uses trust on first use and pins its key in the dedicated directory. The guest runs a root development shell with policy enforcement off. Keep the key, disk, SDK and guest private. Never bridge this VM to a production network.

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Where-Object InterfaceAlias -Match 'VMnet1$'
.\grippact.ps1 create -Address 192.168.23.77 -Vmrun 'F:\Apps\VMware\vmrun.exe'
.\grippact.ps1 verify
.\grippact.ps1 demo
```

[The script](../grippact.ps1) uses mkqnximage with VMware, x86_64, UEFI, 2 CPUs, 1024M and a dedicated public key. It selects host-only vmxnet3 and disables nested virtualization in this guest. The Windows SSH configuration lives in ~/GripPactVM/ssh.conf. It selects hmac-sha2-256 for compatibility with the tested client. Use this to diagnose boot and connectivity.

```powershell
Get-Content "$HOME\GripPactVM\image\output\console.log" -Tail 20
ssh -F "$HOME\GripPactVM\ssh.conf" gp-local 'uname -a; pwd'
```

## Build and audit

```powershell
.\grippact.ps1 build
python tests/evidence.py
python testbed/verify.py
```

The build loads qnxsdp-env.bat and runs make -B with gcc_ntox86_64. Five QNX binaries land in build. Verify also deploys them to a new gp-UTC directory, compares exact bytes, runs native tests, kills a test supervisor, retries the broker, sweeps leak schedules, executes all 52 scenarios and measures frozen-controller recovery with and without two SCHED_RR priority 8 workers. Each worker spins for roughly 800 ms. Use the disposable guest only.

The sixth binary, `testbed/arena`, builds with warnings treated as errors. Verify checks the deployed byte stream, runs the transaction matrix, checks journal recovery and runs the bounded explorer. The additional results go to `captures/arena-<UTC>`. Each guest trial creates a dedicated directory with a small journal under `arena-<binary hash prefix>` in the SSH home. Check both blocks and available file entries with `df -g /data`. Repeated trials consume entries for each run directory, ledger and endpoint CSV. Keep several hundred free before a full campaign. Preserve raw files when archiving older trials. The harness also requires access to `/data/grippact.lock` in this development image.

The latest complete original run is in captures. Demo uses the newest complete original deployment, which must still exist on the same guest, and deploys the current arena executable. Re-run verify after rebuilding the guest. SHA256SUMS includes binaries, so check it before rebuilding. A missing manifest indicates an incomplete original campaign.

```powershell
$run = Get-ChildItem captures -Directory | Where-Object { Test-Path "$($_.FullName)\broker.txt" } | Sort-Object Name -Descending | Select-Object -First 1
Get-Content "$run\SHA256SUMS" | ForEach-Object {
  $hash,$path = $_ -split '  ',2
  if ((Get-FileHash -LiteralPath $path).Hash -ne $hash) { throw $path }
}
$files = (Get-ChildItem "$run\*.json").FullName
python tools/audit.py @files
python tools/sweep.py "$run\sweep.data"
```

The campaign records the base Git revision, working tree status and normalized source hashes. Inspect private paths and identifiers before sharing any new captures. For a separate configured SSH host use `-Guest alias` with verify and demo. The guest must support public channels, FIFO priority 15 and a writable executable home.

[QNX image tool](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html) · [ChannelCreate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html) · [TimerTimeout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)
