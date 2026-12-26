#!/usr/bin/env python3
"""Replay signed OTP stop ordering and reject corrupted observations."""
import argparse
import gzip
import json
from pathlib import Path
import runpy

runner = runpy.run_path(str(Path(__file__).resolve().parents[2] / "libc/run-tests.py"))


def check(text, record):
    service = record["service"]
    root = service["init"]
    launch = runner["rolling_transition"](text, "erts-boot-probe", 1)
    assert launch is not None
    assert launch["asid"] == service["asid"]
    successor = runner["rolling_transition"](text, "erts-boot-probe", 2, launch)
    assert successor == service["successor"]
    receipt = successor["previous_retirement"]
    joined = record["otp_stop"]["native_workers_joined"]
    assert receipt["forced"] is not joined and receipt["acknowledged"] is joined
    app = service["application"]
    assert app in ("stop_service", "busy_stop_service", "stalled_stop_service")
    stalled = app == "stalled_stop_service"
    if stalled:
        assert not joined
        fence = f'[supervisor] deployment retirement completed asid={launch["asid"]} '
        successor_logs = runner["domain_logs"](text.partition(fence)[2], successor["asid"])
        assert "CABI PASS case=0" in successor_logs and "[c-runtime] exit=0 " in successor_logs
        assert "remaining_blocks=0" in successor_logs
    busy = app == "busy_stop_service"
    ready = "{knytos_beam_service," + app + ",started}"
    assert text.count(ready) == 1
    tail = text.split(ready)[1]
    prior = tail.partition("[supervisor] deployment retirement completed asid=" + str(launch["asid"]) + " ")[0]
    logs = runner["domain_logs"](prior, launch["asid"])
    for failure in ("[c-runtime] abort", "[erts] terminal exit", "{knytos_beam_service_failed,"):
        assert failure not in logs
    stop = runner["verify_otp_stop"](text if busy else tail, launch, root["pid"],
                                     root["observer"], receipt if joined else None, busy=busy, stalled=stalled)
    if "rpc_stop" in record:
        assert joined and app == "stop_service"
        assert runner["verify_rpc_stop"](text, launch) == record["rpc_stop"]
        if "late_reply" in record:
            server = record["rpc_stop"]["server"]
            assert runner["verify_late_reply"](text, launch, successor, server) == record["late_reply"]
        else:
            fence = f'[supervisor] deployment retirement completed asid={launch["asid"]} '
            successor_logs = runner["domain_logs"](text.partition(fence)[2], successor["asid"])
            assert "CABI PASS case=0" in successor_logs and "[c-runtime] exit=0 " in successor_logs
            assert "remaining_blocks=0" in successor_logs
    assert stop == record["otp_stop"]
    return stop


def check_node(text, record):
    info = record["node_stop"]
    launch = runner["rolling_transition"](text, "erts-boot-probe", 1)
    assert launch == info["launch"]
    assert runner["rolling_transition"](text, "erts-boot-probe", 2) is None
    logs = runner["domain_logs"](text, launch["asid"])
    assert logs.count("BEAM first process pid=" + info["init"] + " module=init") == 1
    assert logs.count("{knytos_beam_init_root," + info["init"] + "," + info["observer"] + "}") == 1
    busy = info["application"] == "busy_stop_service"
    stalled = info["application"] == "stalled_stop_service"
    short_phase = "phase_grace_ms" in info
    overlap_grace = info["deployment_grace_ms"] if "replacement_generation" in info else None
    assert runner["verify_erts_node"](text, launch, info["init"], info["observer"],
                                      busy, stalled, short_phase, overlap_grace) == info
    if "rpc_node" in record:
        rpc = record["rpc_node"]
        assert runner["verify_rpc_node"](text, launch, rpc.get("client_first", False)) == rpc
    ordered = ["[agent] application domains drained; draining connectors",
               "[agent] child domains drained for node shutdown",
               "[shutdown] DeploymentAgent: acknowledged=1 unacknowledged=0 forced=0 lifecycle_status=2",
               "[shutdown] POWER-OFF REQUESTED via PSCI"]
    assert all(text.count(stage) == 1 for stage in ordered)
    positions = [text.index(stage) for stage in ordered]
    assert positions == sorted(positions)


