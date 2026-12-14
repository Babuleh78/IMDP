from math import inf, isnan, isclose
from model import Config, Simulation


class Fixed:
    def __init__(self, gaps, terms, lives, durations):
        self.gaps = iter(gaps)
        self.terms = iter(terms)
        self.lives = iter(lives)
        self.durations = iter(durations)

    def gap(self, rate):
        return next(self.gaps, inf)

    def term(self):
        return next(self.terms)

    def lifetime(self, life):
        return next(self.lives, inf)

    def duration(self, job):
        return next(self.durations)


def example():
    sample = Fixed([0, 0, 11, 3], [13, 12, 12], [10, 40, .25], [4, .5, 2])
    sim = Simulation(Config(2, 1, warm=0, stop=15), draws=sample, audit=True)
    for when, states, flags in [(0, "E E", 2), (10, "R E", 2), (11, "R E", 2),
                               (12, "R Qc", 1), (13, "R Qc", 0), (14, "E C", 1),
                               (14.25, "Qr C", 1), (14.5, "R G", 1)]:
        sim.step()
        assert sim.now == when and len(sim.active) == flags
        assert [radio.state for radio in sim.radios] == states.split()
    result = sim.run()
    assert result["losses"] == 1 and result["arrivals"] == 4
    assert result["active_h"] == 26 and result["downtime_h"] == 3.75
    assert isclose(result["qr"], .25 / 15)


def ties():
    fixed = Fixed([0, 12.5], [12, 13], [12], [.5])
    sim = Simulation(Config(1, 1, warm=0, stop=14), draws=fixed, audit=True)
    result = sim.run()
    assert result["failures"] == result["losses"] == 0
    assert sim.radios[0].contract == 2
    fixed = Fixed([0], [12], [10], [2])
    result = Simulation(Config(1, 1, warm=11, stop=14), draws=fixed).run()
    assert result["G_h"] == 2 and result["downtime_h"] == 1
    fixed = Fixed([0, 12.5], [12, 13], [13], [.5])
    result = Simulation(Config(1, 1, warm=0, stop=15), draws=fixed).run()
    assert result["failures"] == 0


def queues():
    fixed = Fixed([0, 0, 0], [20, 12, 13], [10, 40, 12.5], [5, 2, .5])
    sim = Simulation(Config(3, 1, warm=0, stop=18), draws=fixed, log=True, audit=True)
    result = sim.run()
    assert result["downtime_h"] == 5.5
    assert [(time, action, idx) for time, action, idx, *_ in sim.log if "start" in action] == [
        (10, "R_start", 1), (15, "R_start", 3), (17, "C_start", 2)]
    assert sim.groups["G"] == {1, 2}


def limits():
    empty = Simulation(Config(rate=0)).run()
    assert empty["u_G"] == 1 and isnan(empty["p_loss"]) and isnan(empty["d_active"])
    healthy = Simulation(Config(life=inf)).run()
    assert healthy["a_tech"] == 1 and healthy["failures"] == healthy["d_active"] == 0
    ample = Simulation(Config(staff=60), audit=True).run()
    assert ample["qr"] == ample["qc"] == 0
    assert Simulation(Config()).run() == Simulation(Config()).run()


if __name__ == "__main__":
    for check in [example, ties, queues, limits]:
        check()
        print(check.__name__, "OK")
