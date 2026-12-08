[CmdletBinding()]
param(
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$coreServices = @("reactor-sim", "fuxa", "openplc")
$attackerContainer = "reactor-modbus-attacker"
$composeStopArguments = @("compose", "stop") + $coreServices

function Invoke-Docker {
    param([string[]]$Arguments)

    & docker @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed: docker $($Arguments -join ' ')"
    }
}

function Test-ContainerRunning {
    param([string]$ContainerName)

    $names = & docker ps --filter "name=^/$ContainerName$" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) {
        throw "Could not list running Docker containers."
    }
    return @($names) -contains $ContainerName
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

try {
    Set-Location -LiteralPath $repositoryRoot

    if ($DryRun) {
        Write-Host "DRY RUN - no Docker changes will be made."
        Write-Host "docker stop $attackerContainer"
        Write-Host ("docker " + ($composeStopArguments -join " "))
        Write-Host "Volumes are preserved."
        exit 0
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "The Docker command was not found. Install Docker Desktop and try again."
    }
    if (-not (Test-DockerEngine)) {
        throw "Docker Desktop is not running. Start Docker Desktop, then try again."
    }

    if (Test-ContainerRunning -ContainerName $attackerContainer) {
        Write-Host "Stopping the external Modbus attacker..."
        Invoke-Docker -Arguments @("stop", $attackerContainer)
    }

    Write-Host "Stopping reactor-sim, FUXA SCADA, and OpenPLC..."
    Invoke-Docker -Arguments $composeStopArguments
    Write-Host "Reactor demo stopped. Volumes are preserved."
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
