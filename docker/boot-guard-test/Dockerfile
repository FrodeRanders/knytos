FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
RUN apt-get update && apt-get install -y --no-install-recommends swtpm tpm2-tools python3 ca-certificates qemu-system-x86 ovmf mtools dosfstools && rm -rf /var/lib/apt/lists/*
# Test owner supplies its own process lifecycle, firmware variables and images.
CMD ["sleep", "infinity"]
