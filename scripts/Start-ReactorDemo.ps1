[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipOpen,
    [ValidateRange(60, 31536000)]
    [int]$SimulationDurationSeconds = 604800,
    [string]$ScadaLtsUrl = "http://127.0.0.1:6081"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$coreServices = @("plc", "hmi", "router")
$coreContainers = @("plc", "HMI", "router")
$demoContainer = "reactor-sim-demo"
$reactorImage = "netsec-reactor-sim:local"
$openPlcProvisionScript = Join-Path $PSScriptRoot "provision_openplc.py"
$scadaLtsProvisionScript = Join-Path $PSScriptRoot "provision_scadalts.py"
$openPlcProgramSource = Join-Path $repositoryRoot "OpenPLC\pous\programs\main.st"
$openPlcMbconfigSource = Join-Path $repositoryRoot "OpenPLC\mbconfig-grfics-reactor.cfg"
$normalizedScadaLtsUrl = $ScadaLtsUrl.TrimEnd("/")
$pages = @(
    "$normalizedScadaLtsUrl/views.shtm?viewXid=GV_REACTOR_DEMO",
    "http://localhost:8082/"
)

$composeUpArguments = @("compose", "up", "-d") + $coreServices
$composeBuildArguments = @(
    "compose", "-f", "docker-compose.grfics.yml", "build", "reactor-sim"
)
$reactorArguments = @(
    "compose", "-f", "docker-compose.grfics.yml", "run", "-d", "--rm",
    "--no-deps", "--name", $demoContainer,
    "-e", "PLC_IP=192.168.95.2",
    "-e", "PLC_PORT=502",
    "-e", "PLC_HOLDING_REGISTER_BASE=1024",
    "-e", "GRFICS_ENABLED=false",
    "reactor-sim", "python", "main.py", "--duration", "$SimulationDurationSeconds",
    "--no-sensor-attack", "--interactive-control"
)

function Format-DockerCommand {
    param([string[]]$Arguments)

    $formatted = foreach ($argument in $Arguments) {
        if ($argument -match "[\s&]") {
            '"{0}"' -f ($argument -replace '"', '\"')
        }
        else {
            $argument
        }
    }
    "docker " + ($formatted -join " ")
}

function Invoke-Docker {
    param([string[]]$Arguments)

    & docker @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed: $(Format-DockerCommand -Arguments $Arguments)"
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

function Test-DockerImage {
    param([string]$ImageName)

    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & docker image inspect $ImageName *> $null
        $dockerExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    return $dockerExitCode -eq 0
}

function Wait-ForDockerEngine {
    param([int]$TimeoutSeconds = 180)

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-DockerEngine) {
            return
        }
        Start-Sleep -Seconds 2
    }
    throw "Docker Desktop did not become ready within $TimeoutSeconds seconds. Open Docker Desktop and try again."
}

function Start-DockerDesktopWithCli {
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $output = & docker desktop start 2>&1
        $dockerExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    if ($dockerExitCode -eq 0) {
        if ($output) {
            $output | ForEach-Object { Write-Host $_ }
        }
        return $true
    }
    return $false
}

function Start-DockerDesktopIfNeeded {
    if (Test-DockerEngine) {
        return
    }

    Write-Host "Starting Docker Desktop..."
    if (Start-DockerDesktopWithCli) {
        Wait-ForDockerEngine
        return
    }

    $desktopCandidates = @(
        (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"),
        (Join-Path $env:LOCALAPPDATA "Docker\Docker Desktop.exe")
    )
    $desktopPath = $desktopCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $desktopPath) {
        throw "Docker Desktop is not running and could not be found. Install or start Docker Desktop, then try again."
    }

    Start-Process -FilePath $desktopPath -WindowStyle Hidden
    Wait-ForDockerEngine
}

function Get-ContainerStatus {
    param([string]$ContainerName)

    if (-not (Test-ContainerExists -ContainerName $ContainerName)) {
        return $null
    }
    $status = & docker inspect --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' $ContainerName 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Could not inspect container '$ContainerName'."
    }
    return ($status | Select-Object -First 1).Trim()
}

