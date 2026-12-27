# Build box for the Knulli A133 PPSSPP: Ubuntu 24.04 = GCC 13.3 (same as the console's
# Buildroot toolchain) and glibc 2.39 (console: 2.40).
FROM ubuntu:24.04
ARG http_proxy
ARG https_proxy
RUN sed -i 's/^Types: deb$/&\nArchitectures: amd64/' /etc/apt/sources.list.d/ubuntu.sources \
 && printf 'Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates noble-security\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' > /etc/apt/sources.list.d/arm64.sources \
 && dpkg --add-architecture arm64 \
 && apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    cmake ninja-build qemu-user patch git file python3 pkg-config ccache \
    g++ g++-13-aarch64-linux-gnu gcc-13-aarch64-linux-gnu g++-aarch64-linux-gnu binutils-aarch64-linux-gnu \
    libsdl2-dev:arm64 libsdl2-ttf-dev:arm64 libgles-dev:arm64 libegl-dev:arm64 \
 && rm -rf /var/lib/apt/lists/*