def stalled_controls(text, marker, asid, scope, generation):
    controls = []
    for message in ("{stalled_stop_service,unexpected_stop}", "{knytos_beam_stop,init_drained,<0.0.0>}",
                    "BEAM stop workers joined=6", "[c-runtime] exit=0", "[c-runtime] abort",
                    "BEAM stop dispatch reason=2", marker):
        controls.append(text.replace(marker, marker + f"\n[EL0 LOG] lp=0 asid={asid} " + message, 1))
    ack = f"[supervisor] {scope} shutdown acknowledged asid={asid} generation={generation}"
    controls.extend([
        text.replace("acknowledged=false forced=true", "acknowledged=false forced=false", 1),
        text.replace(marker, marker + "\n" + ack, 1),
    ])
    return controls


def node_controls(text, record):
    check_node(text, record)
    info = record["node_stop"]
    stop = info["otp_stop"]
    stages = stop["stages"]
    controls = [text.replace(stage, "missing", 1) for stage in stages]
    ack = "[supervisor] node shutdown acknowledged"
    receipt = "[supervisor] node retirement completed"
    request = "[agent] node shutdown requested deadline_ms="
    asid = info["launch"]["asid"]
    generation = info["retirement"]["root_generation"]
    overlap = "replacement_generation" in info
    reason = 1 if overlap else 2
    dispatch = f"BEAM stop dispatch reason={reason} deadline_ms=" + str(stop["deadline_ms"])
    target = f"{receipt} asid={asid} generation={generation}"
    controls.extend([
        text.replace(dispatch, dispatch.replace(f"reason={reason}", f"reason={3-reason}"), 1),
        text.replace(dispatch, dispatch + f"\n[EL0 LOG] lp=0 asid={asid} " + dispatch, 1),
        text.replace(target, f"{receipt} asid={asid} generation={generation + 1}", 1),
        text.replace(target + " principal=", target + " principal=0x1", 1),
        text.replace(request + str(info["enclosing_deadline_ms"]), request + "1", 1),
        text.replace(receipt, "[supervisor] deployment retirement completed", 1),
        text.replace(stages[-2], "swap-stage").replace(stages[-1], stages[-2]).replace("swap-stage", stages[-1]),
        text.replace("[shutdown] POWER-OFF REQUESTED via PSCI", "missing power-off", 1),
        text.replace("[shutdown] DeploymentAgent: acknowledged=1", "[shutdown] DeploymentAgent: acknowledged=0", 1),
    ])
    if "rpc_node" in record:
        rpc = record["rpc_node"]
        server = rpc["server"]["asid"]
        cancelled = ("BEAM RPC peer cancelled case=551" if rpc["cancellation"] == "peer"
                     else "BEAM RPC cancelled case=551")
        joined = "BEAM RPC worker joined"
        accepted = runner["RPC_ACCEPTED"]
        controls.extend(text.replace(marker, "missing", 1) for marker in (
            accepted, "BEAM RPC submitting case=551", "BEAM RPC cancellation requested", cancelled,
            joined, "[m4 hold] retiring sequence=1", f"{ack} asid={server} ", f"{receipt} asid={server} "))
        controls.extend([
            text.replace(accepted, accepted.replace("true", "false"), 1),
            text.replace(accepted, accepted + " " + accepted, 1),
            text.replace(cancelled, cancelled + f"\n[EL0 LOG] lp=0 asid={asid} " + cancelled, 1),
            text.replace(joined, "swap-rpc", 1).replace("BEAM stop pollset closed", joined, 1)
                .replace("swap-rpc", "BEAM stop pollset closed", 1),
            text.replace(f"{receipt} asid={server} generation=", f"{receipt} asid={server} generation=9", 1),
            text.replace(f"{ack} asid={asid} ", "missing client acknowledgement ", 1),
        ])
        if rpc.get("client_first"):
            retained = "[m4 hold] retaining reply during shutdown case=551 delay_ms=250"
            rejected = "[m4 hold] shutdown late reply rejected case=551"
            def reordered(first, second):
                # Preserve source identities, so these controls exercise order
                # independently of the wrong-source rejection below.
                lines = text.splitlines(keepends=True)
                a, = [i for i, line in enumerate(lines) if first in line]
                b, = [i for i, line in enumerate(lines) if second in line]
                lines[a], lines[b] = lines[b], lines[a]
                return "".join(lines)
            controls.extend(text.replace(marker, "missing", 1) for marker in (retained, rejected))
            controls.extend([
                text.replace(cancelled, "BEAM RPC peer cancelled case=551", 1),
                text.replace(retained, retained.replace("250", "0"), 1),
                text.replace(rejected, rejected + f"\n[EL0 LOG] lp=0 asid={server} " + rejected, 1),
                text.replace(rejected, f"wrong source\n[EL0 LOG] lp=0 asid={server + 1} " + rejected, 1),
                reordered(cancelled, rejected),
                reordered(rejected, "[m4 hold] retiring sequence=1"),
            ])
    if overlap:
        deadlines = (stop["deadline_ms"], info["enclosing_deadline_ms"])
        prefix = "BEAM stop update reason=2 deadline_ms="
        update = prefix + str(min(deadlines))
        if "request_deadline_ms" in info:
            suffix = " request_ms=" + str(info["request_deadline_ms"])
            controls.extend([
                text.replace(update + suffix, update, 1),
                text.replace(update + suffix, update + " request_ms=" + str(max(deadlines)), 1),
                text.replace(update + suffix, update + " request_ms=" + str(min(deadlines) - 1), 1),
                text.replace(update + suffix, prefix + str(min(deadlines) - 1) + suffix, 1),
            ])
            update += suffix
        controls.extend([
            text.replace(update, "missing update", 1),
            text.replace(update, update.replace("reason=2", "reason=1"), 1),
            text.replace(update, update.replace(prefix + str(min(deadlines)), prefix + str(max(deadlines))), 1),
            text.replace(update, update + f"\n[EL0 LOG] lp=0 asid={asid} " + update, 1),
            text.replace(update, update + f"\n[EL0 LOG] lp=0 asid={asid} " + stages[1], 1),
            text + '\n[agent] launched "erts-boot-probe" generation=2 asid=19 principal=0x1\n',
        ])
    if "phase_grace_ms" in info:
        # A smaller dispatch deadline would pass the ordinary containment check.
        for delta in (-1, 1):
            changed = "BEAM stop dispatch reason=2 deadline_ms=" + str(stop["deadline_ms"] + delta)
            controls.append(text.replace(dispatch, changed, 1))
    if info["application"] == "stalled_stop_service":
        controls.extend(stalled_controls(text, stages[-1], asid, "node", generation))
        controls.append(text.replace("acknowledged=false forced=true", "acknowledged=true forced=false", 1))
    else:
        controls.extend([
            text.replace(ack, "[supervisor] deployment shutdown acknowledged", 1),
            text.replace("acknowledged=true forced=false", "acknowledged=false forced=true", 1),
            text.replace("remaining_blocks=0", "remaining_blocks=1", 1),
        ])
    return controls


