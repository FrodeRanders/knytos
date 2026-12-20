#!/usr/bin/env python3
"""Exercise optional host tracing before any guest workload is admitted."""
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("host_trace", ROOT / "ports/libc/qemu-timer-trace.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class Qmp:
    def __init__(self, fail_at=None, cpus=None):
        self.fail_at, self.calls, self.closed, self.close_count = fail_at, [], False, 0
        self.cpus = cpus if cpus is not None else [{"cpu-index": 0, "thread-id": 101}, {"cpu-index": 1, "thread-id": 102}]

    def command(self, name, args=None):
        self.calls.append((name, args))
        if len(self.calls) == self.fail_at:
            raise RuntimeError("injected QMP rejection")
        return self.cpus if name == "query-cpus-fast" else {}

    def close(self):
        self.closed = True
        self.close_count += 1


def main():
    checks = []
    with tempfile.TemporaryDirectory() as work:
        def capture(qmp):
            return probe.TimerTrace(work, work, lambda _: qmp, 2)
        qmp = Qmp()
        trace = capture(qmp)
        trace.start()
        trace.stop()
        assert qmp.close_count == 2 and trace.record["state"] == "disabled"
        assert len(qmp.calls) == 2 + 2*len(probe.EVENTS)
        checks.append("enable-disable-and-close")
        qmp=Qmp();trace=probe.TimerTrace(work,work,lambda _:qmp,2,probe.EXPIRY_EVENTS)
        trace.start();trace.stop()
        assert trace.record['events']==list(probe.EXPIRY_EVENTS)
        assert len(qmp.calls)==2+2*len(probe.EXPIRY_EVENTS)
        checks.append('explicit-expiry-event-profile')
        qmp = Qmp(fail_at=4)
        trace = capture(qmp)
        try: trace.start()
        except RuntimeError: pass
        else: raise AssertionError("accepted failed enable")
        assert qmp.closed and trace.record["state"] == "enable-failed"
        assert len(trace.record["enabled"]) == 2
        assert all(not args["enable"] for _,args in qmp.calls[-2:])
        checks.append("partial-enable-rollback")
        qmp=Qmp(cpus=[{"cpu-index": 0, "thread-id": 1}, {"cpu-index": 1, "thread-id": 1}]);trace=capture(qmp);trace.start()
        assert trace.record["host_thread_cpus"] == {"1": [0,1]}
        checks.append("shared-thread-retains-both-cpu-identities")
        for name, cpus in (("index-gap", [{"cpu-index": 0, "thread-id": 1}, {"cpu-index": 2, "thread-id": 2}]),
                           ("boolean-thread", [{"cpu-index": 0, "thread-id": True}, {"cpu-index": 1, "thread-id": 2}])):
            qmp=Qmp(cpus=cpus);trace=capture(qmp)
            try: trace.start()
            except AssertionError: pass
            else: raise AssertionError(name)
            assert qmp.closed and not trace.record["enabled"]
            checks.append(name)
        qmp=Qmp();trace=capture(qmp);trace.start();qmp.fail_at=len(qmp.calls)+1
        try: trace.stop()
        except RuntimeError: pass
        else: raise AssertionError("accepted failed disable")
        assert qmp.closed and trace.record["state"] == "disable-failed"
        assert len(trace.record["disable_errors"]) == 1
        checks.append("disable-failure-attempts-all-events")
        def unavailable(_): raise OSError("no QMP")
        trace=probe.TimerTrace(work,work,unavailable,2)
        try: trace.start()
        except OSError: pass
        else: raise AssertionError("accepted absent QMP")
        assert trace.record["state"] == "enable-failed"
        checks.append("connection-failure")
        probe.LIMIT=16;trace=capture(Qmp());trace.path.write_bytes(b'x'*17)
        for method in (trace.check_budget,trace.finish):
            try: method()
            except RuntimeError: pass
            else: raise AssertionError("accepted overflow")
            assert trace.record["threshold_exceeded"]
        assert trace.record["log_bytes"] == 17 and len(trace.record["log_sha256"]) == 64
        checks.append("threshold-and-finalization-failure")
    print(json.dumps(dict(controls=checks, passed=len(checks)),indent=2))


if __name__ == "__main__":
    main()
