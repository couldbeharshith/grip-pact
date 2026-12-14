param(
    [ValidateSet('build','verify','demo','offline','start','suspend','create')]
    [string]$Action = 'build',
    [string]$Sdp = 'C:\qnx800',
    [string]$Vmrun = 'F:\Apps\VMware\vmrun.exe',
    [string]$Guest = 'gp-local',
    [ipaddress]$Address = '192.168.23.77'
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$vmRoot = Join-Path $HOME 'GripPactVM'
$vm = Join-Path $vmRoot 'image\local\vmware_files\vmware.vmx'
function Assert-Result {
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE" }
}
function Invoke-Sdp([string]$Command) {
    $envFile = (Resolve-Path "$Sdp\qnxsdp-env.bat").Path
    & cmd.exe /d /c "call `"$envFile`" >nul && $Command"
    Assert-Result
}
if ($Action -eq 'create') {
    if (Test-Path $vmRoot) { throw "Existing guest directory $vmRoot. Use start." }
    if ($vmRoot -match '[^a-zA-Z0-9_:\\.-]') { throw 'Use a Windows account with a simple home path for mkqnximage.' }
    New-Item -ItemType Directory "$vmRoot\image" | Out-Null
    Push-Location "$vmRoot\image"
    try {
        & ssh-keygen -q -t ed25519 -N '' -f "$vmRoot\key"
        Assert-Result
        $public = "$vmRoot/key.pub".Replace('\','/')
        Invoke-Sdp "mkqnximage --type=vmware --arch=x86_64 --hostname=grippact --cpu=2 --ram=1024M --ip=$Address --boot-mode=uefi --ssh-ident=$public --noprompt --build"
        (Get-Content $vm) -replace '^vhv.enable .*','vhv.enable = "FALSE"' -replace '^ethernet0.connectionType .*','ethernet0.connectionType = "hostonly"' | Set-Content $vm -Encoding utf8NoBOM
        @"
Host gp-local
    HostName $Address
    User root
    IdentityFile ~/GripPactVM/key
    UserKnownHostsFile ~/GripPactVM/known
    IdentitiesOnly yes
    MACs hmac-sha2-256
    ConnectTimeout 5
"@ | Set-Content "$vmRoot\ssh.conf" -Encoding ascii
    } finally { Pop-Location }
    $Action='start'
}
if ($Action -eq 'start') {
    if (!(Test-Path $Vmrun)) { $Vmrun = "${env:ProgramFiles(x86)}\VMware\VMware Workstation\vmrun.exe" }
    $running = & $Vmrun -T ws list
    Assert-Result
    if ($running -notcontains $vm) { & $Vmrun -T ws start $vm nogui; Assert-Result }
    for ($i=0;$i -lt 20;$i++) {
        & ssh -F "$vmRoot\ssh.conf" -oBatchMode=yes -oStrictHostKeyChecking=accept-new gp-local 'uname -a'
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Seconds 2
    }
    throw "Guest offline. Inspect $vmRoot\image\output\console.log"
}
if ($Action -eq 'suspend') {
    if (!(Test-Path $Vmrun)) { $Vmrun = "${env:ProgramFiles(x86)}\VMware\VMware Workstation\vmrun.exe" }
    & $Vmrun -T ws suspend $vm hard
    Assert-Result
    return
}
if ($Action -eq 'offline') { python testbed/server.py; Assert-Result; return }
if ($Action -in @('build','verify')) {
    Invoke-Sdp 'qcc -V && make -B && make -B -f testbed/Makefile'
    if ($Action -eq 'build') { return }
    python tools/campaign.py $Guest
    Assert-Result
    python testbed/verify.py $Guest
    Assert-Result
    return
}
$run=Get-ChildItem captures -Directory | Where-Object { $_.Name -match '^\d{8}T\d{6}Z$' -and (Test-Path "$($_.FullName)\broker.txt") -and (Test-Path "$($_.FullName)\SHA256SUMS") } | Sort-Object Name -Descending | Select-Object -First 1
if (!$run) { throw 'Run .\grippact.ps1 verify first' }
Invoke-Sdp 'make -f testbed/Makefile'
python testbed/server.py --guest $Guest "gp-$($run.Name)"
Assert-Result
