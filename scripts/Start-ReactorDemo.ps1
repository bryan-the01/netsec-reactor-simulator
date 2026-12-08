[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipOpen,
    [ValidateRange(60, 31536000)]
    [int]$SimulationDurationSeconds = 604800
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$coreServices = @("openplc", "fuxa", "reactor-sim")
$healthyContainers = @("openplc", "fuxa")
$demoContainer = "reactor-sim"
$pages = @(
    "http://localhost:1881/home",
    "http://localhost:8082/"
)

$composeUpArguments = @("compose", "up", "-d", "--build") + $coreServices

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

function Test-ContainerExists {
    param([string]$ContainerName)

    $names = & docker ps -a --filter "name=^/$ContainerName$" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) {
        throw "Could not list Docker containers."
    }
    return @($names) -contains $ContainerName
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

function Test-ContainerRunning {
    param([string]$ContainerName)

    $status = Get-ContainerStatus -ContainerName $ContainerName
    return $status -and $status.StartsWith("running|")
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

function Wait-ForReactorSimulator {
    param([int]$TimeoutSeconds = 180)

    $startedAt = & docker inspect --format '{{.State.StartedAt}}' $demoContainer
    if ($LASTEXITCODE -ne 0 -or -not $startedAt) {
        throw "Could not determine when the reactor simulator started."
    }
    $startedAt = ($startedAt | Select-Object -First 1).Trim()
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (-not (Test-ContainerRunning -ContainerName $demoContainer)) {
            $logs = Get-DockerLogs -ContainerName $demoContainer -Since $startedAt
            throw "The reactor simulator stopped during startup.`n$logs"
        }

        $logs = Get-DockerLogs -ContainerName $demoContainer -Since $startedAt
        if ($logs -match "live: ready") {
            return
        }
        Start-Sleep -Seconds 2
    }
    throw "The reactor simulator did not report ready within $TimeoutSeconds seconds. Run 'docker logs $demoContainer' for details."
}

try {
    Set-Location -LiteralPath $repositoryRoot

    if ($DryRun) {
        Write-Host "DRY RUN - no Docker or browser changes will be made."
        Write-Host "CHECK Docker Desktop and wait for the engine"
        Write-Host "SET SIMULATION_DURATION_S=$SimulationDurationSeconds"
        Write-Host "SET SENSOR_ATTACK_ENABLED=false"
        Write-Host (Format-DockerCommand -Arguments $composeUpArguments)
        Write-Host ("WAIT healthy: " + ($healthyContainers -join " "))
        Write-Host "WAIT logs $demoContainer : live: ready"
        foreach ($page in $pages) {
            Write-Host "OPEN $page"
        }
        exit 0
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "The Docker command was not found. Install Docker Desktop and try again."
    }

    Start-DockerDesktopIfNeeded
    $env:SIMULATION_DURATION_S = [string]$SimulationDurationSeconds
    if (-not $env:SENSOR_ATTACK_ENABLED) {
        $env:SENSOR_ATTACK_ENABLED = "false"
    }
    Write-Host "Starting OpenPLC, FUXA SCADA, and the reactor simulator..."
    Invoke-Docker -Arguments $composeUpArguments
    Wait-ForHealthyContainers -ContainerNames $healthyContainers
    Wait-ForReactorSimulator

    if (-not $SkipOpen) {
        foreach ($page in $pages) {
            Start-Process $page
        }
    }

    Write-Host ""
    Write-Host "Reactor demo is ready."
    Write-Host "FUXA SCADA: $($pages[0])"
    Write-Host "OpenPLC: $($pages[1])"
    Write-Host "Attack Console: Launch Attack Console.cmd"
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