def check_partial(text, record):
    partial = record["partial_stop"]
    launch = runner["rolling_transition"](text, "erts-boot-probe", 1)
    assert launch is not None
    successor = runner["rolling_transition"](text, "erts-boot-probe", 2, launch)
    assert successor is not None
    assert runner["verify_partial_stop"](text, launch, successor) == partial
    fence = f'[supervisor] deployment retirement completed asid={launch["asid"]} '
    logs = runner["domain_logs"](text.partition(fence)[2], successor["asid"])
    assert "CABI PASS case=0" in logs and "[c-runtime] exit=0 " in logs and "remaining_blocks=0" in logs
    assert "service" not in record and "otp_stop" not in record


def partial_controls(text, record):
    check_partial(text, record)
    info = record["partial_stop"]
    pid = info["init"]
    marker = "{knytos_beam_stop,partial_boot," + pid + "," + info["boot_worker"] + "}"
    controls = [
        text.replace("partial_stop_service,starting", "partial_stop_service,missing", 1),
        text.replace("BEAM stop dispatch reason=1", "BEAM stop dispatch reason=2", 1),
        text.replace("deadline_ms=" + str(info["deadline_ms"]), "deadline_ms=0", 1),
        text.replace(marker, "{knytos_beam_stop,partial_boot,<999.0.0>," + info["boot_worker"] + "}", 1),
        text.replace(marker, "{knytos_beam_stop,partial_boot," + pid + "," + pid + "}", 1),
        text.replace("terminal exit code=-2", "terminal exit code=0", 1),
        text.replace("[c-runtime] abort", "missing abort", 1),
        text.replace("Aborting user address space", "missing kernel abort", 1),
        text.replace("acknowledged=false forced=false", "acknowledged=true forced=false", 1),
        text.replace("acknowledged=false forced=false", "acknowledged=false forced=true", 1),
        text.replace("CABI PASS case=0", "missing successor", 1),
    ]
    for message in ("[erts] terminal exit code=0", "BEAM stop dispatch reason=2",
                    "{knytos_beam_service,partial_stop_service,started}",
                    "{knytos_beam_service_failed,boot_timeout}",
                    "{knytos_beam_init_complete," + pid + "," + info["boot_worker"] + "}",
                    "BEAM stop workers joined=6", "[c-runtime] exit=0", marker):
        controls.append(text.replace(marker, marker + "\n[EL0 LOG] lp=0 asid=" +
                                     str(info["asid"]) + " " + message, 1))
    return controls