function Wait-ForHealthyContainers {
    param(
        [string[]]$ContainerNames,
        [int]$TimeoutSeconds = 240
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $pending = @()
        foreach ($containerName in $ContainerNames) {
            $status = Get-ContainerStatus -ContainerName $containerName
            if (-not $status) {
                $pending += $containerName
                continue
            }

            $parts = $status -split '\|', 2
            if ($parts[0] -eq "exited" -or $parts[0] -eq "dead") {
                throw "Container '$containerName' stopped before it became healthy. Run 'docker logs $containerName' for details."
            }
            if ($parts[1] -eq "unhealthy") {
                throw "Container '$containerName' reported unhealthy. Run 'docker logs $containerName' for details."
            }
            if ($parts[0] -ne "running" -or ($parts[1] -ne "healthy" -and $parts[1] -ne "none")) {
                $pending += $containerName
            }
        }

        if ($pending.Count -eq 0) {
            return
        }
        Write-Host ("Waiting for: " + ($pending -join ", "))
        Start-Sleep -Seconds 3
    }
    throw "Timed out waiting for healthy containers: $($ContainerNames -join ', ')."
}

function Test-ContainerRunning {
    param([string]$ContainerName)

    $status = Get-ContainerStatus -ContainerName $ContainerName
    return $status -and $status.StartsWith("running|")
}

function Test-ContainerExists {
    param([string]$ContainerName)

    $names = & docker ps -a --filter "name=^/$ContainerName$" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) {
        throw "Could not list Docker containers."
    }
    return @($names) -contains $ContainerName
}

function Get-DockerLogs {
    param(
        [string]$ContainerName,
        [string]$Since
    )

    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $output = & docker logs --since $Since --tail 50 $ContainerName 2>&1
        $dockerExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    if ($dockerExitCode -ne 0) {
        throw "Could not read logs for container '$ContainerName'."
    }
    return ($output -join [Environment]::NewLine)
}

function Wait-ForReactorBridge {
    param([int]$TimeoutSeconds = 180)

    $startedAt = & docker inspect --format '{{.State.StartedAt}}' $demoContainer
    if ($LASTEXITCODE -ne 0 -or -not $startedAt) {
        throw "Could not determine when the reactor bridge started."
    }
    $startedAt = ($startedAt | Select-Object -First 1).Trim()
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (-not (Test-ContainerRunning -ContainerName $demoContainer)) {
            $logs = Get-DockerLogs -ContainerName $demoContainer -Since $startedAt
            throw "The reactor bridge stopped during startup.`n$logs"
        }

        $logs = Get-DockerLogs -ContainerName $demoContainer -Since $startedAt
        if ($logs -match "live: ready") {
            return
        }
        Start-Sleep -Seconds 2
    }
    throw "The reactor bridge did not report ready within $TimeoutSeconds seconds. Run 'docker logs $demoContainer' for details."
}

function Sync-OpenPlcProgram {
    foreach ($requiredPath in @($openPlcProvisionScript, $openPlcProgramSource, $openPlcMbconfigSource)) {
        if (-not (Test-Path -LiteralPath $requiredPath)) {
            throw "Required OpenPLC file is missing: $requiredPath"
        }
    }

    Write-Host "Verifying OpenPLC reactor program and Modbus settings..."
    Invoke-Docker -Arguments @("cp", $openPlcProvisionScript, "plc:/tmp/provision_openplc.py")
    Invoke-Docker -Arguments @("cp", $openPlcProgramSource, "plc:/tmp/reactor_main.st")
    Invoke-Docker -Arguments @("cp", $openPlcMbconfigSource, "plc:/tmp/reactor_mbconfig.cfg")

    $rawOutput = & docker exec plc /workdir/.venv/bin/python3 /tmp/provision_openplc.py --program /tmp/reactor_main.st --mbconfig /tmp/reactor_mbconfig.cfg
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to provision OpenPLC with the reactor program."
    }

    $jsonLine = ($rawOutput | Where-Object { $_.Trim() } | Select-Object -Last 1)
    if (-not $jsonLine) {
        throw "OpenPLC provisioning returned no status output."
    }
    $result = $jsonLine.Trim() | ConvertFrom-Json
    if ($result.changed) {
        Write-Host "Restarting OpenPLC to activate the reactor program..."
        Invoke-Docker -Arguments @("restart", "plc")
        Wait-ForHealthyContainers -ContainerNames @("plc")
    }
}

