import copy
import sys
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPOSITORY_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import provision_scadalts as pscada


class FakeScadaLtsClient:
    def __init__(self, initial_export: dict) -> None:
        self.exported = copy.deepcopy(initial_export)
        self.authenticated = False
        self.imports: list[dict] = []
        self.restarted_sources: list[str] = []

    def authenticate(self) -> None:
        self.authenticated = True

    def export_config(self) -> dict:
        return copy.deepcopy(self.exported)

    def import_config(self, payload: dict) -> None:
        self.imports.append(copy.deepcopy(payload))
        for key in ("dataSources", "dataPoints", "graphicalViews"):
            existing = {item["xid"]: item for item in self.exported.get(key, [])}
            for item in payload.get(key, []):
                existing[item["xid"]] = copy.deepcopy(item)
            self.exported[key] = list(existing.values())

    def restart_data_source(self, xid: str) -> None:
        self.restarted_sources.append(xid)


class ScadaLtsProvisioningTests(unittest.TestCase):
    def test_emport_payload_covers_all_reactor_modbus_points(self):
        payload = pscada.build_reactor_emport_payload()
        points = {p["xid"]: p for p in payload["dataPoints"]}

        expected_holding = {
            "DP_REACTOR_T1": (1024, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_T2": (1025, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_T3": (1026, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_FLOW": (1027, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_INLET": (1028, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_VOTED_T": (1029, 0.1, "TWO_BYTE_INT_SIGNED"),
            "DP_REACTOR_PUMP_PCT": (1030, 1.0, "TWO_BYTE_INT_UNSIGNED"),
        }
        for xid, (offset, mult, dtype) in expected_holding.items():
            loc = points[xid]["pointLocator"]
            self.assertEqual(loc["range"], "HOLDING_REGISTER")
            self.assertEqual(loc["offset"], offset)
            self.assertAlmostEqual(loc["multiplier"], mult)
            self.assertEqual(loc["modbusDataType"], dtype)

        expected_coils = {
            "DP_REACTOR_COOLING_ON": 0,
            "DP_REACTOR_HIGH_ALARM": 1,
            "DP_REACTOR_VALVE_OPEN": 2,
            "DP_REACTOR_LOW_FLOW_ALARM": 3,
            "DP_REACTOR_VOTE_VALID": 4,
            "DP_REACTOR_S1_REJECTED": 5,
            "DP_REACTOR_S2_REJECTED": 6,
            "DP_REACTOR_S3_REJECTED": 7,
            "DP_236403": 40,
        }
        for xid, offset in expected_coils.items():
            loc = points[xid]["pointLocator"]
            self.assertEqual(loc["range"], "COIL_STATUS")
            self.assertEqual(loc["offset"], offset)
            self.assertEqual(loc["modbusDataType"], "BINARY")

    def test_reactor_view_binds_every_reactor_point_and_trend_chart(self):
        view = pscada.build_reactor_view()
        self.assertEqual(view["xid"], "GV_REACTOR_DEMO")
        self.assertEqual(view["name"], "Reactor Control")

        bound_xids: set[str] = set()
        chart_components = []
        analog_components = []
        for component in view["viewComponents"]:
            if "dataPointXid" in component:
                bound_xids.add(component["dataPointXid"])
            if component["type"] == "IMAGE_CHART":
                chart_components.append(component)
                bound_xids.update(
                    xid for xid in component["children"].values() if xid
                )
            if component["type"] == "ANALOG_GRAPHIC":
                analog_components.append(component)

        expected_xids = {
            spec.xid for spec in pscada.REACTOR_HOLDING_POINTS
        } | {
            spec.xid for spec in pscada.REACTOR_COIL_POINTS
        } | {
            pscada.RUN_POINT_XID
        }
        self.assertEqual(bound_xids, expected_xids)
        self.assertEqual(len(chart_components), 1)
        self.assertEqual(len(analog_components), 1)

    def test_provisioning_is_idempotent_and_preserves_existing_views(self):
        initial = {
            "dataSources": [{"xid": "DS_939670", "host": "192.168.95.2", "port": 502, "updatePeriods": 2}],
            "dataPoints": [{"xid": "DP_909767", "name": "AValve"}],
            "graphicalViews": [{"xid": "GV_910998", "name": "TenEastView1"}],
        }
        client = FakeScadaLtsClient(initial)

        first = pscada.provision_scadalts(client)
        second = pscada.provision_scadalts(client)

        self.assertTrue(client.authenticated)
        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertEqual(len(client.imports), 1)
        self.assertEqual(client.restarted_sources, ["DS_939670"])
        view_xids = {v["xid"] for v in client.exported["graphicalViews"]}
        self.assertEqual(view_xids, {"GV_910998", "GV_REACTOR_DEMO"})


if __name__ == "__main__":
    unittest.main()