def stop_controls(text, record):
    stop = check(text, record)
    stages = stop["stages"]
    joined = stop["native_workers_joined"]
    forced, acknowledged = "acknowledged=false forced=true", "acknowledged=true forced=false"
    controls = [text.replace(stage, "missing", 1) for stage in stages]
    first, second = stages[1:3] if len(stages) == 3 else stages[2:4]
    controls += [
        text.replace(first, "swap-stage").replace(second, first).replace("swap-stage", second),
        text.replace("reason=1 deadline_ms=", "reason=2 deadline_ms=", 1),
        text.replace(acknowledged, forced, 1) if joined else text.replace(forced, acknowledged, 1),
        text.replace(stages[1], stages[1] + "\n[EL0 LOG] lp=0 asid=" + str(record["service"]["asid"]) + " " + stages[1], 1),
    ]
    if "rpc_stop" in record:
        accepted = runner["RPC_ACCEPTED"]
        server = record["rpc_stop"]["server"]["asid"]
        cancelled = "BEAM RPC cancelled case=551"
        joined_rpc = "BEAM RPC worker joined"
        controls.extend(text.replace(marker, "missing", 1) for marker in (
            "BEAM RPC submitting case=551", accepted, "BEAM RPC cancellation requested",
            cancelled, joined_rpc))
        if "late_reply" in record:
            checking = "RPC successor checking case=551"
            rejected = "[m4 hold] late reply rejected case=551"
            report = "[m4 hold] reported sequence=1"
            passed = runner["RPC_SUCCESSOR_PASS"]
            controls.extend(text.replace(marker, "missing", 1) for marker in (checking, rejected, report, passed))
            before, after = text.split(passed)
            exit_record = "[c-runtime] exit=0 " + after.split("[c-runtime] exit=0 ", 1)[1].splitlines()[0]
            controls.extend([
                text.replace(rejected, rejected + f"\n[EL0 LOG] lp=0 asid={server} " + rejected, 1),
                text.replace(rejected, "swap-reply", 1).replace(report, rejected, 1).replace("swap-reply", report, 1),
                text.replace(report, "[m4 hold] reported sequence=2", 1),
                text.replace(rejected, f"wrong source\n[EL0 LOG] lp=0 asid={server + 1} " + rejected, 1),
                before + passed + after.replace("remaining_blocks=0", "remaining_blocks=1", 1),
                before + passed + after.replace("[c-runtime] exit=0 ", "[c-runtime] exit=1 ", 1),
                before + exit_record + after.replace(exit_record, passed, 1),
                text.replace(checking, checking + f"\n[EL0 LOG] lp=0 asid={server} [m4 hold] retiring sequence=1", 1),
            ])
        else:
            controls.append(text.replace("CABI PASS case=0", "missing successor", 1))
        controls.extend([
            text.replace(accepted, accepted.replace("true", "false"), 1),
            text.replace(accepted, accepted + " " + accepted, 1),
            text.replace(accepted, accepted + f"\n[EL0 LOG] lp=0 asid={server} [m4 hold] retiring sequence=1", 1),
            text.replace(accepted, accepted + f"\nAborting user address space {server}", 1),
            text.replace(accepted, accepted + f"\n[EL0 LOG] lp=0 asid={server} [m4 hold] closing endpoint", 1),
            text.replace(cancelled, "swap-rpc", 1).replace(joined_rpc, cancelled, 1)
                .replace("swap-rpc", joined_rpc, 1),
            text.replace(joined_rpc, "swap-rpc", 1).replace("BEAM stop pollset closed", joined_rpc, 1)
                .replace("swap-rpc", "BEAM stop pollset closed", 1),
        ])
    if record["service"]["application"] == "stalled_stop_service":
        asid = record["service"]["asid"]
        controls.extend(stalled_controls(text, stages[-1], asid, "deployment",
                                         record["service"]["retirement"]["root_generation"]))
        controls.append(text.replace("CABI PASS case=0", "missing successor", 1))
    if joined:
        controls.extend([
            text.replace("deployment shutdown acknowledged", "missing acknowledgement", 1),
            text.replace("remaining_blocks=0", "remaining_blocks=1", 1),
            text.replace("workers joined=6", "workers joined=5", 1),
        ])
    if record["service"]["application"] == "busy_stop_service":
        drain = next(stage for stage in stages if stage.startswith("{busy_drained,1,"))
        _, lane, pid, count, final, total = drain[1:-1].split(",")
        def changed(worker=pid, admitted=count, completed=final, checksum=total):
            body = ",".join(["busy_drained", lane, worker, admitted, completed, checksum])
            return text.replace(drain, "{" + body + "}", 1)
        controls.extend([
            changed(worker="<999.999.999>"),
            changed(completed=count, checksum=str(int(count)*32896)),
            changed(checksum=str(int(total)+1)),
            changed(admitted="16", completed="17", checksum=str(17*32896)),
            text.replace("{busy_started,2,", "{busy_started,1,", 1),
            text.replace("BEAM busy timer cancelled", "swap-timer", 1)
                .replace("BEAM stop workers joined=6", "BEAM busy timer cancelled", 1)
                .replace("swap-timer", "BEAM stop workers joined=6", 1),
        ])
    return controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    def read(name):
        path = args.capture / name
        if path.exists():
            return path.read_text()
        with gzip.open(str(path) + ".gz", "rt") as stream:
            return stream.read()

    result = json.loads(read("result.json"))
    assert result["outcome"] == "passed"
    text = read("serial.txt")
    record = result["erts_boot_probe"]
    assert record["orderly_shutdown_qualified"] is False
    if "node_stop" in record:
        node = result["node_shutdown"]
        assert node["admitted_generation"] == 1 and node["qemu_exit_status"] == 0
        event = node["qmp_event"]
        assert event["event"] == "SHUTDOWN" and event["data"]["guest"] is True
        assert event["data"]["reason"] == "guest-shutdown"
        info = record["node_stop"]
        if "replacement_generation" in info:
            assert json.loads(read("erts-service-successor-admission.txt"))["generation"] == 2
            assert read("shutdown-sign.txt").rstrip().endswith(" node_grace_ms=60000 phase_grace_ms=5000")
            assert f' shutdown_grace_ms={info["deployment_grace_ms"]} ' in read("erts-boot-probe-descriptor.txt")
        if "phase_grace_ms" in info:
            assert read("shutdown-sign.txt").rstrip().endswith(
                f' node_grace_ms=60000 phase_grace_ms={info["phase_grace_ms"]}')
            assert f' shutdown_grace_ms={info["deployment_grace_ms"]} ' in read("erts-boot-probe-descriptor.txt")
        controls = node_controls(text, record)
        verify = check_node
        forced = record["node_stop"]["retirement"]["forced"]
        disposition = ("forced" if forced else "acknowledged") + " during node shutdown"
    elif "partial_stop" in record:
        controls = partial_controls(text, record)
        verify = check_partial
        disposition = "aborted during boot without acknowledgement"
    else:
        verify = check
        controls = stop_controls(text, record)
        joined = record["otp_stop"]["native_workers_joined"]
        disposition = "acknowledged" if joined else "forced"
    for index, corrupted in enumerate(controls):
        assert corrupted != text
        try:
            verify(corrupted, record)
        except AssertionError:
            continue
        raise AssertionError(f"accepted corrupted stop control {index}")
    print(f"OTP stop order verified, {len(controls)} corruptions rejected, native retirement {disposition}")


if __name__ == "__main__":
    main()
