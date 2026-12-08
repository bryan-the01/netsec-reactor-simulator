[CmdletBinding()]
param(
    [switch]$DryRun,
    [ValidateSet("normal", "single-spoof", "no-consensus", "majority-spoof", "modbus-flood", "reset", "status")]
    [string]$Action
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$pythonDir = Join-Path $repositoryRoot "python"
$controlScript = Join-Path $pythonDir "attack_control.py"
$demoContainer = "reactor-sim-demo"
$attackerContainer = "reactor-modbus-attacker"
$reactorImage = "netsec-reactor-sim:local"
$modbusNetwork = "grficsv3_b-ics-net"

$modbusRunArguments = @(
    "run", "-d", "--rm",
    "--name", $attackerContainer,
    "--network", $modbusNetwork,
    "-e", "PLC_IP=192.168.95.2",
    "-e", "PLC_PORT=502",
    "-e", "PLC_HOLDING_REGISTER_BASE=1024",
    "-v", "${pythonDir}:/app",
    "-w", "/app",
    $reactorImage,
    "python", "attacker.py", "--sensor", "3", "--temp", "100.0", "--interval", "0.05"
)

function Invoke-Docker {
    param([string[]]$Arguments)

    & docker @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed: docker $($Arguments -join ' ')"
    }
}

function Test-DockerEngine {
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & docker info *> $null
        $dockerExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    return $dockerExitCode -eq 0
}

function Test-ContainerRunning {
    param([string]$ContainerName)

    $names = & docker ps --filter "name=^/$ContainerName$" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) {
        throw "Could not list running Docker containers."
    }
    return @($names) -contains $ContainerName
}

function Invoke-ControlCli {
    param([string[]]$ControlArgs)

    if (-not (Test-Path -LiteralPath $controlScript)) {
        throw "Required attack control script is missing: $controlScript"
    }

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        $output = & $pythonCommand.Source $controlScript @ControlArgs
    }
    else {
        $output = & docker run --rm -v "${pythonDir}:/app" -w /app $reactorImage python attack_control.py @ControlArgs
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Attack control command failed: $($ControlArgs -join ' ')"
    }
    return ($output | Where-Object { $_.Trim() } | Select-Object -Last 1).Trim() | ConvertFrom-Json
}

function Stop-ModbusAttackerIfRunning {
    if (Test-ContainerRunning -ContainerName $attackerContainer) {
        Write-Host "Stopping external Modbus TCP attacker..."
        Invoke-Docker -Arguments @("stop", $attackerContainer) | Out-Null
    }
}

function Start-ModbusAttacker {
    Invoke-ControlCli -ControlArgs @("set", "normal") | Out-Null
    Stop-ModbusAttackerIfRunning
    Write-Host "Starting external Modbus TCP flood (Sensor 3 -> 100.0 C) against 192.168.95.2:502..."
    Invoke-Docker -Arguments $modbusRunArguments | Out-Null
}

function Show-StatusBanner {
    $state = Invoke-ControlCli -ControlArgs @("status")
    $modbusActive = Test-ContainerRunning -ContainerName $attackerContainer
    Write-Host ""
    Write-Host "=== Reactor Attack & Reset Console ==="
    Write-Host "Simulator scenario : $($state.scenario)"
    Write-Host "External Modbus TCP: $(if ($modbusActive) { 'RUNNING (Sensor 3 -> 100.0 C)' } else { 'stopped' })"
    Write-Host "Reset counter      : $($state.reset_nonce)"
    Write-Host "Scada-LTS HMI      : http://127.0.0.1:6081/views.shtm?viewXid=GV_REACTOR_DEMO"
    Write-Host ""
}

