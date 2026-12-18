# Builds the Windows installer of the desktop app from Linux, so Windows needs neither
# Rust nor Visual Studio Build Tools. cargo-xwin downloads the Windows SDK and CRT
# (accepting Microsoft's redistribution licence) and links with clang/lld.
# libayatana-appindicator3-dev: only so the Tauri CLI, which looks for it (pkg-config) when the app
# has a tray icon, does not abort; the Windows build does not use it.
# Tauri calls this cross-compilation experimental. Usage: see "App de escritorio" in README.
# trixie: its NSIS (3.10+) has Win\RestartManager.nsh, which bookworm's 3.08 lacks.
FROM rust:1-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends clang lld llvm nsis nodejs npm \
       pkg-config libayatana-appindicator3-dev \
    && rm -rf /var/lib/apt/lists/*
RUN rustup target add x86_64-pc-windows-msvc \
    && cargo install --locked cargo-xwin

ENV CARGO_TARGET_DIR=/target
WORKDIR /src
