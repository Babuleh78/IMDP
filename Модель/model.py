"""Календарная модель пункта проката радиостанций. Единица времени — час."""
from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import isclose, inf, nan
from random import Random

STATES = ("G", "E", "Qr", "R", "Qc", "C")
END, DONE, FAIL, ARRIVE = range(4)


@dataclass(frozen=True)
class Config:
    fleet: int = 60
    staff: int = 2
    rate: float = 1.0
    warm: float = 336
    stop: float = 2160
    life: float = 120

    def __post_init__(self):
        if not (1 <= self.staff <= self.fleet and self.rate >= 0 and
                0 <= self.warm < self.stop and self.life > 0):
            raise ValueError("Проверьте параметры модели")


@dataclass
class Radio:
    state: str = "G"
    contract: int = 0
    epoch: int = 0
    deadline: float = 0
    queued: float = 0


class Samples:
    def __init__(self, seed):
        self.streams = [Random(10 * seed + offset) for offset in range(5)]

    def gap(self, rate):
        return self.streams[0].expovariate(rate) if rate else inf

    def term(self):
        return self.streams[1].triangular(12, 72, 24)

    def lifetime(self, life):
        return self.streams[2].expovariate(1 / life) if life < inf else inf

    def duration(self, job):
        return (self.streams[3].triangular(1, 5, 2) if job == "R"
                else self.streams[4].triangular(.25, .75, .5))


class Simulation:
    def __init__(self, config, seed=1, draws=None, log=False, audit=False):
        self.cfg = config
        self.draws = draws or Samples(seed)
        self.now = 0
        self.radios = [Radio() for _ in range(config.fleet)]
        self.groups = {state: set() for state in STATES}
        self.groups["G"].update(range(config.fleet))
        self.queues = {"R": deque(), "C": deque()}
        self.free = list(range(config.staff))
        self.busy = {}
        self.calendar = []
        self.sequence = count()
        self.contracts = count(1)
        self.active = set()
        self.area = dict.fromkeys(STATES + ("A", "D"), 0.)
        self.arrivals = self.losses = self.failures = 0
        self.log = [] if log else None
        self.audit = audit
        self.plan(self.draws.gap(config.rate), ARRIVE)

    def plan(self, when, event, *args):
        if when < self.cfg.stop:
            heappush(self.calendar, (when, event, next(self.sequence), args))

    def record(self, action, idx=None, master=None):
        if self.log is not None:
            radio = self.radios[idx] if idx is not None else None
            self.log.append((self.now, action, idx + 1 if radio else "",
                             radio.state if radio else "", radio.contract if radio else "",
                             master + 1 if master is not None else "",
                             len(self.groups["G"]), len(self.active)))

    def move(self, idx, state):
        radio = self.radios[idx]
        self.groups[radio.state].remove(idx)
        if radio.state == "E":
            radio.epoch += 1
        radio.state = state
        self.groups[state].add(idx)
        if state == "E":
            self.plan(self.now + self.draws.lifetime(self.cfg.life), FAIL,
                      idx, radio.contract, radio.epoch)
        elif state in ("Qr", "Qc"):
            radio.queued = self.now
            self.queues[state[1].upper()].append(idx)

    def arrive(self):
        observed = self.now >= self.cfg.warm
        self.arrivals += observed
        if not self.groups["G"]:
            self.losses += observed
            self.record("loss")
        else:
            idx = min(self.groups["G"])
            radio = self.radios[idx]
            radio.contract = next(self.contracts)
            radio.deadline = self.now + self.draws.term()
            self.active.add(idx)
            self.plan(radio.deadline, END, idx, radio.contract)
            self.move(idx, "E")
            self.record("issue", idx)
        self.plan(self.now + self.draws.gap(self.cfg.rate), ARRIVE)

    def handle(self, event, args):
        if event == ARRIVE:
            self.arrive()
            return
        idx, token, *other = args
        radio = self.radios[idx]
        if event == DONE:
            master = token
            assert self.busy.pop(master) == idx
            heappush(self.free, master)
            job = radio.state
            self.move(idx, "E" if radio.contract else "G")
            self.record(job + "_end", idx, master)
        elif token == radio.contract and token:
            if event == END:
                if radio.state == "E":
                    self.move(idx, "Qc")
                self.record("deadline", idx)
                radio.contract = 0
                self.active.remove(idx)
            elif radio.state == "E" and radio.epoch == other[0]:
                self.failures += self.now >= self.cfg.warm
                self.move(idx, "Qr")
                self.record("fail", idx)

    def dispatch(self):
        while self.free and (self.queues["R"] or self.queues["C"]):
            job = "R" if self.queues["R"] else "C"
            idx = self.queues[job].popleft()
            master = heappop(self.free)
            self.busy[master] = idx
            self.move(idx, job)
            self.record(job + "_start", idx, master)
            self.plan(self.now + self.draws.duration(job), DONE, idx, master)

    def integrate(self, until):
        elapsed = until - max(self.now, self.cfg.warm)
        if elapsed > 0:
            for state, group in self.groups.items():
                self.area[state] += elapsed * len(group)
            self.area["A"] += elapsed * len(self.active)
            self.area["D"] += elapsed * (len(self.active) - len(self.groups["E"]))
        self.now = until

    def check(self):
        groups = self.groups
        assert sum(map(len, groups.values())) == self.cfg.fleet
        assert len(self.busy) == len(groups["R"]) + len(groups["C"])
        assert len(self.free) + len(self.busy) == self.cfg.staff
        assert 0 <= self.losses <= self.arrivals
        assert groups["E"] <= self.active <= groups["E"] | groups["Qr"] | groups["R"]
        for job, queue in self.queues.items():
            waiting = groups["Q" + job.lower()]
            assert len(queue) == len(waiting) and set(queue) == waiting
        if self.audit:
            assert set(self.busy.values()) == groups["R"] | groups["C"]
            assert set(self.free) | self.busy.keys() == set(range(self.cfg.staff))
            for idx, radio in enumerate(self.radios):
                assert idx in groups[radio.state]
                assert bool(radio.contract) == (idx in self.active)

    def step(self):
        self.integrate(self.calendar[0][0])
        while self.calendar and self.calendar[0][0] == self.now:
            _, event, _, args = heappop(self.calendar)
            self.handle(event, args)
        self.dispatch()
        self.check()

    def run(self):
        while self.calendar:
            self.step()
        self.integrate(self.cfg.stop)
        hours = self.cfg.stop - self.cfg.warm
        capacity = self.cfg.fleet * hours
        area = self.area
        assert isclose(sum(area[state] for state in STATES), capacity)
        assert isclose(area["A"], area["E"] + area["D"])
        return dict(arrivals=self.arrivals, losses=self.losses, failures=self.failures,
                    p_loss=self.losses / self.arrivals if self.arrivals else nan,
                    d_active=area["D"] / area["A"] if area["A"] else nan,
                    u_E=area["E"] / capacity, u_G=area["G"] / capacity,
                    a_tech=1 - (area["R"] + area["Qr"]) / capacity,
                    rho=(area["R"] + area["C"]) / (self.cfg.staff * hours),
                    qr=area["Qr"] / hours, qc=area["Qc"] / hours,
                    active_h=area["A"], downtime_h=area["D"],
                    **{state + "_h": area[state] for state in STATES})
