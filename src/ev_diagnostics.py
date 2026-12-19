"""EV-only deterministic diagnostics and polling. No hardware writes or legacy imports."""
import csv
import io
import queue
import statistics
import threading
import time
import struct

import ev_links
import ev_jbd
from collections import deque
from dataclasses import dataclass

FAULTS = {bit: (name, "Verify BMS flag, sensor and applicable OEM checks")
          for bit, name in enumerate(ev_jbd.PROTECTION_BITS)}
PROVENANCE = ("simulated", "imported", "measured")


@dataclass(frozen=True)
class Sample:
    job: str
    profile: str
    timestamp: float
    groups_mv: tuple
    current_a: float | None
    soc_pct: float | None
    temps_c: tuple
    flags: int | None
    source: str
    raw_hex: str = ""

    def __post_init__(self):
        if self.source not in PROVENANCE or not self.job or not self.profile:
            raise ValueError("Missing provenance or job/profile")
        if len(self.groups_mv) < 2 or len(self.groups_mv) > 512:
            raise ValueError("Invalid group count")
        if any(not isinstance(v, int) or not 0 < v <= 6000 for v in self.groups_mv):
            raise ValueError("Invalid voltage scale")
        if self.flags is not None and (not isinstance(self.flags, int) or self.flags < 0):
            raise ValueError("Invalid protection flags")
        if self.soc_pct is not None and not 0 <= self.soc_pct <= 100:
            raise ValueError("Invalid SOC")


class DeterministicSimulator:
    """Explicit simulation only; fault and weak group are injected, not genuine device evidence."""
    profile = "SIM-JBD-4S-v1"
    def __init__(self, job="SIM-JOB-01", repaired=False):
        self.job = job
        self.repaired = repaired
        self.tick = 0
        self.connected = True

    def read(self):
        if not self.connected:
            raise ConnectionError("Simulator disconnected")
        t = self.tick
        self.tick += 1
        groups = (3711+t%4, 3714+(t+1)%3,
                  3712+(t%2) if self.repaired else 3510-(t%3)*2,
                  3710+(t+2)%4)
        payload = struct.pack(">4H", *groups)
        body = bytes([4, 0, len(payload)]) + payload
        checksum = (-sum(body[1:])) & 0xffff
        frame = bytes([0xdd]) + body + struct.pack(">H", checksum) + bytes([0x77])
        decoded = ev_links.decode(ev_links.JBD, frame, 4)
        current = -8-t%2
        words = (sum(groups)//10, (current*100)&0xffff, 6200, 10000,
                 40, 0, 0, 0, 0 if self.repaired else 2)
        basic_payload = (struct.pack(">9H", *words) +
                         bytes([0x10, 62, 3, 4, 2]) +
                         struct.pack(">2H", 2971+t%3*10, 2981))
        basic_frame = ev_jbd.frame(3, basic_payload)
        basic = ev_jbd.decode_basic(basic_frame)
        return Sample(self.job, self.profile, 1700000000.0+t, decoded,
                      basic["current_a"], basic["soc_pct"], basic["temps_c"],
                      basic["protection_bits"], "simulated",
                      frame.hex()+basic_frame.hex())

    def close(self):
        self.connected = False


def analyze(sample):
    pairs = sorted(enumerate(sample.groups_mv, 1), key=lambda item: item[1])
    median = statistics.median(sample.groups_mv)
    faults = None if sample.flags is None else [
        {"bit": bit, "meaning": meaning, "check": check}
        for bit, (meaning, check) in FAULTS.items() if sample.flags & (1 << bit)]
    unknown = 0 if sample.flags is None else sample.flags & ~sum(1 << x for x in FAULTS)
    return {"minimum": pairs[0], "maximum": pairs[-1], "median_mv": median,
            "spread_mv": pairs[-1][1] - pairs[0][1],
            "deviations_mv": tuple(v-median for v in sample.groups_mv),
            "faults": faults, "unknown_fault_bits": unknown}


