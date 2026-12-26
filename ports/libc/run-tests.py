#!/usr/bin/env python3
"""Execute C fixtures through ordinary signed, TLS-authorized deployments."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
GUEST_MAC = "52:54:00:12:34:56"
CASES = [("c-hello", 0), ("c-memory", 1), ("c-format", 2), ("c-clock", 3),
         ("c-startup", 4), ("c-exit", 5), ("c-error", 6), ("c-abort", 7), ("c-empty", 8),
         ("c-shutdown-without-request", 9), ("c-survivor", 0)]
HOLD_SERVICE = "m4-hold-service"
ROLLING_ARTIFACT = "c-runtime-campaign"
OTP_GRACE_MS = 2000
OVERLAP_GRACE_MS = 10000
EARLY_REPLACEMENT_GRACE_MS = 4000
SHORT_NODE_PHASE_MS = 1000


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def capture_wait_trace(output, transport, diagnostic):
    """Stop only after the workload verdict; observation grants no cleanup authority."""
    symbols = [line.split() for line in (output / "kernel.symbols").read_text().splitlines()]
    matches = [fields for fields in symbols if len(fields) == 4 and fields[3] == "DEBUG_TRACE"]
    if len(matches) != 1:
        raise RuntimeError("trace kernel lacks one DEBUG_TRACE symbol")
    address, size = (int(value, 16) for value in matches[0][:2])
    if size != 8 + 16384 * 7 * 8:
        raise RuntimeError("unexpected DEBUG_TRACE layout")
    debugger = shutil.which("lldb")
    if debugger is None:
        raise RuntimeError("wait trace requires LLDB")
    qmp = diagnostic.Qmp(Path(transport) / "qmp.sock")
    was_running = None
    trace = output / "wait-trace.bin"
    try:
        was_running = qmp.command("query-status")["running"]
        qmp.command("stop")
        commands = [f"process connect --plugin gdb-remote unix-connect://{transport}/gdb.sock",
                    f'memory read --force --binary --size 1 --count {size} --outfile "{trace}" 0x{address:x}',
                    "process detach"]
        command = [debugger, "--batch", "--file", str(output / "kernel.elf")]
        for item in commands:
            command.extend(["-o", item])
        with (output / "wait-trace-lldb.txt").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=30, check=True)
        if trace.stat().st_size != size or "error:" in (output / "wait-trace-lldb.txt").read_text():
            raise RuntimeError("incomplete wait trace capture")
        return {"sha256": digest(trace), "bytes": size, "address": address,
                "trigger": "service-ready-or-aborted", "kernel_sha256": digest(output / "kernel.elf")}
    finally:
        try:
            if was_running is not None:
                qmp.command("cont" if was_running else "stop")
        finally:
            qmp.close()


def complete_lines(text):
    """Serial reads may stop inside a record, including its exit statistics."""
    return text[:text.rfind("\n") + 1]


def rolling_transition(text, identity, generation, previous=None):
    tail = complete_lines(text)
    launches = list(re.finditer(
        rf'\[agent\] launched "{re.escape(identity)}" generation={generation} asid=(\d+) principal=(0x[0-9a-f]+)\b', tail))
    if not launches:
        return None
    if len(launches) != 1:
        raise AssertionError("duplicate rolling launch")
    launch = launches[0]
    result = {"asid": int(launch[1]), "principal": int(launch[2],16), "generation": generation}
    if not result["principal"]:
        raise AssertionError("zero rolling principal")
    if previous is not None:
        receipts = list(re.finditer(
            rf'(?m)^\[\+\s*\d+\.\d+\] \[supervisor\] deployment retirement completed asid={previous["asid"]} generation=(\d+) '
            rf'principal={previous["principal"]:#x} acknowledged=(true|false) forced=(true|false)\b', tail))
        if len(receipts) != 1 or receipts[0].end() >= launch.start():
            raise AssertionError("successor lacks one preceding exact retirement receipt")
        receipt = receipts[0]
        if int(receipt[1]) <= 0 or result["principal"] != previous["principal"]:
            raise AssertionError("invalid retired generation or changed rolling principal")
        result["previous_retirement"] = {"asid": previous["asid"], "root_generation": int(receipt[1]),
            "principal": previous["principal"], "acknowledged": receipt[2]=="true", "forced": receipt[3]=="true"}
    return result


PARTIAL_START = "{partial_stop_service,starting,"


def verify_partial_stop(text, instance, successor):
    """The incomplete application graph can only take the terminal path."""
    receipt = successor["previous_retirement"]
    assert not receipt["acknowledged"] and not receipt["forced"], receipt
    asid = instance["asid"]
    old, fence, _ = text.partition(f"[supervisor] deployment retirement completed asid={asid} ")
    assert fence and f"deployment shutdown acknowledged asid={asid} " not in old
    logs = domain_logs(old, asid)
    for forbidden in ("{knytos_beam_service,", "{knytos_beam_service_failed,", "{knytos_beam_init_complete,",
                      "{knytos_beam_boot_file,", "unexpected_stop", "BEAM stop workers joined",
                      "{knytos_beam_stop,requested,", "{knytos_beam_stop,init_drained,", "[c-runtime] exit="):
        assert forbidden not in logs, forbidden
    pid = r"(<\d+\.\d+\.\d+>)"
    def one(pattern):
        matches = list(re.finditer(pattern, logs, re.MULTILINE))
        assert len(matches) == 1, (pattern, len(matches))
        return matches[0]
    first = one("BEAM first process pid=" + pid + " module=init")
    root = one(r"\{knytos_beam_init_root," + pid + "," + pid + r"\}$")
    start = one(re.escape(PARTIAL_START) + pid + "," + pid + r"\}$")
    dispatch = one(r"BEAM stop dispatch reason=1 deadline_ms=([1-9]\d*)$")
    stop = one(r"\{knytos_beam_stop,partial_boot," + pid + "," + pid + r"\}$")
    terminal = one(r"\[erts\] terminal exit code=-2 flush=0 initialized=1 message=")
    abort = one(r"\[c-runtime\] abort$")
    for prefix in (PARTIAL_START, "BEAM stop dispatch", "{knytos_beam_stop,", "[erts] terminal exit"):
        assert logs.count(prefix) == 1, prefix
    assert first[1] == root[1] == start[1] == stop[1]
    assert len({root[1], root[2], start[2], stop[2]}) == 4
    events = [first, root, start, dispatch, stop, terminal, abort]
    assert all(a.start() < b.start() for a, b in zip(events, events[1:]))
    kernel = list(re.finditer(rf"Aborting user address space {asid}\b", old))
    abort_line = logs[:abort.end()].splitlines()[-1]
    assert len(kernel) == 1 and old.index(abort_line) < kernel[0].start()
    return dict(asid=asid, init=root[1], observer=root[2], callback=start[2], boot_worker=stop[2],
                deadline_ms=int(dispatch[1]), service_ready=False, native_workers_joined=False,
                successor=successor)


def busy_stop_stages(logs):
    pid = r"(<\d+\.\d+\.\d+>)"
    started = re.findall(r"\{busy_started,(\d+)," + pid + r",16\}", logs)
    drained = re.findall(r"\{busy_drained,(\d+)," + pid + r",(\d+),(\d+),(\d+)\}", logs)
    assert [lane for lane, _ in started] == ["1", "2"] and len(set(dict(started).values())) == 2
    assert [(lane, worker) for lane, worker, *_ in drained] == started
    assert logs.count("{busy_started,") == logs.count("{busy_drained,") == logs.count("{busy_shutdown,") == 2
    before = ["BEAM busy timer armed"]
    after = []
    for lane, worker, count, final, total in drained:
        assert int(count) > 16 and int(final) == int(count) + 1
        assert int(total) == int(final) * int(lane) * sum(range(1, 257))
        before.append(f"{{busy_started,{lane},{worker},16}}")
        after.append(f"{{busy_drained,{lane},{worker},{count},{final},{total}}}")
    before.append("{knytos_beam_service,busy_stop_service,started}")
    # OTP terminates the supervised children in reverse startup order.
    after.extend(f"{{busy_shutdown,{lane},{worker}}}" for lane, worker in reversed(started))
    return before, after


def verify_otp_stop(text, instance, init, observer, joined=None, busy=False, stalled=False, node=False, overlap=False):
    scope = "node" if node else "deployment"
    reason = "2" if node and not overlap else "1"
    # The successor can reuse the same ASID. Bound observations by the
    # retirement receipt already validated by the caller.
    old, fence, _ = text.partition(f'[supervisor] {scope} retirement completed asid={instance["asid"]} ')
    assert fence
    logs = domain_logs(old, instance["asid"])
    dispatch = re.findall(r"BEAM stop dispatch reason=(\d+) deadline_ms=(\d+)", logs)
    assert len(dispatch) == 1 and dispatch[0][0] == reason and int(dispatch[0][1]) > 0, logs
    stages = [
        f"BEAM stop dispatch reason={reason} deadline_ms=" + dispatch[0][1],
        "{knytos_beam_stop,requested," + init + "," + observer + "}",
        "{stop_service,prep_stop}",
        "{stop_service,child_shutdown}",
        "{stop_service,stop}",
        "{knytos_beam_stop,init_drained," + init + "}",
    ]
    if overlap:
        assert node and joined and not busy and not stalled
        stages.insert(3, "{stop_service,resuming}")
    if stalled:
        assert joined is None and not busy
        stages = stages[:2] + ["{stalled_stop_service,prep_stop}"]
        assert logs.count("BEAM stop dispatch ") == logs.count("{knytos_beam_stop,") == 1
        assert logs.count("{stalled_stop_service,") == 1
        for marker in ("BEAM stop schedulers", "BEAM stop dispatcher", "BEAM stop workers",
                       "BEAM stop pollset", "[c-runtime] exit=", "[c-runtime] abort",
                       "[erts] terminal exit", "{knytos_beam_service_failed,"):
            assert marker not in logs, marker
        assert f'[supervisor] {scope} shutdown acknowledged asid={instance["asid"]} ' not in text
        assert not re.search(rf'Aborting user address space {instance["asid"]}\b', old)
    if busy:
        assert joined is not None
        before, drained = busy_stop_stages(logs)
        stages = before + stages[:3] + drained + stages[4:]
    if joined is not None:
        stages.extend(["BEAM stop schedulers idle=5", "BEAM stop dispatcher drained",
                       "BEAM stop workers joined=6", "BEAM stop pollset closed"])
        if busy:
            stages.insert(-1, "BEAM busy timer cancelled")
        exits = [line for line in logs.splitlines() if "[c-runtime] exit=" in line]
        assert len(exits) == 1 and re.search(r"exit=0 released_blocks=[1-9]\d* remaining_blocks=0 ", exits[0])
        assert stages[-1] in logs and logs.index(stages[-1]) < logs.index(exits[0])
        ack = (f'[supervisor] {scope} shutdown acknowledged asid={instance["asid"]} '
               f'generation={joined["root_generation"]}')
        assert old.count(ack + "\n") == 1 and old.index(exits[0]) < old.index(ack)
        assert not joined["forced"] and joined["acknowledged"]
    previous = -1
    for stage in stages:
        matches = [i for i,line in enumerate(logs.splitlines()) if line.endswith(" " + stage)]
        assert len(matches) == 1 and matches[0] > previous, (stage, logs)
        previous = matches[0]
    assert "{init,shutdown_timeout}" not in logs and "partial_boot" not in logs
    return dict(deadline_ms=int(dispatch[0][1]), stages=stages, native_workers_joined=joined is not None)


def verify_erts_node(text, instance, init, observer, busy, stalled=False, short_phase=False, overlap_grace_ms=None):
    overlap = overlap_grace_ms is not None
    assert not (busy and stalled)
    asid = instance["asid"]
    app = "busy_stop_service" if busy else "stop_service"
    if stalled:
        app = "stalled_stop_service"
    ready = "{knytos_beam_service," + app + ",started}"
    logs = domain_logs(text, asid)
    assert logs.count(ready) == logs.count("BEAM stop dispatch ") == 1
    assert all(marker not in logs for marker in ("[c-runtime] abort", "[erts] terminal exit",
                                                 "{knytos_beam_service_failed,"))
    requests = list(re.finditer(r"\[agent\] node shutdown requested deadline_ms=(\d+)", text))
    assert len(requests) == 1
    request = requests[0]
    dispatch = text.index("BEAM stop dispatch ")
    if overlap:
        assert not (busy or stalled or short_phase)
        for marker in ("{stop_service,prep_stop}", "{stop_service,resuming}", "BEAM stop workers joined=6"):
            assert logs.count(marker) == 1
        assert text.index(ready) < dispatch < text.index("{stop_service,prep_stop}") < request.start()
        assert request.end() < text.index("{stop_service,resuming}")
        assert logs.count("BEAM stop update ") == 1
        # Older shortening captures recorded only the runtime's local minimum.
        update = re.search(r"(?m) (BEAM stop update reason=2 deadline_ms=(\d+)(?: request_ms=(\d+))?)$", logs)
        assert update and request.end() < text.index(update[1]) < text.index("BEAM stop workers joined=6")
        assert logs.count("{knytos_beam_stop,requested,") == 1
        assert rolling_transition(text, "erts-boot-probe", 2) is None
        assert f"[supervisor] deployment retirement completed asid={asid} " not in text
    else:
        assert text.index(ready) < request.start() < dispatch
    end = text.index("[agent] application domains drained; draining connectors")
    prefix = f"[supervisor] node retirement completed asid={asid} "
    assert text.count(prefix) == 1
    outcome = "acknowledged=false forced=true" if stalled else "acknowledged=true forced=false"
    receipt = re.search(r"(?m)^\[\+\s*\d+\.\d+\] " + re.escape(prefix) +
                        rf'generation=([1-9]\d*) principal={instance["principal"]:#x} {outcome}\r?$', text)
    assert receipt and request.end() < receipt.start() < end
    retired = dict(asid=asid, principal=instance["principal"], root_generation=int(receipt[1]),
                   acknowledged=not stalled, forced=stalled)
    stop = verify_otp_stop(text, instance, init, observer, None if stalled else retired,
                           busy=busy, stalled=stalled, node=True, overlap=overlap)
    if not overlap:
        assert stop["deadline_ms"] <= int(request[1])
    result = dict(application=app, launch=instance, init=init, observer=observer,
                  enclosing_deadline_ms=int(request[1]), retirement=retired, otp_stop=stop)
    if overlap:
        agent_deadline = int(request[1])
        original = stop["deadline_ms"]
        if overlap_grace_ms == EARLY_REPLACEMENT_GRACE_MS:
            assert original < agent_deadline and update[3] is not None
        else:
            assert overlap_grace_ms == OVERLAP_GRACE_MS and 0 < agent_deadline < original
        expected = min(original, agent_deadline)
        assert int(update[2]) == expected
        if update[3] is not None:
            assert int(update[3]) == expected
            result.update(request_deadline_ms=int(update[3]), effective_deadline_ms=int(update[2]))
        result.update(replacement_generation=2, deployment_grace_ms=overlap_grace_ms)
    if short_phase:
        assert not stalled and SHORT_NODE_PHASE_MS < OTP_GRACE_MS
        assert stop["deadline_ms"] == int(request[1])
        result.update(phase_grace_ms=SHORT_NODE_PHASE_MS, deployment_grace_ms=OTP_GRACE_MS)
    return result


def domain_logs(text, asid):
    prefix = re.compile(rf"\[EL0 LOG\] lp=\d+ asid={asid} ")
    return "\n".join(line for line in complete_lines(text).splitlines() if prefix.search(line))


def published_hold_service(text, sequence):
    launch = re.search(rf'\[agent\] launched "{HOLD_SERVICE}" generation={sequence} asid=(\d+)', text)
    if launch and f"[m4 hold] published sequence={sequence}" in domain_logs(text, launch[1]):
        return int(launch[1])


RPC_ACCEPTED = "[m4 hold] accepted case=551 payload=true"


def verify_rpc_stop(text, instance):
    client = instance["asid"]
    old, fence, _ = text.partition(f"[supervisor] deployment retirement completed asid={client} ")
    assert fence
    server = rolling_transition(old, HOLD_SERVICE, 1)
    assert server and server["asid"] == published_hold_service(old, 1) != client
    assert server["principal"] != instance["principal"]
    client_logs = domain_logs(old, client)
    server_logs = domain_logs(old, server["asid"])
    assert server_logs.count("[m4 hold] accepted") == 1
    for marker in ("[m4 hold] retiring", "[m4 hold] closing endpoint", "[m4 hold] late reply"):
        assert marker not in server_logs
    assert f'Aborting user address space {server["asid"]}\n' not in old
    assert f'[supervisor] deployment retirement completed asid={server["asid"]} ' not in old
    assert "[c-runtime] abort" not in client_logs
    assert client_logs.count("BEAM RPC ") == 4
    markers = ["BEAM RPC submitting case=551", RPC_ACCEPTED, "BEAM stop dispatch reason=1 ",
               "BEAM RPC cancellation requested", "BEAM RPC cancelled case=551",
               "BEAM RPC worker joined", "BEAM stop pollset closed"]
    for marker in markers:
        logs = server_logs if marker == RPC_ACCEPTED else client_logs
        assert logs.count(marker) == old.count(marker) == 1, marker
    positions = [old.index(marker) for marker in markers]
    assert positions == sorted(positions)
    assert old.index("[m4 hold] published sequence=1") < positions[0]
    assert old.index("BEAM stop workers joined=6") < positions[-2]
    return dict(server=server, payload_moved=True, cancelled=True, worker_joined=True)


RPC_SUCCESSOR_PASS = "RPC successor joined rejection=42 sequence=1"


def verify_rpc_node(text, instance, client_first=False):
    server = rolling_transition(text, HOLD_SERVICE, 1)
    client = instance["asid"]
    assert server and server["asid"] == published_hold_service(text, 1) != client
    assert server["principal"] != instance["principal"]
    assert rolling_transition(text, HOLD_SERVICE, 2) is None
    remote = server["asid"]
    logs = domain_logs(text, client)
    server_logs = domain_logs(text, remote)
    assert server_logs.count("[m4 hold] accepted") == 1
    assert "[m4 hold] late reply" not in server_logs and "[m4 hold] closing endpoint" not in server_logs
    assert logs.count("BEAM RPC ") == 4
    local = "BEAM RPC cancelled case=551"
    peer = "BEAM RPC peer cancelled case=551"
    assert logs.count(local) + logs.count(peer) == 1
    outcome = local if local in logs else peer
    retained = "[m4 hold] retaining reply during shutdown case=551 delay_ms=250"
    rejected = "[m4 hold] shutdown late reply rejected case=551"
    if client_first:
        assert outcome == local
        for marker in (retained, rejected):
            assert server_logs.count(marker) == text.count(marker) == 1
    else:
        assert retained not in text and rejected not in text
    published = "[m4 hold] published sequence=1"
    retiring = "[m4 hold] retiring sequence=1"
    trigger = "[agent] node shutdown requested deadline_ms="
    closed = "[agent] application domains drained; draining connectors"
    signal = "BEAM RPC cancellation requested"
    joined = "BEAM RPC worker joined"
    for marker in (published, RPC_ACCEPTED, retiring):
        assert server_logs.count(marker) == text.count(marker) == 1
    for marker in ("BEAM RPC submitting case=551", "BEAM stop dispatch reason=2 ", signal,
                   outcome, "BEAM stop workers joined=6", joined, "BEAM stop pollset closed"):
        assert logs.count(marker) == text.count(marker) == 1
    assert text.index(published) < text.index("BEAM RPC submitting") < text.index(RPC_ACCEPTED) < text.index(trigger)
    assert text.index(trigger) < text.index("BEAM stop dispatch reason=2 ") < text.index(signal) < text.index(joined)
    assert text.index(signal if outcome == local else trigger) < text.index(outcome) < text.index(joined)
    assert text.index("BEAM stop workers joined=6") < text.index(joined) < text.index("BEAM stop pollset closed")
    receipt = re.search(rf"(?m)^\[\+\s*\d+\.\d+\] \[supervisor\] node retirement completed asid={remote} "
                        rf'generation=([1-9]\d*) principal={server["principal"]:#x} acknowledged=true forced=false$', text)
    assert receipt and text.count(f"[supervisor] node retirement completed asid={remote} ") == 1
    ack = f"[supervisor] node shutdown acknowledged asid={remote} generation={receipt[1]}\n"
    assert text.count(ack) == 1
    assert text.index(trigger) < text.index(retiring) < text.index(ack) < receipt.start() < text.index(closed)
    result = dict(server=server, server_root_generation=int(receipt[1]),
                  cancellation="client" if outcome == local else "peer", worker_joined=True)
    if client_first:
        assert text.index(trigger) < text.index(retained) < text.index(rejected) < text.index(retiring)
        assert text.index(outcome) < text.index(rejected)
        result.update(client_first=True, retained_reply_rejected=True)
    return result


def verify_late_reply(text, instance, successor, server):
    fence = f'[supervisor] deployment retirement completed asid={instance["asid"]} '
    assert text.count(fence) == 1
    tail = text.partition(fence)[2]
    remote, client = server["asid"], successor["asid"]
    assert remote != client and server["principal"] != successor["principal"]
    assert rolling_transition(text, HOLD_SERVICE, 1) == server
    assert rolling_transition(text, HOLD_SERVICE, 2) is None
    assert f"[supervisor] deployment retirement completed asid={remote} " not in text
    assert f"Aborting user address space {remote}\n" not in text
    server_logs = domain_logs(text, remote)
    client_logs = domain_logs(tail, client)
    assert server_logs.count("[m4 hold] accepted") == server_logs.count("[m4 hold] late reply") == 1
    assert "[m4 hold] retiring" not in server_logs and "[m4 hold] closing endpoint" not in server_logs
    assert "[c-runtime] abort" not in client_logs and client_logs.count("[c-runtime] exit=") == 1
    stages = [(client, "RPC successor checking case=551"),
              (remote, "[m4 hold] late reply rejected case=551"),
              (remote, "[m4 hold] reported sequence=1"),
              (client, RPC_SUCCESSOR_PASS)]
    previous = -1
    for asid, marker in stages:
        assert tail.count(marker) == 1
        assert sum(line.endswith(" " + marker) for line in domain_logs(tail, asid).splitlines()) == 1
        assert tail.index(marker) > previous
        previous = tail.index(marker)
    exit_line = next(line for line in client_logs.splitlines() if "[c-runtime] exit=" in line)
    assert re.search(r"\[c-runtime\] exit=0 released_blocks=\d+ remaining_blocks=0 ", exit_line)
    assert previous < tail.index(exit_line)
    return dict(rejected=True, server_sequence=1, successor_worker_joined=True)


def verify_active_cancel(text, server_asid, client_asid, successor_asid):
    stages = [
        (server_asid, "[m4 hold] accepted case=1 payload=true"),
        (client_asid, "{m4,cancelling_accepted_call}"),
        (server_asid, "[m4 hold] late reply rejected case=1"),
        (client_asid, "{m4,accepted_cancel_reused_ms,"),
        (server_asid, "[m4 hold] accepted case=2 payload=true"),
        (server_asid, "[m4 hold] late reply rejected case=2"),
        (client_asid, "{m4,accepted_call_timed_out}"),
    ]
    for case in (3, 4):
        stages.extend((
            (server_asid, f"[m4 hold] accepted case={case}"),
            (client_asid, f"{{m4,releasing_request_owner,{case}}}"),
            (server_asid, f"[m4 hold] late reply rejected case={case}"),
            (client_asid, f"{{m4,owner_exit_reused_ms,{case},"),
        ))
    stages.extend((
        (client_asid, "{m4,sync_call_results}"),
        (server_asid, "[m4 hold] accepted case=5 payload=true"),
        (client_asid, "{m4,sync_call_timeout}"),
        (server_asid, "[m4 hold] late reply rejected case=5"),
        (client_asid, "{m4,sync_call_mailbox_clean}"),
        (client_asid, "{m4,byte_payload_roundtrip}"),
        (client_asid, "{m4,byte_payload_bounds}"),
        (client_asid, "{m4,mailbox_backpressure}"),
        (client_asid, "{m4,close_watch_scope}"),
        (server_asid, "[m4 hold] reported sequence=1"),
        (client_asid, "{m4,awaiting_replacement}"),
        (server_asid, "[m4 hold] retiring sequence=1"),
        (client_asid, "{m4,watch_delivery_reserved}"),
        (client_asid, "{m4,replaced_handle_stale}"),
        (successor_asid, "[m4 hold] reported sequence=2"),
        (client_asid, "{m4,replacement_reacquired}"),
        (client_asid, "{m4,awaiting_close_watch}"),
        (successor_asid, "[m4 hold] closing endpoint"),
        (client_asid, "{m4,close_watch_event}"),
    ))
    offset = 0
    for asid, marker in stages:
        match = re.search(rf"\[EL0 LOG\] lp=\d+ asid={asid} {re.escape(marker)}", text[offset:])
        assert match is not None, marker
        offset += match.end()
    acknowledgement, = re.finditer(
        rf"\[supervisor\] deployment shutdown acknowledged asid={server_asid} generation=(\d+)\b", text)
    replacement = re.search(rf'\[agent\] launched "{HOLD_SERVICE}" generation=2 asid={successor_asid}\b', text)
    assert replacement is not None and acknowledgement.end() < replacement.start()
    return int(acknowledgement[1])


def retirement_instance(text, name, generation, mode, schedulers):
    launch = re.search(
        rf'\[agent\] launched "{re.escape(name)}" generation={generation} asid=(\d+)', text)
    if launch is None:
        return None
    lines = domain_logs(text, launch[1])
    if f"{{m3_shutdown,{mode}}}" not in lines:
        return None
    if mode == "busy" and any(
        not re.search(rf"\[EL0 LOG\] lp={slot} asid={launch[1]} \[atomvm\] scheduler entered slot={slot}$",
                      lines, re.MULTILINE) for slot in range(1, schedulers)
    ):
        return None
    return launch[1]


def verify_vm_shutdown(text, name, asid, mode, count, reason, service_worker=False):
    acknowledgements = list(re.finditer(
        rf"\[supervisor\] {reason} shutdown acknowledged asid={asid} generation=(\d+)\b", text))
    assert len(acknowledgements) == 1, (name, domain_logs(text, asid))
    acknowledgement = acknowledgements[0]
    old_lines = domain_logs(text[:acknowledgement.start()], asid)
    assert "[atomvm] runtime=" not in old_lines, name
    source = "cq-wait" if mode == "parked" else "nonblocking"
    if mode == "busy" and (count > 1 or service_worker) and "shutdown source=cq-wait" in old_lines:
        source = "cq-wait"
    stages = [f"[atomvm] reactor shutdown source={source}",
              "[atomvm] schedulers stopped for shutdown", "[c-runtime] exit=0 "]
    if count > 1:
        activated = count - 1 if mode == "busy" else 0
        stages.insert(1, f"[atomvm] schedulers joined={count - 1} activated={activated}")
    if service_worker:
        stages.insert(1, "[atomvm] service worker joined")
    assert all(stage in old_lines for stage in stages), (name, old_lines)
    assert [old_lines.index(stage) for stage in stages] == sorted(
        old_lines.index(stage) for stage in stages), (name, old_lines)
    assert "remaining_blocks=0" in old_lines and "[c-runtime] abort" not in old_lines, old_lines
    assert not re.search(rf"Aborting user address space {asid}\b", text), name
    return {"shutdown_source": source, "acknowledged_root_generation": int(acknowledgement[1]),
            "retired_asid": int(asid)}


def vm_metrics(tls, reader, asid, count):
    response, _ = tls.exchange(
        reader, 28080, b"GET /metrics HTTP/1.1\r\nHost: localhost\r\n\r\n",
        200, 3, include_body=True)
    report = json.loads(response["body"])["threads"]
    rows = sorted((row for row in report["sample"] if row["asid"] == asid),
                  key=lambda row: (row["tid"], row["generation"]))
    domain, = [entry for entry in report["domains"] if entry["asid"] == asid]
    assert len(rows) == count == domain["threads"] and all(not row["saturated"] for row in rows), rows
    assert report["freq_hz"] > 0 and domain["heap_valid"] == 1, (report["freq_hz"], domain)
    return {"ticks": report["mono_ticks"], "frequency_hz": report["freq_hz"],
            "threads": rows, "domain": domain}


def performance_result(lines, count, windows):
    assert f"{{perf,schedulers,{count}}}" in lines and "{perf,pass}" in lines, lines
    assert re.search(r"\[c-runtime\] exit=0 .*remaining_blocks=0", lines), lines
    for slot in range(1, count):
        assert re.search(rf"\[EL0 LOG\] lp={slot} asid=\d+ \[atomvm\] scheduler entered slot={slot}$",
                         lines, re.MULTILINE), lines
    if count > 1:
        assert f"[atomvm] schedulers joined={count - 1} activated={count - 1}" in lines, lines
    throughput = [tuple(map(int, match)) for match in
                  re.findall(r"\{perf,throughput,(\d+),(\d+),(\d+)\}", lines)]
    latency = [tuple(map(int, match)) for match in
               re.findall(r"\{perf,latency,(\d+),(\d+),(\d+)\}", lines)]
    assert [trial for trial, _, _ in throughput] == [1, 2, 3], throughput
    assert all(messages == 96000 and elapsed > 0 for _, messages, elapsed in throughput), throughput
    assert [sample for sample, _, _ in latency] == list(range(1, 33)), latency
    for name, (first, last) in windows.items():
        start, = map(int, re.findall(rf"\{{perf,{name}_start,(\d+)\}}", lines))
        end, = map(int, re.findall(rf"\{{perf,{name}_end,(\d+)(?:,\d+)?\}}", lines))
        frequency = first["frequency_hz"]
        elapsed = last["ticks"] - first["ticks"]
        assert frequency == last["frequency_hz"] and elapsed >= frequency, (name, windows[name])
        assert end - start >= 8000000, (name, start, end)
        assert start <= first["ticks"] * 1000000 // frequency < last["ticks"] * 1000000 // frequency <= end
        slices = []
        for old, new in zip(first["threads"], last["threads"], strict=True):
            assert (old["tid"], old["generation"]) == (new["tid"], new["generation"]), (old, new)
            if name == "idle":
                assert old["state"] == new["state"] == "blocked", (old, new)
            delta = new["runtime_ticks"] - old["runtime_ticks"]
            assert delta >= 0, (old, new)
            slices.append(delta)
        last["elapsed_ticks"] = elapsed
        last["runtime_delta_ticks"] = slices
    return {"throughput_trials": throughput, "timer_and_wake_samples": latency,
            "cpu_windows": windows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--picolibc-source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--firmware", type=Path)
    parser.add_argument("--resource-policy", type=Path,
                        help="trusted kernel resource-policy Rust file for the campaign")
    parser.add_argument("--disk-size-mib", type=int, default=16,
                        help="explicit test disk size, 16--1024 MiB (default: 16)")
    parser.add_argument("--rolling-deployment", action="store_true",
                        help="with --erts-time-init, replace one signed deployment after each fixture verdict")
    parser.add_argument("--atomvm-elf", type=Path)
    parser.add_argument("--erts-boot-probe-elf", type=Path,
                        help="run the experimental official BEAM image; expects its Erlang verdict then domain abort")
    parser.add_argument("--erts-service-record", action="append", default=[],
                        help="expected native log body from a packaged service, once per ASID")
    parser.add_argument("--erts-service-env", action="append", default=[],
                        help="signed NAME=VALUE environment for a packaged service")
    parser.add_argument("--erts-boot-probe-only", action="store_true",
                        help="omit the ordinary C controls during BEAM development iterations")
    parser.add_argument("--erts-wait-trace", action="store_true",
                        help="trace short CQ wait stages and capture after the packaged-service verdict")
    parser.add_argument("--shutdown-request", action="store_true",
                        help="add a signed cooperative C lifecycle request-copy/retirement fixture")
    parser.add_argument("--erts-qemu-timer-trace", action="store_true",
                        help="with --erts-wait-trace, capture bounded host timer/GIC events around service admission")
    parser.add_argument("--erts-qemu-expiry-trace", action="store_true",
                        help="capture explicit poll/expiry epochs from an identified diagnostic QEMU build")
    parser.add_argument("--qemu-binary", type=Path,
                        help="identified alternative emulator for service timer qualification")
    parser.add_argument("--qemu-build-record", type=Path,
                        help="required build identity record for --qemu-binary")
    parser.add_argument("--qemu-event-catalog", type=Path,
                        help="required event catalog for host tracing with --qemu-binary")
    parser.add_argument("--atomvm-utc-elf", type=Path)
    parser.add_argument("--atomvm-semantics-elf", type=Path)
    parser.add_argument("--atomvm-overflow-elf", type=Path)
    parser.add_argument("--atomvm-service-elf", type=Path,
                        help="run the scoped native-service fixture with signed test grants")
    parser.add_argument("--atomvm-active-cancel-elf", type=Path,
                        help="qualify cancellation against a signed service that holds replies")
    parser.add_argument("--atomvm-scheduler-elf", action="append", type=Path, default=[],
                        help="add an AtomVM scheduler workload using its adjacent build manifest")
    parser.add_argument("--atomvm-idle-scheduler-elf", type=Path,
                        help="add the AtomVM hello fixture with prepared but unused workers")
    parser.add_argument("--atomvm-performance-elf", action="append", type=Path, default=[],
                        help="measure signed AtomVM message, timer and CPU performance")
    parser.add_argument("--atomvm-shutdown-busy-elf", action="append", type=Path, default=[],
                        help="retire an AtomVM VM running continuous Erlang work (one or four schedulers)")
    parser.add_argument("--atomvm-shutdown-parked-elf", type=Path,
                        help="retire an AtomVM VM with unused native workers and no timers")
    parser.add_argument("--erts-late-reply", action="store_true",
                        help="have the signed RPC successor test the held reply and reuse the server")
    parser.add_argument("--erts-retain-deadline", action="store_true",
                        help="require an earlier OTP replacement deadline to survive a later node deadline")
    parser.add_argument("--erts-short-node-phase", action="store_true",
                        help="require an idle or busy OTP service to inherit the shorter node phase deadline")
    parser.add_argument("--erts-node-shutdown", action="store_true",
                        help="power off through signed node shutdown with one idle, busy or stalled OTP fixture")
    parser.add_argument("--atomvm-node-shutdown", action="store_true",
                        help="drain all supplied AtomVM shutdown fixtures using one signed node shutdown")
    parser.add_argument("--native-workers", action="store_true")
    worker_profile = parser.add_mutually_exclusive_group()
    worker_profile.add_argument("--worker-libc", action="store_true")
    worker_profile.add_argument("--erts-mutex", action="store_true",
                                help="qualify ERTS synchronization adapters in a separate signed campaign")
    worker_profile.add_argument("--erts-tse", action="store_true",
                                help="qualify ERTS thread-specific event ownership in a separate signed campaign")
    worker_profile.add_argument("--erts-header", action="store_true",
                                help="qualify adapters through the staged upstream ethread.h selection")
    worker_profile.add_argument("--erts-diagnostics", action="store_true",
                                help="qualify ERTS terminal diagnostics in a separate signed campaign")
    worker_profile.add_argument("--erts-bootstrap", action="store_true",
                                help="qualify bounded native ERTS early/late initialization")
    worker_profile.add_argument("--c-clock", action="store_true",
                                help="qualify authorized C realtime queries and missing-grant rejection")
    worker_profile.add_argument("--erts-clock", action="store_true",
                                help="qualify local ERTS monotonic and high-resolution clock reads")
    worker_profile.add_argument("--erts-system-clock", action="store_true",
                                help="qualify published ERTS UTC samples and terminal missing-time policy")
    worker_profile.add_argument("--erts-time-init", action="store_true",
                                help="qualify the pinned ERTS startup time record and performance counter")
    parser.add_argument("--erts-platform-build", type=Path,
                        help="with --erts-time-init, use clocks built through native platform Make rules")
    parser.add_argument("--otp-source", type=Path,
                        help="pinned OTP source required by the ERTS header and diagnostics profiles")
    parser.add_argument("--smp", type=int, choices=(1, 2, 4), default=4)
    parser.add_argument("--case", action="append", type=int, dest="selected_cases",
                        help="restrict worker-profile case IDs; base C controls and survivor always run")
    args = parser.parse_args()
    if args.shutdown_request and (args.rolling_deployment or args.erts_boot_probe_elf or args.atomvm_node_shutdown):
        parser.error("--shutdown-request uses the ordinary standalone C campaign")
    if args.erts_boot_probe_only and not args.erts_boot_probe_elf:
        parser.error("--erts-boot-probe-only requires --erts-boot-probe-elf")
    boot_build = None
    boot_verdicts = {
        "boot": "{knytos_beam_boot,500500}",
        "messages": "{knytos_beam_messages,1000,500500,timers_pass}",
        "otp": "{knytos_beam_otp,1000,500510,supervision_pass}",
        "restart": "{knytos_beam_restart,32,32,cleanup_pass}",
        "application": "{knytos_beam_application,2,100,callbacks_pass}",
        "init": "{knytos_beam_init,init_script,5091,boot_pass}",
        "logger": "{knytos_beam_logger,60,20,30,routing_pass}",
        "code": "{knytos_beam_code,32,11440,752,loading_pass}",
        "io": "{knytos_beam_io,40,40,logs_pass}",
        "file": "{knytos_beam_file,1024,handles_pass}",
        "kernel": "{knytos_beam_kernel,minimal,1764,boot_pass}",
        "release": "{knytos_beam_release,2,200,10214,applications_pass}",
        "service": None,
    }
    rpc_client_node_probe = False
    rpc_node_probe = False
    rpc_stop_probe = False
    overlap_stop_probe = False
    stalled_stop_probe = False
    partial_boot_probe = False
    busy_join_probe = False
    join_probe = False
    stop_probe = False
    boot_workload = "boot"
    if args.erts_boot_probe_elf:
        build_record = args.erts_boot_probe_elf.resolve().parent / "result.json"
        boot_build = json.loads(build_record.read_text())
        if (boot_build.get("schema") != "knytos.erts-boot-probe.v1"
                or not boot_build.get("experimental")
                or digest(args.erts_boot_probe_elf) != boot_build.get("unsigned_elf_sha256")):
            parser.error("BEAM image must match its build-boot-probe.py manifest")
        boot_workload = boot_build.get("workload")
        stop_probe = boot_build.get("stop_probe") is True
        join_probe = boot_build.get("join_probe") is True
        busy_join_probe = boot_build.get("busy_join_probe") is True
        partial_boot_probe = boot_build.get("partial_boot_probe") is True
        stalled_stop_probe = boot_build.get("stalled_stop_probe") is True
        overlap_stop_probe = boot_build.get("overlap_stop_probe") is True
        rpc_stop_probe = boot_build.get("rpc_stop_probe") is True
        rpc_node_probe = boot_build.get("rpc_node_probe") is True
        rpc_client_node_probe = boot_build.get("rpc_client_node_probe") is True
        if rpc_client_node_probe and not rpc_node_probe:
            parser.error("client-first RPC requires its node shutdown fixture")
        if rpc_node_probe and (not rpc_stop_probe or args.erts_short_node_phase or args.erts_late_reply):
            parser.error("RPC node shutdown requires its own normal-phase node fixture")
        if rpc_stop_probe and (not join_probe or not args.erts_boot_probe_only or args.erts_node_shutdown != rpc_node_probe or
                               args.erts_wait_trace or overlap_stop_probe or busy_join_probe or
                               partial_boot_probe or stalled_stop_probe):
            parser.error("held RPC requires the matching isolated node or replacement fixture")
        if overlap_stop_probe and (not args.erts_node_shutdown or args.erts_short_node_phase or
                                   busy_join_probe or partial_boot_probe or stalled_stop_probe):
            parser.error("overlapping shutdown requires its own node shutdown fixture")
        if stalled_stop_probe and (not join_probe or busy_join_probe or partial_boot_probe or args.erts_wait_trace):
            parser.error("stalled stop requires its own two-scheduler shutdown fixture")
        if partial_boot_probe and (not join_probe or busy_join_probe or args.erts_wait_trace):
            parser.error("partial boot requires its own two-scheduler shutdown fixture")
        if busy_join_probe and not join_probe:
            parser.error("busy shutdown requires native joins")
        if join_probe and (not stop_probe or boot_build.get("normal_schedulers") != 2):
            parser.error("native join qualification requires the two-scheduler stop probe")
        if stop_probe and boot_workload != "service":
            parser.error("OTP stop probe requires a service")
        if boot_workload not in boot_verdicts:
            parser.error("unknown BEAM execution workload")
        schedulers = boot_build.get("normal_schedulers")
        if (schedulers not in (1,2) or isinstance(schedulers,bool)
                or boot_build.get("normal_scheduler_processors") != ([1,0] if schedulers == 2 else [1])
                or (schedulers == 2 and boot_workload != "service") or args.smp < 2):
            parser.error("BEAM workload requires its fixed scheduler profile and at least two logical processors")
    if args.erts_late_reply and not rpc_stop_probe:
        parser.error("--erts-late-reply requires an isolated --rpc-stop-probe image")
    if args.erts_retain_deadline and not overlap_stop_probe:
        parser.error("--erts-retain-deadline requires an overlap stop image and --erts-node-shutdown")
    overlap_grace_ms = None
    if overlap_stop_probe:
        overlap_grace_ms = EARLY_REPLACEMENT_GRACE_MS if args.erts_retain_deadline else OVERLAP_GRACE_MS
    if args.erts_short_node_phase and (not args.erts_node_shutdown or stalled_stop_probe):
        parser.error("--erts-short-node-phase requires --erts-node-shutdown with an idle or busy join probe")
    if args.erts_node_shutdown and (not args.erts_boot_probe_only or not join_probe or
                                    partial_boot_probe or args.erts_wait_trace):
        parser.error("--erts-node-shutdown requires an isolated idle, busy or stalled shutdown probe")
    if args.erts_wait_trace and (not args.erts_boot_probe_only or boot_workload != "service"):
        parser.error("--erts-wait-trace requires a packaged service and --erts-boot-probe-only")
    if args.erts_qemu_timer_trace and not args.erts_wait_trace:
        parser.error("--erts-qemu-timer-trace requires --erts-wait-trace")
    if args.erts_qemu_expiry_trace and (not args.erts_wait_trace or not args.qemu_binary):
        parser.error("--erts-qemu-expiry-trace requires --erts-wait-trace and --qemu-binary")
    if args.erts_qemu_timer_trace and args.erts_qemu_expiry_trace:
        parser.error("select one host trace profile")
    qemu_build = None
    if args.qemu_binary:
        if not args.qemu_build_record or boot_workload != "service":
            parser.error("--qemu-binary requires a packaged service and --qemu-build-record")
        qemu_build = json.loads(args.qemu_build_record.read_text())
        if (qemu_build.get('schema') != 'knytos.qemu-timer-build.v1' or
                qemu_build.get('experimental') is not True or
                qemu_build.get('qemu_sha256') != digest(args.qemu_binary)):
            parser.error("alternative emulator does not match its experimental build record")
        if not args.erts_wait_trace:
            if (qemu_build.get('diagnostic') is not False or
                    qemu_build.get('poll_backend') not in ('g_poll-ms', 'darwin-mach-oneshot') or
                    args.qemu_event_catalog):
                parser.error("untraced service requires a non-diagnostic timer build without an event catalog")
        if args.erts_qemu_expiry_trace and qemu_build.get('diagnostic') is not True:
            parser.error("expiry tracing requires the diagnostic emulator variant")
        if args.erts_qemu_expiry_trace and (
                qemu_build.get('probe_protocol') != 'knytos.qemu-expiry.v1' or
                qemu_build.get('poll_backend') != 'g_poll-ms'):
            parser.error("expiry tracing requires the identified poll probe protocol and backend")
        if (args.erts_qemu_timer_trace or args.erts_qemu_expiry_trace) and not args.qemu_event_catalog:
            parser.error("alternative emulator host tracing requires --qemu-event-catalog")
        if args.erts_qemu_expiry_trace and digest(args.qemu_event_catalog) != qemu_build.get('event_catalog_sha256'):
            parser.error("expiry event catalog does not match the emulator build record")
    elif args.qemu_build_record or args.qemu_event_catalog:
        parser.error("emulator build inputs require --qemu-binary")
    if boot_workload == "service":
        if args.rolling_deployment or args.atomvm_node_shutdown:
            parser.error("packaged service qualification uses its own signed replacement control")
        package = boot_build.get("packaged_application")
        if (not isinstance(package,dict) or not re.fullmatch(r"[a-z][A-Za-z0-9_]{0,63}",package.get("application", ""))
                or boot_build.get("release_application_image") is not True):
            parser.error("service workload requires a validated application package")
        expected_app = "busy_stop_service" if busy_join_probe else "stop_service"
        if partial_boot_probe:
            expected_app = "partial_stop_service"
        elif stalled_stop_probe:
            expected_app = "stalled_stop_service"
        if stop_probe and package["application"] != expected_app:
            parser.error("OTP stop qualification requires " + expected_app)
        boot_image = boot_build.get("service_boot_image")
        if (not isinstance(boot_image,dict) or boot_image.get("path") != "/capsule/releases/1/start.boot"
                or boot_image.get("generator") != "otp_systools_make"
                or boot_image.get("control") not in (None,"missing","malformed")):
            parser.error("service workload requires its explicit OTP systools boot-file manifest")
        if boot_build.get("native_system_processes") is not True:
            parser.error("service workload requires the native OTP system-process startup")
        if (boot_build.get("init_completion_notification") is not True or
                boot_build.get("init_is_first_process") is not True or
                boot_build.get("erl_init_entry") is not True or
                boot_build.get("static_nifs") != ["zlib","erl_tracer","prim_buffer"]):
            parser.error("service workload requires its explicit erl_init/static-NIF entry")
        clock_policy = boot_build.get("clock_reactor")
        if (not isinstance(clock_policy,dict) or
                type(clock_policy.get("max_age_ms")) is not int or clock_policy["max_age_ms"] < 4000 or
                clock_policy != dict(max_age_ms=clock_policy["max_age_ms"],
                                     interval_ms=clock_policy["max_age_ms"]/4,publication_attempts=4)):
            parser.error("service workload requires its explicit native clock-reactor policy")
        boot_verdicts["service"] = "{knytos_beam_service," + package["application"] + ",started}"
    elif args.erts_service_record or args.erts_service_env:
        parser.error("service record/environment options require a service image")
    if any(not body or len(body.encode()) > 256 or "\n" in body or "\r" in body for body in args.erts_service_record):
        parser.error("service record must be one nonempty body of at most 256 bytes")
    if boot_workload in ("restart", "application", "init", "logger", "code", "io", "file", "kernel", "release", "service") and (boot_build.get("process_exit") is not True
                                        or boot_build.get("small_memory") is not True):
        parser.error("process lifecycle workload requires process-exit and small-memory build selections")
    if boot_workload == "application" and boot_build.get("embedded_application_config") is not True:
        parser.error("application workload requires embedded configuration selection")
    if boot_workload == "init" and (boot_build.get("embedded_init_script") is not True
                                    or boot_build.get("embedded_application_config") is not False):
        parser.error("init workload requires embedded script and unmodified controller selections")
    if boot_workload == "logger" and boot_build.get("logger_service") is not True:
        parser.error("logger workload requires native logger service selection")
    if boot_workload == "code" and (boot_build.get("embedded_code_image") is not True
                                    or boot_build.get("embedded_init_script") is not True
                                    or boot_build.get("embedded_application_config") is not False):
        parser.error("code workload requires immutable embedded image selection")
    if boot_workload == "io" and boot_build.get("native_log_io") is not True:
        parser.error("I/O workload requires native structured log selection")
    if boot_workload == "file" and (boot_build.get("readonly_file_image") is not True
                                    or boot_build.get("embedded_init_script") is not True
                                    or boot_build.get("embedded_application_config") is not False):
        parser.error("file workload requires read-only image and embedded init selections")
    if boot_workload in ("kernel", "release", "service") and not all(boot_build.get(k) is True for k in
            ("kernel_application", "native_log_io", "native_logger_routing", "readonly_file_image", "embedded_init_script",
             "logger_service", "embedded_code_image", "native_system_logger_pid")):
        parser.error("kernel workload requires native kernel, log I/O, release image and init selections")
    if boot_workload in ("kernel", "release", "service") and (boot_build.get("kernel_profile") != "minimal"
            or boot_build.get("shared_allocators") != ["long_lived"]
            or boot_build.get("kernel_carrier_kib") != 16
            or (boot_build.get("refreshed_c_runtime") or {}).get("profile") != "aarch64-static-c11-service-worker-no-tls"
            or not re.fullmatch(r"[0-9a-f]{64}", boot_build.get("runtime_archive_sha256") or "")):
        parser.error("kernel workload requires the minimal profile, selected pools and refreshed native C runtime")
    if boot_workload == "release" and boot_build.get("release_application_image") is not True:
        parser.error("release workload requires signed application resources")
    if args.rolling_deployment and not args.erts_time_init:
        parser.error("--rolling-deployment requires --erts-time-init")
    if not 16 <= args.disk_size_mib <= 1024:
        parser.error("--disk-size-mib must be between 16 and 1024")
    if args.resource_policy is not None:
        resource_policy = args.resource_policy.resolve()
    elif "KNYTOS_RESOURCE_POLICY" in os.environ:
        selected_policy = os.environ["KNYTOS_RESOURCE_POLICY"]
        if not selected_policy or not Path(selected_policy).is_absolute():
            parser.error("KNYTOS_RESOURCE_POLICY must be an absolute trusted Rust file")
        resource_policy = Path(selected_policy).resolve()
    else:
        resource_policy = ROOT / "crates/catten/src/resource_policy/defaults.rs"
    if not resource_policy.is_file():
        parser.error("resource policy must be a trusted Rust file")
    selected_headers = args.erts_header or args.erts_diagnostics or args.erts_bootstrap
    if (selected_headers or args.erts_time_init) and args.otp_source is None:
        parser.error("ERTS selected-header and time-initialization profiles require --otp-source")
    platform_build = None
    if args.erts_platform_build is not None:
        if not args.erts_time_init:
            parser.error("--erts-platform-build requires --erts-time-init")
        platform_root = args.erts_platform_build.resolve()
        manifest = json.loads((platform_root / "result.json").read_text())
        platform_build = manifest.get("native_platform")
        if manifest["configure_status"] != 0 or not platform_build:
            parser.error("--erts-platform-build requires a qualified native platform configure result")
        if digest(platform_root / "platform/libknytos_erts_clock.a") != platform_build["archive_sha256"]:
            parser.error("native platform clock archive does not match its manifest")
    cases = [] if args.erts_boot_probe_only else CASES[:-1].copy()
    if args.shutdown_request:
        cases.append(("c-shutdown-request", 600))
    vm_cases = {
        551: ("erts-boot-probe", args.erts_boot_probe_elf, boot_verdicts[boot_workload]),
        10: ("avm-hello", args.atomvm_elf, "[atomvm] completed status=0"),
        11: ("avm-utc", args.atomvm_utc_elf, "[atomvm] unsupported: wall clock unavailable"),
        12: ("avm-semantics", args.atomvm_semantics_elf, "[atomvm] completed status=0"),
        13: ("avm-overflow", args.atomvm_overflow_elf, "[atomvm] unsupported: timer deadline overflow"),
    }
    def scheduler_manifest(image):
        manifest = json.loads(image.with_suffix(".atomvm.json").read_text())
        count = manifest["schedulers"]
        if count not in (1, 2, 4) or count > args.smp or digest(image) != manifest["unsigned_elf_sha256"]:
            parser.error(f"Scheduler image does not match its manifest or guest CPU count: {image}")
        if manifest.get("service_worker") and (count != 1 or args.smp < 2):
            parser.error("The service worker requires one Erlang scheduler and two guest CPUs")
        return manifest
    service_case = 35
    active_cancel_case = 36
    service_workers = set()
    if args.atomvm_service_elf:
        if not scheduler_manifest(args.atomvm_service_elf).get("service_worker"):
            parser.error("--atomvm-service-elf requires a service worker image")
        service_workers.add(service_case)
        vm_cases[service_case] = ("avm-native-service", args.atomvm_service_elf, "{m4,native_service,pass}")
    if args.atomvm_active_cancel_elf:
        if not scheduler_manifest(args.atomvm_active_cancel_elf).get("service_worker"):
            parser.error("--atomvm-active-cancel-elf requires a service worker image")
        service_workers.add(active_cancel_case)
        vm_cases[active_cancel_case] = ("avm-active-cancel", args.atomvm_active_cancel_elf,
                                       "{m4,active_cancel,pass}")
    scheduler_cases = {}
    for image in args.atomvm_scheduler_elf:
        count = scheduler_manifest(image)["schedulers"]
        number = 20 + count
        if number in scheduler_cases:
            parser.error(f"Duplicate scheduler count: {count}")
        scheduler_cases[number] = count
        vm_cases[number] = (f"avm-schedulers-{count}", image, "[atomvm] completed status=0")
    idle_case = 25
    if args.atomvm_idle_scheduler_elf:
        count = scheduler_manifest(args.atomvm_idle_scheduler_elf)["schedulers"]
        if count == 1:
            parser.error("The idle scheduler fixture requires worker threads")
        scheduler_cases[idle_case] = count
        vm_cases[idle_case] = ("avm-idle-schedulers", args.atomvm_idle_scheduler_elf, "[atomvm] completed status=0")
    performance_cases = {}
    for image in args.atomvm_performance_elf:
        count = scheduler_manifest(image)["schedulers"]
        number = 30 + count
        if number in performance_cases:
            parser.error(f"Duplicate performance fixture for {count} schedulers")
        scheduler_cases[number] = performance_cases[number] = count
        vm_cases[number] = (f"avm-performance-{count}", image, "[atomvm] completed status=0")
    cases.extend((name, number) for number, (name, path, _) in vm_cases.items() if path)
    worker_cases = {
        14: ("c-workers", 2, "WORKER PASS"),
        # Startup/worker console writes may interleave. This control requires
        # the runtime ownership diagnostic and the same domain's kernel abort.
        15: ("c-unjoined", 2, "[c-runtime] exit with an unjoined worker"),
        16: ("c-worker-reuse", 9, "WORKER exact join and slot reuse"),
        17: ("c-sync", 9, "SYNC PASS"),
        18: ("c-rwlock", 5, "RWLOCK PASS"),
        37: ("c-events", 3, "EVENT PASS"),
    }
    libc_cases = {
        19: ("c-worker-libc", 3, "WORKER LIBC PASS"),
        20: ("c-worker-libc-close", 1, "WORKER LIBC expected fixed-stream close rejection"),
        38: ("c-tsd-cleanup", 3, "TSD CLEANUP PASS"),
        39: ("c-tsd-cleanup-bound", 2, "[c-runtime] TSD destructor iteration limit"),
        40: ("c-erts-event", 2, "ERTS EVENT PASS"),
        41: ("c-erts-event-invalid", 1, "[erts] event operation failed"),
        42: ("c-erts-tsd", 3, "ERTS TSD PASS"),
        43: ("c-erts-thread", 9, "ERTS THREAD PASS"),
        44: ("c-erts-detached", 8, "ERTS DETACHED PASS"),
        45: ("c-erts-names", 3, "ERTS NAMES PASS"),
        46: ("c-erts-exit", 4, "ERTS EXIT PASS"),
        47: ("c-erts-exit-recursive", 2, "[c-runtime] recursive worker exit"),
        48: ("c-erts-exit-handlers", 4, "ERTS HANDLERS PASS"),
        49: ("c-erts-handler-recursive", 2, "[erts] recursive exit handler"),
        50: ("c-erts-handler-limit", 1, "ERTS HANDLERS bounded registration PASS"),
    } if args.worker_libc else {}
    mutex_cases = {
        51: ("c-erts-mutex", 2, "ERTS MUTEX PASS"),
        52: ("c-erts-mutex-foreign", 2, "[erts] mutex operation failed"),
        53: ("c-erts-condition", 4, "ERTS CONDITION PASS"),
        54: ("c-erts-condition-unlocked", 1, "[erts] condition operation failed"),
        55: ("c-erts-rwmutex", 4, "ERTS RWMUTEX PASS"),
        56: ("c-erts-rwmutex-foreign", 2, "[erts] rwmutex operation failed"),
        57: ("c-erts-locks", 5, "ERTS LOCKS PASS"),
        58: ("c-erts-locks-foreign", 2, "[erts] mutex operation failed"),
        59: ("c-erts-init", 4, "ERTS INIT PASS"),
        60: ("c-erts-init-rejected", 1, "ERTS INIT PASS"),
        61: ("c-erts-init-exit", 2, "[erts] thread exit during child initialization"),
        62: ("c-erts-stacklimit", 5, "ERTS STACKLIMIT PASS"),
        63: ("c-erts-atomics", 5, "ERTS ATOMICS PASS"),
    } if args.erts_mutex else {}
    tse_cases = {
        64: ("c-erts-tse", 5, "ERTS TSE PASS"),
        65: ("c-erts-tse-key-limit", 1, "ERTS TSE PASS"),
        66: ("c-erts-tse-busy-exit", 2, "[erts] thread event exit with live borrow"),
        67: ("c-erts-tse-config", 3, "ERTS TS CONFIG PASS"),
        68: ("c-erts-tse-fallback", 1, "ERTS TS CONFIG PASS"),
    } if args.erts_tse else {}
    header_cases = {
        57: ("c-erts-header-locks", 5, "ERTS LOCKS PASS"),
        63: ("c-erts-header-atomics", 5, "ERTS ATOMICS PASS"),
        64: ("c-erts-header-tse", 5, "ERTS TSE PASS"),
        67: ("c-erts-header-config", 3, "ERTS TS CONFIG PASS"),
        69: ("c-erts-header-debug", 5, "ERTS TSE PASS"),
        70: ("c-erts-header-barriers", 2, "ERTS BARRIERS PASS"),
        71: ("c-erts-header-barriers-debug", 2, "ERTS BARRIERS PASS"),
        72: ("c-erts-header-dw", 5, "ERTS DW PASS"),
        73: ("c-erts-header-dw-debug", 5, "ERTS DW PASS"),
        74: ("c-erts-header-atomic-info", 4, "ERTS ATOMIC INFO PASS"),
        75: ("c-erts-header-atomic-info-debug", 4, "ERTS ATOMIC INFO PASS"),
    } if args.erts_header else {}
    if args.erts_diagnostics:
        header_cases = {
            76: ("c-erts-assert-release", 1, "ERTS DIAGNOSTICS assertion macro evaluation PASS"),
            77: ("c-erts-assert-worker", 2, "[erts] assertion failed"),
            78: ("c-erts-fatal-worker", 2, "[erts] fatal error"),
            79: ("c-erts-assert-debug", 1, "ERTS DIAGNOSTICS assertion macro evaluation PASS"),
        }
    if args.erts_bootstrap:
        header_cases = {
            80: ("c-erts-bootstrap", 4, "ERTS BOOTSTRAP PASS"),
            81: ("c-erts-bootstrap-keys", 2, "ERTS BOOTSTRAP PASS"),
            82: ("c-erts-bootstrap-worker-fail", 2, "[erts] worker thread event initialization failed"),
            83: ("c-erts-bootstrap-debug", 4, "ERTS BOOTSTRAP PASS"),
        }
    clock_cases = {
        84: ("c-realtime", 3, "C REALTIME synchronized UTC startup and worker private queues PASS"),
        85: ("c-realtime-denied", 1, "C REALTIME missing signed grant rejected and output preserved PASS"),
        87: ("c-realtime-sample", 2, "C REALTIME SAMPLE bounded local projection startup and worker locked reads PASS"),
        88: ("c-realtime-sample-denied", 1, "C REALTIME SAMPLE missing signed grant preserves complete output PASS"),
    } if args.c_clock else {}
    if args.erts_clock:
        clock_cases = {
            86: ("c-erts-monotonic", 2, "ERTS MONOTONIC startup and worker locked nanosecond reads PASS"),
        }
    if args.erts_system_clock:
        clock_cases = {
            89: ("c-erts-system-time", 2, "ERTS SYSTEM TIME local getters concurrent publication and exact join PASS"),
            90: ("c-erts-system-time-denied", 1, "ERTS SYSTEM TIME missing grant preserves cold state PASS"),
            91: ("c-erts-system-time-cold", 1, "[erts] system clock unavailable stale or out of range"),
        }
    if args.erts_time_init:
        clock_cases = {
            92: ("c-erts-time-init", 2, "ERTS TIME INIT pinned metadata local performance counter and worker reads PASS"),
            93: ("c-erts-time-init-denied", 1, "ERTS TIME INIT missing grant preserves metadata and cold clock PASS"),
            94: ("c-erts-time-init-failed", 1, "[erts] clock initialization failed"),
        }
        if platform_build and platform_build.get("native_time"):
            clock_cases[95] = ("c-erts-calendar-failed", 1, "[erts] UTC calendar unavailable stale or out of range")
    if args.erts_time_init and platform_build and platform_build.get("native_pre_init"):
        clock_cases.update({
            96: ("c-erts-pre-init", 2, "ERTS PRE INIT common time metadata early gate late worker handoff and zero owners PASS"),
            97: ("c-erts-pre-init-repeat", 1, "function=erts_sys_pre_init error=22"),
            98: ("c-erts-pre-init-keys", 1, "function=erts_sys_pre_init error=11"),
            99: ("c-erts-pre-init-denied", 1, "[erts] clock initialization failed"),
            100: ("c-erts-pre-init-worker", 2, "function=erts_sys_pre_init error=13"),
        })
    if args.erts_time_init and platform_build and platform_build.get("native_internal"):
        for number, suffix in ((101, "reentrant"), (102, "allocation-failed"), (103, "regular")):
            clock_cases[number] = ("c-erts-internal-" + suffix, 2,
                "ERTS INTERNAL CPU unknown counts allocation rejection common prefix formatter and exact join PASS")
        clock_cases[102] = ("c-erts-internal-allocation-failed", 1,
            "ERTS INTERNAL CPU common allocation rejection zero owners before native pre-init PASS")
    native_console = bool(platform_build and platform_build.get("native_internal", {}).get("native_console"))
    if args.erts_time_init and native_console:
        clock_cases[102] = ("c-erts-internal-allocation-failed", 1, "[erts] CPU-info allocation failed")
        clock_cases.update({
            104: ("c-erts-console-reentrant", 2, "ERTS CONSOLE fixed streams errors CRLF recursive locks and exact join PASS"),
            105: ("c-erts-console-regular", 2, "ERTS CONSOLE fixed streams errors CRLF recursive locks and exact join PASS"),
            106: ("c-erts-cpu-repeat", 1, "[erts] CPU pre-init requires fresh startup state"),
            107: ("c-erts-cpu-worker", 2, "[erts] CPU pre-init requires fresh startup state"),
            108: ("c-erts-cpu-log-failed", 1, "ERTS CPU rejected preparation preserves outputs and owns zero blocks PASS"),
        })
    native_sleep = bool(platform_build and platform_build.get("native_internal", {}).get("native_sleep"))
    sleep_cases = {}
    if args.erts_time_init and native_sleep:
        for number, suffix in ((109, "reentrant"), (110, "regular"), (111, "wait-rejected"),
                               (112, "overflow"), (113, "clock-failed"), (114, "shutdown"), (115, "diagnostic-failed")):
            sleep_cases[number] = ("c-erts-sleep-" + suffix, 2 if number < 111 else 1,
                "ERTS SLEEP common startup worker unrelated wakes exact deadline and zero owners PASS"
                if number < 111 else "ERTS SLEEP terminal no replay and zero owners PASS")
    sys_alloc = platform_build.get("native_sys_alloc") if platform_build else None
    sys_alloc_cases = {}
    if args.erts_time_init and sys_alloc:
        sys_alloc_cases = {
            116: ("c-erts-sys-alloc", 2, "ERTS SYS ALLOC startup worker alignment failed resize preserves original and zero owners PASS"),
            117: ("c-erts-sys-alloc-retained", 1, "ERTS SYS ALLOC retained ordinary and aligned C owners until exit PASS"),
        }
    alcu = platform_build.get("native_alcu_init") if platform_build else None
    alcu_cases = {}
    if args.erts_time_init and alcu:
        for number, suffix in ((118, "handoff"), (119, "repeat"), (120, "worker"), (121, "overflow"),
                               (122, "null"), (123, "mutex-failed"), (124, "diagnostic-failed"), (125, "maximum")):
            marker = ("ERTS ALCU common bootstrap borrowed mutex worker handoff exact join and retained owner PASS"
                      if number == 118 else "ERTS ALCU maximum representable carrier input retains one mutex PASS"
                      if number == 125 else "ERTS ALCU rejected startup preserves input and exact mutex preparation count PASS")
            alcu_cases[number] = ("c-erts-alcu-" + suffix, 2 if number in (118, 120) else 1, marker)
    utils = platform_build.get("native_utils") if platform_build else None
    utils_cases = {}
    if args.erts_time_init and utils:
        for number, variant in ((126, "reentrant"), (127, "regular")):
            utils_cases[number] = ("c-erts-utils-" + variant, 2,
                "ERTS UTILS common formatting term builders finite classification exact join and zero owners PASS")
    alloc_fatal = platform_build.get("native_alloc_fatal") if platform_build else None
    alloc_fatal_cases = {}
    if args.erts_time_init and alloc_fatal:
        for number, suffix in ((128, "allocation"), (129, "resize"), (130, "worker"),
                               (131, "unsupported"), (132, "missing-type"), (133, "unknown-error"),
                               (134, "diagnostic-failed"), (135, "resize-number")):
            alloc_fatal_cases[number] = ("c-erts-alloc-fatal-" + suffix, 2 if number == 130 else 1,
                "ERTS ALLOC FATAL exact scalar context retained owner one report and terminal abort PASS")
    early_state = platform_build.get("native_early_state") if platform_build else None
    early_state_cases = {}
    if args.erts_time_init and early_state:
        for number, suffix in ((136, "handoff"), (137, "progress-repeat"), (138, "process-repeat"),
                               (139, "progress-worker"), (140, "process-worker"), (141, "progress-key-failed"),
                               (142, "process-key-failed"), (143, "diagnostic-failed")):
            marker = ("ERTS EARLY STATE common term progress process startup worker exact join and zero heap owners PASS"
                      if number == 136 else "ERTS EARLY STATE rejected publication preserves registrations one report and terminal abort PASS")
            early_state_cases[number] = ("c-erts-early-" + suffix, 2 if number in (136, 139, 140) else 1, marker)
    unicode = platform_build.get("native_unicode") if platform_build else None
    unicode_cases = {}
    if args.erts_time_init and unicode:
        unicode_cases[144] = ("c-erts-unicode", 2,
            "ERTS UNICODE common scalar validation resumable analysis caller-owned lists worker exact join and zero heap owners PASS")
    afit_start = platform_build.get("native_afit_start") if platform_build else None
    afit_cases = {}
    if args.erts_time_init and afit_start:
        for number, suffix in ((145, "handoff"), (146, "long-name"), (147, "worker-name"),
                               (148, "alignment"), (149, "carrier-failed"), (150, "diagnostic-failed"),
                               (151, "mutex-failed"), (152, "atom-info"), (153, "migration"),
                               (154, "null-instance"), (155, "null-input")):
            afit_cases[number] = ("c-erts-afit-" + suffix, 2 if number in (145, 147) else 1,
                "ERTS AFIT START common constructors exact-fit names first carriers worker exact join retained owners PASS"
                if number == 145 else
                "ERTS AFIT START rejected preparation retains prior carrier input and mutex one report terminal abort PASS")
    poll_wake = platform_build.get("native_poll_wake") if platform_build else None
    poll_cases = {}
    if args.erts_time_init and poll_wake:
        for number, suffix in ((156, "handoff"), (157, "preparation"), (158, "invalid-interrupt"),
                               (159, "worker-wait-rejected"), (160, "signal-failed"), (161, "reset-failed"),
                               (162, "busy-stop"), (163, "live-counter"), (164, "repeat-stop"),
                               (165, "pooled-stop"), (166, "deferred-stop"), (167, "backend-stop"),
                               (168, "diagnostic-failed")):
            marker = ("ERTS POLL WAKE registered event deadlines common poke exact join and local stop PASS" if number == 156 else
                      "ERTS POLL WAKE preparation and busy close preserve owner PASS" if number == 157 else
                      "ERTS POLL WAKE terminal failure retains wake carrier mutex and input PASS")
            poll_cases[number] = ("c-erts-poll-" + suffix, 2 if number in (156, 157, 159) else 1, marker)
    block_alloc = platform_build.get("native_block_alloc") if platform_build else None
    block_cases = {}
    if args.erts_time_init and block_alloc:
        for number, suffix in ((169, "handoff"), (170, "resize-failed"), (171, "live-mbc"),
                               (172, "live-sbc"), (173, "assert"), (174, "worker-assert"),
                               (175, "runtime-stepback"), (176, "os-stepback-output-failed")):
            marker = ("ERTS BLOCK ALLOC common allocation resize free carriers worker exact join local stop PASS" if number == 169 else
                      "ERTS BLOCK ALLOC rejected preparation and resize retain original data exact join local stop PASS" if number == 170 else
                      "ERTS BLOCK ALLOC terminal failure retains real block carrier mutex and data PASS")
            block_cases[number] = ("c-erts-block-" + suffix, 2 if number in (169, 170, 174) else 1, marker)
    alloc_prereqs = platform_build.get("native_alloc_prereqs") if platform_build else None
    prereq_cases = {}
    if args.erts_time_init and alloc_prereqs:
        for number, suffix in ((177, "handoff"), (178, "resize-failed"), (179, "busy-goodfit"),
                               (180, "live-goodfit"), (181, "custom-goodfit"), (182, "bestfit-atoms"),
                               (183, "worker-goodfit-atoms"), (184, "timer-type"), (185, "diagnostic-failed")):
            marker = ("ERTS ALLOC PREREQS best address-best good fit common blocks timer sizes exact join stop PASS" if number == 177 else
                      "ERTS ALLOC PREREQS best address-best good fit failed resize retained data exact join stop PASS" if number == 178 else
                      "ERTS ALLOC PREREQS terminal failure retains strategies blocks carriers and mutexes PASS")
            prereq_cases[number] = ("c-erts-prereq-" + suffix, 2 if number in (177, 178, 183) else 1, marker)
    terminal_exit = platform_build.get("native_terminal_exit") if platform_build else None
    exit_cases = {}
    if args.erts_time_init and terminal_exit:
        for number, suffix in ((186, "scalars"), (187, "worker-zero"), (188, "flush-bounded"),
                               (189, "initialized-marker"), (190, "unsupported-format"),
                               (191, "diagnostic-failed"), (192, "orphan-epilogue")):
            exit_cases[number] = ("c-erts-exit-" + suffix, 2 if number == 187 else 1,
                "ERTS TERMINAL EXIT bounded request retains held mutex carrier block and data PASS")
    global_alloc = platform_build.get("native_global_alloc") if platform_build else None
    global_cases = {}
    if args.erts_time_init and global_alloc:
        for number, suffix in ((193, "handoff"), (194, "repeat"), (195, "worker"),
                               (196, "key-failed"), (197, "carrier-failed")):
            marker = ("ERTS GLOBAL ALLOC real early prefix typed dispatch preallocator exact join retained bootstrap owners PASS" if number == 193 else
                      "ERTS GLOBAL ALLOC rejected startup retains complete prefix tables registrations and backing PASS")
            global_cases[number] = ("c-erts-global-" + suffix, 2 if number in (193, 195) else 1, marker)
    errno_cases = {}
    if args.erts_time_init and global_alloc and global_alloc.get("native_errno"):
        for number, suffix in ((198, "concurrent"), (199, "unpublished-worker"),
                               (200, "repeat-lock"), (201, "lock-failed")):
            marker = ("ERTS ERRNO real cache full-width names concurrent hash growth stable pointers exact joins PASS" if number == 198 else
                      "ERTS ERRNO rejected lookup or lock preparation retains complete cache tables and backing PASS")
            errno_cases[number] = ("c-erts-errno-" + suffix, 3 if number == 198 else 2 if number == 199 else 1, marker)
    safe_hash_cases = {}
    if args.erts_time_init and global_alloc and global_alloc.get("native_safe_hash"):
        for number, suffix in ((202,"concurrent"),(203,"repeat"),(204,"worker"),
                               (205,"size"),(206,"mutex-failed"),(207,"growth-limit")):
            marker = ("ERTS SAFE HASH real registry concurrent growth exact joins erased entries retained runtime graph PASS" if number == 202 else
                      "ERTS SAFE HASH terminal rejection retains complete table locks entries and backing PASS")
            safe_hash_cases[number] = ("c-erts-safe-hash-"+suffix, 3 if number == 202 else 2 if number == 204 else 1, marker)
    pollset_cases = {}
    if args.erts_time_init and global_alloc and global_alloc.get("native_pollset"):
        pollset_cases = {
            208: ("c-erts-pollset-timers", 2, "ERTS POLLSET real timers fixed deadline interrupt exact tokens cancellation and CQ lease PASS"),
            209: ("c-erts-pollset-unclosed", 1, "ERTS POLLSET unclosed exit retains typed owner and accepted timer before terminal fence PASS"),
        }
    check_io = platform_build.get("native_check_io") if platform_build else None
    check_io_cases = {}
    if args.erts_time_init and check_io:
        for number, suffix in ((210,"regular"),(211,"repeat"),(212,"worker"),
                               (213,"mutex-failed"),(214,"backend-failed"),(215,"arguments"),(216,"dispatch-denied")):
            marker = ("ERTS CHECK IO real common init native one-shot poll interest retained timers exact joins and terminal stop PASS" if number == 210 else
                      "ERTS CHECK IO terminal rejection retains complete common graph and original backing PASS")
            check_io_cases[number] = ("c-erts-check-io-"+suffix, 2 if number in (210,212) else 1, marker)
    progress_init = platform_build.get("native_progress_init") if platform_build else None
    progress_cases = {}
    if args.erts_time_init and progress_init:
        for number, suffix in ((217,"regular"),(218,"repeat"),(219,"worker"),(220,"profile"),
                               (221,"roster-failed"),(222,"queue-failed"),(223,"prerequisite"),
                               (224,"managed-denied"),(225,"unmanaged-denied"),(226,"queue-repeat")):
            marker = ("ERTS PROGRESS INIT real roster queue allocator nested unmanaged delays exact joins and retained current PASS" if number == 217 else
                      "ERTS PROGRESS INIT terminal rejection retains complete roster queue prefix and original backing PASS")
            progress_cases[number] = ("c-erts-progress-init-"+suffix, 2 if number in (217,219) else 1, marker)
    late_startup = platform_build.get("native_late_startup") if platform_build else None
    late_cases = {}
    if args.erts_time_init and late_startup:
        for number, suffix in ((227,"regular"),(228,"repeat"),(229,"worker"),(230,"profile"),
                               (231,"event-failed"),(232,"errno-lock-failed"),(233,"msacc-lock-failed"),
                               (234,"msacc-key-failed"),(235,"prerequisite"),(236,"msacc-repeat")):
            marker = ("ERTS LATE STARTUP actual CPU fallback global allocator callbacks thread events errno and microstate early setup PASS" if number == 227 else
                      "ERTS LATE STARTUP terminal rejection retains complete topology thread event lock and key prefix PASS")
            late_cases[number] = ("c-erts-late-startup-"+suffix, 2 if number in (227,229) else 1, marker)
    capacity_cases = {}
    if args.erts_time_init and late_startup:
        for number, suffix in ((237,"regular"),(238,"submission-failed"),(239,"join-rejected"),(240,"event-failed")):
            marker = ("ERTS WORKER CAPACITY accepted high-slot failure retains complete cohort PASS" if number == 240 else
                      "ERTS WORKER CAPACITY eight participants broadcast high-slot events errno TSD exact joins and reuse PASS")
            capacity_cases[number] = ("c-erts-worker-capacity-"+suffix, 9, marker)
    sys_env = platform_build.get("native_sys_env") if platform_build else None
    env_cases = {}
    if args.erts_time_init and sys_env:
        for number, suffix in ((241,"regular"),(242,"repeat"),(243,"worker"),(244,"lock-failed"),
                               (245,"arguments"),(246,"prerequisite"),(247,"merge-failed"),(248,"import-failed")):
            marker = ("ERTS SYS ENV actual common tree bounded admission copied replacement merge worker locking and exact cleanup PASS" if number == 241 else
                      "ERTS SYS ENV terminal rejection retains complete environment and startup owners PASS")
            env_cases[number] = ("c-erts-sys-env-"+suffix, 3 if number == 241 else 2 if number == 243 else 1, marker)
    sys_init = platform_build.get("native_sys_init") if platform_build else None
    sys_init_cases = {}
    if args.erts_time_init and sys_init:
        for number, suffix in ((249,"regular"),(250,"repeat"),(251,"worker"),(252,"stream-failed"),
                               (253,"float-failed"),(254,"prerequisite"),(255,"float-phase")):
            marker = ("ERTS SYS INIT real float conversion isolated FP controls and status across worker waits exact joins PASS" if number == 249 else
                      "ERTS SYS INIT terminal rejection retains complete startup owners and FP state PASS")
            sys_init_cases[number] = ("c-erts-sys-init-"+suffix, 3 if number == 249 else 2 if number == 251 else 1, marker)
    early_init = platform_build.get("native_early_init") if platform_build else None
    early_cases = {}
    if args.erts_time_init and early_init:
        for number, suffix in ((256,"regular"),(257,"repeat"),(258,"worker"),(259,"profile"),
                               (260,"count"),(261,"io-boundary"),(262,"progress-boundary"),
                               (263,"late-boundary"),(264,"platform-boundary"),(265,"prefix-order")):
            marker = ("ERTS EARLY INIT integrated native startup shared arguments canonical lifetime real timer environment worker exact join PASS" if number == 256 else
                      "ERTS EARLY INIT terminal rejection retains same arguments complete accepted prefix and original backing PASS")
            early_cases[number] = ("c-erts-early-init-"+suffix, 2 if number in (256,258) else 1, marker)
    time_core = platform_build.get("native_time_core") if platform_build else None
    time_cases = {}
    if args.erts_time_init and time_core:
        for number, suffix in ((266,"regular"),(267,"repeat"),(268,"worker"),(269,"prerequisite"),
                               (270,"first-pool"),(271,"second-pool"),(272,"mutex"),(273,"rwlock"),
                               (274,"supervisor-order"),(275,"monitor"),(276,"demonitor")):
            marker = ("ERTS TIME CORE actual supervisor timer pools worker clocks finite deadlines retained sources and exact join PASS" if number == 266 else
                      "ERTS TIME CORE terminal rejection retains accepted pools locks clock graph sources and original backing PASS")
            time_cases[number] = ("c-erts-time-core-"+suffix, 2 if number in (266,268) else 1, marker)
    foundation = platform_build.get("native_vm_foundation") if platform_build else None
    foundation_cases = {}
    if args.erts_time_init and foundation:
        for number, suffix in ((277,"regular"),(278,"repeat"),(279,"worker"),(280,"mutex"),
                               (281,"literal"),(282,"reference-owner"),(283,"second-hash"),
                               (284,"second-lock"),(285,"time-order"),(286,"prerequisite")):
            marker = ("ERTS VM FOUNDATION actual literals growth counters concurrent raw identifiers shared time prefix and exact joins PASS" if number==277 else
                      "ERTS VM FOUNDATION terminal rejection retains accepted literals reference tables locks prefix and original backing PASS")
            foundation_cases[number] = ("c-erts-vm-foundation-"+suffix, 3 if number==277 else 2 if number==279 else 1, marker)
    process = platform_build.get("native_process_core") if platform_build else None
    process_cases = {}
    if args.erts_time_init and process:
        for number, suffix in ((287,"utf8"),(288,"latin1"),(289,"repeat"),(290,"worker"),
                               (291,"last-mutex"),(292,"exit-handler"),(293,"proclist"),
                               (294,"table-lock"),(295,"table-allocation"),(296,"prerequisite"),
                               (297,"parameters"),(298,"late-policy"),(299,"invalid-policy")):
            marker = ("ERTS PROCESS CORE actual filename policy process locks exit callback pool empty table free identifiers and exact join PASS" if number in (287,288) else
                      "ERTS PROCESS CORE terminal rejection retains accepted index locks callback pool table policy and original backing PASS")
            process_cases[number] = ("c-erts-process-core-"+suffix, 2 if number in (287,288,290) else 1, marker)
    layout = platform_build.get("native_scheduler_layout") if platform_build else None
    layout_cases = {}
    if args.erts_time_init and layout:
        for number, suffix in ((300,"regular"),(301,"repeat"),(302,"worker"),(303,"prerequisite"),
                               (304,"parameters"),(305,"first-pool"),(306,"last-runq-lock"),
                               (307,"last-sleep-block"),(308,"second-register"),(309,"aux-queues"),
                               (310,"migration"),(311,"suspend-lock"),(312,"port-key"),
                               (313,"port-busy-pool"),(314,"managed-rejected")):
            marker = ("ERTS SCHEDULER LAYOUT actual run queues sleep records registers shadow processes auxiliary queues pools and exact join PASS" if number==300 else
                      "ERTS SCHEDULER LAYOUT terminal rejection retains accepted pools run queues records callback bindings keys and original backing PASS")
            layout_cases[number] = ("c-erts-scheduler-layout-"+suffix, 2 if number in (300,302) else 1, marker)
    post = platform_build.get("native_post_scheduler") if platform_build else None
    post_cases = {}
    if args.erts_time_init and post:
        for number, suffix in ((315,"regular"),(316,"repeat"),(317,"worker"),(318,"prerequisite"),
                               (319,"topology-order"),(320,"gc-order"),(321,"topology-lock"),
                               (322,"scheduler-map"),(323,"callback"),(324,"group-map"),
                               (325,"dirty-lock"),(326,"request-pool"),(327,"heap-offset"),
                               (328,"heap-upper"),(329,"managed-rejected")):
            marker = ("ERTS POST SCHEDULER actual unbound topology GC tables statistics request pool heap normalization boundaries and exact join PASS" if number==315 else
                      "ERTS POST SCHEDULER terminal rejection retains topology lock maps private callbacks GC tables statistics pool and original backing PASS")
            post_cases[number] = ("c-erts-post-scheduler-"+suffix, 2 if number in (315,317) else 1, marker)
    code = platform_build.get("native_code_foundation") if platform_build else None
    code_cases = {}
    if args.erts_time_init and code:
        for number, suffix in ((330,"regular"),(331,"repeat"),(332,"worker"),(333,"prerequisite"),
                               (334,"debugger-order"),(335,"index-order"),(336,"fun-order"),
                               (337,"debugger-lock"),(338,"stage-permission"),(339,"fun-lock"),
                               (340,"last-hash"),(341,"last-directory"),(342,"managed-rejected"),
                               (343,"first-directory"),(344,"first-hash")):
            marker = ("ERTS CODE FOUNDATION actual debugger code permissions empty staged fun tables interpreter sentinel and exact join PASS" if number==330 else
                      "ERTS CODE FOUNDATION terminal rejection retains debugger permissions fun locks hashes directories callbacks and original backing PASS")
            code_cases[number] = ("c-erts-code-foundation-"+suffix, 2 if number in (330,332) else 1, marker)
    atoms = platform_build.get("native_atom_core") if platform_build else None
    atom_cases = {}
    if args.erts_time_init and atoms:
        for number, suffix in ((345,"regular"),(346,"repeat"),(347,"worker"),(348,"prerequisite"),
                               (349,"lock"),(350,"hash"),(351,"directory"),(352,"record"),
                               (353,"literal-growth"),(354,"first-segment"),(355,"second-segment"),
                               (356,"factory-mode"),(357,"factory-capacity"),(358,"managed-rejected"),
                               (359,"worker-create")):
            marker = ("ERTS ATOM CORE actual predefined atoms tagged literals startup encodings static binary factories worker lookup and exact join PASS" if number==345 else
                      "ERTS ATOM CORE terminal rejection retains atom lock hash directory private records literal reservations static factory and original backing PASS")
            atom_cases[number] = ("c-erts-atom-core-"+suffix, 2 if number in (345,347,359) else 1, marker)
    tables = platform_build.get("native_table_core") if platform_build else None
    table_cases = {}
    if args.erts_time_init and tables:
        for number, suffix in ((360,"regular"),(361,"repeat"),(362,"worker"),(363,"prerequisite"),
                               (364,"export-lock"),(365,"export-hash"),(366,"export-directory"),
                               (367,"record-lock"),(368,"record-hash"),(369,"record-directory"),
                               (370,"module-hash"),(371,"module-directory"),(372,"module-lock"),
                               (373,"register-lock"),(374,"register-hash"),(375,"message-pool"),
                               (376,"managed-rejected"),(377,"constructor-order")):
            marker = ("ERTS TABLE CORE actual empty exports records modules registration message pool worker lookup fallback ownership and exact join PASS" if number==360 else
                      "ERTS TABLE CORE terminal rejection retains staged locks hashes directories module locks registration pool and original backing PASS")
            table_cases[number] = ("c-erts-table-core-"+suffix, 2 if number in (360,362) else 1, marker)
    bifs = platform_build.get("native_bif_core") if platform_build else None
    bif_cases = {}
    if args.erts_time_init and bifs:
        for number, suffix in ((378,"regular"),(379,"repeat"),(380,"worker"),(381,"prerequisite"),
                               (382,"export-record"),(383,"export-literal"),(384,"export-segment"),
                               (385,"os-atom"),(386,"os-temporary"),(387,"os-literal"),(388,"flavor-capacity"),
                               (389,"managed-rejected"),(390,"info-order"),(391,"ddll-order"),
                               (392,"startup-create"),(393,"worker-create"),(394,"retained-os-temporary")):
            marker = ("ERTS BIF CORE actual startup exports shared fun literals process info native OS identity disabled DLL paths worker reads and exact join PASS" if number==378 else
                      "ERTS BIF CORE terminal rejection retains private exports shared fun literals hash prefixes OS temporaries literal locks and original backing PASS")
            bif_cases[number] = ("c-erts-bif-core-"+suffix, 2 if number in (378,380,393) else 1, marker)
    terms = platform_build.get("native_term_core") if platform_build else None
    term_cases = {}
    if args.erts_time_init and terms:
        for number, suffix in ((395,"regular"),(396,"portable-stack"),(397,"portable-stack-grow"),
                               (398,"internal-stack"),(399,"portable-unaligned"),(400,"internal-unaligned"),
                               (401,"map-scratch"),(402,"map-stack"),(403,"factory-capacity"),
                               (404,"worker-map"),(405,"uncorrected-iov")):
            marker = ("ERTS TERM CORE actual portable internal and sliced IOV hashes static flatmap HAMT constructors retained binary borrows worker reads and exact join PASS" if number==395 else
                      "ERTS TERM CORE uncorrected IOV flat=2893811518 split=1114824099 counterexample PASS" if number==405 else
                      "ERTS TERM CORE terminal rejection retains hash stacks map scratch factory regions binary borrows and original backing PASS")
            term_cases[number] = ("c-erts-term-core-"+suffix, 2 if number in (395,404) else 1, marker)
    storage = platform_build.get("native_code_storage") if platform_build else None
    storage_cases = {}
    if args.erts_time_init and storage:
        for number, suffix in ((406,"regular"),(407,"repeat"),(408,"worker"),(409,"prerequisite"),
                               (410,"catch-allocation"),(411,"range-allocation"),(412,"catch-order"),(413,"range-order"),
                               (414,"catch-start"),(415,"catch-end"),(416,"catch-cons"),(417,"catch-delete"),
                               (418,"range-start"),(419,"range-end"),(420,"range-update"),(421,"range-remove"),
                               (422,"catch-empty"),(423,"catch-staging-empty")):
            marker = ("ERTS CODE STORAGE actual catch pools empty code ranges literal scratch startup worker lookups and exact join PASS" if number==406 else
                      "ERTS CODE STORAGE terminal rejection retains catch vector empty range sets literal scratch worker borrow and original backing PASS")
            storage_cases[number] = ("c-erts-code-storage-"+suffix, 2 if number in (406,408) else 1, marker)
    values = platform_build.get("native_value_copy") if platform_build else None
    value_cases = {}
    if args.erts_time_init and values:
        for number, suffix in ((424,"regular"),(425,"size-stack"),(426,"size-stack-grow"),(427,"worker-size"),
                               (428,"lookup-stack"),(429,"lookup-stack-grow"),(430,"worker-lookup"),
                               (431,"copy-capacity"),(432,"worker-capacity")):
            marker = ("ERTS VALUE COPY actual flat sizing copying map lookups fun predicates binary reference census worker copies and exact join PASS" if number==424 else
                      "ERTS VALUE COPY terminal rejection retains traversal stacks copied regions binary references worker borrows and original backing PASS")
            value_cases[number] = ("c-erts-value-copy-"+suffix, 2 if number in (424,427,430,432) else 1, marker)
    io_queue = platform_build.get("native_io_queue") if platform_build else None
    io_queue_cases = {}
    if args.erts_time_init and io_queue:
        for number, suffix in ((433,"regular"),(434,"append-vector"),(435,"append-binaries"),
                               (436,"prepend-vector"),(437,"prepend-binaries"),(438,"append-snapshot"),(439,"prepend-snapshot"),
                               (440,"append-first-copy"),(441,"append-second-copy"),(442,"prepend-first-copy"),(443,"prepend-second-copy"),
                               (444,"append-copied-capacity"),(445,"prepend-copied-capacity"),(446,"bad-input"),(447,"worker-rejection"),
                               (448,"worker-retention"),(449,"uncorrected-prepend"),(450,"uncorrected-partial")):
            marker = ("ERTS IO QUEUE actual normal driver queues transactional copies unchanged inputs alias snapshots partial drains reference census worker handoff and consuming clear PASS" if number==433 else
                      "ERTS IO QUEUE terminal worker retains accepted queue buffers binary references input borrows join owner and original backing PASS" if number==448 else
                      "ERTS IO QUEUE uncorrected normal prepend publishes NULL backing and NULL payload PASS" if number==449 else
                      "ERTS IO QUEUE uncorrected append failure leaves published_bytes=10 reported_bytes=8 PASS" if number==450 else
                      "ERTS IO QUEUE transactional rejection preserves input prefix references and releases unpublished preparation PASS")
            io_queue_cases[number] = ("c-erts-io-queue-"+suffix, 2 if number in (433,447,448) else 1, marker)
    trace_metadata = platform_build.get("native_trace_metadata") if platform_build else None
    trace_cases = {}
    if args.erts_time_init and trace_metadata:
        for number, suffix in ((451,"regular"),(452,"repeat"),(453,"worker"),(454,"prerequisite"),
                               (455,"system-lock"),(456,"session-lock"),(457,"cleaner-lock"),(458,"tracer-lock"),
                               (459,"hash-header"),(460,"hash-buckets"),(461,"breakpoint-lock"),(462,"session-order"),
                               (463,"breakpoint-order"),(464,"full-init"),(465,"full-bif-init"),(466,"message"),
                               (467,"clear"),(468,"worker-full-init"),(469,"getter-order")):
            marker = ("ERTS TRACE METADATA actual legacy session locks empty tracer hash logger profile weak tuple breakpoint state worker reads and exact join PASS" if number==451 else
                      "ERTS TRACE METADATA terminal rejection retains session locks tracer hash breakpoint state worker borrow and original backing PASS")
            trace_cases[number] = ("c-erts-trace-metadata-"+suffix, 2 if number in (451,453,468) else 1, marker)
    process_values = platform_build.get("native_process_values") if platform_build else None
    process_value_cases = {}
    if args.erts_time_init and process_values:
        for number, suffix in ((470,"regular"),(471,"initial-array"),(472,"grow-array"),(473,"shrink-array"),
                               (474,"copy-scratch"),(475,"heap-fragment"),(476,"put-gc"),(477,"grow-gc"),
                               (478,"worker-retention"),(479,"worker-growth")):
            marker = ("ERTS PROCESS VALUES actual pseudo process dictionary growth shrink collision copy BIF budgets heap fragments worker handoff and cleanup PASS" if number==470 else
                      "ERTS PROCESS VALUES terminal rejection retains pseudo process dictionary heap fragments locks copy regions worker borrow and original backing PASS")
            process_value_cases[number] = ("c-erts-process-values-"+suffix, 2 if number in (470,478,479) else 1, marker)
    tuple_bifs = platform_build.get("native_tuple_bifs") if platform_build else None
    tuple_bif_cases = {}
    if args.erts_time_init and tuple_bifs:
        for number, suffix in ((480,"regular"),(481,"first-fragment"),(482,"second-fragment"),(483,"conversion-fragment"),
                               (484,"signal-accounting"),(485,"trap-order"),(486,"worker-retention"),(487,"worker-trap")):
            marker = ("ERTS TUPLE BIFS actual conversions updates copy oracle memory accounting fragments worker handoff and cleanup PASS" if number==480 else
                      "ERTS TUPLE BIFS terminal rejection retains input tuples dictionary copies fragment chain trap storage worker borrow and original backing PASS")
            tuple_bif_cases[number] = ("c-erts-tuple-bifs-"+suffix, 2 if number in (480,486,487) else 1, marker)
    iolist = platform_build.get("native_iolist") if platform_build else None
    iolist_cases = {}
    if args.erts_time_init and iolist:
        for number, suffix in ((488,"regular"),(489,"size-allocation"),(490,"size-reallocation"),
                               (491,"copy-allocation"),(492,"copy-reallocation"),(493,"worker-reallocation"),
                               (494,"worker-retention"),(495,"original-zero")):
            marker = ("ERTS IOLIST actual sizing conversion zero capacity binary views error prefixes stack disposal worker borrows and exact join PASS" if number==488 else
                      "ERTS IOLIST original zero capacity reports success for one byte PASS" if number==495 else
                      "ERTS IOLIST terminal rejection retains traversal stack input binaries output prefix worker borrow and original backing PASS")
            iolist_cases[number] = ("c-erts-iolist-"+suffix, 2 if number in (488,493,494) else 1, marker)
    literal_scan = platform_build.get("native_literal_scan") if platform_build else None
    literal_scan_cases = {}
    if args.erts_time_init and literal_scan:
        for number, suffix in ((496,"regular"),(497,"fragment-allocation"),(498,"block-release"),
                               (499,"literal-gc"),(500,"constructor"),(501,"worker-block"),(502,"worker-retention")):
            marker = ("ERTS LITERAL SCAN actual empty spans exception clearing heap fragment register scans reduction bound missing module worker borrow and exact join PASS" if number==496 else
                      "ERTS LITERAL SCAN terminal rejection retains real pseudo-process heap fragments register borrow reductions and original backing PASS")
            literal_scan_cases[number] = ("c-erts-literal-scan-"+suffix, 2 if number in (496,501,502) else 1, marker)
    code_lifecycle = platform_build.get("native_code_lifecycle") if platform_build else None
    code_lifecycle_cases = {}
    if args.erts_time_init and code_lifecycle:
        for number, suffix in ((503,"regular"),(504,"repeat"),(505,"worker-init"),(506,"trace-prerequisite"),
                               (507,"invalid-limit"),(508,"literal-lock"),(509,"counter-array"),(510,"wait-export"),
                               (511,"purge-lock"),(512,"purge-export"),(513,"early-get"),(514,"worker-retention"),
                               (515,"closed-exports"),(516,"early-set"),(517,"worker-exports")):
            marker = ("ERTS CODE LIFECYCLE actual locks counters two bounded exports purge defaults request limit worker atomics and exact join PASS" if number==503 else
                      "ERTS CODE LIFECYCLE terminal rejection retains literal and purge locks counter array export prefixes original backing and worker borrow PASS")
            code_lifecycle_cases[number] = ("c-erts-code-lifecycle-"+suffix, 2 if number in (503,505,514,517) else 1, marker)
    nfunc = platform_build.get("native_nfunc") if platform_build else None
    nfunc_cases = {}
    if args.erts_time_init and nfunc:
        for number, suffix in ((518,"regular"),(519,"wrapper-allocation"),(520,"psd-allocation"),
                               (521,"growth-allocation"),(522,"negative-arity"),(523,"large-arity"),
                               (524,"schedule"),(525,"live-psd"),(526,"worker-allocation"),
                               (527,"worker-retention"),(528,"original-owner")):
            marker = ("ERTS NFUNC actual zero maximum arity allocation reuse replacement root exclusion worker handoff wrapper destruction and empty PSD cleanup PASS" if number==518 else
                      "ERTS NFUNC original unused owner retains allocator poison before explicit repair and real cleanup PASS" if number==528 else
                      "ERTS NFUNC terminal rejection retains real Process PSD wrapper candidate old payload main lock worker borrow and original backing PASS")
            nfunc_cases[number] = ("c-erts-nfunc-"+suffix, 2 if number in (518,526,527) else 1, marker)
    guard_dispatch = platform_build.get("native_guard_dispatch") if platform_build else None
    guard_dispatch_cases = {}
    if args.erts_time_init and guard_dispatch:
        for number, suffix in ((529,"regular"),(530,"slice-allocation"),(531,"float-allocation"),
                               (532,"bigint-allocation"),(533,"length-trap"),(534,"length-error"),
                               (535,"worker-allocation"),(536,"worker-retention"),(537,"trap-init")):
            marker = ("ERTS GUARD DISPATCH actual generated bindings arithmetic predicates maps floats binary slices bit oracle worker borrows and exact join PASS" if number==529 else
                      "ERTS GUARD DISPATCH terminal rejection retains generated bindings trap storage real Process fragments input binary reduction state and worker borrow PASS")
            guard_dispatch_cases[number] = ("c-erts-guard-dispatch-"+suffix, 2 if number in (529,535,536) else 1, marker)
    env_bifs = platform_build.get("native_env_bifs") if platform_build else None
    env_bif_cases = {}
    if args.erts_time_init and env_bifs:
        for number, suffix in ((538,"regular"),(539,"temporary-allocation"),(540,"get-allocation"),
                               (541,"enumeration-allocation"),(542,"worker-allocation"),
                               (543,"worker-retention"),(544,"unix-pid")):
            marker = ("ERTS ENV BIFS actual launch terms Unicode byte fallback bounded conversion replacement rejection enumeration timestamp signal rejection worker and exact join PASS" if number==538 else
                      "ERTS ENV BIFS terminal rejection retains real environment lock tree conversion prefixes Process fragments input and worker borrow PASS")
            env_bif_cases[number] = ("c-erts-env-bifs-"+suffix, 2 if number in (538,542,543) else 1, marker)
    math_bifs = platform_build.get("native_math_bifs") if platform_build else None
    math_bif_cases = {}
    if args.erts_time_init and math_bifs:
        for number, suffix in ((545,"regular"),(546,"first-allocation"),(547,"late-allocation"),
                               (548,"worker-allocation"),(549,"worker-retention"),(550,"original-errno")):
            marker = ("ERTS MATH BIFS actual 24 functions numeric oracles integers subnormals signed zero error prefixes errno FP isolation worker and exact join PASS" if number==545 else
                      "ERTS MATH original errno control retains finite underflow float after ERANGE rejection and exact join PASS" if number==550 else
                      "ERTS MATH BIFS terminal rejection retains real Process float fragments numeric input FP state errno and worker borrow PASS")
            math_bif_cases[number] = ("c-erts-math-bifs-"+suffix, 2 if number in (545,548,549,550) else 1, marker)
    worker_cases.update(math_bif_cases)
    worker_cases.update(env_bif_cases)
    worker_cases.update(guard_dispatch_cases)
    worker_cases.update(nfunc_cases)
    worker_cases.update(code_lifecycle_cases)
    worker_cases.update(literal_scan_cases)
    worker_cases.update(iolist_cases)
    worker_cases.update(tuple_bif_cases)
    worker_cases.update(process_value_cases)
    worker_cases.update(trace_cases)
    worker_cases.update(io_queue_cases)
    worker_cases.update(value_cases)
    worker_cases.update(storage_cases)
    worker_cases.update(term_cases)
    worker_cases.update(bif_cases)
    worker_cases.update(table_cases)
    worker_cases.update(atom_cases)
    worker_cases.update(code_cases)
    worker_cases.update(post_cases)
    worker_cases.update(layout_cases)
    worker_cases.update(process_cases)
    worker_cases.update(foundation_cases)
    worker_cases.update(time_cases)
    worker_cases.update(early_cases)
    worker_cases.update(sys_init_cases)
    worker_cases.update(env_cases)
    worker_cases.update(capacity_cases)
    worker_cases.update(late_cases)
    worker_cases.update(progress_cases)
    worker_cases.update(check_io_cases)
    worker_cases.update(pollset_cases)
    worker_cases.update(safe_hash_cases)
    worker_cases.update(errno_cases)
    worker_cases.update(global_cases)
    worker_cases.update(exit_cases)
    worker_cases.update(prereq_cases)
    worker_cases.update(block_cases)
    worker_cases.update(poll_cases)
    worker_cases.update(afit_cases)
    worker_cases.update(unicode_cases)
    worker_cases.update(early_state_cases)
    worker_cases.update(alloc_fatal_cases)
    worker_cases.update(utils_cases)
    worker_cases.update(alcu_cases)
    worker_cases.update(sys_alloc_cases)
    worker_cases.update(sleep_cases)
    worker_cases.update(libc_cases)
    worker_cases.update(mutex_cases)
    worker_cases.update(tse_cases)
    worker_cases.update(header_cases)
    worker_cases.update(clock_cases)
    worker_profile_enabled = (args.native_workers or args.worker_libc or args.erts_mutex or args.erts_tse or
                              selected_headers or args.c_clock or args.erts_clock or args.erts_system_clock or args.erts_time_init)
    if args.selected_cases:
        if not worker_profile_enabled:
            parser.error("--case requires a worker-profile selection")
        unexpected = set(args.selected_cases) - worker_cases.keys()
        if unexpected:
            parser.error("case IDs are not in the selected worker profile: " + str(sorted(unexpected)))
        worker_cases = {number: spec for number, spec in worker_cases.items() if number in args.selected_cases}
    if worker_profile_enabled:
        if args.smp < 2:
            parser.error("worker fixtures need at least two guest CPUs")
        cases.extend((name, number) for number, (name, _, _) in worker_cases.items())
    abort_cases = (7, 9, 11, 13, 15, 20, 39, 41, 47, 49, 52, 54, 56, 58, 61, 66, 77, 78, 82, 91, 94, 95, 97, 98, 99, 100)
    if native_console:
        abort_cases += (102, 106, 107, 108)
    if native_sleep:
        abort_cases += (111, 112, 113, 114, 115)
    if alcu:
        abort_cases += (119, 120, 121, 122, 123, 124)
    if alloc_fatal:
        abort_cases += tuple(alloc_fatal_cases)
    if early_state:
        abort_cases += tuple(number for number in early_state_cases if number != 136)
    if afit_start:
        abort_cases += tuple(n for n in afit_cases if n != 145)
    if poll_wake:
        abort_cases += tuple(n for n in poll_cases if n not in (156, 157))
    if block_alloc:
        abort_cases += tuple(n for n in block_cases if n >= 171)
    if alloc_prereqs:
        abort_cases += tuple(n for n in prereq_cases if n >= 179)
    if terminal_exit:
        abort_cases += tuple(exit_cases)
    if global_alloc:
        abort_cases += tuple(n for n in global_cases if n != 193)
    abort_cases += tuple(n for n in errno_cases if n != 198)
    abort_cases += tuple(n for n in safe_hash_cases if n != 202)
    abort_cases += tuple(n for n in pollset_cases if n == 209)
    abort_cases += tuple(n for n in check_io_cases if n != 210)
    abort_cases += tuple(n for n in progress_cases if n != 217)
    abort_cases += tuple(n for n in env_cases if n != 241)
    abort_cases += (448,) if io_queue_cases else ()
    abort_cases += tuple(n for n in trace_cases if n != 451)
    abort_cases += tuple(n for n in process_value_cases if n != 470)
    abort_cases += tuple(n for n in tuple_bif_cases if n != 480)
    abort_cases += tuple(n for n in iolist_cases if n not in (488,495))
    abort_cases += tuple(n for n in literal_scan_cases if n != 496)
    abort_cases += tuple(n for n in code_lifecycle_cases if n != 503)
    abort_cases += tuple(n for n in nfunc_cases if n not in (518,528))
    abort_cases += tuple(n for n in guard_dispatch_cases if n != 529)
    abort_cases += tuple(n for n in env_bif_cases if n != 538)
    abort_cases += tuple(n for n in math_bif_cases if n not in (545,550))
    if args.erts_boot_probe_elf:
        abort_cases += (551,)
    abort_cases += tuple(n for n in value_cases if n != 424)
    abort_cases += tuple(n for n in storage_cases if n != 406)
    abort_cases += tuple(n for n in term_cases if n not in (395,405))
    abort_cases += tuple(n for n in bif_cases if n != 378)
    abort_cases += tuple(n for n in table_cases if n != 360)
    abort_cases += tuple(n for n in atom_cases if n != 345)
    abort_cases += tuple(n for n in code_cases if n != 330)
    abort_cases += tuple(n for n in post_cases if n != 315)
    abort_cases += tuple(n for n in layout_cases if n != 300)
    abort_cases += tuple(n for n in process_cases if n not in (287,288))
    abort_cases += tuple(n for n in foundation_cases if n != 277)
    abort_cases += tuple(n for n in time_cases if n != 266)
    abort_cases += tuple(n for n in early_cases if n != 256)
    abort_cases += tuple(n for n in sys_init_cases if n != 249)
    abort_cases += (240,) if capacity_cases else ()
    abort_cases += tuple(n for n in late_cases if n != 227)
    if not args.erts_boot_probe_only:
        cases += CASES[-1:]
    retirement_cases = {}
    retirement_images = [("parked", args.atomvm_shutdown_parked_elf)]
    retirement_images.extend(("busy", path) for path in args.atomvm_shutdown_busy_elf)
    for mode, image in retirement_images:
        if image is None:
            continue
        manifest = scheduler_manifest(image)
        count = manifest["schedulers"]
        if count not in ((1, 4) if mode == "busy" else (4,)):
            parser.error(f"Unsupported scheduler count for the {mode} retirement fixture: {count}")
        name, number = {
            ("busy", 4): ("avm-shutdown-busy", 26),
            ("parked", 4): ("avm-shutdown-parked", 27),
            ("busy", 1): ("avm-shutdown-busy-1", 28),
        }[mode, count]
        if number in retirement_cases:
            parser.error(f"Duplicate retirement fixture: {name}")
        if manifest.get("service_worker"):
            service_workers.add(number)
        scheduler_cases[number] = count
        retirement_cases[number] = mode
        vm_cases[number] = (name, image, f"{{m3_shutdown,{mode}}}")
        cases.append((name, number))
    if args.atomvm_node_shutdown and not retirement_cases:
        parser.error("--atomvm-node-shutdown requires at least one AtomVM shutdown fixture")
    def interrupted(_signal, _frame):
        raise SystemExit("C runtime campaign interrupted")
    signal.signal(signal.SIGTERM, interrupted)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    if args.rolling_deployment and (retirement_cases or performance_cases or service_workers or any(spec[1] for spec in vm_cases.values())):
        parser.error("--rolling-deployment supports sequential C/ERTS fixtures only")
    deployments = {name: (ROLLING_ARTIFACT, index+1) if args.rolling_deployment else (name, 1)
                   for index, (name, _) in enumerate(cases)}
    record = {"schema": "knytos.c-runtime-m1.v1", "cases": [], "negative_controls": [], "outcome": "running",
              "selected_profile_cases": args.selected_cases, "disk_size_mib": args.disk_size_mib}
    if boot_build:
        record["erts_boot_probe"] = {
            "workload": boot_workload,
            "build_manifest_sha256": digest(build_record),
            "unsigned_elf_sha256": boot_build["unsigned_elf_sha256"],
            "module_sha256": boot_build["module_sha256"],
            "erlang_preload_sha256": boot_build["erlang_preload_sha256"],
            "beam_module_executed": False,
            "orderly_shutdown_qualified": False,
        }
    record["rolling_deployment"] = {"enabled": args.rolling_deployment, "identity": ROLLING_ARTIFACT if args.rolling_deployment else None}
    def save():
        (output / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    def command(arguments, name, env=None, timeout=900, expected_failure=False):
        with (output / (name + ".txt")).open("w") as log:
            completed = subprocess.run([str(a) for a in arguments], cwd=ROOT, env=env,
                                       stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        if bool(completed.returncode) != expected_failure:
            raise RuntimeError(f"{name}: unexpected exit {completed.returncode}")
        return completed.returncode
    save()
    try:
        images = output / "bundle"
        images.mkdir()
        erts_library = output / "erts" / "libknytos_ethread.a"
        clock_library = output / "erts-clock" / "libknytos_erts_clock.a"
        if args.erts_time_init:
            if platform_build:
                clock_library = platform_root / "platform/libknytos_erts_clock.a"
                record["native_platform"] = platform_build
            else:
                command(["python3", ROOT / "ports/erts/build.py", "--platform-clock",
                         "--otp-source", args.otp_source, "--picolibc-source", args.picolibc_source,
                         "--output", clock_library], "erts-time-init-build")
        if args.erts_clock or args.erts_system_clock:
            command(["python3", ROOT / "ports/erts/build.py",
                     "--system-clock" if args.erts_system_clock else "--monotonic-clock",
                     "--picolibc-source", args.picolibc_source,
                     "--output", clock_library], "erts-clock-build")
        if args.worker_libc or args.erts_mutex or args.erts_tse:
            command(["python3", ROOT / "ports/erts/build.py",
                     "--picolibc-source", args.picolibc_source,
                     "--output", erts_library], "erts-library-build")
        if selected_headers:
            command(["python3", ROOT / "ports/erts/check-interface.py", "--upstream-header",
                     "--otp-source", args.otp_source, "--picolibc-source", args.picolibc_source,
                     "--output", erts_library.parent], "erts-header-build")
        for name, number in cases:
            if number in vm_cases:
                shutil.copyfile(vm_cases[number][1], images / (name + ".elf"))
                continue
            if number in worker_cases:
                if number in math_bif_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in math_bifs["original_dependencies_sha256" if number==550 else "dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Math BIF dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in math_bifs["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "acos", "asin", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/math-bifs.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in env_bif_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in env_bifs["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Environment BIF dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in env_bifs["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_knytos_env_alloc", "erts_thr_fatal_error", "abort",
                                   "erts_sys_rlock_global_osenv", "erts_sys_rwlock_global_osenv",
                                   "erts_sys_runlock_global_osenv", "erts_sys_rwunlock_global_osenv"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/env-bifs.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in guard_dispatch_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in guard_dispatch["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Guard dispatch dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in guard_dispatch["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_thr_fatal_error", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/guard-dispatch.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in nfunc_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in nfunc["original_dependencies_sha256" if number==528 else "dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Nfunc dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in nfunc["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_free", "erts_alcu_free_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/nfunc.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in code_lifecycle_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in code_lifecycle["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Code lifecycle dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in code_lifecycle["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "ethr_mutex_init", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/code-lifecycle.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in literal_scan_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in literal_scan["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Literal scan dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in literal_scan["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_thr_fatal_error", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/literal-scan.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in iolist_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in iolist["original_dependencies_sha256" if number==495 else "dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Iolist dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in iolist["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_realloc", "erts_alcu_realloc_ts", "erts_sys_free", "erts_alcu_free_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/iolist.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in tuple_bif_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in tuple_bifs["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Tuple BIF dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in tuple_bifs["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_thr_fatal_error", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/tuple-bifs.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in process_value_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in process_values["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Process values dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in process_values["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_realloc", "erts_alcu_realloc_ts", "erts_thr_fatal_error", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/process-values.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in trace_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in trace_metadata["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Trace metadata dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in trace_metadata["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "ethr_mutex_init", "ethr_rwmutex_init_opt", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/trace-metadata.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in io_queue_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in io_queue["uncorrected_dependencies_sha256" if number in (449,450) else "dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("I/O queue dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in io_queue["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_free", "erts_alcu_free_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/io-queue.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in value_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in values["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Value copy dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in values["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_realloc", "erts_alcu_realloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/value-copy.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in storage_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in storage["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Code storage dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in storage["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/code-storage.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in term_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in terms["uncorrected_dependencies_sha256" if number==405 else "dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Term core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in terms["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_sys_realloc", "erts_alcu_realloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/term-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in bif_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in bifs["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("BIF core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in bifs["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_alcu_alloc_ts", "erts_knytos_literal_chunk_alloc", "os_flavor", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/bif-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in table_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in tables["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Table core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in tables["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_rwmutex_init_opt", "erts_sys_alloc", "erts_alcu_alloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/table-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in atom_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in atoms["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Atom core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in atoms["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_rwmutex_init_opt", "erts_sys_alloc", "erts_alcu_alloc_ts", "erts_knytos_literal_chunk_alloc", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/atom-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in code_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in code["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Code foundation dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in code["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_mutex_init", "ethr_rwmutex_init_opt", "erts_sys_alloc", "erts_alcu_alloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/code-foundation.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in post_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in post["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Post-scheduler dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in post["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_alloc_permanent_aligned", "ethr_mutex_init", "ethr_rwmutex_init_opt", "erts_sys_alloc", "erts_alcu_alloc_ts", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/post-scheduler.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in layout_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in layout["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Scheduler layout dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in layout["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_alloc_permanent_aligned", "ethr_mutex_init", "ethr_tsd_key_create", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/scheduler-layout.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in process_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in process["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Process core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in process["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_alloc_permanent_aligned", "ethr_mutex_init", "ethr_rwmutex_init_opt", "ethr_install_exit_handler", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/process-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in foundation_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in foundation["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("VM foundation dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in foundation["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_knytos_literal_chunk_alloc", "erts_alloc_permanent_aligned", "ethr_mutex_init", "ethr_rwmutex_init_opt", "hash_init", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/vm-foundation.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in time_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in time_core["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common time core dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in time_core["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sspa_create", "ethr_mutex_init", "ethr_rwmutex_init_opt", "knytos_pollset_wait", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/time-core.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in early_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in early_init["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Integrated early initialization dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in early_init["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_init_check_io", "erts_thr_progress_init", "ethr_late_init", "erl_sys_args", "erl_sys_init", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/early-init.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in sys_init_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in sys_init["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("System initialization dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in sys_init["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("setvbuf", "erts_knytos_init_float", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/sys-init.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in env_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in sys_env["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("System environment dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in sys_env["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_knytos_env_alloc", "erts_osenv_put_native", "ethr_rwmutex_init_opt", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/sys-env.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in capacity_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in late_startup["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Worker capacity dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in late_startup["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("knytos_thread_start", "knytos_thread_join", "knytos_event_create", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/worker-capacity.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in late_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in late_startup["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Late startup dependency identity mismatch: " + path)
                        libraries.extend(("--library",path))
                    for include in late_startup["include_directories"]:
                        libraries.extend(("--include",include))
                    for symbol in ("ethr_late_init", "erts_early_init_cpu_topology", "knytos_event_create",
                                   "ethr_rwmutex_init_opt", "ethr_rwmutex_destroy", "ethr_tsd_key_create",
                                   "erts_sys_realloc", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap="+symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/late-startup.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue

                if number in progress_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in progress_init["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Progress startup dependency identity mismatch: " + path)
                        libraries.extend(("--library",path))
                    for include in progress_init["include_directories"]:
                        libraries.extend(("--include",include))
                    for symbol in ("erts_alloc_permanent_aligned", "ethr_mutex_destroy", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap="+symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/progress-init.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue

                if number in check_io_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in check_io["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Check-I/O dependency identity mismatch: " + path)
                        libraries.extend(("--library",path))
                    for include in check_io["include_directories"]:
                        libraries.extend(("--include",include))
                    for symbol in ("ethr_mutex_init", "ethr_mutex_destroy", "knytos_pollset_create", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap="+symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/check-io.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in global_cases or number in errno_cases or number in safe_hash_cases or number in pollset_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in global_alloc["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Global allocator dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in global_alloc["include_directories"]:
                        libraries.extend(("--include", include))
                    symbols = (() if number in pollset_cases else
                               ("ethr_mutex_init", "ethr_mutex_destroy", "knytos_console_write", "abort")
                               if number in safe_hash_cases else
                               ("ethr_rwmutex_init_opt", "ethr_rwmutex_destroy", "knytos_console_write", "abort")
                               if number in errno_cases else
                               ("ethr_tsd_key_create", "erts_alcu_start", "erts_sspa_create", "erts_sys_aligned_alloc",
                                "erts_sys_aligned_free", "erts_sys_realloc", "knytos_console_write", "abort"))
                    for symbol in symbols:
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    source = "pollset.c" if number in pollset_cases else "safe-hash.c" if number in safe_hash_cases else "errno.c" if number in errno_cases else "global-alloc.c"
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests" / source,
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in exit_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in terminal_exit["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Terminal exit dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in terminal_exit["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_aligned_free", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/terminal-exit.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in prereq_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in alloc_prereqs["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Allocator prerequisite dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in alloc_prereqs["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_sys_realloc", "erts_sys_free",
                                   "erts_nif_get_module", "erts_get_monotonic_time", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/alloc-prereqs.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in block_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in block_alloc["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common block API dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in block_alloc["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("erts_sys_alloc", "erts_sys_realloc", "erts_sys_free",
                                   "erts_nif_get_module", "erts_get_monotonic_time", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/block-alloc.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in poll_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in poll_wake["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Native poll-wake dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in poll_wake["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("knytos_event_create", "knytos_event_destroy", "knytos_event_set",
                                   "knytos_event_reset", "knytos_event_wait_on", "ethr_mutex_destroy",
                                   "erts_sys_aligned_free", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/poll-wake.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in afit_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in afit_start["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Adaptive-fit dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in afit_start["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_mutex_init", "ethr_mutex_destroy", "erts_sys_aligned_alloc",
                                   "strlen", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/afit-start.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in unicode_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in unicode["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common Unicode dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in unicode["include_directories"]:
                        libraries.extend(("--include", include))
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/unicode.c",
                             "--service-worker", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in early_state_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in early_state["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common early-state dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in early_state["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_tsd_key_create", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/early-state.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in alloc_fatal_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in alloc_fatal["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common allocation fatal dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in alloc_fatal["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/alloc-fatal.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in utils_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "ERTS_KNYTOS_UTILS",
                                 "--define", "HAVE_CONFIG_H", "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    variant = utils["variants"]["regular" if number == 127 else "reentrant"]
                    for path, expected in variant["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common utility dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in utils["include_directories"]:
                        libraries.extend(("--include", include))
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/common-utils.c",
                             "--service-worker", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in alcu_cases:
                    libraries = ["--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "HAVE_CONFIG_H",
                                 "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for path, expected in alcu["dependencies_sha256"].items():
                        if digest(Path(path)) != expected:
                            raise RuntimeError("Common allocator bootstrap dependency identity mismatch: " + path)
                        libraries.extend(("--library", path))
                    for include in alcu["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("ethr_mutex_init", "knytos_mutex_create", "knytos_console_write", "abort"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/alcu-init.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in sys_alloc_cases:
                    archive = Path(sys_alloc["archive_path"])
                    if digest(archive) != sys_alloc["archive_sha256"]:
                        raise RuntimeError("Native system allocator archive identity mismatch")
                    libraries = ["--library", archive, "--define", "ERTS_KNYTOS_SYS_ALLOC", "--define", "HAVE_CONFIG_H",
                                 "--define", "USE_THREADS", "--define", "_GNU_SOURCE"]
                    for include in sys_alloc["include_directories"]:
                        libraries.extend(("--include", include))
                    for symbol in ("malloc", "realloc", "knytos_aligned_alloc"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/sys-alloc.c",
                             "--service-worker", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                if number in sleep_cases:
                    variant = platform_build["native_internal"]["archives"]["regular" if number == 110 else "reentrant"]
                    archive = Path(variant["path"])
                    if digest(archive) != variant["sha256"]:
                        raise RuntimeError("Native sleep archive identity mismatch")
                    libraries = ["--library", archive, "--include", platform_root / "otp/erts/include/internal"]
                    for symbol in ("abort", "knytos_clock_monotonic_ns", "knytos_thread_wait", "knytos_console_write"):
                        libraries.append("--linker-argument=--wrap=" + symbol)
                    command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/erts/tests/sleep.c",
                             "--worker-libc", "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                             "--output", images / (name + ".elf"), *libraries], name + "-build")
                    continue
                source = {17: "sync.c", 18: "rwlock.c", 37: "events.c"}.get(number, "workers.c")
                profile = "--native-workers"
                if number in libc_cases or number in mutex_cases or number in tse_cases or number in header_cases:
                    source = "tsd-cleanup.c" if number in (38, 39) else "worker-libc.c"
                    profile = "--worker-libc"
                if number in clock_cases:
                    source = "realtime-sample.c" if number in (87, 88) else "realtime.c"
                    profile = "--service-worker"
                if number == 86:
                    profile = "--worker-libc"
                source = {40: ROOT / "ports/erts/tests/event.c",
                          41: ROOT / "ports/erts/tests/event.c",
                          42: ROOT / "ports/erts/tests/tsd.c",
                          43: ROOT / "ports/erts/tests/thread.c",
                          44: ROOT / "ports/erts/tests/detached.c",
                          45: ROOT / "ports/erts/tests/names.c",
                          46: ROOT / "ports/erts/tests/exit.c",
                          47: ROOT / "ports/erts/tests/exit.c",
                          48: ROOT / "ports/erts/tests/exit-handlers.c",
                          49: ROOT / "ports/erts/tests/exit-handlers.c",
                          50: ROOT / "ports/erts/tests/exit-handlers.c",
                          51: ROOT / "ports/erts/tests/mutex.c",
                          52: ROOT / "ports/erts/tests/mutex.c",
                          53: ROOT / "ports/erts/tests/condition.c",
                          54: ROOT / "ports/erts/tests/condition.c",
                          55: ROOT / "ports/erts/tests/rwmutex.c",
                          56: ROOT / "ports/erts/tests/rwmutex.c",
                          57: ROOT / "ports/erts/tests/locks.c",
                          58: ROOT / "ports/erts/tests/locks.c",
                          59: ROOT / "ports/erts/tests/init.c",
                          60: ROOT / "ports/erts/tests/init.c",
                          61: ROOT / "ports/erts/tests/init.c",
                          62: ROOT / "ports/erts/tests/stacklimit.c",
                          63: ROOT / "ports/erts/tests/atomics.c",
                          64: ROOT / "ports/erts/tests/ts-event.c",
                          65: ROOT / "ports/erts/tests/ts-event.c",
                          66: ROOT / "ports/erts/tests/ts-event.c",
                          67: ROOT / "ports/erts/tests/ts-config.c",
                          68: ROOT / "ports/erts/tests/ts-config.c",
                          69: ROOT / "ports/erts/tests/ts-event.c",
                          70: ROOT / "ports/erts/tests/barriers.c",
                          71: ROOT / "ports/erts/tests/barriers.c",
                          72: ROOT / "ports/erts/tests/dw-atomics.c",
                          73: ROOT / "ports/erts/tests/dw-atomics.c",
                          74: ROOT / "ports/erts/tests/atomic-info.c",
                          75: ROOT / "ports/erts/tests/atomic-info.c",
                          76: ROOT / "ports/erts/tests/diagnostics.c",
                          77: ROOT / "ports/erts/tests/diagnostics.c",
                          78: ROOT / "ports/erts/tests/diagnostics.c",
                          79: ROOT / "ports/erts/tests/diagnostics.c",
                          80: ROOT / "ports/erts/tests/bootstrap.c",
                          81: ROOT / "ports/erts/tests/bootstrap.c",
                          82: ROOT / "ports/erts/tests/bootstrap.c",
                          83: ROOT / "ports/erts/tests/bootstrap.c",
                          86: ROOT / "ports/erts/tests/monotonic.c",
                          89: ROOT / "ports/erts/tests/system-time.c",
                          90: ROOT / "ports/erts/tests/system-time.c",
                          91: ROOT / "ports/erts/tests/system-time.c",
                          92: ROOT / "ports/erts/tests/time-init.c",
                          93: ROOT / "ports/erts/tests/time-init.c",
                          94: ROOT / "ports/erts/tests/time-init.c",
                          95: ROOT / "ports/erts/tests/time-init.c",
                          96: ROOT / "ports/erts/tests/pre-init.c",
                          97: ROOT / "ports/erts/tests/pre-init.c",
                          98: ROOT / "ports/erts/tests/pre-init.c",
                          99: ROOT / "ports/erts/tests/pre-init.c",
                          100: ROOT / "ports/erts/tests/pre-init.c",
                          101: ROOT / "ports/erts/tests/internal-cpu.c",
                          102: ROOT / "ports/erts/tests/internal-cpu.c",
                          103: ROOT / "ports/erts/tests/internal-cpu.c",
                          104: ROOT / "ports/erts/tests/console.c",
                          105: ROOT / "ports/erts/tests/console.c",
                          106: ROOT / "ports/erts/tests/console.c",
                          107: ROOT / "ports/erts/tests/console.c",
                          108: ROOT / "ports/erts/tests/internal-cpu.c"}.get(number, ROOT / "ports/libc/tests" / source)
                libraries = (["--library", erts_library, "--include", ROOT / "ports/erts"]
                             if number in (43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83) else [])
                if number in (86, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108):
                    libraries = ["--library", clock_library, "--include", ROOT / "ports/erts"]
                if number in (92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108):
                    if platform_build:
                        if platform_build.get("native_time"):
                            calendar_library = platform_root / "time-supervisor/libknytos_erts_calendar.a"
                            if digest(calendar_library) != platform_build["native_time"]["archive_sha256"]:
                                raise RuntimeError("Native common calendar archive identity mismatch")
                            libraries.extend(("--library", calendar_library,
                                              "--include", ROOT / "ports/erts/tests",
                                              "--define", "KNYTOS_ERTS_CALENDAR_CHECK"))
                        if number in (96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108):
                            pre_init = platform_build["native_pre_init"]
                            for path, expected_hash in pre_init["libraries_sha256"].items():
                                if digest(Path(path)) != expected_hash:
                                    raise RuntimeError("Native pre-init dependency identity mismatch: " + path)
                                if Path(path) not in (calendar_library, clock_library):
                                    libraries.extend(("--library", Path(path)))
                            for include in pre_init["include_directories"]:
                                libraries.extend(("--include", include))
                        if number in (101, 102, 103, 104, 105, 106, 107, 108):
                            internal = platform_build["native_internal"]
                            variant = internal["archives"]["regular" if number in (103, 105) else "reentrant"]
                            for path, expected_hash in ((variant["path"], variant["sha256"]),
                                                        (internal["cpu_archive"], internal["cpu_archive_sha256"])):
                                if digest(Path(path)) != expected_hash:
                                    raise RuntimeError("Native internal dependency identity mismatch: " + path)
                                libraries.extend(("--library", Path(path)))
                            libraries.append("--linker-argument=--wrap=malloc")
                            if native_console:
                                libraries.extend(("--define", "KNYTOS_ERTS_CONSOLE_CHECK"))
                                if number in (101, 102, 103, 108):
                                    libraries.extend(("--linker-argument=--wrap=abort",
                                                      "--linker-argument=--wrap=knytos_console_write"))
                                else:
                                    libraries.extend(("--linker-argument=--wrap=fputc", "--linker-argument=--wrap=fwrite"))
                        for include in platform_build["include_directories"]:
                            libraries.extend(("--include", include))
                        libraries.extend(("--define", "HAVE_CONFIG_H", "--define", "USE_THREADS",
                                          "--define", "_GNU_SOURCE", "--define", "KNYTOS_ERTS_PLATFORM_CHECK"))
                        # OTP's headers intentionally leave unused wrapper
                        # parameters. Scope these two -Wextra diagnostics to
                        # those upstream headers; keep fixture errors fatal.
                        original = source.read_text()
                        anchor = '#include "erts_time_init.h"'
                        assert original.count(anchor) == 1
                        source = output / (name + "-native.c")
                        source.write_text(original.replace(anchor,
                            '#include "config.h"\n#pragma GCC diagnostic push\n'
                            '#pragma GCC diagnostic ignored "-Wunused-parameter"\n'
                            '#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"\n'
                            '#include "sys.h"\n#pragma GCC diagnostic pop\n' + anchor))
                    else:
                        libraries.extend(("--include", clock_library.with_suffix(".build") / "time-contract",
                                          "--define", "KNYTOS_ERTS_TIME_CONTRACT_PROBE"))
                if number in header_cases:
                    original = source.read_text()
                    anchor = '#include "knytos_ethread.h"'
                    assert original.count(anchor) == 1, source
                    selected = output / "erts" / (name + ".c")
                    selected.write_text(original.replace(anchor, '#include "header-profile.h"\n'
                        '#include "ethread.h"\n#include "knytos/ethr_extensions.h"'))
                    source = selected
                    libraries.extend(("--include", erts_library.parent,
                                      "--include", erts_library.parent / "otp/erts/include/internal",
                                      "--include", ROOT / "ports/erts/tests",
                                      "--define", "ETHR_TRY_INLINE_FUNCS=1"))
                    if number in (69, 71, 73, 75, 77, 79, 83):
                        libraries.extend(("--define", "DEBUG"))
                command(["python3", ROOT / "ports/libc/build.py", source,
                         profile, "--define", f"CASE={64 if number == 69 else 76 if number == 79 else 80 if number == 83 else number}",
                         "--picolibc-source", args.picolibc_source,
                         "--output", images / (name + ".elf"), *libraries], name + "-build")
                if number in (70, 71):
                    command(["python3", ROOT / "ports/erts/check-barriers.py",
                             "--elf", images / (name + ".elf"),
                             "--output", output / (name + "-codegen.json")], name + "-codegen-check")
                if number in (72, 73):
                    command(["python3", ROOT / "ports/erts/check-dw-atomics.py",
                             "--elf", images / (name + ".elf"),
                             "--output", output / (name + "-codegen.json")], name + "-codegen-check")
                continue
            command(["python3", ROOT / "ports/libc/build.py", ROOT / ("ports/libc/tests/empty.c" if number == 8 else "ports/libc/tests/suite.c"),
                     *(["--worker-libc"] if number == 600 else []),
                     "--define", f"CASE={number}", "--picolibc-source", args.picolibc_source,
                     "--output", images / (name + ".elf")], name + "-build")
        if args.shutdown_request:
            command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/libc/tests/suite.c",
                     "--define", "CASE=0", "--picolibc-source", args.picolibc_source,
                     "--output", images / "c-shutdown-successor.elf"], "c-shutdown-successor-build")
        if boot_workload == "service" and (not args.erts_node_shutdown or overlap_stop_probe):
            successor_build = ([ROOT / "ports/erts/tests/rpc-successor.c", "--service-worker"]
                               if args.erts_late_reply else [ROOT / "ports/libc/tests/suite.c", "--define", "CASE=0"])
            command(["python3", ROOT / "ports/libc/build.py", *successor_build,
                     "--picolibc-source", args.picolibc_source,
                     "--output", images / "erts-service-successor.elf"], "erts-service-successor-build")
        for source, diagnostic in (("tls-rejected.c", "TLS is unsupported"),
                                   ("unsupported-rejected.c", "undefined symbol: open")):
            if args.erts_boot_probe_only:
                break
            name = source.removesuffix(".c")
            command(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/libc/tests" / source,
                     "--picolibc-source", args.picolibc_source, "--output", output / (name + ".elf")],
                    name, expected_failure=True)
            assert diagnostic in (output / (name + ".txt")).read_text(), name
            record["negative_controls"].append({"name": name, "expected_diagnostic": diagnostic, "passed": True})
        record["resource_policy"] = {"path": str(resource_policy), "sha256": digest(resource_policy)}
        trace_flags = ["--scheduler-trace", "--timeout", "60"] if args.erts_wait_trace else []
        command([ROOT / "scripts/run-aarch64.sh", "release", "--minimal", "--build-only", "--instance", "cabi-m1", *trace_flags],
                "baseline-build", env=dict(os.environ, KNYTOS_RESOURCE_POLICY=str(resource_policy)))
        if digest(resource_policy) != record["resource_policy"]["sha256"]:
            raise RuntimeError("resource policy changed during the kernel build")
        signer = ROOT / "target/debug/cluster-sign"
        key = ROOT / "tools/cluster-sign/dev-key.hex"
        if args.atomvm_active_cancel_elf or rpc_stop_probe:
            service_target = ROOT / "crates/knytos-services/target"
            command(["cargo", "build", "--locked", "-p", "knytos-app", "--features", "test-support",
                     "--example", "atomvm_cancel_fixture", "--target", "crates/knytos-services/aarch64-unknown-none.json",
                     "--target-dir", service_target, "--release", "-Z", "build-std=core,alloc"],
                    HOLD_SERVICE + "-build")
            hold_image = images / (HOLD_SERVICE + ".elf")
            shutil.copyfile(service_target / "aarch64-unknown-none/release/examples/atomvm_cancel_fixture", hold_image)
            command([signer, "elf-sign", hold_image, HOLD_SERVICE, key, "service", "1", "1", "0x7", "-"],
                    HOLD_SERVICE + "-sign")
            command([signer, "deployment-sign", output / (HOLD_SERVICE + ".cdep"), HOLD_SERVICE,
                     "fixture/" + HOLD_SERVICE, hold_image, "0", "1", "16", "1", "5000", key,
                     "m4.hold=publish"], HOLD_SERVICE + "-descriptor")
            if args.atomvm_active_cancel_elf:
                hold_replacement = output / (HOLD_SERVICE + "-replacement.cdep")
                command([signer, "deployment-sign", hold_replacement, HOLD_SERVICE,
                         "fixture/" + HOLD_SERVICE, hold_image, "0", "2", "16", "1", "5000", key,
                         "m4.hold=publish"], HOLD_SERVICE + "-replacement-descriptor")
        for name, number in cases:
            identity, generation = deployments[name]
            image = images / (name + ".elf")
            command([signer, "elf-sign", image, identity, key, "service", "1", "1", "0x7", "-"], name + "-sign")
            thread_limit = (2 if number in service_workers else
                            worker_cases[number][1] if number in worker_cases else scheduler_cases.get(number, 1))
            if number == 551:
                thread_limit = 8
            grants = ["m4.missing=call"] if number in service_workers and number != active_cancel_case else []
            if number == 551:
                grants.append("time=call")
                grants.extend("--env=" + entry for entry in args.erts_service_env)
            if number == service_case:
                grants.extend(("time=call", "observe=call"))
            if number in (84, 87, 89, 92, 96, 97, 98, 100, 101, 103, 104, 105, 107):
                grants.append("time=call")
            if number in global_cases or number in errno_cases or number in safe_hash_cases or number in pollset_cases or number in check_io_cases or number in progress_cases or number in late_cases or number in capacity_cases or number in env_cases or number in sys_init_cases or number in early_cases or number in time_cases or number in foundation_cases or number in process_cases or number in layout_cases or number in post_cases or number in code_cases or number in atom_cases or number in table_cases or number in bif_cases or number in term_cases or number in storage_cases or number in value_cases or number in io_queue_cases or number in trace_cases or number in process_value_cases or number in tuple_bif_cases or number in iolist_cases or number in literal_scan_cases or number in code_lifecycle_cases or number in nfunc_cases or number in guard_dispatch_cases or number in env_bif_cases or number in math_bif_cases:
                grants.append("time=call")
            if number in env_bif_cases:
                grants.extend(("--env=CFG_TEXT=hello", "--env=EMPTY=", "--env=UTF8=café"))
            if number in (256,264):
                grants.append("--env=EARLY_LABEL=integrated")
            if number == 249:
                grants.append("--env=FLOAT_LABEL=native-platform")
            if number in (241,248):
                grants.extend(("--env=LAUNCH_GREETING=native-\u03bb", "--env=EMPTY="))
            if number == active_cancel_case or (number == 551 and rpc_stop_probe):
                grants.append("m4.hold=call")
            if number in retirement_cases and number in service_workers:
                grants.append("time=call")
            grace_ms = 5000
            if number == 551 and boot_workload == "service":
                grace_ms = (overlap_grace_ms or OTP_GRACE_MS) if stop_probe else 0
            command([signer, "deployment-sign", output / (name + ".cdep"), identity, "fixture/" + name,
                     image, "0", str(generation), "64" if number in vm_cases else "16",
                     thread_limit, str(grace_ms), key, *grants], name + "-descriptor")
            if number in retirement_cases and not args.atomvm_node_shutdown:
                command([signer, "deployment-sign", output / (name + "-replacement.cdep"),
                         name, "fixture/" + name, image, "0", "2", "64", thread_limit, "5000", key, *grants],
                        name + "-replacement-descriptor")
        if args.shutdown_request:
            image = images / "c-shutdown-successor.elf"
            command([signer, "elf-sign", image, "c-shutdown-request", key, "service", "1", "1", "0x7", "-"],
                    "c-shutdown-successor-sign")
            command([signer, "deployment-sign", output / "c-shutdown-successor.cdep", "c-shutdown-request",
                     "fixture/c-shutdown-successor", image, "0", "2", "16", "1", "5000", key],
                    "c-shutdown-successor-descriptor")
        if boot_workload == "service" and (not args.erts_node_shutdown or overlap_stop_probe):
            image = images / "erts-service-successor.elf"
            command([signer,"elf-sign",image,"erts-boot-probe",key,"service","1","1","0x7","-"],
                    "erts-service-successor-sign")
            command([signer,"deployment-sign",output / "erts-service-successor.cdep","erts-boot-probe",
                     "fixture/erts-service-successor",image,"0","2","16","2" if args.erts_late_reply else "1",
                     "0",key, *(["m4.hold=call"] if args.erts_late_reply else [])],
                    "erts-service-successor-descriptor")
        signature_control = "erts-boot-probe" if args.erts_boot_probe_only else "c-hello"
        tampered = bytearray((images / (signature_control + ".elf")).read_bytes())
        command([signer, "elf-verify", images / (signature_control + ".elf"), deployments[signature_control][0],
                 "3ddc95c26bd5f4022d95a4c6c8d074f577f11af7873e527b018b21be2c035463"], "signature-accepted")
        # Change a covered executable byte while keeping a well-formed ELF.
        import struct
        phoff = struct.unpack_from("<Q", tampered, 32)[0]
        text_offset = struct.unpack_from("<Q", tampered, phoff + 8)[0]
        tampered[text_offset] ^= 1
        (output / "tampered.elf").write_bytes(tampered)
        command([signer, "elf-verify", output / "tampered.elf", deployments[signature_control][0],
                 "3ddc95c26bd5f4022d95a4c6c8d074f577f11af7873e527b018b21be2c035463"],
                "signature-rejected", expected_failure=True)
        record["negative_controls"].append({"name": "signature-rejected", "passed": True})
        for image in (ROOT / "target/embedded-services/aarch64-unknown-none-minimal").glob("*.elf"):
            shutil.copyfile(image, images / image.name)
        disk_bundle = images
        if args.rolling_deployment or boot_workload == "service" or args.shutdown_request:
            # Keep immutable signed versions of one logical artifact available
            # simultaneously. The agent independently verifies digest + name.
            disk_bundle = output / "disk-bundle"
            disk_bundle.mkdir()
            fixture_names = {name + ".elf" for name, _ in cases}
            if rpc_stop_probe:
                fixture_names.add(HOLD_SERVICE + ".elf")
            if args.shutdown_request:
                fixture_names.add("c-shutdown-successor.elf")
            if boot_workload == "service" and (not args.erts_node_shutdown or overlap_stop_probe):
                fixture_names.add("erts-service-successor.elf")
            for image in images.glob("*.elf"):
                cache_name = "sha256-" + digest(image) + ".elf" if image.name in fixture_names else image.name
                shutil.copyfile(image, disk_bundle / cache_name)
        command(["python3", ROOT / "scripts/make-nvme-image.py", output / "disk.img", disk_bundle,
                 "--size-mib", args.disk_size_mib], "disk")
        boot = ROOT / "os-images/knytos-aarch64-release-cabi-m1-minimal.img"
        shutil.copyfile(boot, output / "boot.img")
        command(["mcopy", "-i", output / "boot.img", "::/knytos", output / "kernel.elf"], "extract-kernel")
        # Immutable debugger symbols describe the selected payload, not a later build.
        llvm = Path(subprocess.check_output(["rustc", "--print", "sysroot"], cwd=ROOT, text=True).strip())
        host = subprocess.check_output(["rustc", "-vV"], cwd=ROOT, text=True).split("host: ")[1].splitlines()[0]
        symbols = subprocess.check_output([llvm / "lib/rustlib" / host / "bin/llvm-nm", "--print-size", "--demangle", output / "kernel.elf"], text=True)
        (output / "kernel.symbols").write_text(symbols)
        qemu = str(args.qemu_binary.resolve()) if args.qemu_binary else shutil.which("qemu-system-aarch64")
        if qemu_build:
            record['qemu_build'] = dict(manifest_sha256=digest(args.qemu_build_record), **qemu_build)
        firmware = args.firmware or Path(qemu).resolve().parents[1] / "share/qemu/edk2-aarch64-code.fd"
        if not firmware.is_file():
            firmware = Path("/opt/homebrew/share/qemu/edk2-aarch64-code.fd")
        if not firmware.is_file():
            raise RuntimeError("pass --firmware with edk2-aarch64-code.fd")
        credentials = Path(str(boot) + ".management")
        environment = dict(os.environ, KNYTOS_MANAGEMENT_CA_FILE=str(credentials / "ca.pem"),
                           KNYTOS_MANAGEMENT_CERT_FILE=str(credentials / "administrator.pem"),
                           KNYTOS_MANAGEMENT_KEY_FILE=str(credentials / "administrator.key"),
                           KNYTOS_MANAGEMENT_READER_CERT_FILE=str(credentials / "reader.pem"),
                           KNYTOS_MANAGEMENT_READER_KEY_FILE=str(credentials / "reader.key"),
                           KNYTOS_MANAGEMENT_SERVER_NAME="127.0.0.1")
        if performance_cases:
            tls_spec = importlib.util.spec_from_file_location(
                "management_tls", ROOT / "scripts/tests/management_tls.py")
            tls = importlib.util.module_from_spec(tls_spec)
            tls_spec.loader.exec_module(tls)
            reader = tls.context("reader", environment)
        record.update(kernel_sha256=digest(output / "kernel.elf"), firmware_sha256=digest(firmware),
                      qemu_sha256=digest(qemu),
                      qemu_version=subprocess.check_output([qemu, "--version"], text=True).strip(),
                      initial_disk_sha256=digest(output / "disk.img"), boot_image_sha256=digest(output / "boot.img"),
                      images_sha256={p.name: digest(p) for p in sorted(images.glob("*.elf"))})
        spec = importlib.util.spec_from_file_location("boot_diagnostics", ROOT / "scripts/boot-diagnostics.py")
        diagnostic = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(diagnostic)
        with tempfile.TemporaryDirectory(prefix="cabi-qmp-", dir="/tmp") as transport:
            serial = output / "serial.txt"
            host_trace = None
            if args.erts_qemu_timer_trace or args.erts_qemu_expiry_trace:
                trace_source = ROOT / "ports/libc/qemu-timer-trace.py"
                trace_spec = importlib.util.spec_from_file_location("qemu_timer_trace", trace_source)
                trace_module = importlib.util.module_from_spec(trace_spec)
                trace_spec.loader.exec_module(trace_module)
                events = trace_module.EXPIRY_EVENTS if args.erts_qemu_expiry_trace else trace_module.EVENTS
                host_trace = trace_module.TimerTrace(output, transport, diagnostic.Qmp, args.smp, events)
                record["qemu_timer_trace"] = host_trace.record
                host_trace.record.update(adapter_sha256=digest(trace_source), qemu_sha256=digest(qemu))
                catalog = args.qemu_event_catalog or Path(qemu).resolve().parents[1] / "share/qemu/trace-events-all"
                host_trace.record["event_catalog_sha256"] = digest(catalog)
                declarations = catalog.read_text().splitlines()
                host_trace.record["event_declarations"] = [line for line in declarations
                    if any(line.startswith(name+"(") for name in events)]
                if len(host_trace.record["event_declarations"]) != len(events):
                    raise RuntimeError("installed QEMU lacks the fixed timer trace grammar")
            options = ["-M", "virt,gic-version=3,msi=gicv2m,iommu=smmuv3,default-bus-bypass-iommu=off",
                       "-m", "512M", "-bios", str(firmware), "-cpu", "cortex-a710", "-smp", str(args.smp),
                       "-drive", f"file={output / 'boot.img'},format=raw,if=none,id=boot0",
                       "-device", "virtio-blk-pci,drive=boot0,addr=3,bootindex=1",
                       "-object", "rng-random,filename=/dev/urandom,id=knytos-rng",
                       "-device", "virtio-rng-pci,rng=knytos-rng,disable-legacy=on,iommu_platform=on,addr=4",
                       "-drive", f"if=none,file={output / 'disk.img'},format=raw,id=nvme0",
                       "-device", "nvme,drive=nvme0,serial=cat0,max_ioqpairs=4,addr=2", "-nic", "none",
                       "-netdev", "user,id=knytos-net,hostfwd=tcp::28080-:443,hostfwd=tcp::28081-:7444",
                       "-device", f"virtio-net-pci,netdev=knytos-net,disable-legacy=on,iommu_platform=on,mac={GUEST_MAC},addr=1,romfile=",
                       "-display", "none", "-serial", f"file:{serial}",
                       "-qmp", f"unix:{transport}/qmp.sock,server=on,wait=off",
                       "-gdb", f"unix:{transport}/gdb.sock,server=on,wait=off"]
            if host_trace:
                options.extend(["-D", str(host_trace.path), "-msg", "timestamp=on"])
            record["qemu_arguments"] = options
            save()
            with (output / "qemu.txt").open("w") as log:
                process = subprocess.Popen([qemu, *options], stdout=log, stderr=subprocess.STDOUT)
                def wait_for(predicate, seconds):
                    deadline = time.monotonic() + seconds
                    while time.monotonic() < deadline:
                        if host_trace:
                            host_trace.check_budget()
                        if process.poll() is not None:
                            raise RuntimeError("guest exited early")
                        text = serial.read_text(errors="replace") if serial.exists() else ""
                        if "Kernel panic:" in text:
                            raise RuntimeError("kernel panic")
                        if predicate(text):
                            return text
                        time.sleep(0.1)
                    raise TimeoutError("native C observation deadline")
                try:
                    wait_for(lambda s: "BOOT COMPLETE:" in s and "[deployd] listening" in s
                             and "[time] synchronized" in s and "[dns] proposed filtered capacity" in s, 180)
                    drain = ROOT / "scripts/tests/test-management-drain.py"
                    live = []
                    previous_deployment = None
                    for name, number in cases:
                        identity, generation = deployments[name]
                        if number == active_cancel_case or (number == 551 and rpc_stop_probe):
                            command([signer, "deployment-notify", output / (HOLD_SERVICE + ".cdep"),
                                     "127.0.0.1:28081"], HOLD_SERVICE + "-admission", env=environment, timeout=40)
                            started = wait_for(lambda s: published_hold_service(s, 1), 60)
                            hold_asid = published_hold_service(started, 1)
                            if rpc_node_probe:
                                # Complete both TLS health checks before starting the
                                # one-second call. Do not restart either time budget.
                                spec = importlib.util.spec_from_file_location("management_drain", drain)
                                management = importlib.util.module_from_spec(spec)
                                sys.path.insert(0, str(drain.parent))
                                try:
                                    spec.loader.exec_module(management)
                                finally:
                                    sys.path.pop(0)
                                drain_args = argparse.Namespace(serial_log=serial, status_port=28080,
                                    deployment_port=28081, client_tool=signer, intent=output / "node.cshutdown")
                                remaining = management.prepare(drain_args, environment)
                        before = len(serial.read_text(errors="replace"))
                        if host_trace:
                            host_trace.start()
                        command([signer, "deployment-notify", output / (name + ".cdep"), "127.0.0.1:28081"], name + "-admission", env=environment, timeout=40)
                        transition = None
                        case_deadline = time.monotonic() + 60
                        if args.rolling_deployment:
                            admitted = json.loads((output / (name + "-admission.txt")).read_text())
                            assert admitted["generation"] == generation, (name, admitted)
                            started = wait_for(lambda s: rolling_transition(s[before:], identity, generation, previous_deployment), max(0, case_deadline-time.monotonic()))
                            transition = rolling_transition(started[before:], identity, generation, previous_deployment)
                            previous_deployment = transition
                        if number == 600:
                            initial = wait_for(lambda s: (
                                (instance := rolling_transition(s[before:], identity, 1)) and
                                "CABI shutdown request ready" in domain_logs(s[before:], instance["asid"])), 60)
                            instance = rolling_transition(initial[before:], identity, 1)
                            replacement_before = len(initial)
                            command([signer, "deployment-notify", output / "c-shutdown-successor.cdep",
                                     "127.0.0.1:28081"], "c-shutdown-successor-admission", env=environment, timeout=40)
                            admitted = json.loads((output / "c-shutdown-successor-admission.txt").read_text())
                            assert admitted["generation"] == 2, admitted
                            finished = wait_for(lambda s: (
                                (successor := rolling_transition(s[replacement_before:], identity, 2, instance)) and
                                "CABI PASS case=0" in domain_logs(s[replacement_before:], successor["asid"])),
                                max(0, case_deadline-time.monotonic()))
                            successor = rolling_transition(finished[replacement_before:], identity, 2, instance)
                            receipt = successor["previous_retirement"]
                            assert receipt["acknowledged"] and not receipt["forced"], receipt
                            old = domain_logs(finished[before:], instance["asid"])
                            requests = re.findall(r"CABI shutdown request reason=(\d+) deadline_ms=(\d+) repeated=1", old)
                            assert old.count("CABI shutdown drain interrupted=1 timeout=1 completed=1 cancelled=1 closed=1") == 1, old
                            assert len(requests) == 1 and requests[0][0] == "1" and int(requests[0][1]) > 0, old
                            assert "[c-runtime] exit=0" in old and "[c-runtime] abort" not in old, old
                            record["cases"].append(dict(name=name, case=number, passed=True,
                                request_reason=1, original_deadline_ms=int(requests[0][1]),
                                repeated_request_equal=True, asid=instance["asid"],
                                successor=successor, observation=finished[before:]))
                            save()
                            continue
                        if number == 551 and boot_workload == "service":
                            trigger = PARTIAL_START if partial_boot_probe else boot_verdicts["service"]
                            def service_ready_or_aborted(serial_text):
                                tail = serial_text[before:]
                                instance = rolling_transition(tail,identity,generation)
                                if not instance:
                                    return False
                                logs = domain_logs(tail,instance["asid"])
                                ready = trigger in logs
                                if rpc_stop_probe:
                                    ready = ready and RPC_ACCEPTED in domain_logs(tail, hold_asid)
                                return (ready or
                                    ("[c-runtime] abort" in logs and re.search(
                                        rf'Aborting user address space {instance["asid"]}\b',
                                        complete_lines(tail)) is not None))
                            started = wait_for(service_ready_or_aborted,max(0,case_deadline-time.monotonic()))
                            instance = rolling_transition(started[before:],identity,generation)
                            text = domain_logs(started[before:],instance["asid"])
                            if host_trace:
                                host_trace.stop()
                            if args.erts_wait_trace:
                                record["wait_trace"] = capture_wait_trace(output, transport, diagnostic)
                                record["wait_trace"]["asid"] = instance["asid"]
                                record["wait_trace"]["service_ready"] = boot_verdicts["service"] in text
                                save()
                            assert trigger in text,(name,"service aborted before replacement trigger")
                            assert "[c-runtime] abort" not in text and "[erts] terminal exit" not in text,name
                            assert "[log level=INFO id=erts.boot]" in text,name
                            assert "removed_failing_handler" not in text,name
                            for startup_record in (
                                    "{knytos_beam_static_nifs,[zlib,erl_tracer,prim_buffer]}",
                                    "{knytos_beam_erl_init,started}"):
                                assert sum(line.endswith(" "+startup_record) for line in text.splitlines()) == 1,name
                            first = re.findall(r"BEAM first process pid=(<\d+\.\d+\.\d+>) module=init",text)
                            roots = re.findall(r"\{knytos_beam_init_root,(<\d+\.\d+\.\d+>),"
                                               r"(<\d+\.\d+\.\d+>)\}",text)
                            assert len(first) == len(roots) == 1,(name,"init identity missing or duplicated")
                            assert first[0] == roots[0][0] != roots[0][1],(name,first,roots)
                            if not partial_boot_probe:
                                boot_workers = re.findall(r"\{knytos_beam_init_complete,"+re.escape(first[0])+
                                                          r",(<\d+\.\d+\.\d+>)\}",text)
                                assert len(boot_workers)==1,(name,"normal init boot completion missing")
                                boot_record = ('{knytos_beam_boot_file,"' + boot_image["path"] +
                                               '",{"Knytos native application","1"}}')
                                assert sum(line.endswith(" " + boot_record) for line in text.splitlines()) == 1,(
                                    name,"boot file observation missing")
                            systems = re.findall(r"BEAM system process role=([a-z_]+) "
                                                 r"pid=(<\d+\.\d+\.\d+>) priority=(\d+)",text)
                            assert len(systems) == 6 and len({pid for _,pid,_ in systems}) == 6,name
                            assert {role:int(priority) for role,_,priority in systems} == {
                                "purger":1,"literals":1,"signals_normal":2,
                                "signals_high":1,"signals_max":0,"traces":2},name
                            for body in args.erts_service_record:
                                assert text.count("] " + body + "\n") + int(text.endswith("] " + body)) == 1,body
                            if args.erts_node_shutdown and not overlap_stop_probe:
                                live.append((name, number, instance["asid"], before))
                                continue
                            replacement_before = len(started)
                            command([signer,"deployment-notify",output / "erts-service-successor.cdep",
                                     "127.0.0.1:28081"],"erts-service-successor-admission",env=environment,timeout=40)
                            admitted = json.loads((output / "erts-service-successor-admission.txt").read_text())
                            assert admitted["generation"] == 2,admitted
                            if overlap_stop_probe:
                                wait_for(lambda s: "{stop_service,prep_stop}" in domain_logs(
                                    s[replacement_before:], instance["asid"]), max(0,case_deadline-time.monotonic()))
                                live.append((name, number, instance["asid"], before))
                                continue
                            replaced = wait_for(lambda s: rolling_transition(
                                s[replacement_before:],identity,2,instance),max(0,case_deadline-time.monotonic()))
                            successor = rolling_transition(replaced[replacement_before:],identity,2,instance)
                            if partial_boot_probe:
                                partial = verify_partial_stop(replaced[before:], instance, successor)
                            else:
                                old_logs = domain_logs(replaced[before:],instance["asid"])
                                for forbidden in ("[c-runtime] abort","[erts] terminal exit","{knytos_beam_service_failed,"):
                                    assert forbidden not in old_logs,(name,forbidden)
                                receipt = successor["previous_retirement"]
                                expect_join = join_probe and not stalled_stop_probe
                                assert receipt["forced"] is not expect_join and receipt["acknowledged"] is expect_join, receipt
                                if stop_probe:
                                    record["erts_boot_probe"]["otp_stop"] = verify_otp_stop(
                                        replaced[before:] if busy_join_probe else replaced[replacement_before:],
                                        instance, first[0], roots[0][1], receipt if expect_join else None,
                                        busy=busy_join_probe, stalled=stalled_stop_probe)
                            if rpc_stop_probe:
                                record["erts_boot_probe"]["rpc_stop"] = verify_rpc_stop(replaced, instance)
                            fence = f'[supervisor] deployment retirement completed asid={instance["asid"]} '
                            def successor_logs(serial_text):
                                return domain_logs(serial_text[replacement_before:].partition(fence)[2], successor["asid"])
                            verdict = RPC_SUCCESSOR_PASS if args.erts_late_reply else "CABI PASS case=0"
                            completed = wait_for(lambda s: verdict in successor_logs(s)
                                and "[c-runtime] exit=0 " in successor_logs(s),max(0,case_deadline-time.monotonic()))
                            successor_text = successor_logs(completed)
                            assert "remaining_blocks=0" in successor_text,name
                            if args.erts_late_reply:
                                probe = record["erts_boot_probe"]
                                probe["late_reply"] = verify_late_reply(
                                    completed, instance, successor, probe["rpc_stop"]["server"])
                            if partial_boot_probe:
                                record["erts_boot_probe"].update(beam_module_executed=True, partial_stop=partial)
                            else:
                                record["erts_boot_probe"].update(beam_module_executed=True,service={
                                    "application":package["application"],"asid":instance["asid"],
                                    "callback_autoloaded":True,"remained_live_until_replacement":True,
                                    "boot_file":boot_image["path"],"boot_file_decoded":True,
                                    "init":{"pid":first[0],"observer":roots[0][1],"is_first_process":True},
                                    "init_boot_worker":boot_workers[0],
                                    "system_processes_published":{role:pid for role,pid,_ in systems},
                                    "active_applications":[a["application"] for a in package["applications"]
                                                           if a["callback"] is not None],
                                    "library_applications":[a["application"] for a in package["applications"]
                                                            if a["callback"] is None],
                                    "expected_records":args.erts_service_record,
                                    "retirement":receipt,"successor":successor})
                            record["cases"].append({"name":name,"case":number,"passed":True,
                                "observation":completed[before:]})
                            save()
                            continue
                        if number in performance_cases:
                            count = performance_cases[number]
                            launch = re.compile(rf'\[agent\] launched "{re.escape(name)}" generation=1 asid=(\d+)')
                            started = wait_for(lambda s: launch.search(s[before:]), 60)
                            asid = int(launch.search(started[before:])[1])
                            windows = {}
                            for phase in ("idle", "load"):
                                wait_for(lambda s: f"{{perf,{phase}_start," in domain_logs(s[before:], asid), 60)
                                first = vm_metrics(tls, reader, asid, count)
                                time.sleep(1.25)  # Space the two observations within the guest phase.
                                last = vm_metrics(tls, reader, asid, count)
                                windows[phase] = (first, last)
                                (output / (name + "-metrics.json")).write_text(json.dumps(windows, indent=2) + "\n")
                            finished = wait_for(lambda s: "[c-runtime] exit=" in domain_logs(s[before:], asid), 60)
                            result = performance_result(domain_logs(finished[before:], asid), count, windows)
                            record["cases"].append({"name": name, "case": number, "passed": True,
                                                    "asid": asid, "performance": result,
                                                    "observation": finished[before:]})
                            save()
                            continue
                        if number in retirement_cases:
                            mode = retirement_cases[number]
                            count = scheduler_cases[number]
                            assert json.loads((output / (name + "-admission.txt")).read_text())["generation"] == 1
                            initial = wait_for(lambda s: retirement_instance(s[before:], name, 1, mode, count), 60)
                            asid = retirement_instance(initial[before:], name, 1, mode, count)
                            if mode == "parked":
                                assert "scheduler entered slot=" not in domain_logs(initial[before:], asid), name
                            if args.atomvm_node_shutdown:
                                live.append((name, number, asid, before))
                                continue
                            replacement_start = len(initial)
                            command([signer, "deployment-notify", output / (name + "-replacement.cdep"),
                                     "127.0.0.1:28081"], name + "-replacement-admission",
                                    env=environment, timeout=40)
                            assert json.loads((output / (name + "-replacement-admission.txt")).read_text())["generation"] == 2
                            serial_text = wait_for(
                                lambda s: retirement_instance(s[replacement_start:], name, 2, mode, count), 60)
                            successor = retirement_instance(serial_text[replacement_start:], name, 2, mode, count)
                            retiring = serial_text[replacement_start:].split(
                                f'[agent] launched "{name}" generation=2 asid=', 1)[0]
                            checked = verify_vm_shutdown(retiring, name, asid, mode, count, "deployment",
                                                         number in service_workers)
                            record["cases"].append({
                                "name": name, "case": number, "passed": True, **checked,
                                "successor_asid": int(successor),
                                "observation": serial_text[before:],
                            })
                            save()
                            continue
                        expected = "CABI expected abort" if number == 7 else "CABI expected nonzero" if number == 6 else "CABI explicit exit" if number == 5 else f"CABI PASS case={number}"
                        if number == 9:
                            expected = "CABI shutdown without request"
                        if number in vm_cases:
                            expected = vm_cases[number][2]
                        if number in worker_cases:
                            expected = worker_cases[number][2]
                        def observation(text):
                            tail = complete_lines(text[before:])
                            launch = re.search(r'\[agent\] launched "' + re.escape(identity) + rf'" generation={generation} asid=(\d+)', tail)
                            if not launch:
                                return ""
                            return domain_logs(tail, launch[1])
                        if number == active_cancel_case:
                            waiting = wait_for(lambda s: "{m4,awaiting_replacement}" in observation(s), 60)
                            command([signer, "deployment-notify", hold_replacement, "127.0.0.1:28081"],
                                    HOLD_SERVICE + "-replacement-admission", env=environment, timeout=40)
                            receipt = json.loads((output / (HOLD_SERVICE + "-replacement-admission.txt")).read_text())
                            assert receipt["generation"] == 2, receipt
                            replaced = wait_for(lambda s: published_hold_service(s[len(waiting):], 2), 60)
                            successor_asid = published_hold_service(replaced[len(waiting):], 2)
                        def complete(text):
                            domain_lines = observation(text)
                            # An aborted BEAM domain cannot produce its verdict
                            # later. Observe that exact launched ASID's terminal
                            # abort now; validation below still rejects the run.
                            if number == 551 and expected not in domain_lines and "[c-runtime] abort" in domain_lines:
                                asid = re.search(r'\[EL0 LOG\] lp=\d+ asid=(\d+) ', domain_lines)[1]
                                return re.search(r'Aborting user address space ' + asid + r'\b',
                                                 complete_lines(text[before:])) is not None
                            terminal = "[c-runtime] abort" if number in abort_cases else f"[c-runtime] exit={17 if number == 6 else 0} "
                            if number == 15:
                                terminal = "[c-runtime] exit with an unjoined worker"
                            if number == 20:
                                terminal = "[worker-libc] libc lock close is unsupported"
                            if number == 39:
                                terminal = "[c-runtime] TSD destructor iteration limit"
                            if number == 47:
                                terminal = "[c-runtime] recursive worker exit"
                            if expected not in domain_lines or terminal not in domain_lines:
                                return False
                            if number == 551:
                                if "[erts] terminal exit code=-2 flush=0 initialized=1 message=" not in domain_lines:
                                    return False
                                asid = re.search(r'\[EL0 LOG\] lp=\d+ asid=(\d+) ', domain_lines)[1]
                                return re.search(r'Aborting user address space ' + asid + r'\b',
                                                 complete_lines(text[before:])) is not None
                            if number == 102 and native_console:
                                if "ERTS CPU rejected preparation preserves outputs and owns zero blocks PASS" not in domain_lines:
                                    return False
                            if number in (92, 96) and platform_build and platform_build.get("native_time"):
                                if "ERTS CALENDAR vectors full Gregorian cycle boundaries and UTC policy PASS" not in domain_lines:
                                    return False
                            if number in (15, 20, 77, 78, 82, 130, 139, 140, 147, 159, 174, 183, 187, 195, 199, 204, 209, 212, 219, 229, 240, 243, 251, 258, 268, 279, 290, 302, 317, 332, 347, 359, 362, 380, 393, 404, 408, 427, 430, 432, 448, 453, 468, 478, 479, 486, 487, 493, 494, 501, 502, 505, 514, 517, 526, 527, 535, 536, 542, 543, 548, 549):
                                asid = re.search(r'\[EL0 LOG\] lp=\d+ asid=(\d+) ', domain_lines)[1]
                                return re.search(r'Aborting user address space ' + asid + r'\b', complete_lines(text[before:])) is not None
                            return True
                        serial_text = wait_for(complete, max(0, case_deadline-time.monotonic()) if args.rolling_deployment else 60)
                        text = observation(serial_text)
                        if number == 551:
                            assert expected in text, (name, "BEAM aborted before its expected verdict")
                        if number not in (7, 8, 9) and number not in vm_cases and number not in worker_cases:
                            assert "CABI FINI" in text, name
                        if number == 9:
                            assert "[c-runtime] shutdown completion without a request" in text, name
                            assert "CABI FINI" not in text, name
                        if number not in abort_cases:
                            assert "remaining_blocks=0" in text, name
                            assert "[log level=INFO id=c.runtime] [c-runtime] exit=" in text, name
                        if number == 0:
                            assert "[log level=INFO id=c.hello] CABI structured ordinary profile" in text, name
                        if number in alloc_fatal_cases:
                            assert "ERTS ALLOC FATAL unexpected finalizer" not in text, name
                        if number in math_bif_cases:
                            assert "ERTS MATH BIFS unexpected finalizer" not in text, name
                            if number==545:
                                assert "[log level=INFO id=erts.math.bifs] ERTS MATH BIFS" in text, name
                            if number==550:
                                assert "[log level=INFO id=erts.math.control] ERTS MATH original" in text, name
                        if number in env_bif_cases:
                            assert "ERTS ENV BIFS unexpected finalizer" not in text, name
                            if number==538:
                                assert "[log level=INFO id=erts.env.bifs] ERTS ENV BIFS" in text, name
                        if number in guard_dispatch_cases:
                            assert "ERTS GUARD DISPATCH unexpected finalizer" not in text, name
                            if number==529:
                                assert "[log level=INFO id=erts.guard.dispatch] ERTS GUARD DISPATCH" in text, name
                        if number in nfunc_cases:
                            assert "ERTS NFUNC unexpected finalizer" not in text, name
                            if number==518:
                                assert "[log level=INFO id=erts.nfunc] ERTS NFUNC" in text, name
                            if number==528:
                                assert "[log level=INFO id=erts.nfunc.control] ERTS NFUNC" in text, name
                        if number in code_lifecycle_cases:
                            assert "ERTS CODE LIFECYCLE unexpected finalizer" not in text, name
                            if number==503:
                                assert "[log level=INFO id=erts.code.lifecycle] ERTS CODE LIFECYCLE" in text, name
                        if number in literal_scan_cases:
                            assert "ERTS LITERAL SCAN unexpected finalizer" not in text, name
                            if number==496:
                                assert "[log level=INFO id=erts.literal.scan] ERTS LITERAL SCAN" in text, name
                        if number in iolist_cases:
                            assert "ERTS IOLIST unexpected finalizer" not in text, name
                            if number==488:
                                assert "[log level=INFO id=erts.iolist] ERTS IOLIST" in text, name
                            if number==495:
                                assert "[log level=INFO id=erts.iolist.control] ERTS IOLIST" in text, name
                        if number in tuple_bif_cases:
                            assert "ERTS TUPLE BIFS unexpected finalizer" not in text, name
                            if number==480:
                                assert "[log level=INFO id=erts.bif.tuples] ERTS TUPLE BIFS" in text, name
                        if number in process_value_cases:
                            assert "ERTS PROCESS VALUES unexpected finalizer" not in text, name
                            if number==470:
                                assert "[log level=INFO id=erts.process.values] ERTS PROCESS VALUES" in text, name
                        if number in trace_cases:
                            assert "ERTS TRACE METADATA unexpected finalizer" not in text, name
                            if number==451:
                                assert "[log level=INFO id=erts.trace.metadata] ERTS TRACE METADATA" in text, name
                        if number in io_queue_cases:
                            assert "ERTS IO QUEUE unexpected finalizer" not in text, name
                            if number==433:
                                assert "[log level=INFO id=erts.ioq] ERTS IO QUEUE" in text, name
                            if number in (449,450):
                                assert "[log level=INFO id=erts.ioq.control] ERTS IO QUEUE" in text, name
                        if number in value_cases:
                            assert "ERTS VALUE COPY unexpected finalizer" not in text, name
                            if number==424:
                                assert "[log level=INFO id=erts.values] ERTS VALUE COPY" in text, name
                        if number in storage_cases:
                            assert "ERTS CODE STORAGE unexpected finalizer" not in text, name
                            if number==406:
                                assert "[log level=INFO id=erts.code.storage] ERTS CODE STORAGE" in text, name
                        if number in term_cases:
                            assert "ERTS TERM CORE unexpected finalizer" not in text, name
                            if number==395:
                                assert "[log level=INFO id=erts.terms] ERTS TERM CORE" in text, name
                            if number==405:
                                assert "[log level=INFO id=erts.terms.control] ERTS TERM CORE" in text, name
                        if number in bif_cases:
                            assert "ERTS BIF CORE unexpected finalizer" not in text, name
                            if number==378:
                                assert "[log level=INFO id=erts.startup.bifs] ERTS BIF CORE" in text, name
                        if number in table_cases:
                            assert "ERTS TABLE CORE unexpected finalizer" not in text, name
                            if number==360:
                                assert "[log level=INFO id=erts.startup.tables] ERTS TABLE CORE" in text, name
                        if number in atom_cases:
                            assert "ERTS ATOM CORE unexpected finalizer" not in text, name
                            if number==345:
                                assert "[log level=INFO id=erts.startup.atoms] ERTS ATOM CORE" in text, name
                        if number in code_cases:
                            assert "ERTS CODE FOUNDATION unexpected finalizer" not in text, name
                            if number==330:
                                assert "[log level=INFO id=erts.startup.code] ERTS CODE FOUNDATION" in text, name
                        if number in post_cases:
                            assert "ERTS POST SCHEDULER unexpected finalizer" not in text, name
                            if number==315:
                                assert "[log level=INFO id=erts.startup.post] ERTS POST SCHEDULER" in text, name
                        if number in layout_cases:
                            assert "ERTS SCHEDULER LAYOUT unexpected finalizer" not in text, name
                            if number==300:
                                assert "[log level=INFO id=erts.startup.schedulers] ERTS SCHEDULER LAYOUT" in text, name
                        if number in process_cases:
                            assert "ERTS PROCESS CORE unexpected finalizer" not in text, name
                            if number in (287,288):
                                assert "[log level=INFO id=erts.startup.process] ERTS PROCESS CORE" in text, name
                        if number in foundation_cases:
                            assert "ERTS VM FOUNDATION unexpected finalizer" not in text, name
                            if number==277:
                                assert "[log level=INFO id=erts.startup.foundation] ERTS VM FOUNDATION" in text, name
                        if number in time_cases:
                            assert "ERTS TIME CORE unexpected finalizer" not in text, name
                            if number == 266:
                                assert "[log level=INFO id=erts.startup.time] ERTS TIME CORE" in text, name
                        if number in early_cases:
                            assert "ERTS EARLY INIT unexpected finalizer" not in text, name
                            if number == 256:
                                assert "[log level=INFO id=erts.startup.early] ERTS EARLY INIT" in text, name
                        if number in sys_init_cases:
                            assert "ERTS SYS INIT unexpected finalizer" not in text, name
                            if number == 249:
                                assert "[log level=INFO id=erts.startup.platform] ERTS SYS INIT" in text, name
                                assert "ERTS SYS INIT fixed headless streams and IEEE controls PASS" in text, name
                        if number in env_cases:
                            assert "ERTS SYS ENV unexpected finalizer" not in text, name
                            if number == 241:
                                assert "[log level=INFO id=erts.startup.environment] ERTS SYS ENV" in text, name
                                assert "ERTS SYS ENV envp before constructors and retained through finalizers PASS" in text, name
                        if number in capacity_cases:
                            assert "ERTS WORKER CAPACITY unexpected finalizer" not in text, name
                            if number != 240:
                                assert "[log level=INFO id=erts.startup.workers] ERTS WORKER CAPACITY" in text, name
                        if number in late_cases:
                            assert "ERTS LATE STARTUP unexpected finalizer" not in text, name
                            if number == 227:
                                assert "[log level=INFO id=erts.startup.late] ERTS LATE STARTUP actual CPU fallback" in text, name

                        if number in progress_cases:
                            assert "ERTS PROGRESS INIT unexpected finalizer" not in text, name
                            if number == 217:
                                assert "[log level=INFO id=erts.startup.progress] ERTS PROGRESS INIT real roster" in text, name

                        if number in check_io_cases:
                            assert "ERTS CHECK IO unexpected finalizer" not in text, name
                            if number == 210:
                                assert "[log level=INFO id=erts.io] ERTS CHECK IO real common init" in text, name
                        if number in pollset_cases:
                            assert "[log level=INFO id=erts.io.pollset]" in text, name
                            if number == 209:
                                assert "[log level=ERROR id=c.runtime] [c-runtime] exit with an unclosed pollset" in text, name
                                assert "[c-runtime] exit=" not in text, name
                        if number in safe_hash_cases:
                            assert "ERTS SAFE HASH unexpected finalizer" not in text, name
                            if number == 202:
                                assert "[log level=INFO id=erts.io.registry] ERTS SAFE HASH real registry" in text, name
                                assert text.count("[log level=DEBUG id=erts.io.registry] ERTS SAFE HASH worker entries ready") == 2, name
                                assert " [truncated]" in text and "non-UTF8 bytes" not in text, name
                                assert "must-not-emit" not in text, name
                        if number in errno_cases:
                            assert "ERTS ERRNO unexpected finalizer" not in text, name
                        if number in global_cases:
                            assert "ERTS GLOBAL ALLOC unexpected finalizer" not in text, name
                        if number in exit_cases:
                            assert "ERTS TERMINAL EXIT unexpected finalizer" not in text, name
                        if number in prereq_cases:
                            assert "ERTS ALLOC PREREQS unexpected finalizer" not in text, name
                            if number in (177, 178):
                                assert "released_blocks=1 " in text, name
                        if number in block_cases:
                            assert "ERTS BLOCK ALLOC unexpected finalizer" not in text, name
                            if number in (169, 170):
                                assert "released_blocks=1 " in text, name
                        if number in poll_cases:
                            assert "ERTS POLL WAKE unexpected finalizer" not in text, name
                            if number in (156, 157):
                                assert "released_blocks=1 " in text, name
                        if number in afit_cases:
                            assert "ERTS AFIT START unexpected finalizer" not in text, name
                            if number == 145:
                                assert "released_blocks=13 " in text, name
                        if number in unicode_cases:
                            assert "released_blocks=0 " in text, name
                        if number in early_state_cases:
                            assert "ERTS EARLY STATE unexpected finalizer" not in text, name
                            if number == 136:
                                assert "released_blocks=0 " in text, name
                        if number in (4, 5, 6):
                            assert "released_blocks=1" in text, name
                        if number in (101, 102, 103) and number not in abort_cases:
                            assert f"released_blocks={0 if number == 102 else 1} " in text, name
                        if number in (104, 105):
                            assert "released_blocks=1 " in text, name
                            for label in ("MAIN", "WORKER"):
                                records = re.findall(r"\[EL0 LOG\] lp=\d+ asid=\d+ ERTS CONSOLE " +
                                                     label + r" n=([0-9]+)$", text, re.MULTILINE)
                                assert sorted(map(int, records)) == list(range(8)), (name, label, records)
                        if number == 117:
                            assert "released_blocks=2 " in text, name
                        if number in (118, 125):
                            assert "released_blocks=1 " in text, name
                        if number in (4, 5):
                            assert text.index("CABI ATEXIT") < text.index("CABI FINI"), name
                        if number in (10, idle_case):
                            assert "[atomvm] wake-before-wait passed" in text, name
                            assert "ATOMVM platform=knytos" in text, name
                            assert "ATOMVM PASS elapsed_ms=" in text, name
                            assert "[atomvm] return=ok" in text, name
                            assert re.search(r'\[atomvm\] reactor waits=[1-9]\d* deadlines=[1-9]\d*', text), name
                        if number == 12:
                            for stage in ("values", "processes", "timers", "supervision"):
                                assert f"{{m3,{stage},ok}}" in text, stage
                            assert "{m3,pass}" in text and "[atomvm] return=ok" in text, name
                            reactor = re.search(r'\[atomvm\] reactor waits=(\d+) deadlines=(\d+)', text)
                            assert reactor and int(reactor[2]) >= 6, name
                        if number == service_case:
                            for stage in ("scalar_reply", "unauthorized", "attachment_rejected",
                                          "timer_with_pending_call", "diagnostics_validated",
                                          "abandoned_slot_reused",
                                          "foreign_cancel_rejected", "cancelled_reply_suppressed",
                                          "cancelled_slot_reused", "reusable_resource_is_scoped",
                                          "closed_resource_is_stale", "resource_gc_reclaimed_slot",
                                          "resource_owner_exit_reclaimed_slot"):
                                assert f"{{m4,{stage}}}" in text, stage
                            records = re.findall(r"\[EL0 LOG\] lp=\d+ asid=\d+ (.*)", text)
                            for line in ("[atomvm debug] m4 diagnostic debug",
                                         "[atomvm info] m4 diagnostic \u03bb",
                                         "[atomvm warning] " + "x" * 239,
                                         "[atomvm error] m4 diagnostic error"):
                                assert records.count(line) == 1, line
                            assert "m4 rejected" not in text, name
                            for stage in ("lookup_cancel_reused_ms", "lookup_exit_reused_ms"):
                                reuse = re.search(rf"\{{m4,{stage},(\d+)\}}", text)
                                assert reuse and int(reuse[1]) < 750, stage
                            assert "[atomvm] service worker joined" in text and "[atomvm] return=ok" in text, name
                        if number == active_cancel_case:
                            client_asid = int(re.search(r"\[EL0 LOG\] lp=\d+ asid=(\d+)", text)[1])
                            retired_generation = verify_active_cancel(serial_text[before:], hold_asid,
                                                                      client_asid, successor_asid)
                            record["service_replacement"] = {
                                "retired_asid": hold_asid,
                                "retired_root_generation": retired_generation,
                                "successor_asid": successor_asid,
                                "successor_sequence": receipt["generation"],
                                "successor_descriptor_sha256": digest(hold_replacement),
                            }
                            assert "[atomvm] service worker joined" in text and "[atomvm] return=ok" in text, name
                        if number in scheduler_cases:
                            count = scheduler_cases[number]
                            assert f" schedulers={count} interpreter=yes" in text, name
                            activated = 0 if number == idle_case else count - 1
                            if number != idle_case:
                                assert f"{{schedulers,{count}}}" in text and "{smp,pass}" in text, name
                            assert "[atomvm] return=ok" in text, name
                            assert re.search(r"\[atomvm\] reactor waits=[1-9]\d* deadlines=[1-9]\d*", text), name
                            if count > 1:
                                assert f"[atomvm] schedulers joined={count - 1} activated={activated}" in text, name
                                for slot in range(1, activated + 1):
                                    assert re.search(rf"\[EL0 LOG\] lp={slot} asid=\d+ \[atomvm\] scheduler entered slot={slot}$",
                                                     text, re.MULTILINE), name
                        if number == 14:
                            assert re.search(r'\[EL0 LOG\] lp=1 asid=\d+ WORKER private queue entry', text), name
                            assert "WORKER cross-CPU handshake and admission" in text, name
                        if number == 15:
                            assert "[c-runtime] exit=" not in text, name
                        if number in (77, 78):
                            assert "[c-runtime] exit=" not in text, name
                            assert "ERTS DIAGNOSTICS unexpected" not in text, name
                            assert " function=worker" in text, name
                            if number == 77:
                                assert ' expression=0 && "native-worker-assertion"' in text, name
                            else:
                                assert re.search(r' error=\d+\b', text), name
                        if number == 82:
                            assert "[c-runtime] exit=" not in text, name
                            assert "ERTS BOOTSTRAP unexpected" not in text, name
                        if number in (80, 81, 83):
                            for marker in ("late prefix rollback configuration and reentry fences",
                                           "automatic events before child hooks and exit handlers",
                                           "copied callbacks exact joins detached drain and zero owners"):
                                assert "ERTS BOOTSTRAP " + marker in text, name
                            if number == 81:
                                assert "ERTS BOOTSTRAP key rejection rolls back before retry" in text, name
                        if number == 16:
                            assert "WORKER finalizer admission fenced" in text, name
                        if number == 17:
                            assert "SYNC one deadline through reacquisition" in text, name
                            assert "SYNC previous slot owner fenced" in text and "released_blocks=1" in text, name
                        if number == 18:
                            for marker in ("shared and nested readers", "writer timeout wakes readers",
                                           "last reader releases writer"):
                                assert "RWLOCK " + marker in text, name
                        if number == 19:
                            assert "WORKER LIBC TSD isolation deletion reuse and admission" in text, name
                            assert text.index("WORKER LIBC held record") < text.index("WORKER LIBC worker acquired stream")
                            for role in ("worker", "startup"):
                                for row in range(8):
                                    line = f"WORKER LIBC {role} row={row} text=clear"
                                    assert sum(entry.endswith(line) for entry in text.splitlines()) == 1, line
                        if number == 37:
                            for marker in ("retained set reset and wake-before-wait",
                                           "unrelated wakes preserve deadline",
                                           "cross-CPU publication and event-only wait"):
                                assert "EVENT " + marker in text, name
                        if number == 38:
                            for marker in ("cleared values rearmed callbacks and event disposal",
                                           "exact join and fresh generation"):
                                assert "TSD CLEANUP " + marker in text, name
                        if number == 40:
                            for marker in ("nanosecond timeout rounds up",
                                           "retained state and signed timeout bounds",
                                           "cross-CPU wait and destruction"):
                                assert "ERTS EVENT " + marker in text, name
                        if number == 42:
                            for marker in ("key exhaustion and stale errno results",
                                           "isolated values and event destruction before join"):
                                assert "ERTS TSD " + marker in text, name
                        if number == 43:
                            for marker in ("bounded roster results and destructor identity",
                                           "stale identity and slot reuse"):
                                assert "ERTS THREAD " + marker in text, name
                        if number == 44:
                            for marker in ("retained admission and join rejection",
                                           "shutdown joined destructors and fenced creation"):
                                assert "ERTS DETACHED " + marker in text, name
                        if number == 45:
                            for marker in ("copied names coherent snapshots and buffer bounds",
                                           "destructor lookup and stale generations"):
                                assert "ERTS NAMES " + marker in text, name
                        if number == 46:
                            for marker in ("nested exit results cleanup and slot reuse",
                                           "detached exit settled by shutdown drain"):
                                assert "ERTS EXIT " + marker in text, name
                        if number == 48:
                            for marker in ("reverse order before TSD and exact joins",
                                           "normal explicit and detached exits"):
                                assert "ERTS HANDLERS " + marker in text, name
                        if number == 51:
                            for marker in ("contended event-only wait and publication",
                                           "trylock busy and destruction"):
                                assert "ERTS MUTEX " + marker in text, name
                        if number == 53:
                            for marker in ("signal selects one and broadcast releases peers",
                                           "event-only reacquisition and busy destruction"):
                                assert "ERTS CONDITION " + marker in text, name
                        if number == 55:
                            for marker in ("shared readers and last-reader writer release",
                                           "event-only reader wake and publication",
                                           "busy destruction and heap size"):
                                assert "ERTS RWMUTEX " + marker in text, name
                        if number == 57:
                            for marker in ("archive-linked blocking spin fallback",
                                           "shared readers writer wake and reader publication",
                                           "public headers TSD and exact joins"):
                                assert "ERTS LOCKS " + marker in text, name
                        if number == 59:
                            for marker in ("copied hooks and child-before-parent handshake",
                                           "normal explicit detached exits and TSD cleanup"):
                                assert "ERTS INIT " + marker in text, name
                        if number == 60:
                            assert "ERTS INIT rejected start parent cleanup and fenced reuse" in text, name
                        if number == 62:
                            for marker in ("unset null rejection and one-time installation",
                                           "isolated participants and fresh slot generation",
                                           "handlers destructors explicit exit and detached drain"):
                                assert "ERTS STACKLIMIT " + marker in text, name
                        if number == 63:
                            for marker in ("all word and 32-bit variants old/new values and wrapping",
                                           "four participants contended arithmetic",
                                           "cross-CPU publication before join"):
                                assert "ERTS ATOMICS " + marker in text, name
                        if number == 64:
                            for marker in ("independent temporary owners busy peek and capacity",
                                           "cross-CPU delivery destructor rearming and exact joins"):
                                assert "ERTS TSE " + marker in text, name
                        if number == 65:
                            assert "ERTS TSE rejected key admission and fresh initialization" in text, name
                        if number == 67:
                            for marker in ("captured allocator prefix failure and reentry rejection",
                                           "participant status normal and explicit destructor cleanup"):
                                assert "ERTS TS CONFIG " + marker in text, name
                        if number == 68:
                            assert "ERTS TS CONFIG incomplete allocator tuple uses whole fallback" in text, name
                        if number == 551:
                            assert "[log level=INFO id=erts.boot]" in text, name
                            assert "[log level=INFO id=erts.runtime] official BEAM native formatted log bridge" in text, name
                            if boot_workload == "messages":
                                observed = re.search(
                                    r'\{beam_message_phase,timers_pass,(\d+),(\d+),(\d+)\}', text)
                                assert observed, name
                                record["erts_boot_probe"]["message_timers"] = {
                                    "round_trips": 1000, "sum": 500500,
                                    "receive_timeout_ms": int(observed[1]),
                                    "unrelated_messages": int(observed[2]),
                                    "cancelled_pending_timers": int(observed[3]),
                                }
                            if boot_workload == "otp":
                                for phase in ("start", "supervisor_init", "server_init",
                                              "supervisor_started", "calls_pass", "system_messages_pass"):
                                    assert "{beam_otp_phase," + phase + "}" in text, name
                                assert boot_build["small_memory"] is True, name
                                record["erts_boot_probe"]["otp_service"] = {
                                    "synchronous_calls": 1000, "counter": 500510,
                                    "system_messages": True, "timer_reply": True,
                                    "small_memory": True,
                                    "child_restart_qualified": False,
                                }
                            if boot_workload == "restart":
                                for marker in ("{beam_restart_phase,normal_exits_pass,32}",
                                               "{beam_restart_phase,logger_reports_pass,32}",
                                               "{beam_restart_phase,supervisor_stop_pass}"):
                                    assert marker in text, name
                                deleted = re.findall(
                                    r"\[log level=INFO id=erts.process\] BEAM process resources released pid=(<[^>]+>)", text)
                                assert len(deleted) == len(set(deleted)) == 66, name
                                record["erts_boot_probe"]["process_restart"] = {
                                    "normal_exits": 32, "supervised_restarts": 32,
                                    "cancelled_exit_timers": 64, "logger_reports": 32,
                                    "process_local_cleanups": len(deleted),
                                    "supervisor_stop": True,
                                    "native_workers_joined": False,
                                }
                            if boot_workload == "application":
                                for marker in ("{beam_application_phase,controller_started}",
                                               "{beam_application_phase,cycle_pass,41,5091}",
                                               "{beam_application_phase,cycle_pass,73,5123}"):
                                    assert marker in text, name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)", text)
                                assert len(cleaned) == len(set(cleaned)) == 10, name
                                record["erts_boot_probe"]["application_lifecycle"] = {
                                    "cycles": 2, "increment_calls_per_cycle": 100,
                                    "initial_values": [41, 73], "final_values": [5091, 5123],
                                    "start_callbacks": 2, "prep_stop_callbacks": 2,
                                    "worker_terminate_callbacks": 2, "stop_callbacks": 2,
                                    "cancelled_exit_timers": 2, "logger_reports": 2,
                                    "process_local_cleanups": len(cleaned),
                                    "application_unloaded": True, "kernel_application_booted": False,
                                }
                            if boot_workload == "init":
                                for marker in ("{beam_init_phase,script_started}",
                                               "{beam_init_phase,application_stop_pass}"):
                                    assert marker in text, name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)", text)
                                assert len(cleaned) == len(set(cleaned)) == 7, name
                                record["erts_boot_probe"]["init_script"] = {
                                    "registered_init": True, "status": ["started", "started"],
                                    "boot_worker_normal_exit": True,
                                    "empty_on_load_handler": True,
                                    "kernel_process_controller_link": True,
                                    "controller_unmodified": True,
                                    "increment_calls": 100, "counter": 5091,
                                    "application_stopped": True, "logger_reports": 1,
                                    "cancelled_exit_timers": 1,
                                    "process_local_cleanups": len(cleaned),
                                    "kernel_application_booted": False,
                                }
                            if boot_workload == "logger":
                                for phase in ("service_started", "routing_pass", "service_stopped"):
                                    assert "{beam_logger_phase," + phase + "}" in text, name
                                events = re.findall(
                                    r"\{beam_logger_event,info,(<[^>]+>),(alpha|beta),#\{sequence=>(\d+)\}\}", text)
                                assert len(events) == len(set(events)) == 60, name
                                assert len({pid for pid, _, _ in events}) == 4, name
                                assert sum(stream == "alpha" for _, stream, _ in events) == 30, name
                                assert sum(stream == "beta" for _, stream, _ in events) == 30, name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)", text)
                                assert len(cleaned) == len(set(cleaned)) == 17, name
                                record["erts_boot_probe"]["logger_service"] = {
                                    "upstream_server": True, "bootstrap_simple_removed": True,
                                    "events": 60, "producer_processes": 4, "independent_sinks": 3,
                                    "aggregate_console_events": len(events),
                                    "alpha_sink_events": 20, "beta_sink_events": 30,
                                    "live_level_update": True, "invalid_update_preserved_config": True,
                                    "server_stopped": True, "ets_table_released": True,
                                    "process_local_cleanups": len(cleaned),
                                }
                            if boot_workload == "code":
                                for phase in ("service_started", "modules_loaded", "execution_pass"):
                                    assert "{beam_code_phase," + phase + "}" in text, name
                                values = [tuple(map(int, row)) for row in re.findall(
                                    r"\{beam_code_result,(\d+),(\d+),(\d+)\}", text)]
                                assert sorted(values) == [(n, n*n, n+7) for n in range(1,33)], name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)", text)
                                assert len(cleaned) == len(set(cleaned)) == 35, name
                                record["erts_boot_probe"]["code_service"] = {
                                    "upstream_code_server": True, "immutable_image": True,
                                    "load_file": True, "load_binary": True,
                                    "modules_loaded": 2, "worker_processes": 32,
                                    "squares": sum(row[1] for row in values),
                                    "added": sum(row[2] for row in values),
                                    "process_local_cleanups": len(cleaned),
                                    "filesystem_backend": False, "purge_qualified": False,
                                }
                            if boot_workload == "io":
                                for phase in ("services_started", "routing_pass", "services_stopped"):
                                    assert "{beam_io_phase," + phase + "}" in text, name
                                for stream, level in (("stdout","INFO"),("stderr","ERROR")):
                                    events = re.findall(r"\[log level=" + level + r" id=erts\." + stream +
                                                        r"\] beam_io_" + stream + r" (\d+) (\d+)",text)
                                    assert sorted((int(n),int(i)) for n,i in events) == [
                                        (n,i) for n in range(1,5) for i in range(1,11)],name
                                assert text.count("[log level=INFO id=erts.stdout]") == 45,name
                                assert text.count("[log level=ERROR id=erts.stderr]") == 41,name
                                assert "[log level=INFO id=erts.stdout] beam_io_unicode λ" in text,name
                                assert "[log level=ERROR id=erts.stderr] beam_io_latin1 é" in text,name
                                assert r"beam_io_controls\u{9}X\u{D}Y\\Z" in text,name
                                chunks = re.findall(r"\[log level=INFO id=erts\.stdout\] (L+)(?:\r?\n|$)",text)
                                assert list(map(len,chunks)) == [128,128,44],name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)",text)
                                assert len(cleaned) == len(set(cleaned)) == 8,name
                                record["erts_boot_probe"]["log_io"] = {
                                    "stdout_events":40,"stderr_events":40,
                                    "producer_processes":4,"native_stdin":False,
                                    "unicode_and_latin1":True,"control_escaping":True,
                                    "long_write_chunks":[128,128,44],
                                    "process_local_cleanups":len(cleaned),
                                }
                            if boot_workload == "file":
                                for phase in ("service_started", "namespace_pass", "handles_pass", "service_stopped", "peer_loss_pass"):
                                    assert "{beam_file_phase," + phase + "}" in text,name
                                assert "{beam_file_content,1024,130560}" in text,name
                                cleaned = re.findall(
                                    r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)",text)
                                assert len(cleaned) == len(set(cleaned)) == 20,name
                                record["erts_boot_probe"]["file_image"] = {
                                    "upstream_file_server":True,"upstream_file_io_loop":True,
                                    "read_only":True,"data_bytes":1024,"data_sum":130560,
                                    "raw_cursor":True,"owner_death":True,
                                    "missing_provider_rejected":True,"snapshot_after_peer_loss":True,
                                    "process_local_cleanups":len(cleaned),
                                    "file_server_stopped":True,
                                }
                            if boot_workload == "kernel":
                                for phase in ("kernel_started", "services_pass"):
                                    assert "{beam_kernel_phase," + phase + "}" in text,name
                                for route,body in (
                                    ("INFO id=erts.stdout", "beam_kernel_stdout 42"),
                                    ("ERROR id=erts.stderr", "beam_kernel_stderr 43"),
                                    ("WARN id=erts.otp", "warning: beam_kernel_logger 44"),
                                    ("ERROR id=erts.otp", "error: beam_kernel_logger_error 45"),
                                    ("WARN id=erts.otp", "warning: beam_kernel_proxy 46")):
                                    assert text.count("[log level=" + route + "] " + body) == 1,name
                                assert text.count("[log level=INFO id=erts.stdout]") == 1,name
                                assert text.count("[log level=ERROR id=erts.stderr]") == 1,name
                                assert text.count("[log level=WARN id=erts.otp]") == 2,name
                                assert text.count("[log level=ERROR id=erts.otp]") == 1,name
                                assert "removed_failing_handler" not in text,name
                                cleaned = re.findall(r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)",text)
                                assert len(cleaned) == len(set(cleaned)) == 11,name
                                record["erts_boot_probe"]["kernel_boot"] = {
                                    "profile":"minimal", "kernel_application_booted":True,
                                    "kernel_children":10, "live_essential_children":9,
                                    "code_start_wrapper":True, "release_files":True,
                                    "headless_io":True, "logger_proxy":True,
                                    "native_log_records":5, "process_local_cleanups":len(cleaned),
                                    "kernel_and_native_cohort_retained":True,
                                }
                            if boot_workload == "release":
                                for phase in ("kernel_started","services_pass"):
                                    assert "{beam_release_phase," + phase + "}" in text,name
                                for route,body in (
                                    ("INFO id=erts.stdout","beam_release_stdout 42"),
                                    ("ERROR id=erts.stderr","beam_release_stderr 43"),
                                    ("WARN id=erts.otp","warning: beam_release_logger 44"),
                                    ("ERROR id=erts.otp","error: beam_release_logger_error 45"),
                                    ("WARN id=erts.otp","warning: beam_release_proxy 46"),
                                    ("WARN id=erts.otp","warning: beam_release_cycle 41 5091"),
                                    ("WARN id=erts.otp","warning: beam_release_cycle 73 5123")):
                                    assert text.count("[log level=" + route + "] " + body) == 1,name
                                assert text.count("[log level=INFO id=erts.stdout]") == 1,name
                                assert text.count("[log level=ERROR id=erts.stderr]") == 1,name
                                assert text.count("[log level=WARN id=erts.otp]") == 4,name
                                assert text.count("[log level=ERROR id=erts.otp]") == 1,name
                                assert "{beam_release_phase,cycle_pass,41,5091}" in text,name
                                assert "{beam_release_phase,cycle_pass,73,5123}" in text,name
                                assert "removed_failing_handler" not in text,name
                                cleaned = re.findall(r"\[log level=INFO id=erts\.process\] BEAM process resources released pid=(<[^>]+>)",text)
                                assert len(cleaned) == len(set(cleaned)) == 21,name
                                record["erts_boot_probe"]["release_boot"] = {
                                    "applications":["kernel","stdlib","knytos_application_demo"],
                                    "application_cycles":2,"calls":200,
                                    "autoloaded_application_modules":2, "native_log_records":7,
                                    "missing_dependency_rejected":True,"missing_resource_rejected":True,
                                    "process_local_cleanups":len(cleaned),
                                    "kernel_and_native_cohort_retained":True,
                                }
                            record["erts_boot_probe"]["beam_module_executed"] = True
                        record["cases"].append({"name": name, "case": number, "passed": True,
                                                "deployment": transition, "observation": serial_text[before:]})
                        save()
                    if args.atomvm_node_shutdown or args.erts_node_shutdown:
                        command([signer, "node-key", GUEST_MAC], "shutdown-node-key")
                        node = (output / "shutdown-node-key.txt").read_text().strip()
                        now = int(time.time())
                        intent = output / "node.cshutdown"
                        command([signer, "shutdown-sign", intent, now, node, now, now + 300,
                                 60000, SHORT_NODE_PHASE_MS if args.erts_short_node_phase else 5000, key],
                                "shutdown-sign")
                        initial = serial.read_text(errors="replace")
                        if args.erts_node_shutdown:
                            assert len(live) == 1 and live[0][1] == 551
                        for name, _, asid, before in live:
                            assert "[c-runtime] exit=" not in domain_logs(initial[before:], asid), name
                        qmp = diagnostic.Qmp(transport + "/qmp.sock")
                        try:
                            deadline = time.monotonic() + 90
                            if rpc_node_probe:
                                with (output / "shutdown-admission.txt").open("w") as admission:
                                    management.submit_prepared(drain_args, remaining, environment=environment, log=admission)
                            else:
                                command(["python3", drain, "submit", "--intent", intent,
                                         "--client-tool", signer, "--status-port", 28080,
                                         "--deployment-port", 28081, "--serial-log", serial],
                                        "shutdown-admission", env=environment, timeout=50)
                            event = qmp.receive(deadline)
                            while event.get("event") != "SHUTDOWN":
                                event = qmp.receive(deadline)
                            assert event["data"]["guest"] is True and event["data"]["reason"] == "guest-shutdown", event
                            assert process.wait(timeout=max(0, deadline - time.monotonic())) == 0
                        finally:
                            qmp.close()
                        command(["python3", drain, "verify", serial], "shutdown-ingress-verify")
                        final = serial.read_text(errors="replace")
                        stopping = final[len(initial):]
                        ordered = ["[agent] node shutdown requested deadline_ms=",
                                   "[agent] application domains drained; draining connectors",
                                   "[agent] child domains drained for node shutdown",
                                   "[shutdown] DeploymentAgent: acknowledged=1 unacknowledged=0 forced=0 lifecycle_status=2",
                                   "[shutdown] POWER-OFF REQUESTED via PSCI"]
                        positions = [stopping.index(stage) for stage in ordered]
                        assert positions == sorted(positions), positions
                        vm_drain = stopping[positions[0]:positions[1]]
                        for name, number, asid, before in live:
                            if args.erts_node_shutdown:
                                checked = verify_erts_node(final[before:], instance, first[0], roots[0][1],
                                                           busy_join_probe, stalled_stop_probe, args.erts_short_node_phase,
                                                           overlap_grace_ms)
                                if rpc_node_probe:
                                    record["erts_boot_probe"]["rpc_node"] = verify_rpc_node(
                                        final, instance, rpc_client_node_probe)
                                record["erts_boot_probe"].update(beam_module_executed=True, node_stop=checked)
                            else:
                                checked = verify_vm_shutdown(vm_drain, name, asid, retirement_cases[number],
                                                             scheduler_cases[number], "node", number in service_workers)
                            record["cases"].append({"name": name, "case": number, "passed": True,
                                                    **checked, "observation": final[before:]})
                        admitted = [json.loads(line)["generation"]
                                    for line in (output / "shutdown-admission.txt").read_text().splitlines()
                                    if line.startswith("{")]
                        assert admitted == [1], admitted
                        record["node_shutdown"] = {"admitted_generation": admitted[0], "target_node": node,
                                                   "intent_sha256": digest(intent), "qmp_event": event,
                                                   "qemu_exit_status": process.returncode}
                    record["outcome"] = "passed"
                except BaseException:
                    record["snapshot"] = diagnostic.capture(output, {"serial_log": str(serial), "transport": transport, "cpus": args.smp}, "C-runtime-fixture-failure")
                    raise
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                    if host_trace:
                        host_trace.finish()
    except BaseException as error:
        record.update(outcome="failed", error=repr(error))
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
