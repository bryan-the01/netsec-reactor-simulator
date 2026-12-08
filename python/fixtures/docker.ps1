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

if ($commandName -eq "image" -and $args -contains "inspect") {
    if (
        $env:FAKE_DOCKER_IMAGE_STATE -and
        -not (Test-Path -LiteralPath $env:FAKE_DOCKER_IMAGE_STATE)
    ) {
        [Console]::Error.WriteLine("error: no such image: netsec-reactor-sim:local")
        $global:LASTEXITCODE = 1
    }
    return
}

if ($commandName -eq "compose") {
    if ($args -contains "build") {
        if ($env:FAKE_DOCKER_BUILD_FAIL -eq "1") {
            [Console]::Error.WriteLine("error: fake reactor image build failed")
            $global:LASTEXITCODE = 1
            return
        }
        if ($env:FAKE_DOCKER_IMAGE_STATE) {
            [IO.File]::WriteAllText($env:FAKE_DOCKER_IMAGE_STATE, "available")
        }
        if ($env:FAKE_DOCKER_BUILD_LOG) {
            [IO.File]::AppendAllText(
                $env:FAKE_DOCKER_BUILD_LOG,
                "reactor-sim" + [Environment]::NewLine
            )
        }
        Write-Output "fake-reactor-image-built"
        return
    }
    if ($args -contains "run") {
        [IO.File]::WriteAllText($env:FAKE_DOCKER_STATE, "running")
        Write-Output "fake-reactor-container-id"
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
    if ($argumentText.Contains("reactor-modbus-attacker") -and $env:FAKE_MODBUS_ATTACKER_STATE -and (Test-Path -LiteralPath $env:FAKE_MODBUS_ATTACKER_STATE)) {
        Write-Output "reactor-modbus-attacker"
    }
    if ($argumentText.Contains("reactor-sim-demo") -and (Test-Path -LiteralPath $env:FAKE_DOCKER_STATE)) {
        if ($env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE) {
            if (-not (Test-Path -LiteralPath $env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE)) {
                [IO.File]::WriteAllText($env:FAKE_REACTOR_DISAPPEAR_AFTER_REUSE, "checked")
                Write-Output "reactor-sim-demo"
            }
        }
        else {
            Write-Output "reactor-sim-demo"
        }
    }
    if ($argumentText.Contains("plc")) { Write-Output "plc" }
    if ($argumentText.ToLowerInvariant().Contains("hmi")) { Write-Output "HMI" }
    if ($argumentText.Contains("router")) { Write-Output "router" }
    return
}

if ($commandName -eq "inspect") {
    if ($argumentText.Contains("StartedAt")) {
        Write-Output "2026-11-30T00:00:00Z"
        return
    }
    if ($argumentText.Contains("reactor-sim-demo")) {
        if (Test-Path -LiteralPath $env:FAKE_DOCKER_STATE) {
            Write-Output "running|none"
            return
        }
        [Console]::Error.WriteLine("error: no such object: reactor-sim-demo")
        $global:LASTEXITCODE = 1
        return
    }
    Write-Output "running|healthy"
    return
}

if ($commandName -eq "cp" -or $commandName -eq "restart") {
    return
}

if ($commandName -eq "exec") {
    if ($env:FAKE_OPENPLC_NEEDS_PROVISION -eq "1") {
        Write-Output '{"changed": true, "recompiled": true, "reason": "provisioned"}'
    }
    else {
        Write-Output '{"changed": false, "recompiled": false, "reason": "already_provisioned"}'
    }
    return
}

if ($commandName -eq "logs") {
    [Console]::Error.WriteLine("WARNING: harmless startup warning")
    Write-Output "live: ready after first successful control cycle"
}
