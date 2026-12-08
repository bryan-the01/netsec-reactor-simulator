FROM frangoteam/fuxa:latest

WORKDIR /usr/src/app/FUXA/server

# Preinstall FUXA's dynamic Modbus driver plugin so OpenPLC_Reactor connects
# immediately on first boot without manual plugin installation in the UI.
RUN npm install --no-audit --no-fund modbus-serial@8.0.19
