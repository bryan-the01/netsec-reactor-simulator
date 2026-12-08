FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    autoconf \
    automake \
    bison \
    build-essential \
    ca-certificates \
    cmake \
    curl \
    flex \
    git \
    libtool \
    make \
    openssl \
    pkg-config \
    python3 \
    python3-pip \
    python3-venv \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workdir

# Clone upstream OpenPLC v3 and disable DNP3 (avoidsprivileged swapfile creation
# and long DNP3 compilation during Docker builds; Modbus TCP + Web UI remain active).
RUN git clone --depth 1 https://github.com/thiagoralves/OpenPLC_v3.git /workdir \
    && sed -i 's/install_opendnp3 "\$1"/disable_opendnp3 "\$1"/' background_installer.sh \
    && sed -i '/^[[:space:]]*python3 -m pip install pymodbus/d' background_installer.sh \
    && sed -i 's/-lasiodnp3 -lasiopal -lopendnp3 -lopenpal//g' webserver/scripts/compile_program.sh \
    && mkdir -p /docker_persistent \
    && ./install.sh docker \
    && touch /docker_persistent/mbconfig.cfg \
    && touch /docker_persistent/persistent.file \
    && mkdir -p /docker_persistent/st_files \
    && cp /workdir/webserver/openplc.db /docker_persistent/openplc.db \
    && mv /workdir/webserver/openplc.db /workdir/webserver/openplc_default.db \
    && cp /workdir/webserver/dnp3.cfg /docker_persistent/dnp3.cfg \
    && mv /workdir/webserver/dnp3.cfg /workdir/webserver/dnp3_default.cfg \
    && cp -r /workdir/webserver/st_files/. /docker_persistent/st_files/ \
    && mv /workdir/webserver/st_files /workdir/webserver/st_files_default \
    && cp /workdir/webserver/active_program /docker_persistent/active_program \
    && mv /workdir/webserver/active_program /workdir/webserver/active_program_default \
    && ln -sf /docker_persistent/mbconfig.cfg /workdir/webserver/mbconfig.cfg \
    && ln -sf /docker_persistent/persistent.file /workdir/webserver/persistent.file \
    && ln -sf /docker_persistent/openplc.db /workdir/webserver/openplc.db \
    && ln -sf /docker_persistent/dnp3.cfg /workdir/webserver/dnp3.cfg \
    && ln -sf /docker_persistent/st_files /workdir/webserver/st_files \
    && ln -sf /docker_persistent/active_program /workdir/webserver/active_program

COPY pous/programs/main.st /reactor_program/main.st
COPY docker-entrypoint.sh /usr/local/bin/openplc-entrypoint.sh
RUN chmod +x /usr/local/bin/openplc-entrypoint.sh \
    && /usr/local/bin/openplc-entrypoint.sh --precompile-only

VOLUME /docker_persistent
EXPOSE 502 8080

ENTRYPOINT ["/usr/local/bin/openplc-entrypoint.sh"]
