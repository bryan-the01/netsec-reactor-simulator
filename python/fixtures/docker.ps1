$commandName = $args[0]
$argumentText = $args -join " "
$global:LASTEXITCODE = 0

if ($env:FAKE_DOCKER_COMMAND_LOG) {
    [IO.File]::AppendAllText(
        $env:FAKE_DOCKER_COMMAND_LOG,
        $argumentText + [Environment]::NewLine
    )
}

if ($commandName -eq "info") {
    if (
        $env:FAKE_DOCKER_INFO_FAIL_UNTIL -and
        -not (Test-Path -LiteralPath $env:FAKE_DOCKER_INFO_FAIL_UNTIL)
    ) {
        [Console]::Error.WriteLine("error: Docker engine unavailable")
        $global:LASTEXITCODE = 1
        return
    }
    if ($env:FAKE_DOCKER_INFO_FAIL -eq "1") {
        [Console]::Error.WriteLine("error: Docker engine unavailable")
        $global:LASTEXITCODE = 1
    }
    return
}

if ($commandName -eq "desktop" -and $args -contains "start") {
    [IO.File]::WriteAllText($env:FAKE_DOCKER_DESKTOP_STATE, "running")
    Write-Output "Docker Desktop started"
    return
}

if ($commandName -eq "compose") {
    if ($args -contains "up") {
        if ($env:FAKE_DOCKER_STATE) {
            [IO.File]::WriteAllText($env:FAKE_DOCKER_STATE, "running")
        }
    }
    return
}

if ($commandName -eq "run") {
    if ($argumentText.Contains("reactor-modbus-attacker") -and $env:FAKE_MODBUS_ATTACKER_STATE) {
        [IO.File]::WriteAllText($env:FAKE_MODBUS_ATTACKER_STATE, "running")
        Write-Output "fake-attacker-container-id"
    }
    return
}

if ($commandName -eq "stop") {
    if ($argumentText.Contains("reactor-modbus-attacker") -and $env:FAKE_MODBUS_ATTACKER_STATE -and (Test-Path -LiteralPath $env:FAKE_MODBUS_ATTACKER_STATE)) {
        Remove-Item -LiteralPath $env:FAKE_MODBUS_ATTACKER_STATE -Force
    }
    return
}

if ($commandName -eq "ps") {
    if ($argumentText.Contains("reactor-modbus-attacker")) {
        if ($env:FAKE_MODBUS_ATTACKER_STATE -and (Test-Path -LiteralPath $env:FAKE_MODBUS_ATTACKER_STATE)) {
            Write-Output "reactor-modbus-attacker"
        }
        return
    }
    if ($argumentText.Contains("reactor-sim")) {
        if ($env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE) {
            if (-not (Test-Path -LiteralPath $env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE)) {
                [IO.File]::WriteAllText($env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE, "checked")
                Write-Output "reactor-sim"
            }
        }
        elseif (-not $env:FAKE_DOCKER_STATE -or (Test-Path -LiteralPath $env:FAKE_DOCKER_STATE)) {
            Write-Output "reactor-sim"
        }
    }
    if ($argumentText.Contains("openplc")) { Write-Output "openplc" }
    if ($argumentText.Contains("fuxa")) { Write-Output "fuxa" }
    return
}

if ($commandName -eq "inspect") {
    if ($argumentText.Contains("StartedAt")) {
        Write-Output "2026-12-07T00:00:00Z"
        return
    }
    if ($argumentText.Contains("reactor-sim")) {
        if ($env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE -and (Test-Path -LiteralPath $env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE)) {
            Write-Output "exited|none"
            return
        }
        if (-not $env:FAKE_DOCKER_STATE -or (Test-Path -LiteralPath $env:FAKE_DOCKER_STATE)) {
            Write-Output "running|none"
            return
        }
        [Console]::Error.WriteLine("error: no such object: reactor-sim")
        $global:LASTEXITCODE = 1
        return
    }
    Write-Output "running|healthy"
    return
}

if ($commandName -eq "logs") {
    [Console]::Error.WriteLine("WARNING: harmless startup warning")
    Write-Output "live: ready after first successful control cycle"
}