function Invoke-AttackAction {
    param([string]$SelectedAction)

    switch ($SelectedAction) {
        "status" {
            Show-StatusBanner
        }
        "normal" {
            Stop-ModbusAttackerIfRunning
            Invoke-ControlCli -ControlArgs @("set", "normal") | Out-Null
            Write-Host "Restored honest sensor reporting (normal)."
        }
        "single-spoof" {
            Stop-ModbusAttackerIfRunning
            Invoke-ControlCli -ControlArgs @("set", "single-spoof") | Out-Null
            Write-Host "Active: Single-sensor spoof (Sensor 3 -> 100.0 C). Watch Sensor 3 turn REJECTED in Scada-LTS."
        }
        "no-consensus" {
            Stop-ModbusAttackerIfRunning
            Invoke-ControlCli -ControlArgs @("set", "no-consensus") | Out-Null
            Write-Host "Active: Loss of consensus (S2 -> 55.0 C, S3 -> 100.0 C). Watch Fail-Safe 100% cooling activate."
        }
        "majority-spoof" {
            Stop-ModbusAttackerIfRunning
            Invoke-ControlCli -ControlArgs @("set", "majority-spoof") | Out-Null
            Write-Host "Active: Coordinated 2-of-3 spoof (S1 & S2 -> 40.0 C). Watch PLC cut cooling while core heats."
        }
        "modbus-flood" {
            Start-ModbusAttacker
            Write-Host "Active: External Modbus TCP flood container writing directly to OpenPLC."
        }
        "reset" {
            Stop-ModbusAttackerIfRunning
            Invoke-ControlCli -ControlArgs @("reset") | Out-Null
            Write-Host "Full reset sent: sensors restored to normal and plant reset to 70.0 C / 20 kW."
        }
    }
}

try {
    Set-Location -LiteralPath $repositoryRoot

    if ($DryRun) {
        Write-Host "DRY RUN - no Docker or attack changes will be made."
        Write-Host "CHECK running container: $demoContainer"
        Write-Host "CONTROL scenarios via python/attack_control.py: normal, single-spoof, no-consensus, majority-spoof, reset"
        Write-Host ("EXTERNAL MODBUS FLOOD: docker " + ($modbusRunArguments -join " "))
        exit 0
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "The Docker command was not found. Install Docker Desktop and try again."
    }
    if (-not (Test-DockerEngine)) {
        throw "Docker Desktop is not running. Start Start Reactor Demo.cmd first."
    }
    if (-not (Test-ContainerRunning -ContainerName $demoContainer)) {
        throw "The reactor demo ($demoContainer) is not running. Double-click Start Reactor Demo.cmd first."
    }

    if ($Action) {
        Invoke-AttackAction -SelectedAction $Action
        exit 0
    }

    while ($true) {
        Show-StatusBanner
        Write-Host "  [1] Single-sensor spoof      (S3 -> 100.0 C; PLC rejects outlier)"
        Write-Host "  [2] Loss of consensus        (S2 -> 55.0 C, S3 -> 100.0 C; 100% fail-safe)"
        Write-Host "  [3] Coordinated 2-of-3 spoof (S1 & S2 -> 40.0 C; PLC cuts cooling)"
        Write-Host "  [4] External Modbus flood    (network writes directly to OpenPLC)"
        Write-Host "  [0] Stop attack              (restore honest sensors)"
        Write-Host "  [R] Full thermal reset       (stop attack + reset tank to 70.0 C)"
        Write-Host "  [S] Refresh status"
        Write-Host "  [Q] Quit console"
        Write-Host ""
        $choice = (Read-Host "Select action").Trim().ToUpperInvariant()

        switch ($choice) {
            "1" { Invoke-AttackAction -SelectedAction "single-spoof" }
            "2" { Invoke-AttackAction -SelectedAction "no-consensus" }
            "3" { Invoke-AttackAction -SelectedAction "majority-spoof" }
            "4" { Invoke-AttackAction -SelectedAction "modbus-flood" }
            "0" { Invoke-AttackAction -SelectedAction "normal" }
            "R" { Invoke-AttackAction -SelectedAction "reset" }
            "S" { continue }
            "Q" { break }
            default { Write-Host "Unrecognized option '$choice'." }
        }
        if ($choice -eq "Q") {
            break
        }
    }
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
