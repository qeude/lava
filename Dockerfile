# The one way Lava is built for others. tools/interface.sh must have made web/ and release/ first, except for the targets `test` and `files`.
#   docker build .                          the image
#   docker build --target files -o DIR .    the program alone
#   docker build --target test .            the checks that need no interface
# Debian 12, whose C library is old enough for a Raspberry Pi OS of 2023 and all that came since.
FROM debian:12-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c AS source
ARG BLOOD=0.0.30 BLOOD_x86_64=634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab BLOOD_aarch64=db755c912a1de54152ba1cb7bebcc0cf7266356416df4f29e650df3bae96a387
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends bash ca-certificates curl clang-19 git lld-19 libc6-dev openssl procps python3 tzdata unzip >/dev/null \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld
WORKDIR /tools
RUN m=$(uname -m); case $m in x86_64) a=x86_64 s=$BLOOD_x86_64;; aarch64) a=arm64 s=$BLOOD_aarch64;; *) echo "no Blood for $m"; exit 1;; esac \
 && curl -fsSL --retry 3 -o b.tgz "https://github.com/anomalyco/blood/releases/download/v$BLOOD/blood-$BLOOD-linux-$a.tar.gz" && echo "$s  b.tgz" | sha256sum -c && mkdir blood && tar xzf b.tgz -C blood && rm b.tgz
ENV PATH=/tools/blood:$PATH BLOOD_CPU=generic
WORKDIR /lava
COPY package.blood package.lock ./
RUN blood pkg fetch
COPY src src

FROM source AS build
ARG VERSION=dev
RUN sed -i "s/^const VERSION: str = \"dev\"/const VERSION: str = \"$VERSION\"/" src/main.blood && blood --frozen build --opt s -o build/lava && build/lava version

# Side by side: the unit tests, and a server with modules.
FROM source AS unit
COPY ref/templates ref/templates
COPY ref/automations ref/automations
RUN blood --frozen check && blood --frozen test && touch /passed
FROM build AS modules
COPY ref/modules_test.py ref/accounts_test.py ref/backup_test.py ref/replay_test.py ref/
COPY page/backup.sh page/
COPY examples examples
RUN python3 ref/modules_test.py && python3 ref/accounts_test.py && python3 ref/backup_test.py && python3 ref/replay_test.py && touch /passed
FROM build AS kit
COPY ref/kit_test.py ref/
COPY tools/module.py tools/
COPY examples examples
COPY kit kit
RUN (cd kit && blood test) && python3 ref/kit_test.py && touch /passed
FROM scratch AS test
COPY --from=unit /passed /unit
COPY --from=modules /passed /modules
COPY --from=kit /passed /kit

FROM scratch AS files
COPY --from=build /lava/build/lava /

# Python, for the backups and because most modules are written in it.
FROM debian:12-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends bash ca-certificates curl openssl python3 tzdata >/dev/null && rm -rf /var/lib/apt/lists/* \
 && useradd -u 1000 -m lava && install -d -o lava -g lava -m 700 /house
COPY --from=build /lava/build/lava /opt/lava/lava
COPY LICENSE NOTICE.md /opt/lava/
COPY web /opt/lava/web
COPY release /opt/lava/release
COPY deploy/start.sh /usr/local/bin/lava
USER lava
VOLUME /house
EXPOSE 8123
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD curl -sf -o /dev/null http://127.0.0.1:8123/manifest.json
ENTRYPOINT ["lava"]
CMD ["serve"]
