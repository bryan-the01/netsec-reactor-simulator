#!/usr/bin/env python3
"""Generate the pre-configured FUXA SCADA project (fuxa/reactor.fuxap.json)."""

import json
from pathlib import Path


DEVICE_ID = "d_openplc_reactor"
DEVICE_NAME = "OpenPLC_Reactor"


def _holding_tag(
    tag_id: str,
    name: str,
    word_offset: int,
    *,
    base: int = 1024,
    divisor: int = 10,
    decimals: int = 1,
    description: str = "",
) -> dict:
    # FUXA ModbusTCP uses 1-based register addresses (protocol_offset = int(address) - 1).
    address_1based = base + word_offset + 1
    return {
        "id": tag_id,
        "name": name,
        "label": name,
        "type": "Int16",
        "memaddress": "400000",
        "address": str(address_1based),
        "divisor": divisor,
        "format": decimals,
        "daq": {
            "enabled": True,
            "changed": True,
            "interval": 5,
            "restored": False,
        },
        "description": description,
    }


def _coil_tag(
    tag_id: str,
    name: str,
    coil_offset: int,
    *,
    description: str = "",
) -> dict:
    return {
        "id": tag_id,
        "name": name,
        "label": name,
        "type": "Bool",
        "memaddress": "000000",
        "address": str(coil_offset + 1),
        "divisor": 1,
        "format": 0,
        "daq": {
            "enabled": True,
            "changed": True,
            "interval": 10,
            "restored": False,
        },
        "description": description,
    }


def _value_item(
    item_id: str,
    name: str,
    variable_id: str,
    unit: str,
    digits: int,
    *,
    blink_on_tag: str | None = None,
) -> dict:
    actions = []
    if blink_on_tag:
        actions.append(
            {
                "variableId": blink_on_tag,
                "bitmask": None,
                "range": {"min": 1, "max": 1},
                "type": "blink",
                "options": {
                    "fillA": "#FCA5A5",
                    "fillB": "#EF4444",
                    "strokeA": "none",
                    "strokeB": "none",
                    "interval": 600,
                },
            }
        )
    return {
        "id": item_id,
        "name": name,
        "type": "svg-ext-value",
        "label": "Value",
        "hide": False,
        "lock": False,
        "property": {
            "variableId": variable_id,
            "ranges": [
                {
                    "type": 1,
                    "text": unit,
                    "fractionDigits": str(digits),
                }
            ],
            "actions": actions,
            "events": [],
        },
    }


def _shape_color_item(
    item_id: str,
    name: str,
    variable_id: str,
    ranges: list[dict],
    *,
    actions: list[dict] | None = None,
) -> dict:
    return {
        "id": item_id,
        "name": name,
        "type": "svg-ext-shapes",
        "label": "Shapes",
        "hide": False,
        "lock": False,
        "property": {
            "variableId": variable_id,
            "ranges": ranges,
            "actions": actions or [],
            "events": [],
        },
    }


def _progress_svg(
    gid: str,
    x: int,
    y: int,
    width: int,
    height: int,
    *,
    bar_color: str = "#38BDF8",
) -> str:
    return (
        f'<g id="{gid}" type="svg-ext-gauge_progress">'
        f'<rect id="A-{gid}" x="{x}" y="{y}" width="{width}" height="{height}" '
        f'rx="4" fill="#0F172A" stroke="#334155" stroke-width="1.5"/>'
        f'<rect id="B-{gid}" x="{x}" y="{y + height}" width="{width}" height="0" '
        f'rx="3" fill="{bar_color}"/>'
        f'<foreignObject id="H-{gid}" x="{x}" y="{y}" width="{width}" height="{height}">'
        f'<div xmlns="http://www.w3.org/1999/xhtml" '
        f'style="position:relative;width:100%;height:100%;font-family:sans-serif;font-size:10px;color:#E2E8F0;">'
        f'<span id="M-{gid}" style="display:none;position:absolute;top:2px;right:4px;"></span>'
        f'<span id="m-{gid}" style="display:none;position:absolute;bottom:2px;right:4px;"></span>'
        f'<span id="V-{gid}" style="display:none;position:absolute;left:4px;"></span>'
        f"</div></foreignObject></g>"
    )


def _progress_item(
    gid: str,
    name: str,
    variable_id: str,
    min_val: float,
    max_val: float,
    color: str,
    unit: str,
) -> dict:
    return {
        "id": gid,
        "name": name,
        "type": "svg-ext-gauge_progress",
        "label": "HtmlProgress",
        "hide": False,
        "lock": False,
        "property": {
            "variableId": variable_id,
            "ranges": [
                {
                    "type": 5,
                    "min": min_val,
                    "max": max_val,
                    "style": [False, False],
                    "color": color,
                    "stroke": "none",
                    "text": unit,
                }
            ],
        },
    }


def _pipe_item(
    gid: str,
    name: str,
    variable_id: str,
    pipe_color: str,
    content_color: str,
) -> dict:
    return {
        "id": gid,
        "name": name,
        "type": "svg-ext-pipe",
        "label": "Pipe",
        "hide": False,
        "lock": False,
        "property": {
            "variableId": variable_id,
            "options": {
                "pipe": pipe_color,
                "content": content_color,
            },
            "actions": [
                {
                    "variableId": variable_id,
                    "bitmask": None,
                    "range": {"min": 0, "max": 0},
                    "type": "hidecontent",
                    "options": {},
                },
                {
                    "variableId": variable_id,
                    "bitmask": None,
                    "range": {"min": 1, "max": 1},
                    "type": "clockwise",
                    "options": {},
                },
            ],
        },
    }


def _chart_item(
    gid: str,
    name: str,
    chart_id: str,
    *,
    realtime_minutes: int = 15,
) -> dict:
    return {
        "id": gid,
        "name": name,
        "type": "svg-ext-html_chart",
        "label": "HtmlChart",
        "hide": False,
        "lock": False,
        "property": {
            "id": chart_id,
            "type": "realtime1",
            "options": {
                "realtime": realtime_minutes,
                "fontFamily": "Arial",
                "legendFontSize": 11,
                "axisLabelFontSize": 11,
                "titleHeight": 22,
                "legendMode": "always",
            },
            "events": [],
        },
    }


