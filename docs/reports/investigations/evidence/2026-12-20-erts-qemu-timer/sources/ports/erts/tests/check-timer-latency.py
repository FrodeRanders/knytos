#!/usr/bin/env python3
"""Validate timer diagnostics without treating a timeout capture as readiness."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

PID = r"<\d+\.\d+\.\d+>"
STATS = r"\{\d+,\d+,\d+,\d+,\d+,\{\d+,\d+,\d+,\d+,\d+,\d+\}\}"
LOG = re.compile(r"\[\+\s+([0-9.]+)\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)")


def stats(value):
    numbers = tuple(map(int, re.findall(r"\d+", value)))
    count, elapsed, total, low, high, *bins = numbers
    assert 0 < count <= 3000 and count % 250 == 0, numbers
    assert len(bins) == 6 and sum(bins) == count, numbers
    assert 0 <= low <= high and low * count <= total <= high * count, numbers
    assert elapsed >= total, numbers
    floors = (0, 2000, 4000, 8000, 16000, 32000)
    assert sum(low >= bound for bound in floors[1:]) == next(i for i, n in enumerate(bins) if n), numbers
    assert sum(high >= bound for bound in floors[1:]) == max(i for i, n in enumerate(bins) if n), numbers
    assert total >= sum(n * floor for n, floor in zip(bins, floors)), numbers
    if not bins[-1]:
        assert total <= sum(n * (bound - 1) for n, bound in zip(bins, floors[1:])), numbers
    return numbers


def verify(text, schedulers, asid=None):
    assert schedulers in (1, 2)
    workers, progress, cleanups, pending, native = {}, {}, {}, {}, {}
    publications, starts, idle, completed, expired, ready, init = [], [], [], [], [], [], []
    markers = Counter()
    for index, line in enumerate(text.splitlines()):
        timestamp, lp, body = None, None, line
        if asid is not None:
            match = LOG.fullmatch(line)
            if not match or int(match[3]) != asid:
                continue
            timestamp, lp, body = float(match[1]), int(match[2]), match[4]
        match = re.fullmatch(r"\{timer_probe_started,(-?\d+),20000\}", body)
        if match:
            starts.append(index)
        match = re.fullmatch(r"\{timer_probe_idle_complete,(\d+)\}", body)
        if match:
            assert int(match[1]) >= 6500
            idle.append(index)
        match = re.fullmatch(r"\{timer_probe_worker,([1-4]),(" + PID + r"),([12])\}", body)
        if match:
            n, pid, lane = int(match[1]), match[2], int(match[3])
            assert n not in workers and pid not in [w[0] for w in workers.values()]
            assert lane == 1 + n % schedulers
            workers[n] = (pid, index)
            progress[n] = []
        match = re.fullmatch(r"\{timer_probe_progress,([1-4]),(" + PID + r"),(" + STATS + r")\}", body)
        if match:
            n, pid, sample = int(match[1]), match[2], stats(match[3])
            assert n in workers and workers[n][0] == pid and n not in cleanups
            previous = progress[n][-1][0] if progress[n] else None
            assert sample[0] == (previous[0] + 250 if previous else 250)
            if previous:
                assert sample[1] >= previous[1] and sample[2] >= previous[2]
                assert sample[1] - previous[1] >= sample[2] - previous[2]
                assert sample[3] <= previous[3] and sample[4] >= previous[4]
                assert all(a >= b for a, b in zip(sample[5:], previous[5:]))
            progress[n].append((sample, index))
        match = re.fullmatch(r"\{timer_probe_cleanup,([1-4]),(" + PID + r")\}", body)
        if match:
            n, pid = int(match[1]), match[2]
            assert n in workers and workers[n][0] == pid and n not in cleanups
            assert progress[n] and progress[n][-1][0][0] == 3000
            cleanups[n] = index
        match = re.fullmatch(r"\{timer_probe_pending,([1-4]),(" + PID + r"),(true|false),(true|false),(none|" + STATS + r")\}", body)
        if match:
            n, pid = int(match[1]), match[2]
            assert n in workers and workers[n][0] == pid and n not in pending
            done, down = match[3] == "true", match[4] == "true"
            sample = None if match[5] == "none" else stats(match[5])
            previous = progress[n][-1][0] if progress[n] else None
            if sample and previous:
                assert sample[0] == previous[0] and sample[2:] == previous[2:]
                assert sample[1] >= previous[1]
            else:
                assert sample is previous is None
            assert (done and down) == (n in cleanups)
            if done:
                assert sample and sample[0] == 3000
            pending[n] = dict(done=done, down=down, stats=sample)
        match = re.fullmatch(r"\{timer_probe_complete,(\d+)\}", body)
        if match:
            assert 6500 <= int(match[1]) < 20000
            completed.append((int(match[1]), index))
        match = re.fullmatch(r"\{timer_probe_deadline,(\d+)\}", body)
        if match:
            assert int(match[1]) >= 20000
            expired.append((int(match[1]), index))
        expected = f"timer_latency_service ready workers=4 reads=12000 wait_ms=2 schedulers={schedulers}"
        if body == ("[log level=INFO id=erts.stdout] " if asid is not None else "") + expected:
            ready.append(index)
        match = re.fullmatch(r"\[log level=INFO id=erts.time\] BEAM clock refresh sequence=(\d+) attempts=([1-4]) age_limit_ms=5000 query_ns=(\d+)", body)
        if match:
            assert lp == 0
            publications.append((int(match[1]), int(match[3]), timestamp, index))
        match = re.fullmatch(r"\[log level=INFO id=erts.process\] BEAM process resources released pid=(" + PID + r")", body)
        if match:
            native.setdefault(match[1], []).append(index)
        match = re.fullmatch(r"\[log level=INFO id=erts.smp\] normal_scheduler=(\d+)", body)
        if match:
            markers[int(match[1]), lp] += 1
        match = re.fullmatch(r"\{knytos_beam_init_complete,(" + PID + r"),(" + PID + r")\}", body)
        if match:
            init.append((match[1], match[2], index))

    assert len(starts) == len(idle) == 1 and starts[0] < idle[0]
    assert set(workers) == {1, 2, 3, 4}
    assert all(idle[0] < where for _, where in workers.values())
    success = bool(ready)
    if success:
        assert len(ready) == len(completed) == 1 and not expired and not pending
        assert set(cleanups) == {1, 2, 3, 4}
        assert max(cleanups.values()) < completed[0][1] < ready[0]
    else:
        assert len(expired) == 1 and not completed
        assert set(pending) == {1, 2, 3, 4} or set(cleanups) == {1, 2, 3, 4}
        assert all(index < expired[0][1] for samples in progress.values() for _, index in samples)
        assert "timer_probe_timeout" in text
    if asid is not None:
        assert len(publications) >= 5
        assert [p[0] for p in publications] == list(range(1, len(publications) + 1))
        assert markers == (Counter({(1, 1): 1, (2, 0): 1}) if schedulers == 2 else Counter())
        for n, where in cleanups.items():
            pid = workers[n][0]
            assert len(native.get(pid, [])) == 1 and native[pid][0] < where
        if success:
            assert len(init) == 1 and ready[0] < init[0][2]
            assert len(native.get(init[0][1], [])) == 1
            assert ready[0] < native[init[0][1]][0] < init[0][2]
        else:
            assert not init and re.search(r"Aborting user address space " + str(asid) + r"\b", text)

    result = dict(outcome="ready" if success else "timeout", normal_schedulers=schedulers,
                  elapsed_ms=(completed if success else expired)[0][0], workers={},
                  native_cleanup_correlations=len(cleanups) if asid is not None else None)
    if asid is not None and success:
        result["init_pid"], result["init_boot_worker"] = init[0][:2]
    for n, (pid, _) in workers.items():
        sample = progress[n][-1][0] if progress[n] else None
        result["workers"][str(n)] = dict(pid=pid, checkpoints=len(progress[n]),
            last_stats=sample, cleaned=n in cleanups,
            mean_wait_us=round(sample[2] / sample[0], 3) if sample else None,
            other_us=sample[1] - sample[2] if sample else None)
    if publications:
        end = ready[0] if success else expired[0][1]
        active = [p for p in publications if idle[0] < p[3] < end]
        assert active
        result["queries"] = dict(publications=len(publications),
            sum_ns=sum(p[1] for p in publications), max_ns=max(p[1] for p in publications),
            active_count=len(active), active_sum_ns=sum(p[1] for p in active),
            active_max_ns=max(p[1] for p in active),
            durations_ns=[p[1] for p in publications],
            max_publication_gap_seconds=max(b[2] - a[2] for a, b in zip(publications, publications[1:])))
    return result


def controls(text, schedulers, asid):
    first = re.search(r"\{timer_probe_progress,([1-4]),(" + PID + r"),(" + STATS + r")\}", text)
    assert first
    n, pid, sample = first.groups()
    corrupt = {
        "bad-progress-count": text.replace(sample, sample.replace("{250,", "{249,", 1), 1),
        "wrong-worker-pid": text.replace(first[0], first[0].replace(pid, "<9.9.9>"), 1),
        "missing-checkpoint": text.replace(first[0], "{removed_checkpoint}", 1),
        "duplicate-checkpoint": text.replace(first[0], first[0] + "\n" + first[0], 1),
        "missing-idle": re.sub(r"\{timer_probe_idle_complete,\d+\}", "{removed_idle}", text, count=1),
        "bad-histogram-total": text.replace(sample, re.sub(r",\{\d+,", ",{9999,", sample), 1),
    }
    if asid is not None:
        # Preserve the log envelope when duplicating the first progress record.
        line = next(line for line in text.splitlines() if first[0] in line)
        corrupt["duplicate-checkpoint"] = text.replace(line, line + "\n" + line, 1)
        corrupt["changed-age-policy"] = text.replace("age_limit_ms=5000", "age_limit_ms=5001", 1)
        corrupt["missing-query-measurement"] = re.sub(r" query_ns=\d+", "", text, count=1)
        if "timer_probe_complete," in text:
            corrupt["missing-native-cleanup"] = text.replace(
                "BEAM process resources released pid=" + pid, "removed_native_cleanup", 1)
            corrupt["wrong-init-worker"] = re.sub(
                r"(\{knytos_beam_init_complete," + PID + r",)" + PID,
                r"\g<1><9.9.9>", text, count=1)
        else:
            corrupt["missing-abort"] = re.sub(r"Aborting user address space " + str(asid) + r"\b", "removed_abort", text)
    for name, value in corrupt.items():
        try:
            verify(value, schedulers, asid)
        except AssertionError:
            continue
        raise AssertionError("unsafe diagnostic capture accepted: " + name)
    return list(corrupt)


def wait_windows(text, asid):
    clocks, windows, idle, end = {}, [], None, None
    pattern = (r"\[log level=INFO id=erts.wait\] BEAM wait seq=(\d+) total=(\d+) n=(\d+) lost=(\d+) "
               r"deadlines=(\d+) ready=(\d+) req_ns=(\d+) round_ns=(\d+) actual_ns=(\d+) max_ns=(\d+) early=(\d+)")
    for index, line in enumerate(text.splitlines()):
        match = LOG.fullmatch(line)
        if not match or int(match[3]) != asid:
            continue
        body = match[4]
        clock = re.match(r"\[log level=INFO id=erts.time\] BEAM clock refresh sequence=(\d+) ", body)
        if clock:
            clocks[int(clock[1])] = index
        if body.startswith("{timer_probe_idle_complete,"):
            idle = index
        if body.startswith("{timer_probe_deadline,") or "timer_latency_service ready workers=" in body:
            end = index
        if not body.startswith("[log level=INFO id=erts.wait]"):
            continue
        record = re.fullmatch(pattern, body)
        assert record and int(match[2]) == 0, body
        seq, total, n, lost, deadlines, ready, requested, rounded, actual, maximum, early = map(int, record.groups())
        assert 0 <= total <= 65536 and n + lost == min(total, 128)
        assert deadlines + ready == n and early == 0
        if deadlines:
            assert 0 < requested <= rounded <= deadlines * 10000000
            assert rounded >= deadlines * 1000000 and rounded % 1000000 == 0
            assert rounded - requested < deadlines * 1000000
            assert actual >= rounded and maximum * deadlines >= actual
        else:
            assert requested == rounded == actual == maximum == 0
        assert seq in clocks and clocks[seq] < index
        if windows:
            assert total >= windows[-1]["total"]
        windows.append(dict(seq=seq, total=total, n=n, lost=lost, deadlines=deadlines,
                            ready=ready, requested_ns=requested, rounded_ns=rounded,
                            actual_ns=actual, max_ns=maximum, index=index))
    assert [w["seq"] for w in windows] == sorted(clocks) == list(range(1, len(clocks) + 1))
    assert idle is not None and end is not None and idle < end
    selected, previous_end = [], 0
    for window in windows:
        if idle < window["index"] < end and window["total"] - min(window["total"], 128) >= previous_end:
            selected.append(window)
            previous_end = window["total"]
    count = sum(w["deadlines"] for w in selected)
    assert count > 0
    requested = sum(w["requested_ns"] for w in selected)
    rounded = sum(w["rounded_ns"] for w in selected)
    actual = sum(w["actual_ns"] for w in selected)
    return dict(windows=windows, selected_sequences=[w["seq"] for w in selected],
                deadline_samples=count, ready_samples=sum(w["ready"] for w in selected),
                unavailable=sum(w["lost"] for w in selected),
                requested_mean_us=round(requested / count / 1000, 3),
                rounded_mean_us=round(rounded / count / 1000, 3),
                actual_mean_us=round(actual / count / 1000, 3),
                rounding_mean_us=round((rounded - requested) / count / 1000, 3),
                backend_mean_us=round((actual - rounded) / count / 1000, 3),
                capped=any(w["total"] == 65536 for w in windows))


def wait_controls(text, asid):
    active = next(line for line in text.splitlines()
                  if f"asid={asid} " in line and "BEAM wait seq=" in line
                  and re.search(r"deadlines=[1-9]\d* ", line))
    corrupt = {
        "missing-window": text.replace(active, "removed_wait_window", 1),
        "wrong-window-accounting": text.replace(active, re.sub(r" n=\d+", " n=999", active), 1),
        "invalid-rounding": text.replace(active, re.sub(r" round_ns=\d+", " round_ns=0", active), 1),
        "early-deadline": text.replace(active, active.replace("early=0", "early=1"), 1),
    }
    for name, value in corrupt.items():
        try:
            wait_windows(value, asid)
        except AssertionError:
            continue
        raise AssertionError("unsafe wait window accepted: " + name)
    return list(corrupt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--build-manifest", type=Path)
    parser.add_argument("--host-schedulers", type=int, choices=(1, 2))
    parser.add_argument("--allow-timeout", action="store_true",
                        help="analyze partial timeout measurements; campaign outcome remains failed")
    parser.add_argument("--wait-diagnostics", action="store_true",
                        help="also require and validate sampled short-event wait windows")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.wait_diagnostics and args.host_schedulers:
        parser.error("--wait-diagnostics requires a native capture")
    if args.host_schedulers:
        text = args.capture.read_text()
        result = verify(text, args.host_schedulers)
        result["controls_rejected"] = controls(text, args.host_schedulers, None)
    else:
        if not args.build_manifest:
            parser.error("native captures require --build-manifest")
        record = json.loads(args.capture.read_text())
        build = json.loads(args.build_manifest.read_text())
        execution = record["erts_boot_probe"]
        assert hashlib.sha256(args.build_manifest.read_bytes()).hexdigest() == execution["build_manifest_sha256"]
        assert build["unsigned_elf_sha256"] == execution["unsigned_elf_sha256"]
        assert build["clock_diagnostics"] is True
        assert build["clock_reactor"] == dict(max_age_ms=5000, interval_ms=1250, publication_attempts=4)
        assert build["packaged_application"]["application"] == "timer_latency_service"
        assert build["packaged_application"]["boot_timeout_ms"] == 30000
        text = (args.capture.parent / "serial.txt").read_text()
        origins = re.findall(r"\[EL0 LOG\] lp=\d+ asid=(\d+) \{timer_probe_started,-?\d+,20000\}", text)
        assert len(origins) == 1
        asid = int(origins[0])
        result = verify(text, build["normal_schedulers"], asid)
        assert record["outcome"] == ("passed" if result["outcome"] == "ready" else "failed")
        if result["outcome"] == "ready":
            service = execution["service"]
            assert service["asid"] == asid and service["application"] == "timer_latency_service"
            assert service["init"]["is_first_process"] and service["init"]["pid"] == result["init_pid"]
            assert service["init_boot_worker"] == result["init_boot_worker"]
            assert service["retirement"]["forced"] and not service["retirement"]["acknowledged"]
        result["campaign_outcome"] = record["outcome"]
        result["controls_rejected"] = controls(text, build["normal_schedulers"], asid)
        if args.wait_diagnostics:
            assert build["wait_diagnostics"] == dict(capacity=128, max_samples=65536, max_timeout_ns=10000000)
            result["wait_observations"] = wait_windows(text, asid)
            result["wait_controls_rejected"] = wait_controls(text, asid)
    if result["outcome"] == "timeout" and not args.allow_timeout:
        parser.error("capture timed out; use --allow-timeout to analyze retained partial data")
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded)
    print(encoded, end="")


if __name__ == "__main__":
    main()