def compare(before, after):
    if (before.job, before.profile, len(before.groups_mv)) != (
            after.job, after.profile, len(after.groups_mv)):
        raise ValueError("Mixed jobs, profile or group topology")
    if before.source != after.source:
        raise ValueError("Mixed simulated/imported/measured provenance")
    if before.soc_pct is not None and after.soc_pct is not None and abs(
            before.soc_pct-after.soc_pct) > 2:
        raise ValueError("SOC mismatch")
    if before.current_a is not None and after.current_a is not None and abs(
            before.current_a-after.current_a) > 3:
        raise ValueError("Current mismatch")
    a, b = analyze(before), analyze(after)
    old = before.flags
    new = after.flags
    return {"spread_before_mv": a["spread_mv"], "spread_after_mv": b["spread_mv"],
            "group_deltas_mv": tuple(y-x for x,y in zip(before.groups_mv, after.groups_mv)),
            "new_fault_bits": None if old is None or new is None else new & ~old,
            "unresolved_fault_bits": None if old is None or new is None else new & old,
            "temperature_comparable": bool(before.temps_c and after.temps_c
                and max(abs(x-y) for x,y in zip(before.temps_c,after.temps_c)) <= 5
                and len(before.temps_c) == len(after.temps_c))}


def export_csv(samples):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["job","profile","source","timestamp","group_id","millivolts",
                     "current_a","soc_pct","temps_c","flags","raw_evidence"])
    for s in samples:
        for i, mv in enumerate(s.groups_mv, 1):
            writer.writerow([s.job,s.profile,s.source,s.timestamp,f"G{i:03}",mv,
                "" if s.current_a is None else s.current_a,
                "" if s.soc_pct is None else s.soc_pct,
                ";".join(map(str,s.temps_c)), "" if s.flags is None else hex(s.flags),s.raw_hex])
    return out.getvalue()


class LiveSession:
    """Single-owner worker, bounded history/queue, explicit reconnect after failure."""
    def __init__(self, source, interval=0.25, history=256, stale_after=2.0):
        if not 0.05 <= interval <= 60 or not 1 <= history <= 10000:
            raise ValueError("Polling bounds")
        self.source = source
        self.interval = interval
        self.stale_after = stale_after
        self.history = deque(maxlen=history)
        self.events = queue.Queue(maxsize=history+2)
        self.stop_event = threading.Event()
        self.thread = None
        self.error = None
        self.first_received = None
        self.last_received = None
        self.sample_count = 0
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self.thread is not None:
                raise RuntimeError("Explicitly create a new session to reconnect")
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def _offer(self, event):
        try:
            self.events.put_nowait(event)
        except queue.Full:
            try:
                self.events.get_nowait()
            except queue.Empty:
                pass
            self.events.put_nowait(event)

    def _run(self):
        try:
            while not self.stop_event.is_set():
                started = time.monotonic()
                sample = self.source.read()
                if self.stop_event.is_set():
                    break
                if self.history and (sample.job, sample.profile) != (
                        self.history[-1].job, self.history[-1].profile):
                    raise ValueError("Profile/job mismatch; stopped")
                self.history.append(sample)
                now = time.monotonic()
                if self.first_received is None:
                    self.first_received = now
                self.last_received = now
                self.sample_count += 1
                self._offer(("sample", sample))
                self.stop_event.wait(max(0, self.interval-(time.monotonic()-started)))
        except Exception as exc:
            self.error = str(exc)
            self._offer(("error", self.error))
        finally:
            self.stop_event.set()
            try:
                self.source.close()
            finally:
                self._offer(("stopped", None))

    @property
    def sample_rate(self):
        if self.sample_count < 2 or self.first_received is None:
            return 0.0
        return (self.sample_count-1)/max(0.001, self.last_received-self.first_received)

    @property
    def stale(self):
        return (self.last_received is None or self.stop_event.is_set()
                or time.monotonic()-self.last_received > self.stale_after)

    def stop(self):
        self.stop_event.set()
        if self.thread and threading.current_thread() is not self.thread:
            self.thread.join(timeout=3)
        return not (self.thread and self.thread.is_alive())
