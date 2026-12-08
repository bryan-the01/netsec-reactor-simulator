"""Idempotently provision Scada-LTS with reactor Modbus points and control view."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import http.cookiejar
import io
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from typing import Any

DATA_SOURCE_XID = "DS_939670"
DATA_SOURCE_NAME = "TenEast"
RUN_POINT_XID = "DP_236403"
VIEW_XID = "GV_REACTOR_DEMO"
VIEW_NAME = "Reactor Control"
VIEW_RESOLUTION = "R1280x720"


@dataclass(frozen=True)
class HoldingPointSpec:
    xid: str
    name: str
    offset: int
    multiplier: float
    modbus_data_type: str
    suffix: str
    chart_colour: str | None = None


@dataclass(frozen=True)
class CoilPointSpec:
    xid: str
    name: str
    offset: int


REACTOR_HOLDING_POINTS: tuple[HoldingPointSpec, ...] = (
    HoldingPointSpec(
        xid="DP_REACTOR_T1",
        name="Reactor Sensor 1 Temp",
        offset=1024,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" C",
        chart_colour="#2563eb",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_T2",
        name="Reactor Sensor 2 Temp",
        offset=1025,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" C",
        chart_colour="#0891b2",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_T3",
        name="Reactor Sensor 3 Temp",
        offset=1026,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" C",
        chart_colour="#dc2626",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_FLOW",
        name="Reactor Coolant Flow",
        offset=1027,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" L/min",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_INLET",
        name="Reactor Inlet Temp",
        offset=1028,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" C",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_VOTED_T",
        name="Reactor Voted Temp",
        offset=1029,
        multiplier=0.1,
        modbus_data_type="TWO_BYTE_INT_SIGNED",
        suffix=" C",
        chart_colour="#16a34a",
    ),
    HoldingPointSpec(
        xid="DP_REACTOR_PUMP_PCT",
        name="Reactor Pump Speed",
        offset=1030,
        multiplier=1.0,
        modbus_data_type="TWO_BYTE_INT_UNSIGNED",
        suffix=" %",
    ),
)

REACTOR_COIL_POINTS: tuple[CoilPointSpec, ...] = (
    CoilPointSpec(xid="DP_REACTOR_COOLING_ON", name="Reactor Cooling ON", offset=0),
    CoilPointSpec(xid="DP_REACTOR_HIGH_ALARM", name="Reactor High Temp Alarm", offset=1),
    CoilPointSpec(
        xid="DP_REACTOR_VALVE_OPEN", name="Reactor Cooling Valve Open", offset=2
    ),
    CoilPointSpec(
        xid="DP_REACTOR_LOW_FLOW_ALARM", name="Reactor Low Flow Alarm", offset=3
    ),
    CoilPointSpec(
        xid="DP_REACTOR_VOTE_VALID", name="Reactor Sensor Vote Valid", offset=4
    ),
    CoilPointSpec(
        xid="DP_REACTOR_S1_REJECTED", name="Reactor Sensor 1 Rejected", offset=5
    ),
    CoilPointSpec(
        xid="DP_REACTOR_S2_REJECTED", name="Reactor Sensor 2 Rejected", offset=6
    ),
    CoilPointSpec(
        xid="DP_REACTOR_S3_REJECTED", name="Reactor Sensor 3 Rejected", offset=7
    ),
)


def _base_point_dict(
    *,
    xid: str,
    name: str,
    point_locator: dict[str, Any],
    chart_colour: str | None = None,
    text_renderer: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "xid": xid,
        "loggingType": "ON_CHANGE",
        "intervalLoggingPeriodType": "MINUTES",
        "intervalLoggingType": "INSTANT",
        "purgeType": "YEARS",
        "pointLocator": point_locator,
        "eventDetectors": [],
        "engineeringUnits": "",
        "purgeStrategy": "PERIOD",
        "chartColour": chart_colour,
        "chartRenderer": None,
        "dataSourceXid": DATA_SOURCE_XID,
        "defaultCacheSize": 1,
        "description": "",
        "deviceName": DATA_SOURCE_NAME,
        "discardExtremeValues": False,
        "discardHighLimit": 1.7976931348623157e308,
        "discardLowLimit": -1.7976931348623157e308,
        "enabled": True,
        "eventTextRenderer": {"type": "EVENT_NONE"},
        "intervalLoggingPeriod": 15,
        "name": name,
        "purgePeriod": 1,
        "purgeValuesLimit": 100,
        "textRenderer": text_renderer or {"type": "PLAIN", "suffix": ""},
        "tolerance": 0.0,
    }


def _holding_point(spec: HoldingPointSpec) -> dict[str, Any]:
    return _base_point_dict(
        xid=spec.xid,
        name=spec.name,
        chart_colour=spec.chart_colour,
        point_locator={
            "range": "HOLDING_REGISTER",
            "modbusDataType": spec.modbus_data_type,
            "additive": 0.0,
            "bit": 0,
            "charset": "ASCII",
            "multiplier": spec.multiplier,
            "offset": spec.offset,
            "registerCount": 0,
            "settableOverride": False,
            "slaveId": 1,
            "slaveMonitor": False,
            "socketMonitor": False,
        },
        text_renderer={"type": "ANALOG", "format": "0.0", "suffix": spec.suffix},
    )


def _coil_point(spec: CoilPointSpec) -> dict[str, Any]:
    return _base_point_dict(
        xid=spec.xid,
        name=spec.name,
        point_locator={
            "range": "COIL_STATUS",
            "modbusDataType": "BINARY",
            "additive": 0.0,
            "bit": 0,
            "charset": "ASCII",
            "multiplier": 1.0,
            "offset": spec.offset,
            "registerCount": 0,
            "settableOverride": False,
            "slaveId": 1,
            "slaveMonitor": False,
            "socketMonitor": False,
        },
        text_renderer={"type": "PLAIN", "suffix": ""},
    )


def _run_coil_point() -> dict[str, Any]:
    return _coil_point(CoilPointSpec(xid=RUN_POINT_XID, name="Run", offset=40))


def _data_source_dict(base_data_source: dict[str, Any] | None = None) -> dict[str, Any]:
    source = dict(base_data_source or {})
    source.update(
        {
            "xid": DATA_SOURCE_XID,
            "type": "MODBUS_IP",
            "alarmLevels": {
                "POINT_WRITE_EXCEPTION": "URGENT",
                "DATA_SOURCE_EXCEPTION": "URGENT",
                "POINT_READ_EXCEPTION": "URGENT",
            },
            "updatePeriodType": "SECONDS",
            "transportType": "TCP_KEEP_ALIVE",
            "contiguousBatches": False,
            "createSlaveMonitorPoints": False,
            "createSocketMonitorPoint": False,
            "enabled": True,
            "encapsulated": False,
            "host": source.get("host", "192.168.95.2"),
            "maxReadBitCount": 2000,
            "maxReadRegisterCount": 125,
            "maxWriteRegisterCount": 120,
            "name": DATA_SOURCE_NAME,
            "port": int(source.get("port", 502)),
            "quantize": False,
            "retries": 2,
            "timeout": 500,
            "updatePeriods": 1,
        }
    )
    return source


def build_reactor_schematic_html() -> str:
    """Return an inline SVG control-room backdrop for the Reactor Control view."""
    return """<div style="width:1260px;min-width:1260px;height:700px;background:#0f172a;border-radius:10px;border:1px solid #334155;font-family:'Segoe UI',Arial,sans-serif;color:#e2e8f0;box-sizing:border-box;">
  <svg width="1260" height="700" viewBox="0 0 1260 700" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="hdrGrad" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#1e293b"/>
        <stop offset="100%" stop-color="#0f172a"/>
      </linearGradient>
      <linearGradient id="vesselGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#334155"/>
        <stop offset="100%" stop-color="#1e293b"/>
      </linearGradient>
      <linearGradient id="coreGlow" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f97316" stop-opacity="0.45"/>
        <stop offset="100%" stop-color="#dc2626" stop-opacity="0.7"/>
      </linearGradient>
    </defs>

    <!-- Header -->
    <rect x="0" y="0" width="1260" height="58" rx="10" fill="url(#hdrGrad)"/>
    <line x1="0" y1="58" x2="1260" y2="58" stroke="#334155" stroke-width="1.5"/>
    <text x="24" y="34" fill="#f8fafc" font-size="20" font-weight="700">REACTOR THERMAL CONTROL &amp; SENSOR-VOTING HMI</text>
    <text x="24" y="50" fill="#94a3b8" font-size="11">OpenPLC 192.168.95.2:502  |  Scada-LTS 1s Poll  |  3-Sensor Median/Pair Voting + Fail-Safe Cooling</text>
    <rect x="1115" y="14" width="125" height="30" rx="6" fill="#0f172a" stroke="#334155"/>

    <!-- Panel 1: Reactor Vessel & Sensors -->
    <rect x="20" y="72" width="390" height="370" rx="8" fill="#1e293b" stroke="#334155"/>
    <text x="36" y="96" fill="#38bdf8" font-size="13" font-weight="700">REACTOR VESSEL &amp; TEMPERATURE SENSORS</text>
    <line x1="20" y1="106" x2="410" y2="106" stroke="#334155"/>

    <!-- Thermometer Card -->
    <rect x="32" y="138" width="66" height="154" rx="8" fill="#ffffff" stroke="#64748b" stroke-width="1.5"/>
    <text x="65" y="128" text-anchor="middle" fill="#94a3b8" font-size="10" font-weight="600">TEMP GAUGE</text>

    <!-- Coolant Inlet & Outlet Pipes -->
    <path d="M 32 365 L 112 365" stroke="#38bdf8" stroke-width="8" stroke-linecap="round"/>
    <polygon points="100,359 112,365 100,371" fill="#38bdf8"/>
    <path d="M 212 185 L 228 185" stroke="#f97316" stroke-width="8" stroke-linecap="round"/>

    <!-- Reactor Vessel -->
    <rect x="112" y="138" width="100" height="254" rx="20" fill="url(#vesselGrad)" stroke="#64748b" stroke-width="2.5"/>
    <rect x="128" y="292" width="68" height="82" rx="8" fill="url(#coreGlow)" stroke="#fb923c" stroke-width="1"/>
    <rect x="138" y="158" width="8" height="175" rx="3" fill="#94a3b8"/>
    <rect x="158" y="158" width="8" height="175" rx="3" fill="#94a3b8"/>
    <rect x="178" y="158" width="8" height="175" rx="3" fill="#94a3b8"/>
    <text x="162" y="128" text-anchor="middle" fill="#cbd5e1" font-size="11" font-weight="600">CORE COOLANT</text>
    <text x="32" y="394" fill="#7dd3fc" font-size="11" font-weight="600">INLET TEMP</text>

    <!-- Sensor Cards -->
    <rect x="228" y="120" width="166" height="84" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="240" y="139" fill="#93c5fd" font-size="12" font-weight="700">SENSOR 1 (%MW0)</text>
    <rect x="228" y="220" width="166" height="84" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="240" y="239" fill="#67e8f9" font-size="12" font-weight="700">SENSOR 2 (%MW1)</text>
    <rect x="228" y="320" width="166" height="84" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="240" y="339" fill="#fca5a5" font-size="12" font-weight="700">SENSOR 3 (%MW2)</text>

    <!-- Panel 2: Coolant Loop & Actuators -->
    <rect x="428" y="72" width="404" height="370" rx="8" fill="#1e293b" stroke="#334155"/>
    <text x="444" y="96" fill="#38bdf8" font-size="13" font-weight="700">COOLANT LOOP &amp; ACTUATORS</text>
    <line x1="428" y1="106" x2="832" y2="106" stroke="#334155"/>

    <!-- Loop piping graphic -->
    <path d="M 455 190 L 495 190 M 645 190 L 675 190" stroke="#38bdf8" stroke-width="6" stroke-linecap="round"/>
    <rect x="444" y="120" width="206" height="150" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="456" y="138" fill="#cbd5e1" font-size="11" font-weight="700">COOLANT PUMP</text>

    <rect x="664" y="120" width="152" height="72" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="676" y="139" fill="#94a3b8" font-size="11" font-weight="700">PUMP SPEED (%MW6)</text>

    <rect x="664" y="202" width="152" height="68" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="676" y="221" fill="#94a3b8" font-size="11" font-weight="700">COOLING (%QX0.0)</text>

    <rect x="444" y="286" width="176" height="136" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="456" y="306" fill="#94a3b8" font-size="11" font-weight="700">COOLING VALVE (%QX0.2)</text>
    <text x="456" y="390" fill="#64748b" font-size="11">Opens when speed &gt; 0%</text>

    <rect x="634" y="286" width="182" height="136" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="646" y="306" fill="#94a3b8" font-size="11" font-weight="700">COOLANT FLOW (%MW3)</text>
    <text x="646" y="390" fill="#64748b" font-size="11">Design max: 12.0 L/min</text>
    <text x="646" y="407" fill="#64748b" font-size="11">Ramp limit: 3.0 L/min/s</text>

    <!-- Panel 3: PLC Voting & Alarms -->
    <rect x="850" y="72" width="390" height="370" rx="8" fill="#1e293b" stroke="#334155"/>
    <text x="866" y="96" fill="#38bdf8" font-size="13" font-weight="700">PLC VOTING, FAIL-SAFE &amp; ALARMS</text>
    <line x1="850" y1="106" x2="1240" y2="106" stroke="#334155"/>

    <rect x="866" y="120" width="358" height="80" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="880" y="140" fill="#86efac" font-size="12" font-weight="700">VOTED TEMPERATURE (%MW5)</text>
    <text x="1065" y="140" fill="#64748b" font-size="11">Ramp: 60-85 C (0-100%)</text>

    <rect x="866" y="212" width="358" height="76" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="944" y="232" fill="#cbd5e1" font-size="12" font-weight="700">VOTE CONSENSUS (%QX0.4)</text>

    <rect x="866" y="300" width="358" height="58" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="912" y="320" fill="#cbd5e1" font-size="11" font-weight="700">HIGH TEMP ALARM (%QX0.1)</text>

    <rect x="866" y="368" width="358" height="58" rx="6" fill="#0f172a" stroke="#334155"/>
    <text x="912" y="388" fill="#cbd5e1" font-size="11" font-weight="700">LOW FLOW ALARM (%QX0.3)</text>

    <!-- Panel 4: Live Trend Chart -->
    <rect x="20" y="456" width="1220" height="230" rx="8" fill="#1e293b" stroke="#334155"/>
    <text x="36" y="479" fill="#38bdf8" font-size="13" font-weight="700">LIVE TEMPERATURE &amp; SENSOR INTEGRITY TREND (LAST 5 MINUTES)</text>
    <text x="835" y="479" fill="#94a3b8" font-size="11">Sensors 1, 2, 3 &amp; Voted Temperature (see chart legend below)</text>
  </svg>
