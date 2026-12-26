#!/usr/bin/env python3
"""Build an isolated official BEAM execution experiment from a qualified export."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OTP_PIN = "d199a49a01a2079afb6f2c5c9ae047cd4555e68d"
TARGET = "aarch64-unknown-knytos"
OTP_PRELOADS = [
    ("erts/preloaded/ebin/erts_internal.beam", "ee0c7acce5b3fa0d3a8176e2816216fb037cabba"),
    ("erts/preloaded/ebin/persistent_term.beam", "669dedcf0422f48a2e399e3db63c867526118189"),
    ("bootstrap/lib/stdlib/ebin/lists.beam", "ecf18ea8f9b5361accc859b4b7a5c83658fb32ef"),
    ("bootstrap/lib/stdlib/ebin/maps.beam", "d01a902630dc4badb5fc486c8955e8469b204b11"),
    ("bootstrap/lib/stdlib/ebin/gen.beam", "e8f85320680350b80179f24cf840a86a00028746"),
    ("bootstrap/lib/stdlib/ebin/proc_lib.beam", "bc0770fc65a1d17d24ce704a0647270f044bbf8f"),
    ("bootstrap/lib/stdlib/ebin/gen_server.beam", "af23cb38423a239e7f03dc8bde50e1e8ded73ecf"),
    ("bootstrap/lib/stdlib/ebin/supervisor.beam", "d972f9a39bc14604840c08b36207b42e966db2f7"),
    ("bootstrap/lib/stdlib/ebin/sys.beam", "bad2c156cba7300dee47b76468d869193b2e2742"),
    ("bootstrap/lib/kernel/ebin/logger.beam", "7a2ba6ecd6404b0478153901fcd3b0ef16d329db"),
    ("bootstrap/lib/kernel/ebin/logger_config.beam", "13d95c41812cdb5489d6a342e8d6f0dae48c7749"),
]

BOOT_TOOLS = [
    ("lib/sasl/src/systools_make.erl", "6853dd0dbb745d9da9d5febfa2c259203815f04b"),
    ("lib/sasl/src/systools_lib.erl", "10c369a0fe70073b138712ab2afd2c555cb1054e"),
    ("lib/sasl/src/systools.hrl", "3b920edbe35e1293747f6bd14287d31ff1beaf14"),
]

# Inputs read by OTP's unicode_util generator, verified before execution.
UNICODE_INPUTS = [
    ("gen_unicode_mod.escript", "278c63e4109058df001bcc540b629123f4ced75f"),
    ("UnicodeData.txt", "fca68e3e154e62e49727ecf69f1df442582bfa96"),
    ("SpecialCasing.txt", "1013344a6f203ff4dc05e9769ff8e9545f8435a8"),
    ("CaseFolding.txt", "a0b0f07fd64598e698fc7da3e55ca72077dd6071"),
    ("CompositionExclusions.txt", "e2403892a92f1ec091dcab69d9f6fbc95af92043"),
    ("emoji-data.txt", "450252c4df3fc9477f6df6635f7b4aaf61db5a0f"),
    ("GraphemeBreakProperty.txt", "19b13571f347af21a499eeb5ac0f27fc4602dacd"),
    ("PropList.txt", "e64b4224d7271c8463b4c5f80fd6e9dbb5865fbb"),
    ("IndicSyllabicCategory.txt", "43287cca65e978e4ca04a49faa7032dde3ddf250"),
    ("EastAsianWidth.txt", "3e46eb65df2e27fc48a516a5f62bafba9c8533f1"),
]


def load_segments(path):
    """Identity of every loaded byte, address, extent and permission."""
    data = path.read_bytes()
    header = struct.unpack_from("<16sHHIQQQIHHHHHH",data)
    assert header[0][:6] == b"\x7fELF\x02\x01" and header[2] == 183
    result = []
    for i in range(header[10]):
        ph = struct.unpack_from("<IIQQQQQQ",data,header[5]+i*header[9])
        if ph[0] == 1:
            assert ph[2]+ph[5] <= len(data)
            result.append((ph[1:],data[ph[2]:ph[2]+ph[5]]))
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_boot_input(tree, name, expected):
    payload = (tree / name).read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
    if actual != expected:
        raise ValueError("boot input differs from pinned OTP Git blob: " + name)
    return dict(git_blob=actual, sha256=hashlib.sha256(payload).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform-build", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--erlc", default="erlc")
    parser.add_argument("--workload", choices=("boot", "messages", "otp", "restart", "application", "init", "logger", "code", "io", "file", "kernel", "release", "service"), default="boot")
    parser.add_argument("--application-dir", type=Path,
                        help="captured precompiled ebin input for --workload service")
    parser.add_argument("--dependency-dir", type=Path, action="append", default=[],
                        help="repeat for each dependency ebin directory; service only, at most 8 applications total")
    parser.add_argument("--boot-timeout-ms", type=int, default=5000,
                        help="finite service boot watchdog, 1..60000 ms")
    parser.add_argument("--normal-schedulers", type=int, choices=(1,2), default=1,
                        help="experimental fixed normal scheduler count; 2 requires service")
    parser.add_argument("--rpc-client-node-probe", action="store_true",
                        help="require client cancellation while the node's hold server retains its reply")
    parser.add_argument("--rpc-node-probe", action="store_true",
                        help="shut down the OTP RPC client and its hold server together")
    parser.add_argument("--rpc-stop-probe", action="store_true",
                        help="cancel a held native service call during signed OTP replacement")
    parser.add_argument("--overlap-stop-probe", action="store_true",
                        help="hold application shutdown for a node request during replacement")
    parser.add_argument("--stalled-stop-probe", action="store_true",
                        help="block prep_stop until forced retirement of a two-scheduler service")
    parser.add_argument("--partial-boot-probe", action="store_true",
                        help="replace a two-scheduler service while its start callback is held")
    parser.add_argument("--busy-join-probe", action="store_true",
                        help="join two busy scheduler lanes and cancel a retained pollset timer")
    parser.add_argument("--join-probe", action="store_true",
                        help="two-scheduler stop_service: join workers and acknowledge retirement")
    parser.add_argument("--stop-probe", action="store_true",
                        help="service only: test OTP stop before forced native retirement")
    parser.add_argument("--clock-diagnostics", action="store_true",
                        help="service only: append measured refresh-query duration to clock records")
    parser.add_argument("--wait-diagnostics", action="store_true",
                        help="with --clock-diagnostics: sample short native event waits")
    parser.add_argument("--boot-image-control", choices=("missing","malformed"),
                        help="test-only service boot-file rejection control")
    args = parser.parse_args()
    if (args.workload == "service") != (args.application_dir is not None):
        parser.error("--application-dir is required only with --workload service")
    if args.dependency_dir and args.workload != "service":
        parser.error("--dependency-dir requires --workload service")
    if args.normal_schedulers == 2 and args.workload != "service":
        parser.error("two normal schedulers require --workload service")
    variants = (args.busy_join_probe, args.partial_boot_probe, args.stalled_stop_probe,
                args.overlap_stop_probe, args.rpc_stop_probe, args.rpc_node_probe, args.rpc_client_node_probe)
    if any(variants):
        if args.join_probe or sum(variants) != 1:
            parser.error("select exactly one shutdown fixture")
        args.join_probe = True
        args.rpc_node_probe |= args.rpc_client_node_probe
        args.rpc_stop_probe |= args.rpc_node_probe
    if args.join_probe:
        if args.normal_schedulers != 2 or args.stop_probe:
            parser.error("--join-probe requires two schedulers and replaces --stop-probe")
        args.stop_probe = True
    if args.stop_probe and (args.workload != "service" or args.boot_image_control):
        parser.error("--stop-probe requires a normal packaged service")
    if args.clock_diagnostics and args.workload != "service":
        parser.error("--clock-diagnostics requires --workload service")
    if args.wait_diagnostics and not args.clock_diagnostics:
        parser.error("--wait-diagnostics requires --clock-diagnostics")
    if args.boot_image_control and args.workload != "service":
        parser.error("--boot-image-control requires --workload service")
    if not 1 <= args.boot_timeout_ms <= 60000:
        parser.error("--boot-timeout-ms must be 1..60000")
    otp_workload = args.workload in ("otp", "restart", "application", "init", "logger", "code", "io", "file", "kernel", "release", "service")
    process_exit = args.workload in ("restart", "application", "init", "logger", "code", "io", "file", "kernel", "release", "service")
    base = args.platform_build.resolve()
    out = args.output.resolve()
    record = json.loads((base / "result.json").read_text())
    if record["otp_revision"] != OTP_PIN or record["configure_status"]:
        parser.error("requires the configured pinned OTP 29.1.2 export")
    platform = record["native_platform"]
    dependencies = platform["native_math_bifs"]["dependencies_sha256"]
    for name, expected in dependencies.items():
        if digest(Path(name)) != expected:
            parser.error("changed qualified dependency: " + name)
    for name, expected in record["sdk_sha256"].items():
        if digest(base / "sdk" / name) != expected:
            parser.error("changed native SDK input: " + name)
    for name, expected in platform["staged_outputs_sha256"].items():
        if digest(base / "otp" / name) != expected:
            parser.error("changed configured source: " + name)
    out.mkdir(parents=True, exist_ok=False)
    commands = {}

    def run(label, command, *, cwd=ROOT, timeout=None):
        command = [str(x) for x in command]
        commands[label] = command
        (out / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (out / (label + ".txt")).open("w") as log:
            subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout)

    package = None
    package_files = {}
    boot_image = None
    boot_tools = {}
    if args.workload == "service":
        from package_ebin import capture_bundle
        try:
            app_name, package_files = capture_bundle(args.application_dir, args.dependency_dir)
        except (ValueError,OSError) as error:
            parser.error(str(error))
        if args.join_probe:
            # The terminal barrier only covers this driverless application.
            # A matching name alone cannot establish that resource inventory.
            fixture_name = "busy_stop_service" if args.busy_join_probe else "stop_service"
            if args.partial_boot_probe:
                fixture_name = "partial_stop_service"
            elif args.stalled_stop_probe:
                fixture_name = "stalled_stop_service"
            fixture = ROOT / "ports/erts/tests" / (fixture_name + ".erl")
            expected = out / "join-fixture"
            expected.mkdir()
            run("join-fixture-compile", [args.erlc, "+deterministic", "+no_debug_info",
                "+no_line_info", *(["-DOVERLAP_STOP"] if args.overlap_stop_probe else []), "-o", expected, fixture])
            if package_files != {fixture_name: {
                    fixture_name + ".app": fixture.with_suffix(".app").read_bytes(),
                    fixture_name + ".beam": (expected / (fixture_name + ".beam")).read_bytes()}}:
                parser.error("join probe requires the exact standalone " + fixture_name + " fixture")
        snapshot = out / "application-inputs"
        snapshot.mkdir()
        for app, files in package_files.items():
            (snapshot / app).mkdir()
            for name,data in files.items():
                (snapshot / app / name).write_bytes(data)
        helper = ROOT / "ports/erts/knytos_package.erl"
        for name, expected in BOOT_TOOLS:
            boot_tools[name] = check_boot_input(base / "otp", name, expected)
        run("application-validator-build", [args.erlc,"+deterministic","-I",base / "otp/lib/sasl/src",
            "-o",out,helper,*[base / "otp" / name for name,_ in BOOT_TOOLS if name.endswith(".erl")]])
        erl = Path(shutil.which("erl")).resolve()
        run("application-validator", [erl,"+S1","+SDcpu1","+SDio1","-noshell","-pa",out,
            "-s","knytos_package","validate","-extra",snapshot / app_name,
            base / "otp/lib/kernel/src/kernel.app.src",base / "otp/lib/stdlib/src/stdlib.app.src",
            out / "application.json",
            *[snapshot / name for name in sorted(package_files) if name != app_name]], timeout=30)
        package = json.loads((out / "application.json").read_text())
        if package["application"] != app_name:
            raise ValueError("application validator name mismatch")
        for app in package["applications"]:
            app["files"] = {name:{"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
                            for name,data in package_files[app["application"]].items()}
        package["validator_erl"] = {"path":str(erl),"sha256":digest(erl)}
        package["boot_timeout_ms"] = args.boot_timeout_ms

    runtime_archive = None
    runtime_control = None
    if args.workload in ("kernel", "release", "service"):
        # Keep the qualified platform export immutable. Refresh only the C
        # runtime archive through its normal builder and require the public
        # header and C bridge to remain byte-identical to the captured SDK.
        control = out / "runtime-control.elf"
        run("runtime-control", ["python3", ROOT / "ports/libc/build.py",
            ROOT / "ports/libc/tests/empty.c", "--service-worker",
            "--picolibc-source", ROOT / ".dependencies/picolibc", "--output", control])
        runtime_control = json.loads(control.with_suffix(".build.json").read_text())
        if runtime_control["profile"] != "aarch64-static-c11-service-worker-no-tls":
            raise ValueError("requires the service-worker C runtime")
        if digest(ROOT / "ports/libc/include/knytos.h") != digest(base / "sdk/include/knytos.h"):
            raise ValueError("refreshed C runtime changed the qualified public ABI header")
        if digest(control.with_suffix(".build") / "bridge.o") != digest(base / "sdk/bridge.o"):
            raise ValueError("refreshed C runtime changed the qualified C bridge")
        runtime_archive = out / "libknytos_cabi.a"
        shutil.copyfile(ROOT / "target/aarch64-unknown-none/release/libknytos_cabi.a", runtime_archive)

    # Never patch or rebuild the earlier qualified export in place.
    tree = out / "otp"
    if sys.platform == "darwin":
        run("copy", ["cp", "-cR", base / "otp", tree])
    else:
        shutil.copytree(base / "otp", tree)
    source_inputs = {str(p.relative_to(tree)): digest(p) for p in sorted(tree.rglob("*"))
                     if p.is_file() and p.suffix in (".c", ".h", ".mk", ".in")}
    patch = ROOT / "ports/erts/otp-29.1.2-boot-probe.patch"
    run("patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", patch], cwd=tree)
    if args.workload == "service":
        run("system-processes-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-system-processes.patch"], cwd=tree)
        raw = (tree / "erts/preloaded/src/erl_init.erl").read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if actual != "1ec50d34b3ea130c55c5554df31d01ea67d00046":
            raise ValueError("erl_init differs from pinned OTP Git blob")
        run("erl-init-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-erl-init.patch"], cwd=tree)
    if args.workload == "service":
        age_ms = record["native_clock"]["archive"]["clock_sample_age_ms"]
        if age_ms < 4000:
            raise ValueError("service clock refresh requires at least 4000 ms sample age")
        shutil.copyfile(ROOT / "ports/erts/erts_clock_reactor.h",
                        tree / "erts/emulator/sys/knytos/erts_clock_reactor.h")
        run("clock-reactor-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-clock-reactor.patch"], cwd=tree)
    if args.workload == "service":
        if args.stop_probe:
            run("stop-reactor-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
                ROOT / "ports/erts/otp-29.1.2-stop-reactor.patch"], cwd=tree)
        run("dictionary-gc-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-dictionary-gc.patch"], cwd=tree)
    exit_patch = ROOT / "ports/erts/otp-29.1.2-process-exit-probe.patch"
    if process_exit:
        run("exit-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", exit_patch], cwd=tree)
    io_patch = ROOT / "ports/erts/otp-29.1.2-log-io-probe.patch"
    io_source_blobs = {}
    if args.workload in ("io", "kernel", "release", "service"):
        for path, expected in (
                ("lib/kernel/src/standard_error.erl", "2a0f2df1aa84d727ec6e405d4e42b0611118d719"),
                ("lib/kernel/include/logger.hrl", "e4e421176d2c5d0228eac2dcd6b86bf5824233a6")):
            raw = (tree / path).read_bytes()
            actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            if actual != expected:
                raise ValueError("I/O source differs from pinned Git blob: " + path)
            io_source_blobs[path] = actual
        run("io-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", io_patch], cwd=tree)
        run("native-logger-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-native-logger.patch"], cwd=tree)
    system_logger_patch = ROOT / "ports/erts/otp-29.1.2-system-logger-probe.patch"
    if args.workload in ("kernel", "release", "service"):
        run("system-logger-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", system_logger_patch], cwd=tree)
    if args.normal_schedulers == 2:
        run("two-schedulers-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-two-schedulers.patch"], cwd=tree)
    if args.join_probe:
        run("join-workers-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
            ROOT / "ports/erts/otp-29.1.2-join-workers.patch"], cwd=tree)
    emu = tree / "erts/emulator"
    makefile = out / "boot.mk"
    makefile.write_text(f"include {TARGET}/Makefile\n.PHONY: boot-list\nboot-list:\n"
                        "\t@echo $(OBJS) $(ZLIB_OBJS) $(PCRE_OBJS) $(RYU_OBJS)\n")
    make = ["make", "--no-print-directory", "-f", makefile, f"ERL_TOP={tree}",
            f"TARGET={TARGET}", "TYPE=opt", "FLAVOR=emu", "V=1", "ERTS_SKIP_DEPEND=true",
            "-o", f"{TARGET}/gen_git_version.mk",
            f"YCF_EXECUTABLE_PATH={tree}/erts/lib_src/yielding_c_fun/bin/yielding_c_fun.bin"]
    run("objects", [*make, "boot-list"], cwd=emu)
    objects = []
    for name in (out / "objects.txt").read_text().split():
        p = Path(name)
        if p.stem.startswith(("socket", "prim_socket", "prim_net")) or p.stem in (
                "erl_crash_dump", "prim_tty_nif"):
            continue
        p = p if p.is_absolute() else emu / p
        if p not in objects:
            objects.append(p)
    # Every selected provider is rebuilt with the same experimental selection,
    # including callers that inline the heap-factory header.
    for p in objects:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
    memory_flag = " -DSMALL_MEMORY" if otp_workload else ""
    if args.workload == "service":
        memory_flag += " -DERTS_KNYTOS_CLOCK_REACTOR"
    if args.normal_schedulers == 2:
        memory_flag += " -DERTS_KNYTOS_SMP_PROBE -I" + str(ROOT / "ports/erts")
    makefile.write_text(makefile.read_text() + "\n" + " ".join(str(p) for p in objects) +
                        ": CFLAGS += -ffunction-sections -fdata-sections -DERTS_KNYTOS_BOOT_PROBE" + memory_flag + "\n"
                        ".PHONY: boot-core\nboot-core: " + " ".join(str(p) for p in objects) + "\n")
    # Make's relative object rules require relative target names inside emu.
    makefile.write_text(makefile.read_text().replace(str(emu) + "/obj/", "obj/"))
    run("core", [*make, "-j4", "boot-core"], cwd=emu)
    sdk = base / "sdk"
    archive = out / "libbeam_boot.a"
    run("archive", [sdk / "llvm-ar", "rcs", archive, *objects])

    module_name = {"boot": "knytos_boot_probe", "messages": "knytos_message_probe",
                   "otp": "knytos_otp_probe", "restart": "knytos_restart_probe",
                   "application": "knytos_application_probe", "init": "knytos_init_probe",
                   "logger": "knytos_logger_probe", "code": "knytos_code_probe", "io": "knytos_io_probe", "file": "knytos_file_probe", "kernel": "knytos_kernel_probe", "release": "knytos_release_probe", "service": "knytos_service_boot"}[args.workload]
    module = (ROOT / "ports/erts" if args.workload == "service" else ROOT / "ports/erts/tests") / (module_name + ".erl")
    erlc = Path(shutil.which(args.erlc) or args.erlc).resolve()
    support = ([ROOT / "ports/erts/tests" / (n + ".erl")
                for n in ("knytos_otp_sup", "knytos_otp_server")] if otp_workload else [])
    if args.workload == "restart":
        support = [ROOT / "ports/erts/tests/knytos_restart_server.erl"]
    if args.workload in ("application", "init"):
        support = [ROOT / "ports/erts/tests" / (n + ".erl")
                   for n in ("knytos_application_demo", "knytos_application_counter")]
    if args.workload in ("logger", "code"):
        support = []
    if args.workload in ("io", "kernel", "release", "service"):
        support = [ROOT / "ports/erts/knytos_erts_io.erl"]
    if args.workload == "file":
        support = [ROOT / "ports/erts/knytos_erts_file.erl"]
    if args.workload in ("kernel", "release", "service"):
        support = [ROOT / "ports/erts" / (n + ".erl") for n in
                   ("knytos_erts_io", "knytos_erts_file", "knytos_erts_logger")]
    assets = []
    image_module = None
    if args.workload in ("code", "file", "kernel", "release", "service"):
        names = ("knytos_code_payload", "knytos_code_second") if args.workload == "code" else ("knytos_code_payload",)
        if args.workload == "service":
            names = ()
        if args.workload == "release":
            names += ("knytos_application_demo", "knytos_application_counter")
        assets = [ROOT / "ports/erts/tests" / (n + ".erl")
                  for n in names]
        if assets:
            run("image-payloads", [erlc, "+deterministic", "+no_debug_info", "+no_line_info",
                                   "-o", out, *assets])
        entries = []
        for asset in assets:
            data = (out / (asset.stem + ".beam")).read_bytes()
            entries.append('"/capsule/lib/knytos-1/ebin/' + asset.stem +
                           '.beam" => <<' + ','.join(str(x) for x in data) + '>>')
        image_name = "knytos_" + args.workload + "_image"
        if args.workload in ("file", "kernel", "release"):
            for name, data in (
                    ("/capsule/data.bin", bytes(range(256)) * 4),
                    ("/capsule/config/sys.config", b"%% Knytos authenticated release configuration\n[{knytos_demo,[{mode,headless}]}].\n")):
                entries.append('"' + name + '" => <<' + ','.join(str(x) for x in data) + '>>')
        if args.workload in ("release","service"):
            resources = [
                ("/capsule/lib/kernel-11.0.4/ebin/kernel.app",
                 (tree / "lib/kernel/src/kernel.app.src").read_bytes().replace(b"%VSN%", b"11.0.4")),
                ("/capsule/lib/stdlib-8.1.1/ebin/stdlib.app",
                 (tree / "lib/stdlib/src/stdlib.app.src").read_bytes().replace(b"%VSN%", b"8.1.1")),

            ]
            if args.workload == "release":
                resources.append(("/capsule/lib/knytos-1/ebin/knytos_application_demo.app",
                    (ROOT / "ports/erts/tests/knytos_application_demo.app").read_bytes()))
            else:
                for app in package["applications"]:
                    app["image_path"] = "/capsule/lib/" + app["application"] + "-" + app["version"] + "/ebin"
                    resources += [(app["image_path"] + "/" + name,data)
                                  for name,data in package_files[app["application"]].items()]
                kernel_resource = out / "kernel.app"
                kernel_resource.write_bytes(resources[0][1])
                stdlib_resource = out / "stdlib.app"
                stdlib_resource.write_bytes(resources[1][1])
                generated_boot = out / "start.boot"
                run("boot-script", [erl,"+S1","+SDcpu1","+SDio1","-noshell","-pa",out,
                    "-s","knytos_package","make_boot","-extra",kernel_resource,stdlib_resource,
                    out / "application.json",out / "application-inputs",generated_boot], timeout=30)
                resources[0] = (resources[0][0],
                    (out / "boot-inputs/kernel-11.0.4/ebin/kernel.app").read_bytes())
                boot_bytes = generated_boot.read_bytes()
                embedded = b"\x83a\x07" if args.boot_image_control == "malformed" else boot_bytes
                boot_path = "/capsule/releases/1/start.boot"
                boot_image = dict(path=boot_path,generator="otp_systools_make",
                    release_sha256=digest(out / "start.rel"),script_sha256=digest(out / "start.script"),
                    generated_sha256=hashlib.sha256(boot_bytes).hexdigest(),
                    generated_bytes=len(boot_bytes),control=args.boot_image_control,
                    embedded_sha256=None if args.boot_image_control == "missing" else hashlib.sha256(embedded).hexdigest(),
                    embedded_bytes=0 if args.boot_image_control == "missing" else len(embedded))
                if args.boot_image_control != "missing":
                    (out / "embedded-start.boot").write_bytes(embedded)
                    resources.append((boot_path,embedded))
            for name, data in resources:
                entries.append('"' + name + '" => <<' + ','.join(str(x) for x in data) + '>>')
        image_module = out / (image_name + ".erl")
        image_module.write_text("-module(" + image_name + ").\n-export([files/0]).\nfiles() -> #{" +
                                ",\n".join(entries) + "}.\n")
        if args.workload in ("kernel", "release"):
            app = (tree / "lib/kernel/src/kernel.app.src").read_text().replace("%VSN%", "11.0.4")
            image_module.write_text(image_module.read_text().replace(
                "-export([files/0]).", "-export([files/0,kernel_spec/0]).") +
                "\nkernel_spec() ->\n" + app)
        if args.workload == "service":
            exports = "-export([application/0,applications/0,boot_file/0,boot_timeout/0]).\n"
            applications = "[" + ",".join("{" + app["application"] + "," +
                ("library" if app["callback"] is None else "{callback," + app["callback"] + "}") + "," +
                json.dumps(app["image_path"]) + "}" for app in package["applications"]) + "]"
            functions = ("application() -> " + package["application"] + ".\n"
                         "applications() -> " + applications + ".\n"
                         "boot_file() -> " + json.dumps(boot_path.removesuffix(".boot")) + ".\n"
                         "boot_timeout() -> " + str(args.boot_timeout_ms) + ".\n")
            generated = image_module.read_text().replace(
                "-export([files/0]).", "-export([files/0]).\n" + exports.rstrip())
            image_module.write_text(generated + functions)
        run("image-module", [erlc, "+deterministic", "+no_debug_info", "+no_line_info",
                             "-o", out, image_module])
    module_includes = ["-I", tree / "lib/kernel/include"] if args.workload in ("file", "kernel", "release", "service") else []
    run("module", [erlc, *module_includes, "+deterministic", "+no_debug_info", "+no_line_info", "-o", out, *support, module])
    beam = out / (module_name + ".beam")
    # Upstream's pinned erlang preload activates real BIF export stubs. Without
    # it, a loaded consumer's calls to those exports still go to error_handler.
    erlang = tree / "erts/preloaded/ebin/erlang.beam"
    data = erlang.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if blob != "f5fd07888d8a38969331f462a5a355301b600b59":
        raise ValueError("erlang preload differs from the pinned OTP Git blob")
    arrays = []
    for name, payload in (("probe_code", beam.read_bytes()), ("erlang_code", data)):
        arrays.append("static const unsigned char " + name + "[] = {\n" +
            ",\n".join(",".join(str(x) for x in payload[i:i+24])
                        for i in range(0, len(payload), 24)) + "\n};\n")
    preloads = []
    extra_entries = []
    selected_preloads = OTP_PRELOADS.copy() if otp_workload else []
    if args.workload == "service":
        selected_preloads += [
            ("erts/preloaded/ebin/zlib.beam", "f006c9dbe1786eb632be28d6aa8efaeb0483c0c3"),
            ("erts/preloaded/ebin/erl_tracer.beam", "463ccca992c3bebd241b39c2e78e15c8c3f9e4f0"),
            ("erts/preloaded/ebin/prim_buffer.beam", "7dd678233e9782a05a401795bb76f88d7286ab05"),
            ("bootstrap/lib/stdlib/ebin/erl_eval.beam", "9cbdb712bf9a8a6a1be0362e1b6241cfde12920f"),
            ("bootstrap/lib/stdlib/ebin/erl_lint.beam", "5e5213c483fd8578f06b97920554a2790da990e5"),
            ("bootstrap/lib/kernel/ebin/error_logger.beam", "654c2d0282b6364edfa353c27487669c12f262f2"),
            ("bootstrap/lib/kernel/ebin/heart.beam", "61afc28079a70bcb69145d7f159ff39dfc1c20ee"),
            ("erts/preloaded/ebin/erts_code_purger.beam", "363e1a0e78f0c0ce51845a3a740c36cfdb686617"),
            ("erts/preloaded/ebin/erts_literal_area_collector.beam", "3f056e35b03d9f4e3b720ea1acd633007834b7c2"),
            ("erts/preloaded/ebin/erts_dirty_process_signal_handler.beam", "77935cf98df63006899adc94fde65b5554962d75"),
            ("erts/preloaded/ebin/erts_trace_cleaner.beam", "fc9f5d419ce940a3dfecf7b1fd2d43bac3fa2209"),
        ]
    if args.workload == "code":
        # The direct code-server startup uses its own receive loop. Do not
        # charge this fixed-heap capsule for unrelated OTP supervisor services.
        unused = {"gen", "proc_lib", "gen_server", "supervisor", "sys"}
        selected_preloads = [(path, blob) for path, blob in selected_preloads
                             if Path(path).stem not in unused]
    if args.workload in ("io", "file"):
        selected_preloads = [(path, blob) for path, blob in selected_preloads
                             if Path(path).stem != "supervisor"]
    if process_exit:
        selected_preloads += [
            ("bootstrap/lib/stdlib/ebin/ets.beam", "ee191aeb2f8281be913217382db07ce0670b9a87"),
            ("bootstrap/lib/kernel/ebin/logger_backend.beam", "ba030c6c6f4d1a5f405787b9804ca8bc540d7897"),
        ]
    if args.workload in ("application", "init", "logger", "code", "io", "file", "kernel", "release", "service"):
        selected_preloads.append(("bootstrap/lib/stdlib/ebin/proplists.beam",
                                  "d83b4611fe2d3495a8eb3254dca71ac3ed678c5d"))
    if args.workload in ("logger", "kernel", "release", "service"):
        selected_preloads += [
            ("bootstrap/lib/kernel/ebin/logger_server.beam", "8ba1b3a5023d9b13a81d99e7172dd57c3aa6e399"),
            ("bootstrap/lib/kernel/ebin/logger_simple_h.beam", "212ceb94bcd8f2a990c5b7ad90dac7bcac23267e"),
            ("bootstrap/lib/kernel/ebin/logger_proxy.beam", "60ec2b2b4fe8b2c3a1d8d4561bac42d45453267a"),
            ("bootstrap/lib/kernel/ebin/logger_olp.beam", "f83d35d5f1bed0c0c61b8c0dc033f219990cc80a"),
            ("bootstrap/lib/kernel/ebin/logger_filters.beam", "7013776cd9c6629fc227e4864ca58232f73ce9f1"),
            ("bootstrap/lib/kernel/ebin/logger_formatter.beam", "9d12a77d47d43b46f12a525587d64b122f39a473"),
            ("bootstrap/lib/kernel/ebin/code.beam", "dbda10de92727e172703c6532348670a721f6c58"),
            ("bootstrap/lib/stdlib/ebin/queue.beam", "07162dffc755e48f8e88613cb1ef7a1b72c167ce"),
        ]
    if args.workload in ("io", "kernel", "release", "service"):
        selected_preloads += [
            ("bootstrap/lib/kernel/ebin/group.beam", "59d0cadede0521aaf6b0c22963888f9364f8ac12"),
            ("bootstrap/lib/stdlib/ebin/supervisor_bridge.beam", "d35ade5c8489a9bdd528dc4560e3c272ff562239"),
            ("bootstrap/lib/stdlib/ebin/io.beam", "99ca45ab593a1c4502be19f80eddfdf9771f1920"),
            ("bootstrap/lib/stdlib/ebin/io_lib.beam", "2a6cf0463f3f66f137ef2cd905d74d9c241d4bfd"),
            ("bootstrap/lib/stdlib/ebin/io_lib_format.beam", "8b62c33522869a9e209bebdd24424a7d25c0b096"),
            ("bootstrap/lib/stdlib/ebin/unicode.beam", "948c2986443c0cf82298bb576be60ed02500750e"),
        ]
    if args.workload in ("kernel", "release", "service"):
        selected_preloads += [
            ("bootstrap/lib/kernel/ebin/kernel_config.beam", "34b38db8f5105d88ab1b4aa5fc4f69b906012b6c"),
            ("bootstrap/lib/kernel/ebin/kernel_refc.beam", "15ab9a5699171fe840c25d5474f673ac51c8d938"),
            ("bootstrap/lib/kernel/ebin/logger_sup.beam", "58168c1f527b355be885d32cb3a3197a9bf05042"),
            ("bootstrap/lib/kernel/ebin/logger_handler_watcher.beam", "a699182cf6d0629f62d8720c972696f9d8f44ac7"),
            ("bootstrap/lib/kernel/ebin/erl_signal_handler.beam", "eb11f5acf76ff3962396bfd00e8e7694d9aebc15"),
            ("bootstrap/lib/stdlib/ebin/gen_event.beam", "40302819f22f05f7a8ef5c6c9bb7595e41d0b751"),
            ("bootstrap/lib/stdlib/ebin/beam_lib.beam", "b01ed755724687fd4036b6fcc54e7e394617839b"),
            ("bootstrap/lib/stdlib/ebin/gb_sets.beam", "8ba825f777c33ee930f4edc7b0557c541ee701ef"),
            ("bootstrap/lib/stdlib/ebin/gb_trees.beam", "85a5a82411504634033cb80183a94e1313fd6780"),
            ("bootstrap/lib/stdlib/ebin/erl_features.beam", "16e585fd3f4933d90480908aa699c260e389cc80"),
        ]
        selected_preloads = list(dict.fromkeys((path,blob) for path,blob in selected_preloads
                                                if Path(path).stem != "group"))
    if args.workload in ("release","service"):
        selected_preloads += [
            ("bootstrap/lib/kernel/ebin/error_handler.beam", "65483124463cb918f358c5dc63e99089917f1022"),
            ("bootstrap/lib/stdlib/ebin/erl_posix_msg.beam", "19e7b4e2c75b65a9d70f308c299082c1747375e5"),
            ("bootstrap/lib/stdlib/ebin/epp.beam", "2ceca7739d925cd9552209ebf9a7bcb19c91137a"),
            ("bootstrap/lib/stdlib/ebin/erl_anno.beam", "c47c3250cb3cb9d595f830fbc7ec3ae38d2e6f7f"),
            ("bootstrap/lib/stdlib/ebin/erl_scan.beam", "fd370d146db4ffe98fafce5bbb669ca9eb726c0a"),
            ("bootstrap/lib/stdlib/ebin/erl_parse.beam", "2ad9eb497a4c5a4364137fe5cff4a7c8ac73c913"),
        ]
    if args.workload == "service":
        # proc_lib crash reports use erl_error to render exceptions and
        # io_lib_pretty to render terms, including before application readiness.
        selected_preloads += [
            ("bootstrap/lib/stdlib/ebin/erl_error.beam", "5082e749f22db960034751d80db0bcab27c5cb74"),
            ("bootstrap/lib/stdlib/ebin/erl_internal.beam", "907ba23b6b7291578444d40b3ff32a49b7d1bed9"),
            ("bootstrap/lib/stdlib/ebin/io_lib_pretty.beam", "fc7f79ec9b43907a513c6fdb5a342ec55a7fb50d"),
            ("bootstrap/lib/stdlib/ebin/string.beam", "9e454f44c9e8d60fd4c8fde1a38eeb7ee77ffb11"),
        ]
        # proc_lib measures Unicode graphemes even with unlimited chars_limit.
        # Generate the real OTP tables, then restrict exports so erlc can
        # discard unused data. The complete module exceeds the image budget.
        unicode_patch = ROOT / "ports/erts/otp-29.1.2-unicode-format.patch"
        stdlib = tree / "lib/stdlib"
        for filename, expected in UNICODE_INPUTS:
            name = "lib/stdlib/uc_spec/" + filename
            boot_tools[name] = check_boot_input(tree, name, expected)
        escript = Path(shutil.which("escript")).resolve()
        run("unicode-generate", [escript, stdlib / "uc_spec/gen_unicode_mod.escript"],
            cwd=stdlib / "src", timeout=60)
        run("unicode-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", unicode_patch], cwd=tree)
        unicode_src = stdlib / "src/unicode_util.erl"
        run("unicode-compile", [erlc, "+deterministic", "+no_debug_info", "+no_line_info",
                                "-o", out, unicode_src])
        unicode_beam = out / "unicode_util.beam"
        preloads.append(dict(module="unicode_util", path=str(unicode_beam),
                             source=str(unicode_src.relative_to(tree)),
                             source_sha256=digest(unicode_src), sha256=digest(unicode_beam)))
    for path, expected in selected_preloads:
        payload = (tree / path).read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
        if actual != expected:
            raise ValueError("OTP preload differs from the pinned Git blob: " + path)
        preloads.append(dict(module=Path(path).stem, path=path, git_blob=actual,
                             sha256=digest(tree / path)))
    if args.workload in ("code", "file", "kernel", "release", "service"):
        selected = [
            ("bootstrap/lib/kernel/ebin/code.beam", "dbda10de92727e172703c6532348670a721f6c58"),
            ("bootstrap/lib/kernel/ebin/code_server.beam", "27371b6c0f55dc687e568443ec7b85334813b2f9"),
            ("bootstrap/lib/stdlib/ebin/filename.beam", "16f672953d9d276f1880604862e81d1d2dc20d23"),
            ("bootstrap/lib/kernel/ebin/os.beam", "9e985f12f82dc6f40365aa8d781f2a64bc159647"),
            ("bootstrap/lib/stdlib/ebin/binary.beam", "ed21bb8791d18c6c44832fb9033bc4113bc20698"),
        ]
        if args.workload == "file":
            selected = [(path, blob) for path, blob in selected
                        if Path(path).stem not in ("code", "code_server")]
            selected += [
                ("bootstrap/lib/stdlib/ebin/io.beam", "99ca45ab593a1c4502be19f80eddfdf9771f1920"),
                ("bootstrap/lib/stdlib/ebin/io_lib.beam", "2a6cf0463f3f66f137ef2cd905d74d9c241d4bfd"),
                ("bootstrap/lib/stdlib/ebin/unicode.beam", "948c2986443c0cf82298bb576be60ed02500750e"),
            ]
        for path, expected in selected:
            payload = (tree / path).read_bytes()
            actual = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
            if actual != expected:
                raise ValueError("code-server preload differs from pinned Git blob: " + path)
            preloads.append(dict(module=Path(path).stem, path=path, git_blob=actual,
                                 sha256=digest(tree / path)))
        preloads.append(dict(module=image_name, path=str(out / (image_name + ".beam")),
                             source=str(image_module), source_sha256=digest(image_module),
                             sha256=digest(out / (image_name + ".beam"))))
    application_patch = ROOT / "ports/erts/otp-29.1.2-application-probe.patch"
    application_sources = [
        ("lib/kernel/src/application.erl", "ccef5f79830f39e2b3b5b59479ff2839e838cb5e"),
        ("lib/kernel/src/application_controller.erl", "108d7c0d8e14ee191546a77bea0738482b5149ba"),
        ("lib/kernel/src/application_master.erl", "b8c0cf7fe81e9e55e1503291960f17058c301879"),
        ("lib/kernel/src/application_master.hrl", "7eb1bc781e52c26ece9352bf47b21fe104a03a1a"),
        ("lib/kernel/include/logger.hrl", "e4e421176d2c5d0228eac2dcd6b86bf5824233a6"),
    ]
    application_inputs = {}
    init_patch = ROOT / "ports/erts/otp-29.1.2-init-probe.patch"
    if args.workload in ("init", "code", "file", "kernel", "release", "service"):
        application_sources.append(("erts/preloaded/src/init.erl", "d09a1ed23bf1da13c76180230ef357d0a14e90ba"))
    loader_patch = ROOT / "ports/erts/otp-29.1.2-embedded-loader-probe.patch"
    file_patch = ROOT / "ports/erts/otp-29.1.2-file-image-probe.patch"
    if args.workload in ("code", "file", "kernel", "release", "service"):
        application_sources = [
            ("erts/preloaded/src/init.erl", "d09a1ed23bf1da13c76180230ef357d0a14e90ba"),
            ("erts/preloaded/src/erl_prim_loader.erl", "0c472fa9e30cccc74d9ca448d0355d1059389462"),
            ("lib/kernel/src/inet_boot.hrl", "c2eb9110abcdcd40c84876fec68800ca411e7ad7"),
            ("lib/kernel/include/file.hrl", "f2c2bbed8398b378204e3816c8e96399b315af7a"),
        ]
    if args.workload in ("file", "kernel", "release", "service"):
        application_sources += [
            ("lib/kernel/src/file.erl", "bac83444cf5974b3f9a14057f5b4f4ec8c792001"),
            ("lib/kernel/src/file_server.erl", "d11bdd6ef68b910cd1f51ad46125313fd72a9df6"),
            ("lib/kernel/src/file_io_server.erl", "956fcd7d60bb95d9e47cecdccc08cc84434458eb"),
            ("lib/kernel/src/file_int.hrl", "93600d2d9ab2c87418a67c97d2ae6e0292fce9e3"),
            ("lib/kernel/include/logger.hrl", "e4e421176d2c5d0228eac2dcd6b86bf5824233a6"),
        ]
    if args.workload == "io":
        application_sources = [
            ("lib/kernel/src/standard_error.erl", "2a0f2df1aa84d727ec6e405d4e42b0611118d719"),
            ("lib/kernel/include/logger.hrl", "e4e421176d2c5d0228eac2dcd6b86bf5824233a6"),
        ]
    kernel_patch = ROOT / "ports/erts/otp-29.1.2-kernel-probe.patch"
    if args.workload in ("kernel", "release", "service"):
        application_sources += [
            ("lib/kernel/src/application.erl", "ccef5f79830f39e2b3b5b59479ff2839e838cb5e"),
            ("lib/kernel/src/application_controller.erl", "108d7c0d8e14ee191546a77bea0738482b5149ba"),
            ("lib/kernel/src/application_master.erl", "b8c0cf7fe81e9e55e1503291960f17058c301879"),
            ("lib/kernel/src/application_master.hrl", "7eb1bc781e52c26ece9352bf47b21fe104a03a1a"),
            ("lib/kernel/src/kernel.erl", "09281afbf76067aaa18646baa4c17877e678ebb3"),
            ("lib/kernel/src/kernel.app.src", "54d288387fbc6377c12749dffe308f74bdcfd408"),
            ("lib/kernel/vsn.mk", "5bd2992a27a64aa39fb7c5ee9de8f2c92589e88e"),
            ("lib/kernel/src/standard_error.erl", "2a0f2df1aa84d727ec6e405d4e42b0611118d719"),
        ]
    if args.workload in ("release","service"):
        application_sources += [
            ("lib/stdlib/src/stdlib.app.src", "27cbb5e0fa7ab23fc2fd7ea275be87f004c9139f"),
            ("lib/stdlib/vsn.mk", "dccad75e2a0e1464045ad6828d7783d07c25a674"),
        ]
    if args.workload in ("application", "init", "code", "io", "file", "kernel", "release", "service"):
        if args.workload == "service":
            # Its consumed base was checked before the service patch above.
            application_inputs["erts/preloaded/src/erl_init.erl"] = "1ec50d34b3ea130c55c5554df31d01ea67d00046"
        for path, expected in application_sources:
            raw = (tree / path).read_bytes()
            actual = (io_source_blobs[path] if path in io_source_blobs else
                      hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest())
            if actual != expected:
                raise ValueError("application source differs from pinned Git blob: " + path)
            application_inputs[path] = actual
        if args.workload == "application":
            run("application-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", application_patch], cwd=tree)
        elif args.workload in ("init", "code", "file", "kernel", "release", "service"):
            run("init-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", init_patch], cwd=tree)
        if args.workload == "service":
            run("image-boot-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
                ROOT / "ports/erts/otp-29.1.2-image-boot.patch"], cwd=tree)
            if args.stop_probe:
                run("stop-init-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
                    ROOT / "ports/erts/otp-29.1.2-stop-init.patch"], cwd=tree)
            if args.join_probe:
                run("join-init-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
                    ROOT / "ports/erts/otp-29.1.2-join-init.patch"], cwd=tree)
            run("release-startup-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i",
                ROOT / "ports/erts/otp-29.1.2-release-startup.patch"], cwd=tree)
        if args.workload in ("code", "file", "kernel", "release", "service"):
            run("loader-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", loader_patch], cwd=tree)
        if args.workload in ("file", "kernel", "release", "service"):
            run("file-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", file_patch], cwd=tree)
        if args.workload in ("kernel", "release", "service"):
            run("kernel-patch", ["patch", "--batch", "--fuzz=0", "-p1", "-i", kernel_patch], cwd=tree)
        compiled_sources = [tree / path for path, _ in application_sources if path.endswith(".erl")]
        if args.workload == "service":
            compiled_sources.append(tree / "erts/preloaded/src/erl_init.erl")
        run("application-modules", [erlc, "+deterministic", "+no_debug_info", "+no_line_info",
                                   "-I", tree / "lib/kernel/src", "-I", tree / "lib/kernel/include",
                                   "-o", out, *compiled_sources])
        for path in compiled_sources:
            module_beam = out / (path.stem + ".beam")
            preloads.append(dict(module=path.stem, path=str(module_beam),
                                 source=str(path.relative_to(tree)),
                                 source_git_blob=application_inputs[str(path.relative_to(tree))],
                                 source_sha256=digest(path), sha256=digest(module_beam)))

    if args.workload in ("kernel", "release", "service"):
        preloads = list({info["module"]: info for info in preloads}.values())

    # Decode larger modules while the heap has its largest free spans. Their
    # imports retain real export entries and are resolved before process entry.
    preloads.sort(key=lambda info: (tree / info["path"]).stat().st_size, reverse=True)
    for src in support:
        preloads.append(dict(module=src.stem, path=str(out / (src.stem + ".beam")),
                             source=str(src.relative_to(ROOT)), sha256=digest(out / (src.stem + ".beam"))))
    for index, info in enumerate(preloads):
        p = tree / info["path"] if "git_blob" in info else Path(info["path"])
        payload = p.read_bytes()
        name = f"otp_code_{index}"
        arrays.append("static const unsigned char " + name + "[] = {\n" +
            ",\n".join(",".join(str(x) for x in payload[i:i+24])
                        for i in range(0, len(payload), 24)) + "\n};\n")
        extra_entries.append('{"' + info["module"] + '",sizeof(' + name + '),(unsigned char*)' + name + '},')
    (out / "boot-probe-module.h").write_text(
        '#define KNYTOS_PROBE_MODULE "' + module_name + '"\n' +
        ('#define KNYTOS_BOOT_SYSTEM_PROCESSES 1\n' if args.workload == "service" else '') +
        ('static void knytos_boot_load_note(Preload *pre);\n' if otp_workload else '') +
        '#define KNYTOS_LOAD_NOTE(p) ' + ('knytos_boot_load_note(p)' if otp_workload else '') + '\n' +
        '#define KNYTOS_EXTRA_PRELOADS ' + ' '.join(extra_entries) + '\n' + "".join(arrays))
    # Reuse the captured native compiler/SDK link contract, replacing only the
    # consumer, copied source includes, archive group and final output/map.
    template = json.loads((base / "math-bifs/commands.json").read_text())["consumer"]
    link = [x.replace(str(base / "otp"), str(tree)) for x in template
            if not x.startswith("-Wl,-Map=")]
    i = next(i for i, x in enumerate(link) if x.endswith("/consumer.c"))
    source = ROOT / "ports/erts/tests/boot-probe.c"
    link[i] = str(source)
    kernel_allocators = ROOT / "ports/erts/erts_alloc_bootstrap.c"
    kernel_sys_alloc = ROOT / "ports/erts/erts_sys_alloc.c"
    if args.workload in ("kernel", "release", "service"):
        link[i:i] = ["-DERTS_KNYTOS_KERNEL_PROBE", str(kernel_allocators), str(kernel_sys_alloc)]
    link[1:1] = ["-DERTS_KNYTOS_BOOT_PROBE", "-I", str(out)]
    if args.normal_schedulers == 2:
        # Override the SDK's thread adapter through the same retained roster;
        # its existing object is not extracted once these strong definitions link.
        link[1:1] = ["-DERTS_KNYTOS_SMP_PROBE", "-I", str(ROOT / "ports/erts"),
                     str(ROOT / "ports/erts/ethr_thread.c")]
    if args.workload == "service":
        link[1:1] = ["-DERTS_KNYTOS_CLOCK_REACTOR", "-I", str(ROOT / "ports/erts"),
                     str(ROOT / "ports/erts/erts_clock_reactor.c")]
        if args.rpc_client_node_probe:
            link[1:1] = ["-DERTS_KNYTOS_RPC_CLIENT_NODE_PROBE"]
        if args.rpc_node_probe:
            link[1:1] = ["-DERTS_KNYTOS_RPC_NODE_PROBE"]
        if args.rpc_stop_probe:
            link[1:1] = ["-DERTS_KNYTOS_RPC_STOP_PROBE"]
        if args.busy_join_probe:
            link[1:1] = ["-DERTS_KNYTOS_BUSY_JOIN_PROBE"]
        if args.join_probe:
            link[1:1] = ["-DERTS_KNYTOS_JOIN_PROBE"]
        if args.stop_probe:
            link[1:1] = ["-DERTS_KNYTOS_STOP_PROBE"]
        if args.clock_diagnostics:
            link[1:1] = ["-DERTS_KNYTOS_CLOCK_DIAGNOSTICS"]
        if args.wait_diagnostics:
            # Supply the same complete event interface ahead of the immutable
            # SDK archive, adding only opt-in scalar observation hooks.
            link[1:1] = ["-DERTS_KNYTOS_WAIT_DIAGNOSTICS",
                         str(ROOT / "ports/erts/ethr_event.c"),
                         str(ROOT / "ports/erts/erts_wait_probe.c")]
    if otp_workload:
        link[1:1] = ["-DERTS_KNYTOS_OTP_PROBE", "-DSMALL_MEMORY"]
    a = link.index("-Wl,--start-group") + 1
    b = link.index("-Wl,--end-group", a)
    link[a:b] = [str(archive), *dependencies]
    kernel_linker = ROOT / "ports/erts/kernel-probe-link.x"
    if args.workload in ("kernel", "release", "service"):
        link = [arg.replace(str(sdk / "link.x"), str(kernel_linker)) for arg in link]
        link = [str(runtime_archive) if arg == str(sdk / "libknytos_cabi.a") else arg for arg in link]
    elf = out / "beam-boot.elf"
    link[link.index("-o") + 1] = str(elf)
    link += ["-Wl,-Map=" + str(out / "link-map.txt")]
    run("link", link)
    debug_elf = None
    if args.workload == "service":
        debug_elf = out / "beam-boot.debug.elf"
        elf.rename(debug_elf)
        run("link-stripped", [*link,"-Wl,--strip-all"])
        if load_segments(debug_elf) != load_segments(elf):
            raise ValueError("stripping changed loaded ELF bytes or segment layout")
    spec = importlib.util.spec_from_file_location("c_build", ROOT / "ports/libc/build.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    builder.check_elf(elf)
    inputs = [Path(__file__), patch, module, *support, *assets, source, ROOT / "ports/libc/run-tests.py"]
    if process_exit:
        inputs.append(exit_patch)
    if args.workload == "application":
        inputs.append(application_patch)
    if args.workload in ("init", "code", "file", "kernel", "release", "service"):
        inputs.append(init_patch)
    if args.workload in ("code", "file", "kernel", "release", "service"):
        inputs.append(loader_patch)
    if args.workload in ("file", "kernel", "release", "service"):
        inputs.append(file_patch)
    if args.workload in ("kernel", "release", "service"):
        inputs += [kernel_patch, kernel_linker, kernel_allocators, kernel_sys_alloc, system_logger_patch]
    if args.workload in ("io", "kernel", "release", "service"):
        inputs += [io_patch, ROOT / "ports/erts/otp-29.1.2-native-logger.patch"]
    if args.workload == "release":
        inputs.append(ROOT / "ports/erts/tests/knytos_application_demo.app")
    if args.workload == "service":
        inputs += [unicode_patch, ROOT / "ports/erts/package_ebin.py", ROOT / "ports/erts/knytos_package.erl",
                   ROOT / "ports/erts/otp-29.1.2-image-boot.patch",
                   ROOT / "ports/erts/otp-29.1.2-release-startup.patch",
                   ROOT / "ports/erts/otp-29.1.2-erl-init.patch",
                   ROOT / "ports/erts/otp-29.1.2-system-processes.patch",
                   ROOT / "ports/erts/erts_clock_reactor.c", ROOT / "ports/erts/erts_clock_reactor.h",
                   ROOT / "ports/erts/otp-29.1.2-clock-reactor.patch",
                   ROOT / "ports/erts/otp-29.1.2-dictionary-gc.patch"]
    if args.normal_schedulers == 2:
        inputs += [ROOT / "ports/erts/otp-29.1.2-two-schedulers.patch",
                   ROOT / "ports/erts/ethr_thread.c", ROOT / "ports/erts/erts_smp_probe.h"]
    if args.rpc_stop_probe:
        inputs.append(ROOT / "ports/erts/tests/rpc-stop-probe.h")
    if args.join_probe:
        inputs += [ROOT / "ports/erts/otp-29.1.2-join-workers.patch",
                   ROOT / "ports/erts/otp-29.1.2-join-init.patch",
                   ROOT / "ports/erts/tests/join-probe.h", fixture, fixture.with_suffix(".app")]
    if args.stop_probe:
        inputs += [ROOT / "ports/erts/otp-29.1.2-stop-reactor.patch",
                   ROOT / "ports/erts/otp-29.1.2-stop-init.patch"]
    if args.wait_diagnostics:
        inputs += [ROOT / "ports/erts/ethr_event.c", ROOT / "ports/erts/erts_wait_probe.c",
                   ROOT / "ports/erts/erts_wait_probe.h"]
    tools = {"clang": Path(shutil.which("clang")).resolve(),
             "llvm-ar": (sdk / "llvm-ar").resolve(), "linker": (sdk / "ld.lld").resolve(),
             "host-ycf": tree / "erts/lib_src/yielding_c_fun/bin/yielding_c_fun.bin"}
    if args.workload == "service":
        tools["escript"] = escript
    result = dict(schema="knytos.erts-boot-probe.v1", experimental=True,
                  workload=args.workload, stop_probe=args.stop_probe, join_probe=args.join_probe,
                  busy_join_probe=args.busy_join_probe, partial_boot_probe=args.partial_boot_probe,
                  stalled_stop_probe=args.stalled_stop_probe, overlap_stop_probe=args.overlap_stop_probe,
                  rpc_stop_probe=args.rpc_stop_probe, rpc_node_probe=args.rpc_node_probe,
                  rpc_client_node_probe=args.rpc_client_node_probe,
                  module_name=module_name,
                  normal_schedulers=args.normal_schedulers,
                  normal_scheduler_processors=[1,0] if args.normal_schedulers == 2 else [1],
                  small_memory=otp_workload,
                  process_exit=process_exit,
                  application_source_blobs=application_inputs,
                  embedded_application_config=args.workload == "application",
                  embedded_init_script=args.workload in ("init", "code", "file", "kernel", "release", "service"),
                  logger_service=args.workload in ("logger", "kernel", "release", "service"),
                  embedded_code_image=args.workload in ("code", "kernel", "release", "service"),
                  native_log_io=args.workload in ("io", "kernel", "release", "service"),
                  native_logger_routing=args.workload in ("kernel", "release", "service"),
                  readonly_file_image=args.workload in ("file", "kernel", "release", "service"),
                  release_application_image=args.workload in ("release","service"),
                  packaged_application=package,
                  service_boot_image=boot_image,
                  boot_tools=boot_tools,
                  diagnostic_elf=None if debug_elf is None else dict(
                      path=str(debug_elf),sha256=digest(debug_elf),bytes=debug_elf.stat().st_size,
                      load_segments_identical=True),
                  native_system_processes=args.workload == "service",
                  erl_init_entry=args.workload == "service",
                  init_is_first_process=args.workload == "service",
                  init_completion_notification=args.workload == "service",
                  clock_reactor=dict(max_age_ms=age_ms,interval_ms=age_ms/4,
                                     publication_attempts=4) if args.workload == "service" else None,
                  clock_diagnostics=args.clock_diagnostics,
                  wait_diagnostics=dict(capacity=128,max_samples=65536,max_timeout_ns=10000000)
                      if args.wait_diagnostics else None,
                  static_nifs=["zlib","erl_tracer","prim_buffer"] if args.workload == "service" else [],
                  kernel_application=args.workload in ("kernel", "release", "service"),
                  kernel_profile="minimal" if args.workload in ("kernel", "release", "service") else None,
                  native_system_logger_pid=args.workload in ("kernel", "release", "service"),
                  shared_allocators=["long_lived"] if args.workload in ("kernel", "release", "service") else [],
                  kernel_carrier_kib=16 if args.workload in ("kernel", "release", "service") else None,
                  refreshed_c_runtime=runtime_control,
                  runtime_archive_sha256=digest(runtime_archive) if runtime_archive else None,
                  code_image_assets=[dict(source=str(p.relative_to(ROOT)), source_sha256=digest(p),
                                          module=p.stem, sha256=digest(out / (p.stem + ".beam")))
                                     for p in assets],
                  extra_preloads=preloads,
                  otp_revision=OTP_PIN, baseline_result_sha256=digest(base / "result.json"),
                  baseline_sources_sha256=source_inputs, dependencies_sha256=dependencies,
                  sdk_sha256=record["sdk_sha256"], erlc_path=str(erlc), erlc_sha256=digest(erlc),
                  sdk_headers_sha256={str(p.relative_to(sdk)): digest(p) for p in sorted(sdk.rglob("*.h"))},
                  tools={name: {"path": str(p), "sha256": digest(p)} for name, p in tools.items()},
                  clang_version=subprocess.check_output(["clang", "--version"], text=True).strip(),
                  make_version=subprocess.check_output(["make", "--version"], text=True).strip(),
                  inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in inputs},
                  objects_sha256={str(p.relative_to(tree)): digest(p) for p in objects},
                  archive_sha256=digest(archive), module_sha256=digest(beam),
                  erlang_preload_sha256=digest(erlang), erlang_preload_git_blob=blob,
                  unsigned_elf_sha256=digest(elf), elf_bytes=elf.stat().st_size,
                  link_map_sha256=digest(out / "link-map.txt"),
                  beam_module_executed=False, orderly_shutdown_qualified=False)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Built experimental official BEAM image: {elf}")


if __name__ == "__main__":
    main()
