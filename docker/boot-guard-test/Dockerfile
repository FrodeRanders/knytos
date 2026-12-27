FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get update && apt-get install -y --no-install-recommends swtpm tpm2-tools python3 ca-certificates qemu-system-x86 ovmf mtools dosfstools && rm -rf /var/lib/apt/lists/*
# Test owner supplies its own process lifecycle, firmware variables and images.
CMD ["sleep", "infinity"]
