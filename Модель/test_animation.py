"""Запуск из командной строки из папки модели. Не требует графического окна."""
from math import isclose
from model import Config, Simulation
from playback import Playback, Scenario, CASES

def tests():
    p = Playback(CASES[1])
    path = [(0,"E E",2),(10,"R E",2),(11,"R E",2),(12,"R Qc",1),
            (13,"R Qc",0),(14,"E C",1),(14.25,"Qr C",1),(14.5,"R G",1)]
    for t,states,count in path:
        p.step()
        assert p.time==t
        assert [r.state for r in p.sim.radios]==states.split()
        assert p.stats()['active']==count
    p.step()
    assert p.finished and p.stats()['downtime_h']==3.75 and p.stats()['active_h']==26
    assert p.stats()['p_loss']==.25
    assert p.stats()['d_active']==3.75/26
    for t,states,count in path[::-1]:
        p.back()
        assert p.time==t and not p.ready
        assert [r.state for r in p.sim.radios]==states.split()
    p.back()
    assert p.ready and not p.sim.log
    p.seek(12.5)
    assert p.stats()['downtime_h']==2.5
    p.seek(13.5)
    assert p.stats()['downtime_h']==3 and p.stats()['offline']==0
    p.seek(14.375)
    assert isclose(p.stats()['downtime_h'],3.0+(14.375-14.25))
    p.seek(15)
    assert p.result['active_h']==26
    print('Control: 8 timestamps, reverse steps, partial intervals and final statistics OK')
    for scenario in CASES + (Scenario("boundary",Config(80,80,3),17),Scenario("single",Config(1,1,.1),23)):
        if scenario.control: continue
        p=Playback(scenario)
        ref=Simulation(scenario.cfg,scenario.seed,log=True,audit=True)
        result=ref.run()
        for target in [0,4.7,336,682.33,517,601.57,1999.1,2160]:
            p.seek(target)
            assert p.sim.log==[row for row in ref.log if row[0]<=target]
            if target<336: assert p.stats()['active_h']==p.stats()['downtime_h']==0
        assert p.result==result
        for key in ('active_h','downtime_h','rho','p_loss','d_active'):
            assert p.stats()[key]==result[key]
        p.reset()
        for j in range(1,1001):
            p.advance(2160*j/1000)
        assert p.result==result and p.sim.log==ref.log
    print('All stochastic scenarios and two boundary configurations: exact matches')
    empty=Playback(Scenario('empty',Config(rate=0)))
    empty.step()
    assert empty.finished and empty.stats()['p_loss'] is None and empty.stats()['d_active'] is None
    print('No arrivals: undefined ratios OK')

if __name__ == '__main__':
    tests()
