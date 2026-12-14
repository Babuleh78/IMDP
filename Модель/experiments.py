"""Воспроизводимый план опытов. CSV с разделителем ; и десятичной запятой."""
import csv
from dataclasses import asdict, replace
from math import sqrt, isfinite, nan
from pathlib import Path
from statistics import mean, stdev
from scipy.stats import t
from model import Config, Simulation

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "Результаты"
BASE = Config()
METRICS = ("p_loss", "d_active", "u_E", "u_G", "a_tech", "rho", "qr", "qc")


def save(path, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(rows[0].keys())
        for row in rows:
            writer.writerow([str(value).replace(".", ",") if isinstance(value, float)
                             else value for value in row.values()])


def series(name, config, size=30, start=2026000):
    return [dict(scenario=name, **asdict(config), seed=seed, **Simulation(config, seed).run())
            for seed in range(start, start + size)]


def summarize(rows):
    result = {key: rows[0][key] for key in ["scenario", *asdict(BASE)]}
    result["reps"] = len(rows)
    for key in METRICS:
        values = [row[key] for row in rows if isfinite(row[key])]
        size = len(values)
        center = mean(values) if values else nan
        half = float(t.ppf(.975, size - 1)) * stdev(values) / sqrt(size) if size > 1 else nan
        result.update({key: center, key + "_lo": center - half, key + "_hi": center + half})
    result["ok"] = int(result["p_loss_hi"] < .05 and result["d_active_hi"] < .03)
    return result


def plan():
    for name, changes in [("База", {}), ("N40", dict(fleet=40)), ("N80", dict(fleet=80)),
                          ("M1", dict(staff=1)), ("M3", dict(staff=3)),
                          ("L05", dict(rate=.5)), ("L15", dict(rate=1.5))]:
        yield name, replace(BASE, **changes), 30, 2026000
    for staff in (1, 2, 3):
        for fleet in range(39, 49):
            yield f"grid_{fleet}_{staff}", Config(fleet, staff), 30, 2026000
    yield "warm28", replace(BASE, warm=672, stop=2496), 30, 2026000
    yield "base60", BASE, 60, 2026000
    for fleet in (42, 43, 44, 45, 46):
        yield f"check_{fleet}", Config(fleet, 2), 100, 3030000


def main():
    all_rows = []
    summaries = []
    cache = {}
    for name, config, size, start in plan():
        key = (config, size, start)
        if key not in cache:
            cache[key] = series(name, config, size, start)
        rows = [dict(row, scenario=name) for row in cache[key]]
        summary = summarize(rows)
        print(name, *(round(summary[key] * 100, 4) for key in
                      ("p_loss", "p_loss_hi", "d_active", "d_active_hi")), flush=True)
        all_rows.extend(rows)
        summaries.append(summary)
    save(DATA / "Прогоны.csv", all_rows)
    save(DATA / "Сводка.csv", summaries)
    sim = Simulation(BASE, 2026000, log=True, audit=True)
    sim.run()
    fields = ("time", "event", "radio", "state", "contract_at_event", "master", "ready", "active_before_close")
    save(DATA / "Журнал.csv", [dict(zip(fields, row)) for row in sim.log])


if __name__ == "__main__":
    main()
