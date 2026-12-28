FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get update && apt-get install -y --no-install-recommends swtpm tpm2-tools python3 ca-certificates qemu-system-arm qemu-system-x86 && rm -rf /var/lib/apt/lists/*
# The per-case worker owns both paused QEMU and swtpm, with no guest firmware.