def build_pid_view() -> dict:
    items = {}

    # Alarm & system status annunciators in top bar
    items["SHP_vote_badge"] = _shape_color_item(
        "SHP_vote_badge",
        "vote_consensus_badge",
        "t_vote_valid",
        [
            {"min": 0, "max": 0, "color": "#991B1B", "stroke": "#F87171"},
            {"min": 1, "max": 1, "color": "#065F46", "stroke": "#34D399"},
        ],
        actions=[
            {
                "variableId": "t_vote_valid",
                "bitmask": None,
                "range": {"min": 0, "max": 0},
                "type": "blink",
                "options": {
                    "fillA": "#DC2626",
                    "fillB": "#7F1D1D",
                    "strokeA": "#FCA5A5",
                    "strokeB": "#EF4444",
                    "interval": 700,
                },
            }
        ],
    )
    items["SHP_alm_hightemp"] = _shape_color_item(
        "SHP_alm_hightemp",
        "high_temp_annunciator",
        "t_high_temp_alarm",
        [
            {"min": 0, "max": 0, "color": "#1E293B", "stroke": "#334155"},
            {"min": 1, "max": 1, "color": "#DC2626", "stroke": "#FCA5A5"},
        ],
        actions=[
            {
                "variableId": "t_high_temp_alarm",
                "bitmask": None,
                "range": {"min": 1, "max": 1},
                "type": "blink",
                "options": {
                    "fillA": "#DC2626",
                    "fillB": "#7F1D1D",
                    "strokeA": "#FCA5A5",
                    "strokeB": "#F87171",
                    "interval": 500,
                },
            }
        ],
    )
    items["SHP_alm_lowflow"] = _shape_color_item(
        "SHP_alm_lowflow",
        "low_flow_annunciator",
        "t_low_flow_alarm",
        [
            {"min": 0, "max": 0, "color": "#1E293B", "stroke": "#334155"},
            {"min": 1, "max": 1, "color": "#D97706", "stroke": "#FDE68A"},
        ],
        actions=[
            {
                "variableId": "t_low_flow_alarm",
                "bitmask": None,
                "range": {"min": 1, "max": 1},
                "type": "blink",
                "options": {
                    "fillA": "#D97706",
                    "fillB": "#78350F",
                    "strokeA": "#FDE68A",
                    "strokeB": "#F59E0B",
                    "interval": 600,
                },
            }
        ],
    )
    items["SHP_alm_sensorfault"] = _shape_color_item(
        "SHP_alm_sensorfault",
        "sensor_fault_annunciator",
        "t_sensor_fault",
        [
            {"min": 0, "max": 0, "color": "#1E293B", "stroke": "#334155"},
            {"min": 1, "max": 1, "color": "#B45309", "stroke": "#FBBF24"},
        ],
    )

    # Reactor core coolant thermal zone color
    items["SHP_core_fluid"] = _shape_color_item(
        "SHP_core_fluid",
        "reactor_core_fluid",
        "t_plant_temp",
        [
            {"min": -50, "max": 64.9, "color": "#0369A1", "stroke": "#38BDF8"},
            {"min": 65.0, "max": 79.9, "color": "#0F766E", "stroke": "#2DD4BF"},
            {"min": 80.0, "max": 89.9, "color": "#C2410C", "stroke": "#FB923C"},
            {"min": 90.0, "max": 250.0, "color": "#B91C1C", "stroke": "#F87171"},
        ],
    )

    # Animated coolant pipes
    items["PIE_cold"] = _pipe_item(
        "PIE_cold", "cold_leg_pipe", "t_cooling_on", "#1E3A5F", "#38BDF8"
    )
    items["PIE_hot"] = _pipe_item(
        "PIE_hot", "hot_leg_pipe", "t_cooling_on", "#4C1D24", "#FB923C"
    )

    # Valve & Pump dynamic P&ID symbols
    items["SHP_valve_body"] = _shape_color_item(
        "SHP_valve_body",
        "cooling_valve_symbol",
        "t_valve_open",
        [
            {"min": 0, "max": 0, "color": "#475569", "stroke": "#94A3B8"},
            {"min": 1, "max": 1, "color": "#16A34A", "stroke": "#86EFAC"},
        ],
    )
    items["SHP_pump_ring"] = _shape_color_item(
        "SHP_pump_ring",
        "coolant_pump_housing",
        "t_cooling_on",
        [
            {"min": 0, "max": 0, "color": "#1E293B", "stroke": "#64748B"},
            {"min": 1, "max": 1, "color": "#0F3F3C", "stroke": "#2DD4BF"},
        ],
    )
    items["SHP_pump_impeller"] = _shape_color_item(
        "SHP_pump_impeller",
        "coolant_pump_impeller",
        "t_cooling_on",
        [
            {"min": 0, "max": 0, "color": "#64748B", "stroke": "#94A3B8"},
            {"min": 1, "max": 1, "color": "#38BDF8", "stroke": "#BAE6FD"},
        ],
        actions=[
            {
                "variableId": "t_cooling_on",
                "bitmask": None,
                "range": {"min": 1, "max": 1},
                "type": "clockwise",
                "options": {},
            },
            {
                "variableId": "t_cooling_on",
                "bitmask": None,
                "range": {"min": 0, "max": 0},
                "type": "stop",
                "options": {},
            },
        ],
    )

    # Sensor 1, 2, 3 rejection status LEDs
    for idx in (1, 2, 3):
        items[f"SHP_s{idx}_led"] = _shape_color_item(
            f"SHP_s{idx}_led",
            f"sensor_{idx}_status_led",
            f"t_sensor{idx}_rejected",
            [
                {"min": 0, "max": 0, "color": "#22C55E", "stroke": "#86EFAC"},
                {"min": 1, "max": 1, "color": "#EF4444", "stroke": "#FCA5A5"},
            ],
        )

    # Progress bar gauges
    items["GXP_core_temp"] = _progress_item(
        "GXP_core_temp",
        "core_temp_bar",
        "t_voted_temp",
        0,
        120,
        "#F97316",
        "°C",
    )
    items["GXP_pump_speed"] = _progress_item(
        "GXP_pump_speed",
        "pump_speed_bar",
        "t_pump_speed",
        0,
        100,
        "#38BDF8",
        "%",
    )
    items["GXP_flow_rate"] = _progress_item(
        "GXP_flow_rate",
        "coolant_flow_bar",
        "t_coolant_flow",
        0,
        12,
        "#2DD4BF",
        "L/min",
    )

    # Digital readouts
    items["VAL_voted_temp"] = _value_item(
        "VAL_voted_temp",
        "voted_temp_display",
        "t_voted_temp",
        "°C",
        1,
        blink_on_tag="t_high_temp_alarm",
    )
    items["VAL_plant_temp"] = _value_item(
        "VAL_plant_temp", "plant_temp_display", "t_plant_temp", "°C", 1
    )
    items["VAL_inlet_temp"] = _value_item(
        "VAL_inlet_temp", "inlet_temp_display", "t_inlet_temp", "°C", 1
    )
    items["VAL_coolant_flow"] = _value_item(
        "VAL_coolant_flow", "coolant_flow_display", "t_coolant_flow", "L/min", 1
    )
    items["VAL_pump_speed"] = _value_item(
        "VAL_pump_speed", "pump_speed_display", "t_pump_speed", "%", 0
    )
    items["VAL_heat_in"] = _value_item(
        "VAL_heat_in", "heat_input_display", "t_heat_input", "kW", 1
    )
    items["VAL_heat_out"] = _value_item(
        "VAL_heat_out", "heat_removed_display", "t_heat_removed", "kW", 1
    )
    items["VAL_s1_temp"] = _value_item(
        "VAL_s1_temp", "sensor_1_display", "t_sensor1_temp", "°C", 1
    )
    items["VAL_s2_temp"] = _value_item(
        "VAL_s2_temp", "sensor_2_display", "t_sensor2_temp", "°C", 1
    )
    items["VAL_s3_temp"] = _value_item(
        "VAL_s3_temp", "sensor_3_display", "t_sensor3_temp", "°C", 1
    )

    # Embedded real-time trend chart on main P&ID
    items["HXC_pid_temps"] = _chart_item(
        "HXC_pid_temps", "pid_temperature_trend", "chart_temperatures"
    )

    svg = f"""<svg width="1440" height="860" viewBox="0 0 1440 860" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0B1120"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <linearGradient id="vesselSteel" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#334155"/>
      <stop offset="50%" stop-color="#475569"/>
      <stop offset="100%" stop-color="#1E293B"/>
    </linearGradient>
  </defs>

  <!-- Background -->
  <rect x="0" y="0" width="1440" height="860" fill="url(#bgGrad)"/>

  <!-- Header Bar & Annunciator Strip -->
  <rect x="18" y="14" width="1404" height="68" rx="10" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="38" y="43" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="20" font-weight="bold">REACTOR THERMAL CONTROL CPS — FUXA SCADA</text>
  <text x="38" y="65" fill="#94A3B8" font-family="Arial, sans-serif" font-size="12">OpenPLC 2-of-3 Sensor Voting  |  Linear Coolant Ramp (60–85 °C)  |  Design Flow 12.0 L/min</text>

  <!-- Annunciator Tiles -->
  <g id="SHP_vote_badge" type="svg-ext-shapes">
    <rect x="650" y="25" width="180" height="46" rx="7" fill="#065F46" stroke="#34D399" stroke-width="1.5"/>
  </g>
  <text x="740" y="45" text-anchor="middle" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="11" font-weight="bold" pointer-events="none">2-OF-3 VOTE CONSENSUS</text>
  <text x="740" y="61" text-anchor="middle" fill="#D1FAE5" font-family="Arial, sans-serif" font-size="10" pointer-events="none">GREEN = VALID | RED = FALLBACK</text>

  <g id="SHP_alm_sensorfault" type="svg-ext-shapes">
    <rect x="844" y="25" width="180" height="46" rx="7" fill="#1E293B" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="934" y="45" text-anchor="middle" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="11" font-weight="bold" pointer-events="none">SENSOR OUTLIER / FDI</text>
  <text x="934" y="61" text-anchor="middle" fill="#CBD5E1" font-family="Arial, sans-serif" font-size="10" pointer-events="none">&gt; 5.0 °C PAIRWISE DELTA</text>

  <g id="SHP_alm_lowflow" type="svg-ext-shapes">
    <rect x="1038" y="25" width="180" height="46" rx="7" fill="#1E293B" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="1128" y="45" text-anchor="middle" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="11" font-weight="bold" pointer-events="none">LOW COOLANT FLOW</text>
  <text x="1128" y="61" text-anchor="middle" fill="#CBD5E1" font-family="Arial, sans-serif" font-size="10" pointer-events="none">&lt; 50% TARGET FOR 3s</text>

  <g id="SHP_alm_hightemp" type="svg-ext-shapes">
    <rect x="1232" y="25" width="174" height="46" rx="7" fill="#1E293B" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="1319" y="45" text-anchor="middle" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="11" font-weight="bold" pointer-events="none">HIGH TEMP ALARM</text>
  <text x="1319" y="61" text-anchor="middle" fill="#CBD5E1" font-family="Arial, sans-serif" font-size="10" pointer-events="none">VOTED TEMP &gt;= 90.0 °C</text>

  <!-- Main Left P&ID Panel -->
  <rect x="18" y="96" width="844" height="746" rx="12" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="40" y="126" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="15" font-weight="bold">PRIMARY COOLANT LOOP P&amp;ID</text>
  <line x1="38" y1="138" x2="840" y2="138" stroke="#1E293B" stroke-width="1"/>

  <!-- Heat Exchanger / Chilled Water Source (Left) -->
  <rect x="52" y="340" width="136" height="230" rx="12" fill="#0F172A" stroke="#38BDF8" stroke-width="2"/>
  <text x="120" y="368" text-anchor="middle" fill="#7DD3FC" font-family="Arial, sans-serif" font-size="13" font-weight="bold">HEAT SINK</text>
  <text x="120" y="385" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11">HX-101 SUPPLY</text>
  <path d="M 76 410 L 164 430 L 76 452 L 164 474 L 76 496 L 164 518" fill="none" stroke="#0284C7" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="120" y="544" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11">INLET TEMP</text>
  <g id="VAL_inlet_temp" type="svg-ext-value">
    <text x="120" y="563" text-anchor="middle" fill="#38BDF8" font-family="Arial, sans-serif" font-size="16" font-weight="bold">25.0 °C</text>
  </g>

  <!-- Hot Leg Return Pipe (Reactor Top Right -> Top Left -> Heat Sink Top) -->
  <g id="PIE_hot" type="svg-ext-pipe">
    <path id="pPIE_hot" d="M 555 270 L 555 205 L 120 205 L 120 340" fill="none" stroke="#4C1D24" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
    <path id="cPIE_hot" d="M 555 270 L 555 205 L 120 205 L 120 340" fill="none" stroke="#FB923C" stroke-width="6" stroke-dasharray="14,14" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <text x="335" y="192" text-anchor="middle" fill="#FDBA74" font-family="Arial, sans-serif" font-size="12" font-weight="bold">&lt;── HOT COOLANT RETURN LEG</text>

  <!-- Cold Leg Supply Pipe (Heat Sink Bottom -> Valve -> Pump -> Reactor Bottom) -->
  <g id="PIE_cold" type="svg-ext-pipe">
    <path id="pPIE_cold" d="M 120 570 L 120 660 L 555 660 L 555 595" fill="none" stroke="#1E3A5F" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
    <path id="cPIE_cold" d="M 120 570 L 120 660 L 555 660 L 555 595" fill="none" stroke="#38BDF8" stroke-width="6" stroke-dasharray="14,14" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <text x="335" y="692" text-anchor="middle" fill="#7DD3FC" font-family="Arial, sans-serif" font-size="12" font-weight="bold">COLD SUPPLY LEG ──&gt;</text>

  <!-- Cooling Isolation Valve CV-101 on Cold Leg -->
  <g id="SHP_valve_body" type="svg-ext-shapes">
    <polygon points="222,642 252,660 222,678" fill="#16A34A" stroke="#86EFAC" stroke-width="2"/>
    <polygon points="282,642 252,660 282,678" fill="#16A34A" stroke="#86EFAC" stroke-width="2"/>
    <line x1="252" y1="660" x2="252" y2="626" stroke="#CBD5E1" stroke-width="3"/>
    <rect x="236" y="616" width="32" height="10" rx="3" fill="#334155" stroke="#CBD5E1" stroke-width="1.5"/>
  </g>
  <text x="252" y="608" text-anchor="middle" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="12" font-weight="bold">CV-101</text>

  <!-- Variable-Speed Coolant Pump P-101 on Cold Leg -->
  <g id="SHP_pump_ring" type="svg-ext-shapes">
    <circle cx="395" cy="660" r="34" fill="#0F3F3C" stroke="#2DD4BF" stroke-width="3"/>
  </g>
  <g id="SHP_pump_impeller" type="svg-ext-shapes">
    <line x1="373" y1="660" x2="417" y2="660" stroke="#38BDF8" stroke-width="4" stroke-linecap="round"/>
    <line x1="395" y1="638" x2="395" y2="682" stroke="#38BDF8" stroke-width="4" stroke-linecap="round"/>
    <circle cx="395" cy="660" r="7" fill="#38BDF8" stroke="#BAE6FD" stroke-width="1.5"/>
  </g>
  <text x="395" y="615" text-anchor="middle" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="12" font-weight="bold">PUMP P-101</text>

  <!-- Pump & Flow Telemetry Card inside P&ID -->
  <rect x="206" y="458" width="244" height="128" rx="10" fill="#0F172A" stroke="#1E293B" stroke-width="1.5"/>
  <text x="222" y="482" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">PUMP COMMAND</text>
  <g id="VAL_pump_speed" type="svg-ext-value">
    <text x="432" y="483" text-anchor="end" fill="#38BDF8" font-family="Arial, sans-serif" font-size="17" font-weight="bold">0 %</text>
  </g>
  {_progress_svg("GXP_pump_speed", 222, 492, 210, 14, bar_color="#38BDF8")}

  <text x="222" y="534" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">COOLANT FLOW</text>
  <g id="VAL_coolant_flow" type="svg-ext-value">
    <text x="432" y="535" text-anchor="end" fill="#2DD4BF" font-family="Arial, sans-serif" font-size="17" font-weight="bold">0.0 L/min</text>
  </g>
  {_progress_svg("GXP_flow_rate", 222, 544, 210, 14, bar_color="#2DD4BF")}
  <text x="222" y="574" fill="#64748B" font-family="Arial, sans-serif" font-size="10">Ramp limit: 3.0 L/min/s | Max: 12.0 L/min</text>

  <!-- Reactor Vessel RV-101 -->
  <path d="M 480 300 Q 480 245 555 245 Q 630 245 630 300 L 630 565 Q 630 620 555 620 Q 480 620 480 565 Z" fill="url(#vesselSteel)" stroke="#94A3B8" stroke-width="3"/>
  <g id="SHP_core_fluid" type="svg-ext-shapes">
    <rect x="495" y="305" width="120" height="260" rx="14" fill="#0F766E" stroke="#2DD4BF" stroke-width="2"/>
  </g>
  <!-- Core Fuel / Heater Element Graphic -->
  <rect x="515" y="370" width="14" height="145" rx="4" fill="#F59E0B" opacity="0.88"/>
  <rect x="548" y="355" width="14" height="160" rx="4" fill="#F97316" opacity="0.92"/>
  <rect x="581" y="370" width="14" height="145" rx="4" fill="#F59E0B" opacity="0.88"/>
  <text x="555" y="335" text-anchor="middle" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="13" font-weight="bold" pointer-events="none">REACTOR CORE</text>
  <text x="555" y="545" text-anchor="middle" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="11" pointer-events="none">100 kJ/K VOLUME</text>

  <!-- Vertical Core Temp Gauge Bar beside Vessel -->
  {_progress_svg("GXP_core_temp", 648, 305, 22, 260, bar_color="#F97316")}
  <text x="659" y="295" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="10">120°</text>
  <text x="659" y="580" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="10">0°C</text>

  <!-- Reactor Core Readout Box (Right of Vessel inside P&ID panel) -->
  <rect x="688" y="250" width="156" height="360" rx="10" fill="#0F172A" stroke="#1E293B" stroke-width="1.5"/>
  <text x="766" y="278" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">PLC VOTED TEMP</text>
  <g id="VAL_voted_temp" type="svg-ext-value">
    <text x="766" y="312" text-anchor="middle" fill="#38BDF8" font-family="Arial, sans-serif" font-size="24" font-weight="bold">70.0 °C</text>
  </g>
  <line x1="704" y1="330" x2="828" y2="330" stroke="#1E293B" stroke-width="1"/>

  <text x="766" y="356" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">TRUE PLANT TEMP</text>
  <g id="VAL_plant_temp" type="svg-ext-value">
    <text x="766" y="386" text-anchor="middle" fill="#4ADE80" font-family="Arial, sans-serif" font-size="20" font-weight="bold">70.0 °C</text>
  </g>
  <line x1="704" y1="404" x2="828" y2="404" stroke="#1E293B" stroke-width="1"/>

  <text x="766" y="432" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">THERMAL HEAT IN</text>
  <g id="VAL_heat_in" type="svg-ext-value">
    <text x="766" y="460" text-anchor="middle" fill="#FB923C" font-family="Arial, sans-serif" font-size="19" font-weight="bold">20.0 kW</text>
  </g>
  <text x="766" y="478" text-anchor="middle" fill="#64748B" font-family="Arial, sans-serif" font-size="10">Steps to 40 kW @ 30s</text>
  <line x1="704" y1="494" x2="828" y2="494" stroke="#1E293B" stroke-width="1"/>

  <text x="766" y="522" text-anchor="middle" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">COOLING REMOVED</text>
  <g id="VAL_heat_out" type="svg-ext-value">
    <text x="766" y="550" text-anchor="middle" fill="#2DD4BF" font-family="Arial, sans-serif" font-size="19" font-weight="bold">0.0 kW</text>
  </g>
  <text x="766" y="572" text-anchor="middle" fill="#64748B" font-family="Arial, sans-serif" font-size="10">m_dot * Cp * (T - Tin)</text>

  <!-- Controller Curve Footer Note inside P&ID -->
  <rect x="40" y="732" width="800" height="90" rx="8" fill="#0F172A" stroke="#1E293B" stroke-width="1"/>
  <text x="58" y="756" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="12" font-weight="bold">OPENPLC CONTROL &amp; CYBER-RESILIENCE SUMMARY</text>
  <text x="58" y="778" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11">• Sensor Voting (%MW0..%MW2): Accepts 3-sensor average or unique agreeing pair (&lt;= 5.0 °C). Ambiguous/no majority forces 100% fail-safe cooling.</text>
  <text x="58" y="798" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11">• Pump Curve (%MW6): 0% &lt;= 60 °C, linear ramp 60..85 °C, 100% &gt;= 85 °C. High-temp alarm at 90 °C (%QX0.1); Low-flow alarm after 3 s (%QX0.3).</text>

  <!-- Right Top Panel: TMR Sensor Voting Matrix -->
  <rect x="878" y="96" width="544" height="316" rx="12" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="900" y="126" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="15" font-weight="bold">TRIPLE-SENSOR VOTING MATRIX (TOLERANCE: 5.0 °C)</text>
  <line x1="898" y1="138" x2="1402" y2="138" stroke="#1E293B" stroke-width="1"/>

  <!-- Sensor 1 Row -->
  <rect x="900" y="154" width="500" height="66" rx="8" fill="#0F172A" stroke="#1E293B" stroke-width="1.5"/>
  <g id="SHP_s1_led" type="svg-ext-shapes">
    <circle cx="928" cy="187" r="11" fill="#22C55E" stroke="#86EFAC" stroke-width="2"/>
  </g>
  <text x="952" y="182" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="14" font-weight="bold">SENSOR 1 (TT-101)</text>
  <text x="952" y="201" fill="#64748B" font-family="Arial, sans-serif" font-size="11">Modbus HR %MW0  |  Reject Coil %QX0.5</text>
  <g id="VAL_s1_temp" type="svg-ext-value">
    <text x="1380" y="194" text-anchor="end" fill="#C4B5FD" font-family="Arial, sans-serif" font-size="22" font-weight="bold">70.0 °C</text>
  </g>

  <!-- Sensor 2 Row -->
  <rect x="900" y="232" width="500" height="66" rx="8" fill="#0F172A" stroke="#1E293B" stroke-width="1.5"/>
  <g id="SHP_s2_led" type="svg-ext-shapes">
    <circle cx="928" cy="265" r="11" fill="#22C55E" stroke="#86EFAC" stroke-width="2"/>
  </g>
  <text x="952" y="260" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="14" font-weight="bold">SENSOR 2 (TT-102)</text>
  <text x="952" y="279" fill="#64748B" font-family="Arial, sans-serif" font-size="11">Modbus HR %MW1  |  Reject Coil %QX0.6</text>
  <g id="VAL_s2_temp" type="svg-ext-value">
    <text x="1380" y="272" text-anchor="end" fill="#FDE047" font-family="Arial, sans-serif" font-size="22" font-weight="bold">70.0 °C</text>
  </g>

  <!-- Sensor 3 Row -->
  <rect x="900" y="310" width="500" height="66" rx="8" fill="#0F172A" stroke="#1E293B" stroke-width="1.5"/>
  <g id="SHP_s3_led" type="svg-ext-shapes">
    <circle cx="928" cy="343" r="11" fill="#22C55E" stroke="#86EFAC" stroke-width="2"/>
  </g>
  <text x="952" y="338" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="14" font-weight="bold">SENSOR 3 (TT-103 — DEFAULT FDI TARGET)</text>
  <text x="952" y="357" fill="#64748B" font-family="Arial, sans-serif" font-size="11">Modbus HR %MW2  |  Reject Coil %QX0.7  (Green = Accepted, Red = Outlier)</text>
  <g id="VAL_s3_temp" type="svg-ext-value">
    <text x="1380" y="350" text-anchor="end" fill="#FCA5A5" font-family="Arial, sans-serif" font-size="22" font-weight="bold">100.0 °C</text>
  </g>

  <!-- Right Bottom Panel: Live Temperature & Sensor Compromise Chart -->
  <rect x="878" y="426" width="544" height="416" rx="12" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="900" y="456" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="15" font-weight="bold">LIVE TEMPERATURE &amp; VOTING TREND</text>
  <g id="HXC_pid_temps" type="svg-ext-html_chart">
    <foreignObject x="894" y="468" width="512" height="358">
      <div xmlns="http://www.w3.org/1999/xhtml" id="D-HXC_pid_temps" style="width:100%;height:100%;background:#F8FAFC;border-radius:8px;overflow:hidden;"></div>
    </foreignObject>
  </g>
</svg>"""

    return {
        "id": "v_reactor_pid",
        "name": "Reactor P&ID",
        "type": "svg",
        "profile": {
            "width": 1440,
            "height": 860,
            "bkcolor": "#0B1120",
            "margin": 0,
            "align": "topCenter",
            "gridType": "Fixed",
            "viewRenderDelay": 0,
        },
        "items": items,
        "variables": {},
        "svgcontent": svg,
        "property": {"events": []},
    }


