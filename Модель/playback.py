"""Воспроизведение одного прогона без изменения алгоритмов в model.py."""
from dataclasses import dataclass
from model import Config, Simulation, DONE
from checks import Fixed

SEED = 2026000

@dataclass(frozen=True)
class Scenario:
    name: str
    cfg: Config
    seed: int = SEED
    control: bool = False


CASES = (
    Scenario("Базовый вариант", Config()),
    Scenario("Пример из § 3.3", Config(2, 1, warm=0, stop=15), control=True),
    Scenario("Один мастер", Config(staff=1)),
    Scenario("45 станций · 2 мастера", Config(45, 2)),
    Scenario("43 станции · 3 мастера", Config(43, 3)),
    Scenario("Парк из 40 станций", Config(40, 2)),
    Scenario("Парк из 80 станций", Config(80, 2)),
    Scenario("Три мастера", Config(staff=3)),
    Scenario("Спрос 0,5 в час", Config(rate=.5)),
    Scenario("Спрос 1,5 в час", Config(rate=1.5)),
)


class Observed(Simulation):
    """Запоминает срок каждой работы для индикаторов, в том числе за горизонтом T."""
    def __init__(self, case):
        self.work = {}
        draws = None
        if case.control:
            draws = Fixed([0, 0, 11, 3], [13, 12, 12], [10, 40, .25], [4, .5, 2])
        super().__init__(case.cfg, case.seed, draws=draws, log=True)

    def plan(self, when, event, *args):
        if event == DONE:
            idx, master = args
            self.work[master] = (self.now, when)
        super().plan(when, event, *args)


def ratio(a, b):
    return a / b if b > 0 else None


class Playback:
    """Часы экрана отделены от календаря. Частота кадров не меняет статистику."""
    def __init__(self, case=CASES[0]):
        self.case = case
        self.cfg = case.cfg
        self.reset()

    def reset(self):
        self.sim = Observed(self.case)
        self.time = 0.
        self.history = []
        self.ready = True
        self.finished = False
        self.result = None

    @property
    def next_time(self):
        return self.sim.calendar[0][0] if self.sim.calendar else self.cfg.stop

    def _one(self):
        s = self.sim
        n = len(s.log)
        s.step()
        if len(s.log) != n:
            self.history.append(s.now)
        return len(s.log) != n

    def _finish(self):
        if not self.finished:
            self.result = self.sim.run()
            self.time = float(self.cfg.stop)
            self.finished = True
            self.ready = False

    def advance(self, target):
        if self.finished:
            return
        self.ready = False
        target = min(self.cfg.stop, max(target, self.time))
        while self.sim.calendar and self.next_time <= target:
            self._one()
        self.time = target
        if target >= self.cfg.stop:
            self._finish()

    def step(self):
        """Пропустить только устаревшие отметки, которые ничего не изменили."""
        if self.finished:
            return
        self.ready = False
        while self.sim.calendar:
            if self._one():
                self.time = self.sim.now
                return
        self._finish()

    def seek(self, target):
        if target <= 0:
            self.reset()
            return
        if target < self.time:
            self.reset()
        self.advance(target)

    def back(self):
        previous = next((t for t in reversed(self.history) if t < self.time - 1e-10), None)
        self.reset()
        if previous is not None:
            self.advance(previous)

    def stats(self):
        s = self.sim
        in_use = len(s.groups["E"])
        contracts = len(s.active)
        offline = contracts - in_use
        # До следующей отметки все счётчики состояния остаются постоянными.
        dt = max(0., self.time - max(s.now, self.cfg.warm))
        hours = max(0., self.time - self.cfg.warm)
        ah = s.area['A'] + dt * contracts
        dh = s.area['D'] + dt * offline
        work = s.area['R'] + s.area['C'] + dt * len(s.busy)
        return dict(active=contracts, offline=offline, arrivals=s.arrivals,
                    losses=s.losses, active_h=ah, downtime_h=dh, hours=hours,
                    p_loss=ratio(s.losses, s.arrivals), d_active=ratio(dh, ah),
                    rho=ratio(work, self.cfg.staff * hours))


def decimal(n, digits=2):
    return f"{n:.{digits}f}".replace(".", ",")


def clock(t, seconds=False):
    sec = int(t*3600 + 1e-6)
    return f"{sec//3600:02}:{sec//60%60:02}" + (f":{sec%60:02}" if seconds else "")


def pct(n):
    return "—" if n is None else decimal(100*n)+" %"


def message(row):
    t, task, number, state, contract, master, ready, active = row
    if task == "loss":
        return "Отказ в аренде · нет готовых станций"
    name = f"№ {number:02}"
    if task == "issue":
        return f"{name} выдана · договор № {contract}"
    if task == "deadline":
        line = {"R": "ремонт продолжается", "Qr": "остаётся в очереди"}.get(state,"на проверку")
        return f"{name} срок истёк · {line}"
    if task == "fail":
        return f"{name} неисправна · в очередь на ремонт"
    if task == "R_start":
        return f"{name} ремонт · мастер {master}"
    if task == "C_start":
        return f"{name} проверка · мастер {master}"
    if task == "R_end":
        return f"{name} исправна · " + ("к арендатору" if state == "E" else "в резерв")
    if task == "C_end":
        return f"{name} проверена · в резерв"
    return task
