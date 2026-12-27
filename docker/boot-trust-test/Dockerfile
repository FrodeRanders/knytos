FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
RUN apt-get update && apt-get install -y --no-install-recommends swtpm tpm2-tools python3 ca-certificates && rm -rf /var/lib/apt/lists/*
ENV TPM2TOOLS_TCTI=swtpm:path=/tmp/knytos-tpm.sock
# State is disposable container storage. The test runner removes the container.
CMD ["sh", "-c", "mkdir -p -m 700 /tmp/tpm-state && exec swtpm socket --tpm2 --tpmstate dir=/tmp/tpm-state --server type=unixio,path=/tmp/knytos-tpm.sock --ctrl type=unixio,path=/tmp/knytos-tpm.sock.ctrl --flags not-need-init,startup-clear"]