</div>"""


def _html_component(index: int, content: str, *, x: int, y: int, z: int = 1) -> dict[str, Any]:
    return {
        "type": "HTML",
        "content": content,
        "idSuffix": None,
        "index": index,
        "x": x,
        "y": y,
        "z": z,
    }


def _script_component(
    index: int,
    data_point_xid: str,
    script: str,
    *,
    x: int,
    y: int,
    z: int = 2,
) -> dict[str, Any]:
    return {
        "type": "SCRIPT",
        "dataPointXid": data_point_xid,
        "bkgdColorOverride": "",
        "displayControls": False,
        "idSuffix": None,
        "index": index,
        "nameOverride": "",
        "script": script,
        "settableOverride": False,
        "x": x,
        "y": y,
        "z": z,
    }


def _binary_graphic(
    index: int,
    data_point_xid: str,
    *,
    image_set: str,
    zero_index: int,
    one_index: int,
    x: int,
    y: int,
    z: int = 2,
) -> dict[str, Any]:
    return {
        "type": "BINARY_GRAPHIC",
        "dataPointXid": data_point_xid,
        "imageSet": image_set,
        "bkgdColorOverride": "",
        "displayControls": False,
        "displayText": False,
        "idSuffix": None,
        "index": index,
        "nameOverride": "",
        "oneImageIndex": one_index,
        "settableOverride": False,
        "x": x,
        "y": y,
        "z": z,
        "zeroImageIndex": zero_index,
    }


def _analog_graphic(
    index: int,
    data_point_xid: str,
    *,
    image_set: str,
    min_value: float,
    max_value: float,
    x: int,
    y: int,
    z: int = 2,
) -> dict[str, Any]:
    return {
        "type": "ANALOG_GRAPHIC",
        "dataPointXid": data_point_xid,
        "imageSet": image_set,
        "min": min_value,
        "max": max_value,
        "bkgdColorOverride": "",
        "displayControls": False,
        "displayText": False,
        "idSuffix": None,
        "index": index,
        "nameOverride": "",
        "settableOverride": False,
        "x": x,
        "y": y,
        "z": z,
    }


def _image_chart_component(
    index: int,
    children: dict[str, str],
    *,
    x: int,
    y: int,
    width: int,
    height: int,
    duration_type: str = "MINUTES",
    duration_periods: int = 5,
    z: int = 2,
) -> dict[str, Any]:
    full_children: dict[str, str | None] = {
        f"point{i}": children.get(f"point{i}") for i in range(1, 11)
    }
    return {
        "type": "IMAGE_CHART",
        "width": width,
        "height": height,
        "durationType": duration_type,
        "durationPeriods": duration_periods,
        "children": full_children,
        "idSuffix": None,
        "index": index,
        "name": None,
        "x": x,
        "y": y,
        "z": z,
    }


def _temp_script(colour: str, size_px: int = 22) -> str:
    return (
        f"return \"<span style='color:{colour};font-size:{size_px}px;"
        f"font-weight:700;white-space:nowrap;display:inline-block;'>\" + value.toFixed(1) + \" &deg;C</span>\";"
    )


def _rejected_script() -> str:
    return (
        "return value ? \"<span style='color:#f87171;font-size:12px;"
        "font-weight:700;white-space:nowrap;display:inline-block;'>REJECTED (OUTLIER)</span>\" : "
        "\"<span style='color:#4ade80;font-size:12px;"
        "font-weight:700;white-space:nowrap;display:inline-block;'>TRUSTED</span>\";"
    )


def _binary_text_script(
    one_text: str, zero_text: str, one_colour: str, zero_colour: str
) -> str:
    return (
        f"return value ? \"<span style='color:{one_colour};font-size:12px;"
        f"font-weight:700;white-space:nowrap;display:inline-block;'>{one_text}</span>\" : "
        f"\"<span style='color:{zero_colour};font-size:12px;"
        f"font-weight:700;white-space:nowrap;display:inline-block;'>{zero_text}</span>\";"
    )


def build_reactor_view() -> dict[str, Any]:
    """Return the Scada-LTS Graphical View JSON definition for Reactor Control."""
    components: list[dict[str, Any]] = [
        _html_component(1, build_reactor_schematic_html(), x=0, y=0, z=1),
        _binary_graphic(
            2, RUN_POINT_XID, image_set="Leds16", zero_index=7, one_index=4, x=1128, y=21
        ),
        _script_component(
            3,
            RUN_POINT_XID,
            _binary_text_script("PLC RUN", "PLC STOP", "#4ade80", "#f87171"),
            x=1152,
            y=20,
        ),
        _analog_graphic(
            4,
            "DP_REACTOR_VOTED_T",
            image_set="GreenThermo",
            min_value=20.0,
            max_value=110.0,
            x=36,
            y=148,
        ),
        _script_component(
            5, "DP_REACTOR_INLET", _temp_script("#7dd3fc", 15), x=32, y=402
        ),
        # Sensor 1, 2, 3 cards
        _script_component(6, "DP_REACTOR_T1", _temp_script("#f8fafc", 22), x=240, y=148),
        _binary_graphic(
            7,
            "DP_REACTOR_S1_REJECTED",
            image_set="Leds16",
            zero_index=4,
            one_index=7,
            x=366,
            y=150,
        ),
        _script_component(8, "DP_REACTOR_S1_REJECTED", _rejected_script(), x=240, y=180),
        _script_component(9, "DP_REACTOR_T2", _temp_script("#f8fafc", 22), x=240, y=248),
        _binary_graphic(
            10,
            "DP_REACTOR_S2_REJECTED",
            image_set="Leds16",
            zero_index=4,
            one_index=7,
            x=366,
            y=250,
        ),
        _script_component(11, "DP_REACTOR_S2_REJECTED", _rejected_script(), x=240, y=280),
        _script_component(12, "DP_REACTOR_T3", _temp_script("#f8fafc", 22), x=240, y=348),
        _binary_graphic(
            13,
            "DP_REACTOR_S3_REJECTED",
            image_set="Leds16",
            zero_index=4,
            one_index=7,
            x=366,
            y=350,
        ),
        _script_component(14, "DP_REACTOR_S3_REJECTED", _rejected_script(), x=240, y=380),
        # Coolant loop & actuators
        _binary_graphic(
            15,
            "DP_REACTOR_COOLING_ON",
            image_set="Bomba-On-Off-md",
            zero_index=0,
            one_index=1,
            x=472,
            y=146,
        ),
        _script_component(
            16,
            "DP_REACTOR_PUMP_PCT",
            "return \"<span style='color:#38bdf8;font-size:24px;font-weight:700;"
            "white-space:nowrap;display:inline-block;'>\" + Math.round(value) + \" %</span>\";",
            x=676,
            y=152,
        ),
        _binary_graphic(
            17,
            "DP_REACTOR_COOLING_ON",
            image_set="Leds16",
            zero_index=9,
            one_index=4,
            x=676,
            y=236,
        ),
        _script_component(
            18,
            "DP_REACTOR_COOLING_ON",
            _binary_text_script("COOLING ON", "COOLING OFF", "#4ade80", "#94a3b8"),
            x=700,
            y=236,
        ),
        _binary_graphic(
            19,
            "DP_REACTOR_VALVE_OPEN",
            image_set="Leds16",
            zero_index=9,
            one_index=4,
            x=456,
            y=334,
        ),
        _script_component(
            20,
            "DP_REACTOR_VALVE_OPEN",
            _binary_text_script("VALVE OPEN", "VALVE CLOSED", "#4ade80", "#94a3b8"),
            x=480,
            y=334,
        ),
        _script_component(
            21,
            "DP_REACTOR_FLOW",
            "return \"<span style='color:#38bdf8;font-size:24px;font-weight:700;"
            "white-space:nowrap;display:inline-block;'>\" + value.toFixed(1) + \" L/min</span>\";",
            x=646,
            y=330,
        ),
        # PLC voting & alarms
        _script_component(
            22, "DP_REACTOR_VOTED_T", _temp_script("#4ade80", 28), x=880, y=152
        ),
        _binary_graphic(
            23,
            "DP_REACTOR_VOTE_VALID",
            image_set="Leds48",
            zero_index=7,
            one_index=4,
            x=880,
            y=226,
        ),
        _script_component(
            24,
            "DP_REACTOR_VOTE_VALID",
            _binary_text_script(
                "VALID CONSENSUS", "NO CONSENSUS (FAIL-SAFE 100%)", "#4ade80", "#f87171"
            ),
            x=944,
            y=252,
        ),
        _binary_graphic(
            25,
            "DP_REACTOR_HIGH_ALARM",
            image_set="Leds16",
            zero_index=3,
            one_index=7,
            x=882,
            y=328,
        ),
        _script_component(
            26,
            "DP_REACTOR_HIGH_ALARM",
            _binary_text_script(
                "ALARM ACTIVE (>= 90 C)", "NORMAL (< 90 C)", "#f87171", "#4ade80"
            ),
            x=912,
            y=332,
        ),
        _binary_graphic(
            27,
            "DP_REACTOR_LOW_FLOW_ALARM",
            image_set="Leds16",
            zero_index=3,
            one_index=7,
            x=882,
            y=396,
        ),
        _script_component(
            28,
            "DP_REACTOR_LOW_FLOW_ALARM",
            _binary_text_script(
                "ALARM ACTIVE (< 50% DESIGN FLOW)", "NORMAL", "#f87171", "#4ade80"
            ),
            x=912,
            y=400,
        ),
        # Live temperature trend chart
        _image_chart_component(
            29,
            {
                "point1": "DP_REACTOR_T1",
                "point2": "DP_REACTOR_T2",
                "point3": "DP_REACTOR_T3",
                "point4": "DP_REACTOR_VOTED_T",
            },
            x=36,
            y=490,
            width=1188,
            height=184,
        ),
    ]

    return {
        "user": "admin",
        "anonymousAccess": "NONE",
        "sharingUsers": [],
        "resolution": VIEW_RESOLUTION,
        "backgroundFilename": None,
        "name": VIEW_NAME,
        "xid": VIEW_XID,
        "viewComponents": components,
    }


def build_reactor_emport_payload(
    base_data_source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the Scada-LTS JSON import payload for Reactor Control."""
    points = (
        [_holding_point(spec) for spec in REACTOR_HOLDING_POINTS]
        + [_coil_point(spec) for spec in REACTOR_COIL_POINTS]
        + [_run_coil_point()]
    )
    return {
        "dataSources": [_data_source_dict(base_data_source)],
        "dataPoints": points,
        "graphicalViews": [build_reactor_view()],
    }


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def needs_scadalts_update(
    exported_config: dict[str, Any], desired_payload: dict[str, Any]
) -> bool:
    """Return True if any desired data source, point, or view differs from export."""
    exported_sources = {
        item["xid"]: item for item in exported_config.get("dataSources", [])
    }
    for desired_source in desired_payload["dataSources"]:
        current = exported_sources.get(desired_source["xid"])
        if current is None or _canonical_json(current) != _canonical_json(desired_source):
            return True

    exported_points = {
        item["xid"]: item for item in exported_config.get("dataPoints", [])
    }
    for desired_point in desired_payload["dataPoints"]:
        current = exported_points.get(desired_point["xid"])
        if current is None or _canonical_json(current) != _canonical_json(desired_point):
            return True

    exported_views = {
        item["xid"]: item for item in exported_config.get("graphicalViews", [])
    }
    for desired_view in desired_payload["graphicalViews"]:
        current = exported_views.get(desired_view["xid"])
        if current is None or _canonical_json(current) != _canonical_json(desired_view):
            return True

    return False