function Sync-ScadaLtsView {
    if (-not (Test-Path -LiteralPath $scadaLtsProvisionScript)) {
        throw "Required Scada-LTS provisioning script is missing: $scadaLtsProvisionScript"
    }

    Write-Host "Verifying Scada-LTS Reactor Control view..."
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        & $pythonCommand.Source $scadaLtsProvisionScript --url $normalizedScadaLtsUrl
    }
    else {
        $containerUrl = $normalizedScadaLtsUrl -replace "://(127\.0\.0\.1|localhost)(?=[:/]|$)", "://host.docker.internal"
        Invoke-Docker -Arguments @(
            "run", "--rm", "--add-host=host.docker.internal:host-gateway",
            "-v", "${PSScriptRoot}:/scripts:ro",
            $reactorImage, "python", "/scripts/provision_scadalts.py", "--url", $containerUrl
        )
    }

    if ($LASTEXITCODE -ne 0) {
        throw "Failed to provision Scada-LTS with the Reactor Control view."
    }
}

try {
    Set-Location -LiteralPath $repositoryRoot

    if ($DryRun) {
        Write-Host "DRY RUN - no Docker or browser changes will be made."
        Write-Host "CHECK Docker Desktop and wait for the engine"
        Write-Host "CHECK local image: $reactorImage"
        Write-Host ("IF MISSING: " + (Format-DockerCommand -Arguments $composeBuildArguments))
        Write-Host (Format-DockerCommand -Arguments $composeUpArguments)
        Write-Host ("WAIT healthy: " + ($coreContainers -join " "))
        Write-Host "PROVISION OpenPLC with OpenPLC/pous/programs/main.st and OpenPLC/mbconfig-grfics-reactor.cfg"
        Write-Host "PROVISION Scada-LTS Reactor Control view (GV_REACTOR_DEMO)"
        Write-Host (Format-DockerCommand -Arguments $reactorArguments)
        foreach ($page in $pages) {
            Write-Host "OPEN $page"
        }
        exit 0
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "The Docker command was not found. Install Docker Desktop and try again."
    }

    Start-DockerDesktopIfNeeded
    if (-not (Test-DockerImage -ImageName $reactorImage)) {
        Write-Host "Building the local reactor image (first launch may need internet access)..."
        Invoke-Docker -Arguments $composeBuildArguments
    }
    Write-Host "Starting the PLC, Scada-LTS HMI, and router..."
    Invoke-Docker -Arguments $composeUpArguments
    Wait-ForHealthyContainers -ContainerNames $coreContainers
    Sync-OpenPlcProgram
    Sync-ScadaLtsView

    if (Test-ContainerRunning -ContainerName $demoContainer) {
        Write-Host "The reactor bridge is already running; reusing it."
    }
    else {
        if (Test-ContainerExists -ContainerName $demoContainer) {
            Invoke-Docker -Arguments @("rm", $demoContainer)
        }
        Write-Host "Starting the reactor bridge..."
        Invoke-Docker -Arguments $reactorArguments
    }
    Wait-ForReactorBridge

    if (-not $SkipOpen) {
        foreach ($page in $pages) {
            Start-Process $page
        }
    }

    Write-Host ""
    Write-Host "Reactor demo is ready."
    Write-Host "Scada-LTS: $($pages[0])"
    Write-Host "OpenPLC: $($pages[1])"
    Write-Host "Attack Console: Launch Attack Console.cmd"
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
