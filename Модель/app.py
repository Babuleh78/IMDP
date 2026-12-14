"""Панель экспериментов. python app.py --export сохраняет три экрана в PNG."""
import csv
import sys
import tkinter as tk
from collections import Counter
from functools import lru_cache
from threading import Thread
from tkinter import filedialog, messagebox, simpledialog
from PIL import Image, ImageDraw, ImageFont, ImageTk
from experiments import DATA, Config, Simulation, save, series, summarize

WIDTH, HEIGHT = 1200, 660
BACKGROUND, PANEL, EDGE = "#edf0f2", "#fafbfc", "#cbd2d8"
INK, MUTED, ACCENT = "#202c37", "#526271", "#38546c"
SELECTED, BARS, LIMIT = "#e0e8ee", "#638095", "#864e3b"
STATES = {
    "G": ("Готовы к выдаче", "#f7f9fa"),
    "E": ("У арендатора", "#dce6ef"),
    "Qr": ("Ожидают ремонта", "#f1e2dd"),
    "R": ("В ремонте", "#e7d8c5"),
    "Qc": ("Ожидают проверки", "#e7e5ed"),
    "C": ("На проверке", "#d9e5e0"),
}
NAV = ["Станции", "Аналитика", "Сценарии"]
LABELS = ["Базовый вариант", "40 радиостанций", "80 радиостанций", "Один мастер",
          "Три мастера", "Спрос 0,5 в час", "Спрос 1,5 в час"]


def read(name):
    with (DATA / name).open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def num(row, key):
    return float(str(row[key]).replace(",", "."))


def fmt(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def pct(value):
    return fmt(value * 100) + " %"


@lru_cache(maxsize=40)
def font(size, bold):
    return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)


