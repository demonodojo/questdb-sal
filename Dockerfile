FROM rust:1-trixie AS build

ARG SAL_REV=2e1156c8b50bf5ed2ca2f69fde51e877679b207e
ENV SAL_STD=/sal/std

RUN apt-get update \
    && apt-get install -y --no-install-recommends clang git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/demonodojo/sal.git /sal \
    && git -C /sal checkout --detach "${SAL_REV}" \
    && cargo build --locked --release --manifest-path /sal/Cargo.toml

WORKDIR /app
COPY Sal.toml ./Sal.toml
COPY Sal.lock ./Sal.lock
COPY src/ ./src/

RUN /sal/target/release/sal install \
    && mkdir -p /out \
    && /sal/target/release/sal build src/main.sal --release -o /out/questdb-sal

FROM debian:trixie-slim AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends bash coreutils socat curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system qdb \
    && useradd --system --gid qdb --home-dir /data --no-create-home qdb \
    && mkdir -p /data \
    && chown qdb:qdb /data

COPY --from=build /out/questdb-sal /usr/local/bin/questdb-sal
COPY docker/entrypoint.sh /usr/local/bin/qdb-sal-entrypoint
RUN chmod 0755 /usr/local/bin/qdb-sal-entrypoint

COPY LICENSE.txt NOTICE THIRD_PARTY_LICENSES.txt /usr/share/doc/questdb-sal/
COPY --from=build /sal/LICENSE.txt /sal/NOTICE /usr/share/doc/questdb-sal/sal/

USER qdb:qdb
EXPOSE 9000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:9000/health >/dev/null || exit 1

ENTRYPOINT ["/usr/local/bin/qdb-sal-entrypoint"]
CMD ["/data", "9000"]