def build_trends_view() -> dict:
    items = {
        "HXC_trend_temps": _chart_item(
            "HXC_trend_temps",
            "full_temperature_trend",
            "chart_temperatures",
            realtime_minutes=30,
        ),
        "HXC_trend_power": _chart_item(
            "HXC_trend_power",
            "full_cooling_power_trend",
            "chart_cooling_power",
            realtime_minutes=30,
        ),
        "VAL_tr_voted": _value_item(
            "VAL_tr_voted", "tr_voted", "t_voted_temp", "°C", 1
        ),
        "VAL_tr_actual": _value_item(
            "VAL_tr_actual", "tr_actual", "t_plant_temp", "°C", 1
        ),
        "VAL_tr_pump": _value_item(
            "VAL_tr_pump", "tr_pump", "t_pump_speed", "%", 0
        ),
        "VAL_tr_flow": _value_item(
            "VAL_tr_flow", "tr_flow", "t_coolant_flow", "L/min", 1
        ),
        "VAL_tr_hin": _value_item(
            "VAL_tr_hin", "tr_hin", "t_heat_input", "kW", 1
        ),
        "VAL_tr_hout": _value_item(
            "VAL_tr_hout", "tr_hout", "t_heat_removed", "kW", 1
        ),
    }

    svg = """<svg width="1440" height="860" viewBox="0 0 1440 860" xmlns="http://www.w3.org/2000/svg">
  <rect x="0" y="0" width="1440" height="860" fill="#0B1120"/>

  <!-- Header -->
  <rect x="18" y="14" width="1404" height="64" rx="10" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="38" y="42" fill="#F8FAFC" font-family="Arial, sans-serif" font-size="20" font-weight="bold">THERMAL BALANCE &amp; SENSOR COMPROMISE TRENDS</text>
  <text x="38" y="62" fill="#94A3B8" font-family="Arial, sans-serif" font-size="12">Compare reported sensor registers (%MW0..%MW2), PLC voted temperature (%MW5), true coolant temperature (%MW7), and heat balance (%MW8..%MW9)</text>

  <!-- KPI Strip -->
  <rect x="18" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="34" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">PLC VOTED TEMP (%MW5)</text>
  <g id="VAL_tr_voted" type="svg-ext-value"><text x="34" y="148" fill="#38BDF8" font-family="Arial, sans-serif" font-size="22" font-weight="bold">70.0 °C</text></g>

  <rect x="254" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="270" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">TRUE PLANT TEMP (%MW7)</text>
  <g id="VAL_tr_actual" type="svg-ext-value"><text x="270" y="148" fill="#4ADE80" font-family="Arial, sans-serif" font-size="22" font-weight="bold">70.0 °C</text></g>

  <rect x="490" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="506" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">PUMP SPEED (%MW6)</text>
  <g id="VAL_tr_pump" type="svg-ext-value"><text x="506" y="148" fill="#38BDF8" font-family="Arial, sans-serif" font-size="22" font-weight="bold">0 %</text></g>

  <rect x="726" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="742" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">COOLANT FLOW (%MW3)</text>
  <g id="VAL_tr_flow" type="svg-ext-value"><text x="742" y="148" fill="#2DD4BF" font-family="Arial, sans-serif" font-size="22" font-weight="bold">0.0 L/min</text></g>

  <rect x="962" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="978" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">HEAT INPUT (%MW8)</text>
  <g id="VAL_tr_hin" type="svg-ext-value"><text x="978" y="148" fill="#FB923C" font-family="Arial, sans-serif" font-size="22" font-weight="bold">20.0 kW</text></g>

  <rect x="1198" y="92" width="224" height="74" rx="8" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="1214" y="116" fill="#94A3B8" font-family="Arial, sans-serif" font-size="11" font-weight="bold">HEAT REMOVED (%MW9)</text>
  <g id="VAL_tr_hout" type="svg-ext-value"><text x="1214" y="148" fill="#4ADE80" font-family="Arial, sans-serif" font-size="22" font-weight="bold">0.0 kW</text></g>

  <!-- Chart 1: Temperatures -->
  <rect x="18" y="182" width="1404" height="324" rx="12" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="38" y="210" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="14" font-weight="bold">REACTOR &amp; SENSOR TEMPERATURES (°C)</text>
  <g id="HXC_trend_temps" type="svg-ext-html_chart">
    <foreignObject x="34" y="220" width="1372" height="272">
      <div xmlns="http://www.w3.org/1999/xhtml" id="D-HXC_trend_temps" style="width:100%;height:100%;background:#F8FAFC;border-radius:8px;overflow:hidden;"></div>
    </foreignObject>
  </g>

  <!-- Chart 2: Pump, Flow & Power -->
  <rect x="18" y="520" width="1404" height="324" rx="12" fill="#111827" stroke="#1E293B" stroke-width="1.5"/>
  <text x="38" y="548" fill="#E2E8F0" font-family="Arial, sans-serif" font-size="14" font-weight="bold">COOLANT PUMP SPEED (%), FLOW (L/MIN) &amp; THERMAL POWER BALANCE (KW)</text>
  <g id="HXC_trend_power" type="svg-ext-html_chart">
    <foreignObject x="34" y="558" width="1372" height="272">
      <div xmlns="http://www.w3.org/1999/xhtml" id="D-HXC_trend_power" style="width:100%;height:100%;background:#F8FAFC;border-radius:8px;overflow:hidden;"></div>
    </foreignObject>
  </g>
</svg>"""

    return {
        "id": "v_thermal_trends",
        "name": "Thermal Trends",
        "type": "svg",
        "profile": {
            "width": 1440,
            "height": 860,
            "bkcolor": "#0B1120",
            "margin": 0,
            "align": "topCenter",
            "gridType": "Fixed",
            "viewRenderDelay": 0,
        },
        "items": items,
        "variables": {},
        "svgcontent": svg,
        "property": {"events": []},
    }