class Dashboard:
    def __init__(self):
        self.scenarios = read("Сводка.csv")[:7]
        self.raw = read("Прогоны.csv")
        self.select(0)

    def select(self, index):
        entry = self.scenarios[index]
        rows = [row for row in self.raw if row["scenario"] == entry["scenario"]]
        self.update(Config(int(entry["fleet"]), int(entry["staff"]), num(entry, "rate")),
                    rows, entry, LABELS[index])

    def update(self, cfg, rows, summary, title):
        self.cfg, self.rows, self.summary, self.title = cfg, rows, summary, title
        self.sim = Simulation(cfg, int(rows[0]["seed"]))
        self.result = self.sim.run()

    def box(self, left, top, right, bottom, fill=PANEL, border=EDGE):
        self.draw.rectangle((left, top, right, bottom), fill, border)

    def text(self, left, top, content, size=17, color=INK, bold=False, anchor="lm"):
        self.draw.text((left, top), str(content), font=font(size, bold), fill=color, anchor=anchor)

    def render(self, page, waiting=False):
        self.image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
        self.draw = ImageDraw.Draw(self.image)
        self.draw.rectangle((0, 0, WIDTH, 66), fill=PANEL)
        self.draw.line((0, 66, WIDTH, 66), EDGE)
        self.text(28, 33, "Прокат радиостанций", 21, INK, True)
        for index, name in enumerate(NAV):
            center = 471 + index * 148
            active = index == page
            self.text(center, 33, name, 17, ACCENT if active else MUTED, active, "mm")
            if active:
                self.draw.line((center - 58, 65, center + 58, 65), ACCENT, 3)
        self.box(862, 12, 1040, 55, ACCENT, ACCENT)
        self.text(951, 33, "Расчёт…" if waiting else "Параметры", 17, PANEL, True, "mm")
        self.box(1052, 12, 1172, 55)
        self.text(1112, 33, "Экспорт", 17, ACCENT, True, "mm")
        headings = ["Состояние радиостанций", "Результаты по повторам", "Сравнение сценариев"]
        self.text(28, 100, headings[page], 24, INK, True)
        if page == 2:
            details = f"{len(self.scenarios)} сценариев     ·     {len(self.rows)} повторов в каждом"
        else:
            rate = str(self.cfg.rate).replace(".", ",")
            details = (f"{self.title}     ·     Приборов: {self.cfg.fleet}     ·     "
                       f"Мастеров: {self.cfg.staff}     ·     Спрос, заявок/ч: {rate}")
        self.text(1172, 101, details, 16, MUTED, anchor="rm")
        [self.fleet, self.analytics, self.compare][page]()
        return self.image

    def metrics(self, values):
        self.box(28, 521, 1172, 614)
        for index, (label, value) in enumerate(values):
            left = 28 + index * 286
            if index:
                self.draw.line((left, 536, left, 599), EDGE)
            self.text(left + 20, 546, label, 16, MUTED)
            self.text(left + 20, 582, value, 26, INK, True)

    def fleet(self):
        self.box(28, 133, 761, 503)
        self.text(48, 160, "Радиостанции", 18, INK, True)
        self.text(741, 160, f"Конец прогона, {self.cfg.stop} ч", 16, MUTED, anchor="rm")
        self.draw.line((28, 185, 761, 185), EDGE)
        rows = (self.cfg.fleet + 9) // 10
        step = min(48, 288 // rows)
        for index, radio in enumerate(self.sim.radios):
            left = 48 + index % 10 * 70
            top = 200 + index // 10 * step
            bottom = top + step - 6
            middle = (top + bottom) // 2
            self.box(left, top, left + 63, bottom, STATES[radio.state][1])
            self.text(left + 7, middle, f"{index + 1:02d}", 16, INK, True)
            self.text(left + 56, middle, radio.state, 14, ACCENT, anchor="rm")

        self.box(777, 133, 1172, 503)
        self.text(797, 160, "Состояние", 18, INK, True)
        self.text(1152, 160, "Приборов", 16, MUTED, anchor="rm")
        self.draw.line((777, 185, 1172, 185), EDGE)
        counts = Counter(radio.state for radio in self.sim.radios)
        for index, (key, (name, shade)) in enumerate(STATES.items()):
            middle = 208 + index * 42
            self.box(797, middle - 13, 835, middle + 13, shade)
            self.text(816, middle, key, 15, ACCENT, True, "mm")
            self.text(849, middle, name)
            self.text(1152, middle, counts[key], 18, INK, True, "rm")
        self.draw.line((777, 444, 1172, 444), EDGE)
        self.text(797, 473, "Активных договоров", 17, INK, True)
        self.text(1152, 473, len(self.sim.active), 18, INK, True, "rm")

        row = self.result
        self.metrics([("Всего заявок", row["arrivals"]), ("Отклонено", row["losses"]),
                      ("Потери заявок", pct(row["p_loss"])), ("Простой в аренде", pct(row["d_active"]))])
        self.text(28, 636, f"Повтор 1     ·     Начальное число: {self.rows[0]['seed']}     ·     "
                  f"Период наблюдения: [{self.cfg.warm}, {self.cfg.stop}) ч", 15, MUTED)

    def analytics(self):
        charts = [("p_loss", "Потери заявок", 5), ("d_active", "Простой в аренде", 3)]
        for index, (key, name, limit) in enumerate(charts):
            left = 28 + index * 578
            self.box(left, 133, left + 566, 503)
            self.text(left + 20, 160, name + ", %", 18, INK, True)
            self.text(left + 545, 160, f"Порог {limit} %", 16, LIMIT, anchor="rm")
            self.draw.line((left, 185, left + 566, 185), EDGE)
            values = [num(row, key) * 100 for row in self.rows]
            ceiling = max(max(values), limit) * 1.15

            def ypos(value):
                return 405 - round(value * 195 / ceiling)

            for value in (0, ceiling / 2, ceiling):
                self.draw.line((left + 64, ypos(value), left + 544, ypos(value)), EDGE)
                self.text(left + 53, ypos(value), fmt(value, 1), 15, MUTED, anchor="rm")
            for pos, value in enumerate(values, 1):
                center = left + 72 + (pos - 1) * 16
                if value > 0:
                    self.draw.rectangle((center - 5, min(404, ypos(value)), center + 5, 404), BARS)
                if pos == 1 or pos % 5 == 0:
                    self.text(center, 423, pos, 15, MUTED, anchor="mm")
            for start in range(left + 64, left + 544, 12):
                self.draw.line((start, ypos(limit), start + 7, ypos(limit)), LIMIT, 2)
            self.draw.line((left, 446, left + 566, 446), EDGE)
            self.text(left + 20, 474, "Среднее: " + pct(num(self.summary, key)), 17, INK, True)
            bounds = [fmt(num(self.summary, key + end) * 100) for end in ("_lo", "_hi")]
            self.text(left + 546, 474, "95 % ДИ: [" + "; ".join(bounds) + "] %", 16, MUTED, anchor="rm")

        self.metrics([(label, pct(num(self.summary, key))) for label, key in
                      [("Эксплуатация", "u_E"), ("Готовы к выдаче", "u_G"),
                       ("Исправность", "a_tech"), ("Загрузка мастеров", "rho")]])
        self.text(28, 636, "По горизонтали — номер повтора. Пунктиром отмечен порог для среднего значения.", 15, MUTED)

    def compare(self):
        self.box(28, 133, 1172, 530)
        self.box(28, 133, 1172, 186, "#e4e9ed")
        columns = [(377, "Потери", "p_loss"), (509, "Верх. ДИ", "p_loss_hi"),
                   (649, "Простой", "d_active"), (781, "Верх. ДИ", "d_active_hi"),
                   (922, "Загрузка", "rho")]
        self.text(49, 160, "Вариант", 16, MUTED, True)
        for right, label, _ in columns:
            self.text(right, 160, label, 16, MUTED, True, "rm")
        self.text(981, 160, "Отбор", 16, MUTED, True)
        for index, row in enumerate(self.scenarios):
            top = 187 + index * 49
            middle = top + 24
            selected = self.title == LABELS[index]
            if selected:
                self.draw.rectangle((29, top, 1171, top + 47), SELECTED)
                self.draw.rectangle((28, top, 31, top + 47), ACCENT)
            self.draw.line((28, top + 48, 1172, top + 48), EDGE)
            self.text(49, middle, LABELS[index], 17, INK, selected)
            for right, _, key in columns:
                self.text(right, middle, pct(num(row, key)), 17, INK, anchor="rm")
            ok = int(row["ok"])
            self.text(981, middle, "Проходит" if ok else "Не проходит", 17, ACCENT if ok else LIMIT, True)
        self.text(28, 565, "Критерий отбора", 17, INK, True)
        self.text(28, 594, "Верхние границы 95 %-х доверительных интервалов ниже 5 % по потерям и 3 % по простою.")
        self.text(28, 636, "Выберите строку, чтобы открыть состояние радиостанций для этого сценария.", 15, MUTED)


def main():
    panel = Dashboard()
    if "--export" in sys.argv:
        destination = DATA / "Экраны"
        destination.mkdir(exist_ok=True)
        for page, name in enumerate(NAV):
            panel.render(page).save(destination / (name + ".png"))
        return
    root = tk.Tk()
    root.title("ИМДП   /   Пункт проката радиостанций")
    scale = min(1., (root.winfo_screenwidth()-32)/WIDTH, (root.winfo_screenheight()-110)/HEIGHT)
    view = tk.Label(root, borderwidth=0)
    view.pack()
    root.resizable(False, False)
    page = 0
    waiting = False

    def refresh():
        image = panel.render(page, waiting)
        view.image = ImageTk.PhotoImage(image.resize((int(WIDTH*scale),int(HEIGHT*scale)), Image.Resampling.LANCZOS))
        view.configure(image=view.image, cursor="watch" if waiting else "arrow")

    def done(data):
        nonlocal waiting, page
        waiting = False
        if isinstance(data, Exception):
            messagebox.showerror("Расчёт", str(data))
        else:
            panel.update(*data)
            page = 1
        refresh()

    def run(cfg):
        try:
            rows = series("Заданный вариант", cfg)
            data = (cfg, rows, summarize(rows), "Заданный вариант")
        except Exception as error:
            data = error
        root.after(0, done, data)

    def control_at(event):
        left, top = event.x / scale, event.y / scale
        if 12 <= top <= 55:
            if 397 <= left < 841:
                return "tab", int((left - 397) // 148)
            if 862 <= left <= 1040:
                return "parameters", None
            if 1052 <= left <= 1172:
                return "export", None
        if page == 2 and 28 <= left <= 1172 and 187 <= top < 530:
            return "scenario", int((top - 187) // 49)
        return None, None

    def cursor(event):
        action, _ = control_at(event)
        view.configure(cursor="watch" if waiting else "hand2" if action else "arrow")

    def click(event):
        nonlocal page, waiting
        if waiting:
            return
        action, index = control_at(event)
        if action == "tab":
            page = index
        elif action == "scenario":
            panel.select(index)
            page = 0
        elif action == "parameters":
            fleet = simpledialog.askinteger("Радиостанции", "Число станций (1–80)", minvalue=1,
                                            maxvalue=80, initialvalue=panel.cfg.fleet)
            if fleet is None:
                return
            staff = simpledialog.askinteger("Сервис", "Число мастеров", minvalue=1, maxvalue=fleet,
                                            initialvalue=min(fleet,panel.cfg.staff))
            if staff is None:
                return
            rate = simpledialog.askfloat("Спрос", "Заявок в час (0.1–3.0, через точку)", minvalue=.1,
                                         maxvalue=3., initialvalue=panel.cfg.rate)
            if rate is None:
                return
            waiting = True
            Thread(target=run, args=(Config(fleet, staff, rate),), daemon=True).start()
        elif action == "export":
            target = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("Экран","*.png"), ("Прогоны","*.csv")])
            if target:
                from pathlib import Path
                path = Path(target)
                if path.suffix.lower() == ".csv":
                    save(path, panel.rows)
                else:
                    panel.image.save(path, format="PNG")
        else:
            return
        refresh()

    view.bind("<Motion>", cursor)
    view.bind("<Button-1>",click)
    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
