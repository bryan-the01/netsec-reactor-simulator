# Legacy GRFICSv3 Files (Archived)

FUXA is now the primary SCADA/HMI visualization in the root `docker-compose.yml`.
The original GRFICSv3 setup and Modbus visualization bridge are preserved here
for archival reference or optional comparison runs.

## Contents

| File | Original Path | Purpose |
|---|---|---|
| `docker-compose.grfics-full.yml` | `docker-compose.yml` | Original GRFICSv3 lab services (`fortiphyd/grfics-*`) and macvlan networks |
| `docker-compose.grfics-overlay.yml` | `docker-compose.grfics.yml` | Reactor bridge overlay targeting GRFICS Feed2/Purge Modbus endpoints |
| `grfics_bridge.py` | `python/grfics_bridge.py` | Flow and temperature Modbus bridge for GRFICSv3 I/O |
| `mbconfig-grfics-reactor.cfg` | `OpenPLC/mbconfig-grfics-reactor.cfg` | Disables stock GRFICS PLC Modbus master polling |
| `zeek/` | `zeek/` | Host mirror helpers for the legacy GRFICS Zeek profile |

## Running the legacy GRFICS stack (optional)

From the repository root on a host configured for the GRFICS macvlan networks:

```bash
docker compose -f legacy/grfics/docker-compose.grfics-full.yml up -d simulation plc hmi router
docker compose -f legacy/grfics/docker-compose.grfics-overlay.yml up
```
