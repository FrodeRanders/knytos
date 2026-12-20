#!/usr/bin/env python3
"""Bounded hosted QMP control for the optional ERTS timer diagnostic."""
import hashlib
from pathlib import Path
import time

EVENTS = ("arm_gt_cval_write", "arm_gt_tval_write", "arm_gt_cntvoff_write",
          "arm_gt_cntpoff_write", "arm_gt_recalc", "arm_gt_update_irq",
          "gicv3_redist_set_irq", "gicv3_icc_iar1_read")
EXPIRY_EVENTS = ("knytos_main_poll", "knytos_vtimer_expiry")
LIMIT = 32 * 1024 * 1024


class TimerTrace:
    def __init__(self, output, transport, qmp_factory, cpus, events=EVENTS):
        self.path = Path(output) / "qemu-timer.log"
        self.endpoint = Path(transport) / "qmp.sock"
        self.qmp_factory, self.cpus = qmp_factory, cpus
        self.events = tuple(events)
        self.record = dict(events=list(self.events), threshold_bytes=LIMIT, state="prepared", enabled=[],
                           log_file=self.path.name, threshold_exceeded=False)

    def check_budget(self):
        size = self.path.stat().st_size if self.path.exists() else 0
        if size > LIMIT:
            self.record.update(threshold_exceeded=True, observed_bytes=size)
            raise RuntimeError("QEMU timer trace exceeded observation threshold")

    def start(self):
        assert self.record["state"] == "prepared", "trace already started"
        self.record["state"] = "enabling"
        qmp = None
        enabled = []
        try:
            qmp = self.qmp_factory(self.endpoint)
            cpus = qmp.command("query-cpus-fast")
            self.record["cpus"] = cpus
            assert all(type(c["cpu-index"]) is int for c in cpus)
            assert sorted(c["cpu-index"] for c in cpus) == list(range(self.cpus)), "CPU index mismatch"
            assert all(type(c["thread-id"]) is int and c["thread-id"] > 0 for c in cpus)
            self.record["host_thread_cpus"] = {str(tid): [c["cpu-index"] for c in cpus if c["thread-id"] == tid]
                for tid in {c["thread-id"] for c in cpus}}
            self.record["enable_started"] = dict(wall_ns=time.time_ns(), monotonic_ns=time.monotonic_ns())
            for event in self.events:
                qmp.command("trace-event-set-state", {"name": event, "enable": True, "ignore-unavailable": False})
                enabled.append(event)
                self.record["enabled"] = enabled.copy()
            self.record["state"] = "enabled"
            try:
                self.record["accel_thread_property"] = qmp.command("qom-get", {"path": "/machine/accel", "property": "thread"})
            except Exception as error:
                self.record["accel_thread_property_error"] = repr(error)
        except BaseException:
            self.record["state"] = "enable-failed"
            errors = []
            for event in reversed(enabled):
                try:
                    qmp.command("trace-event-set-state", {"name": event, "enable": False})
                except Exception as error:
                    errors.append(repr(error))
            self.record["rollback_errors"] = errors
            raise
        finally:
            if qmp is not None:
                qmp.close()

    def stop(self):
        assert self.record["state"] == "enabled", "trace not enabled"
        self.record["state"] = "disabling"
        qmp = None
        errors = []
        try:
            qmp = self.qmp_factory(self.endpoint)
            for event in self.events:
                try:
                    qmp.command("trace-event-set-state", {"name": event, "enable": False})
                except Exception as error:
                    errors.append(repr(error))
            self.record["disable_finished"] = dict(wall_ns=time.time_ns(), monotonic_ns=time.monotonic_ns())
            self.record.update(state="disable-failed" if errors else "disabled", disable_errors=errors)
            if errors:
                raise RuntimeError("QEMU timer trace disable failed")
        except BaseException:
            self.record["state"] = "disable-failed"
            raise
        finally:
            if qmp is not None:
                qmp.close()
        self.check_budget()

    def finish(self):
        # Called after the complete guest-process owner has terminated. A failed
        # trace control is diagnostic failure, never workload completion.
        if self.path.exists():
            self.record.update(log_bytes=self.path.stat().st_size,
                               log_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest())
            if self.record["log_bytes"] > LIMIT:
                self.record["threshold_exceeded"] = True
        self.check_budget()
