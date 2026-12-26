#!/usr/bin/env python3
"""Build a matched pair in a disposable, configured Darwin QEMU 11.1.3 tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build = args.build.resolve()
    out = args.output.resolve()
    config = (build / "config-host.h").read_text().splitlines()
    if (platform.system() != "Darwin" or "#define CONFIG_DARWIN" not in config or
            "#undef CONFIG_PPOLL" not in config):
        parser.error("requires the Darwin g_poll configuration")
    make = (build / "config-host.mak").read_text().splitlines()
    source = Path(next(line.split("=", 1)[1] for line in make if line.startswith("SRC_PATH=")))
    loop = source / "util/main-loop.c"
    timer = source / "util/qemu-timer.c"
    header = source / "util/knytos-darwin-poll.h"
    if (digest(loop) != "70384823d9fc7f78785019be5bd521e1b18a70b5a98eb844db53c9704f39b7ea" or
            digest(timer) != "2b8436271d4638cf97927981c1ab26934488c3c819e44d6aa5b870fa0621317c" or
            (source / "VERSION").read_text().strip() != "11.1.3" or header.exists()):
        parser.error("requires unmodified QEMU 11.1.3 main-loop and timer sources")
    call = "ret = qemu_poll_ns((GPollFD *)gpollfds->data, gpollfds->len, timeout);"
    include = '#include "qemu/timer.h"'
    original = loop.read_text()
    if original.count(call) != 1 or original.count(include) != 1:
        parser.error("unexpected patch context")
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, PKG_CONFIG_LIBDIR="/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig",
               SDKROOT="/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk",
               MACOSX_DEPLOYMENT_TARGET="26.0")
    env.pop("PKG_CONFIG_PATH", None)
    options = build / "meson-info/intro-buildoptions.json"

    def compile_variant(name, backend):
        with (out / (name + ".log")).open("wb") as log:
            subprocess.run(["ninja", "qemu-system-aarch64"], cwd=build, env=env,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        binary = out / name
        shutil.copy2(build / "qemu-system-aarch64", binary)
        libraries = subprocess.check_output(["otool", "-L", binary], text=True).splitlines()[1:]
        record = dict(schema="knytos.qemu-timer-build.v1", experimental=True,
                      diagnostic=False, poll_backend=backend, qemu_sha256=digest(binary),
                      version=subprocess.check_output([binary, "--version"], text=True).strip(),
                      main_loop_sha256=digest(loop), timer_sha256=digest(timer),
                      configuration_sha256=digest(build / "config.status"),
                      options_sha256=digest(options), libraries=libraries)
        if name == "mach":
            record["darwin_poll_sha256"] = digest(header)
        (out / (name + ".json")).write_text(json.dumps(record, indent=2) + "\n")
        return record

    baseline = compile_variant("baseline", "g_poll-ms")
    with header.open("xb") as target:
        target.write(Path(__file__).with_name("darwin-poll.h").read_bytes())
    patched = original.replace(include, include + '\n#include "knytos-darwin-poll.h"')
    loop.write_text(patched.replace(call, call.replace("qemu_poll_ns", "knytos_darwin_poll_ns")))
    mach = compile_variant("mach", "darwin-mach-oneshot")
    for key in ("configuration_sha256", "options_sha256", "libraries", "version", "timer_sha256"):
        if baseline[key] != mach[key]:
            raise RuntimeError(f"unmatched QEMU builds: {key}")
    if baseline["qemu_sha256"] == mach["qemu_sha256"]:
        raise RuntimeError("timer change missing from executable")
    print("Built separate baseline and Mach main-loop binaries in", out)


if __name__ == "__main__":
    main()