def generate_project(
    *,
    plc_address: str = "openplc:502",
    holding_base: int = 1024,
) -> dict:
    tags = {
        "t_sensor1_temp": _holding_tag(
            "t_sensor1_temp",
            "Sensor_1_Temp_C",
            0,
            base=holding_base,
            description="Sensor 1 reported temperature (°C)",
        ),
        "t_sensor2_temp": _holding_tag(
            "t_sensor2_temp",
            "Sensor_2_Temp_C",
            1,
            base=holding_base,
            description="Sensor 2 reported temperature (°C)",
        ),
        "t_sensor3_temp": _holding_tag(
            "t_sensor3_temp",
            "Sensor_3_Temp_C",
            2,
            base=holding_base,
            description="Sensor 3 reported temperature (°C)",
        ),
        "t_coolant_flow": _holding_tag(
            "t_coolant_flow",
            "Coolant_Flow_L_Min",
            3,
            base=holding_base,
            description="Measured coolant loop flow (L/min)",
        ),
        "t_inlet_temp": _holding_tag(
            "t_inlet_temp",
            "Coolant_Inlet_Temp_C",
            4,
            base=holding_base,
            description="Coolant inlet temperature (°C)",
        ),
        "t_voted_temp": _holding_tag(
            "t_voted_temp",
            "Voted_Temp_C",
            5,
            base=holding_base,
            description="OpenPLC 2-of-3 voted temperature (°C)",
        ),
        "t_pump_speed": _holding_tag(
            "t_pump_speed",
            "Pump_Speed_Pct",
            6,
            base=holding_base,
            divisor=1,
            decimals=0,
            description="OpenPLC requested coolant pump speed (%)",
        ),
        "t_plant_temp": _holding_tag(
            "t_plant_temp",
            "Actual_Plant_Temp_C",
            7,
            base=holding_base,
            description="Simulated true mixed coolant temperature (°C)",
        ),
        "t_heat_input": _holding_tag(
            "t_heat_input",
            "Heat_Input_kW",
            8,
            base=holding_base,
            description="Reactor thermal heat input (kW)",
        ),
        "t_heat_removed": _holding_tag(
            "t_heat_removed",
            "Heat_Removed_kW",
            9,
            base=holding_base,
            description="Coolant loop heat removed (kW)",
        ),
        "t_cooling_on": _coil_tag(
            "t_cooling_on",
            "Cooling_ON",
            0,
            description="PLC cooling enable command (%QX0.0)",
        ),
        "t_high_temp_alarm": _coil_tag(
            "t_high_temp_alarm",
            "High_Temp_Alarm",
            1,
            description="High temperature alarm >= 90 °C (%QX0.1)",
        ),
        "t_valve_open": _coil_tag(
            "t_valve_open",
            "Cooling_Valve_Open",
            2,
            description="Cooling isolation valve open (%QX0.2)",
        ),
        "t_low_flow_alarm": _coil_tag(
            "t_low_flow_alarm",
            "Low_Flow_Alarm",
            3,
            description="Low coolant flow alarm after 3 s (%QX0.3)",
        ),
        "t_vote_valid": _coil_tag(
            "t_vote_valid",
            "Sensor_Vote_Valid",
            4,
            description="2-of-3 temperature sensor vote valid (%QX0.4)",
        ),
        "t_sensor1_rejected": _coil_tag(
            "t_sensor1_rejected",
            "Sensor_1_Rejected",
            5,
            description="Sensor 1 rejected by voting logic (%QX0.5)",
        ),
        "t_sensor2_rejected": _coil_tag(
            "t_sensor2_rejected",
            "Sensor_2_Rejected",
            6,
            description="Sensor 2 rejected by voting logic (%QX0.6)",
        ),
        "t_sensor3_rejected": _coil_tag(
            "t_sensor3_rejected",
            "Sensor_3_Rejected",
            7,
            description="Sensor 3 rejected by voting logic (%QX0.7)",
        ),
        "t_sensor_fault": _coil_tag(
            "t_sensor_fault",
            "Sensor_Fault_Active",
            8,
            description="One or more sensors rejected or vote unavailable (%QX1.0)",
        ),
    }

    disabled_sub = {
        "enabled": False,
        "checkdelay": 1,
        "min": 0,
        "max": 0,
        "timedelay": 0,
        "text": "",
        "group": "",
        "ackmode": "alarm.ack-active",
        "bkcolor": "#FFFFFF",
        "color": "#000000",
    }

    alarms = [
        {
            "name": "alm_high_reactor_temp",
            "property": {
                "variableId": "t_high_temp_alarm",
                "permission": None,
                "permissionRoles": {"show": None, "enabled": None},
            },
            "highhigh": {
                "enabled": True,
                "checkdelay": 1,
                "min": 1,
                "max": 1,
                "timedelay": 0,
                "text": "CRITICAL: Voted Reactor Coolant Temperature >= 90.0 °C",
                "group": "Reactor Thermal Safety",
                "ackmode": "alarm.ack-active",
                "bkcolor": "#DC2626",
                "color": "#FFFFFF",
            },
            "high": dict(disabled_sub),
            "low": dict(disabled_sub),
            "info": dict(disabled_sub),
            "actions": {"enabled": False, "values": []},
        },
        {
            "name": "alm_low_coolant_flow",
            "property": {
                "variableId": "t_low_flow_alarm",
                "permission": None,
                "permissionRoles": {"show": None, "enabled": None},
            },
            "highhigh": dict(disabled_sub),
            "high": {
                "enabled": True,
                "checkdelay": 1,
                "min": 1,
                "max": 1,
                "timedelay": 0,
                "text": "WARNING: Coolant Flow Below 50% Requested Design Flow (>3s)",
                "group": "Coolant Loop",
                "ackmode": "alarm.ack-active",
                "bkcolor": "#D97706",
                "color": "#FFFFFF",
            },
            "low": dict(disabled_sub),
            "info": dict(disabled_sub),
            "actions": {"enabled": False, "values": []},
        },
        {
            "name": "alm_no_sensor_consensus",
            "property": {
                "variableId": "t_vote_valid",
                "permission": None,
                "permissionRoles": {"show": None, "enabled": None},
            },
            "highhigh": {
                "enabled": True,
                "checkdelay": 1,
                "min": 0,
                "max": 0,
                "timedelay": 1,
                "text": "CRITICAL: No 2-of-3 Sensor Consensus — Fail-Safe 100% Cooling Active",
                "group": "Sensor Integrity",
                "ackmode": "alarm.ack-active",
                "bkcolor": "#991B1B",
                "color": "#FFFFFF",
            },
            "high": dict(disabled_sub),
            "low": dict(disabled_sub),
            "info": dict(disabled_sub),
            "actions": {"enabled": False, "values": []},
        },
        {
            "name": "alm_sensor_outlier_detected",
            "property": {
                "variableId": "t_sensor_fault",
                "permission": None,
                "permissionRoles": {"show": None, "enabled": None},
            },
            "highhigh": dict(disabled_sub),
            "high": dict(disabled_sub),
            "low": dict(disabled_sub),
            "info": {
                "enabled": True,
                "checkdelay": 1,
                "min": 1,
                "max": 1,
                "timedelay": 0,
                "text": "ADVISORY: Temperature Sensor Outlier Rejected (>5.0 °C Pairwise Tolerance)",
                "group": "Sensor Integrity",
                "ackmode": "alarm.ack-float",
                "bkcolor": "#F59E0B",
                "color": "#111827",
            },
            "actions": {"enabled": False, "values": []},
        },
    ]

    charts = [
        {
            "id": "chart_temperatures",
            "name": "Reactor & Sensor Temperatures (°C)",
            "lines": [
                {
                    "device": DEVICE_NAME,
                    "id": "t_voted_temp",
                    "name": "Voted_Temp_C",
                    "label": "PLC Voted (°C)",
                    "color": "#0284C7",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 3,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_plant_temp",
                    "name": "Actual_Plant_Temp_C",
                    "label": "True Plant (°C)",
                    "color": "#16A34A",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_sensor1_temp",
                    "name": "Sensor_1_Temp_C",
                    "label": "Sensor 1 (°C)",
                    "color": "#7C3AED",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 1,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_sensor2_temp",
                    "name": "Sensor_2_Temp_C",
                    "label": "Sensor 2 (°C)",
                    "color": "#CA8A04",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 1,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_sensor3_temp",
                    "name": "Sensor_3_Temp_C",
                    "label": "Sensor 3 (°C)",
                    "color": "#DC2626",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
            ],
        },
        {
            "id": "chart_cooling_power",
            "name": "Pump, Flow & Thermal Balance",
            "lines": [
                {
                    "device": DEVICE_NAME,
                    "id": "t_pump_speed",
                    "name": "Pump_Speed_Pct",
                    "label": "Pump Speed (%)",
                    "color": "#0284C7",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_coolant_flow",
                    "name": "Coolant_Flow_L_Min",
                    "label": "Flow (L/min)",
                    "color": "#0D9488",
                    "yaxis": 2,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_heat_input",
                    "name": "Heat_Input_kW",
                    "label": "Heat Input (kW)",
                    "color": "#EA580C",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
                {
                    "device": DEVICE_NAME,
                    "id": "t_heat_removed",
                    "name": "Heat_Removed_kW",
                    "label": "Heat Removed (kW)",
                    "color": "#16A34A",
                    "yaxis": 1,
                    "lineInterpolation": 0,
                    "lineWidth": 2,
                    "spanGaps": True,
                },
            ],
        },
    ]

    return {
        "version": "1.02",
        "server": {
            "id": "0",
            "name": "FUXA Server",
            "type": "FuxaServer",
            "property": {},
        },
        "devices": {
            DEVICE_ID: {
                "id": DEVICE_ID,
                "name": DEVICE_NAME,
                "enabled": True,
                "type": "ModbusTCP",
                "polling": 500,
                "property": {
                    "address": plc_address,
                    "slaveid": "1",
                    "connectionOption": "TcpPort",
                    "delay": 10,
                    "timeout": 2000,
                    "forceFC16": False,
                },
                "tags": tags,
            }
        },
        "hmi": {
            "layout": {
                "autoresize": True,
                "start": "v_reactor_pid",
                "navigation": {
                    "mode": "over",
                    "type": "inline",
                    "bkcolor": "#111827",
                    "fgcolor": "#F8FAFC",
                    "logo": False,
                    "items": [
                        {
                            "id": "nav_pid",
                            "text": "Reactor P&ID",
                            "view": "v_reactor_pid",
                            "icon": "Memory",
                            "link": "",
                            "image": "",
                        },
                        {
                            "id": "nav_trends",
                            "text": "Thermal Trends",
                            "view": "v_thermal_trends",
                            "icon": "ShowChart",
                            "link": "",
                            "image": "",
                        },
                    ],
                },
                "header": {
                    "title": "Reactor Thermal Control SCADA",
                    "alarms": "fix",
                    "infos": "hide",
                    "bkcolor": "#0F172A",
                    "fgcolor": "#F8FAFC",
                    "height": 44,
                    "buttonHeight": 34,
                    "fontSize": 14,
                    "items": [],
                    "itemsAnchor": "left",
                    "loginInfo": "nothing",
                    "language": "nothing",
                },
                "showdev": True,
                "zoom": "autoresize",
                "inputdialog": "false",
                "hidenavigation": False,
                "theme": "",
                "loginonstart": False,
                "loginoverlaycolor": "none",
                "show_connection_error": True,
                "customStyles": "",
            },
            "views": [build_pid_view(), build_trends_view()],
        },
        "charts": charts,
        "graphs": [],
        "alarms": alarms,
        "notifications": [],
        "scripts": [],
        "reports": [],
        "texts": [],
        "recipes": [],
    }


def main():
    output_path = Path(__file__).resolve().parent / "reactor.fuxap.json"
    project = generate_project()
    output_path.write_text(
        json.dumps(project, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
