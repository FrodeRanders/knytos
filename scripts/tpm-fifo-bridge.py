#!/usr/bin/env python3
"""One host-test client of a paused QEMU locality-zero MMIO page. No I/O log."""
import socket
import sys

base = int(sys.argv[1])
if base <= 0 or base & 4095:
    raise ValueError("invalid locality page")
with socket.socket(socket.AF_UNIX) as peer:
    peer.settimeout(2)
    peer.connect("/tmp/fifo-qtest.sock")
    with peer.makefile("rwb", buffering=0) as stream:
        for line in sys.stdin:
            fields = line.split()
            if len(fields) not in (2, 3): raise ValueError("invalid MMIO request")
            command, offset = fields[0], int(fields[1])
            if command not in ("readb", "readl", "writeb") or not 0 <= offset < 4096:
                raise ValueError("unbounded MMIO request")
            if command == "readl" and (offset & 3 or offset > 4092): raise ValueError("unaligned MMIO")
            request = f"{command} {base + offset:#x}"
            if command == "writeb":
                if len(fields) != 3 or not 0 <= int(fields[2]) <= 255: raise ValueError("invalid byte")
                request += " " + fields[2]
            elif len(fields) != 2: raise ValueError("unexpected data")
            stream.write((request + "\n").encode())
            response = stream.readline(128).decode().split()
            if not response or response[0] != "OK": raise RuntimeError("qtest operation failed")
            if command == "writeb":
                if response != ["OK"]: raise RuntimeError("unexpected write result")
                print("0x0", flush=True)
            else:
                if len(response) != 2: raise RuntimeError("unexpected read result")
                print(hex(int(response[1], 0)), flush=True)