def _encode_dwr_plaincall(method: str, params: list[str] | None = None) -> bytes:
    lines = [
        "callCount=1",
        "page=/emport.shtm",
        "httpSessionId=",
        "scriptSessionId=reactorProvision0",
        "c0-scriptName=EmportDwr",
        f"c0-methodName={method}",
        "c0-id=0",
    ]
    for idx, value in enumerate(params or []):
        encoded = urllib.parse.quote(value, safe="")
        lines.append(f"c0-param{idx}=string:{encoded}")
    lines.append("batchId=0")
    return ("\n".join(lines) + "\n").encode("utf-8")


class ScadaLtsClient:
    """Minimal authenticated HTTP/DWR client for Scada-LTS provisioning."""

    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def authenticate(self) -> None:
        user_q = urllib.parse.quote(self.username, safe="")
        pass_q = urllib.parse.quote(self.password, safe="")
        url = f"{self.base_url}/api/auth/{user_q}/{pass_q}"
        with self._opener.open(url, timeout=15) as resp:
            body = resp.read().decode("utf-8").strip().lower()
        if body != "true":
            raise RuntimeError(f"Scada-LTS authentication failed: {body!r}")

    def export_config(self) -> dict[str, Any]:
        url = f"{self.base_url}/api/export/config/only-text/"
        with self._opener.open(url, timeout=30) as resp:
            raw = resp.read()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            return json.loads(archive.read("json_project.txt").decode("utf-8"))

    def _dwr_call(self, method: str, params: list[str] | None = None) -> str:
        url = f"{self.base_url}/dwr/call/plaincall/EmportDwr.{method}.dwr"
        req = urllib.request.Request(
            url,
            data=_encode_dwr_plaincall(method, params),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
        with self._opener.open(req, timeout=30) as resp:
            return resp.read().decode("utf-8")

    def import_config(
        self, payload: dict[str, Any], *, timeout_s: float = 30.0
    ) -> None:
        json_text = json.dumps(payload, indent=2)
        reply = self._dwr_call("importData", [json_text])
        if not re.search(r"importStarted\s*[:=]\s*true", reply):
            raise RuntimeError(f"Scada-LTS import did not start:\n{reply}")

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            update_reply = self._dwr_call("importUpdate")
            if re.search(r"complete\s*[:=]\s*true", update_reply):
                if re.search(r"hasMessages\s*[:=]\s*true", update_reply):
                    lowered = update_reply.lower()
                    if re.search(r"error|exception|invalid|failed|unable", lowered):
                        raise RuntimeError(
                            f"Scada-LTS import reported errors:\n{update_reply}"
                        )
                return
            if re.search(r"cancelled\s*[:=]\s*true", update_reply):
                raise RuntimeError(f"Scada-LTS import cancelled:\n{update_reply}")
            time.sleep(0.25)

        raise TimeoutError("Timed out waiting for Scada-LTS import to complete.")


    def restart_data_source(self, xid: str) -> None:
        with self._opener.open(f"{self.base_url}/api/datasource/getAll", timeout=15) as resp:
            sources = json.loads(resp.read().decode("utf-8"))
        match = next((s for s in sources if s.get("xid") == xid), None)
        if match is None:
            raise RuntimeError(f"Scada-LTS data source {xid!r} not found after import")

        ds_id = int(match["id"])
        url = f"{self.base_url}/dwr/call/plaincall/DataSourceListDwr.toggleDataSource.dwr"

        def _toggle() -> str:
            body = (
                "callCount=1\n"
                "page=/data_sources.shtm\n"
                "httpSessionId=\n"
                "scriptSessionId=reactorProvision0\n"
                "c0-scriptName=DataSourceListDwr\n"
                "c0-methodName=toggleDataSource\n"
                "c0-id=0\n"
                f"c0-param0=number:{ds_id}\n"
                "batchId=0\n"
            ).encode("utf-8")
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "text/plain; charset=utf-8"}
            )
            with self._opener.open(req, timeout=15) as resp:
                return resp.read().decode("utf-8")

        if match.get("enabled"):
            _toggle()
        reply = _toggle()
        if "enabled:true" not in reply:
            raise RuntimeError(f"Could not re-enable data source {xid!r}:\n{reply}")


def provision_scadalts(client: Any) -> dict[str, Any]:
    """Ensure Scada-LTS has the Reactor Control points and graphical view."""
    client.authenticate()
    exported = client.export_config()
    existing_sources = {
        item["xid"]: item for item in exported.get("dataSources", [])
    }
    desired = build_reactor_emport_payload(existing_sources.get(DATA_SOURCE_XID))
    if not needs_scadalts_update(exported, desired):
        return {
            "changed": False,
            "reason": "already_provisioned",
            "viewXid": VIEW_XID,
        }

    client.import_config(desired)
    client.restart_data_source(DATA_SOURCE_XID)
    return {
        "changed": True,
        "reason": "provisioned",
        "viewXid": VIEW_XID,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:6081")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="admin")
    args = parser.parse_args()

    client = ScadaLtsClient(args.url, args.username, args.password)
    result = provision_scadalts(client)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
