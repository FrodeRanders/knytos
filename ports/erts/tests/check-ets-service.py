#!/usr/bin/env python3
"""Correlate ETS ownership checks with normal LPs and native local cleanup."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

LOG = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)")
PID = r"(<\d+\.\d+\.\d+>)"
ROLES = {"writer1", "writer2", "heir_owner", "giveaway_owner"}


def verify(text, asid, schedulers):
    markers = Counter()
    cleanup = {}
    native = {}
    readiness = []
    expected = (f"[log level=INFO id=erts.stdout] ets_service ready schedulers={schedulers} "
                "rows=2000 total=1001000 gc=20 transfers=3 exits=4")
    for index, line in enumerate(text.splitlines()):
        match = LOG.fullmatch(line)
        if not match or int(match[2]) != asid:
            continue
        lp, body = int(match[1]), match[3]
        marker = re.fullmatch(r"\[log level=INFO id=erts.smp\] normal_scheduler=(\d+)", body)
        if marker:
            markers[int(marker[1]), lp] += 1
        role = re.fullmatch(r"\{ets_service_cleanup,([a-z0-9_]+)," + PID + r"\}", body)
        if role:
            assert role[1] in ROLES and role[1] not in cleanup, body
            cleanup[role[1]] = (role[2], index)
        released = re.fullmatch(r"\[log level=INFO id=erts.process\] "
                                r"BEAM process resources released pid=" + PID, body)
        if released:
            native.setdefault(released[1], []).append(index)
        if body == expected:
            readiness.append(index)
    assert markers == (Counter({(1, 1): 1, (2, 0): 1}) if schedulers == 2 else Counter()), markers
    assert len(readiness) == 1, readiness
    assert set(cleanup) == ROLES, cleanup
    assert len({pid for pid, _ in cleanup.values()}) == 4, cleanup
    for role, (pid, index) in cleanup.items():
        assert len(native.get(pid, [])) == 1, (role, pid, native.get(pid))
        assert native[pid][0] < index < readiness[0], (role, pid)
    return dict(asid=asid, normal_schedulers=schedulers, shared_rows=2000,
                atomic_update_total=1001000, explicit_gc=20, heir_transfers=1,
                explicit_giveaways=2, process_local_cleanup={role: pid for role, (pid, _) in cleanup.items()},
                private_table_cleanup_verified=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--build-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    record = json.loads(args.run.read_text())
    manifest = json.loads(args.build_manifest.read_text())
    assert record["outcome"] == "passed"
    execution = record["erts_boot_probe"]
    assert hashlib.sha256(args.build_manifest.read_bytes()).hexdigest() == execution["build_manifest_sha256"]
    assert manifest["unsigned_elf_sha256"] == execution["unsigned_elf_sha256"]
    schedulers = manifest["normal_schedulers"]
    assert schedulers in (1, 2)
    assert manifest["normal_scheduler_processors"] == ([1, 0] if schedulers == 2 else [1])
    service = execution["service"]
    assert service["application"] == "ets_service"
    assert service["active_applications"] == ["ets_service"] and service["library_applications"] == []
    assert service["retirement"]["forced"] and not service["retirement"]["acknowledged"]
    asid = service["asid"]
    text = (args.run.parent/"serial.txt").read_text()
    result = verify(text, asid, schedulers)
    lines = text.splitlines(keepends=True)
    target_pid = result["process_local_cleanup"]["writer1"]
    release = next(line for line in lines if f"asid={asid} " in line
                   and line.rstrip().endswith("BEAM process resources released pid="+target_pid))
    role = next(line for line in lines if f"asid={asid} " in line
                and f"{{ets_service_cleanup,writer1,{target_pid}}}" in line)
    ready = next(line for line in lines if f"asid={asid} " in line
                 and "ets_service ready schedulers=" in line)
    controls = {
        "missing-native-cleanup": text.replace(release, ""),
        "duplicate-managed-role": text+role,
        "wrong-atomic-total": text.replace(ready, ready.replace("total=1001000", "total=1001001")),
        "wrong-process-correlation": text.replace(role, role.replace(target_pid, "<999.999.999>")),
        "missing-readiness": text.replace(ready, ""),
    }
    if schedulers == 2:
        marker = next(line for line in lines if f"asid={asid} " in line and "normal_scheduler=2" in line)
        controls["both-normal-markers-on-lp1"] = text.replace(marker, marker.replace("lp=0 ", "lp=1 "))
    for name, bad in controls.items():
        try:
            verify(bad, asid, schedulers)
        except AssertionError:
            continue
        raise AssertionError("unsafe checker control accepted: "+name)
    result["unsafe_checker_controls_rejected"] = list(controls)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
