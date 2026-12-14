"""Панель экспериментов. python app.py --export сохраняет три экрана в PNG."""
import csv
import sys
import tkinter as tk
from collections import Counter
from functools import lru_cache
from threading import Thread
from tkinter import filedialog, messagebox, simpledialog
from PIL import Image, ImageDraw, ImageFont, ImageTk
from experiments import BASE, DATA, Config, Simulation, save, series, summarize

WIDTH, HEIGHT = 1200, 660
SKY, MINT, AMBER, RED = "#55d9f6", "#66e4bc", "#ffc465", "#ff878e"
INK, MUTED, EDGE, PANEL = "#f3f7ff", "#a0b7cd", "#274561", "#11253b"
NAV = ["Парк", "Аналитика", "Сценарии"]
LABELS = ["Базовый вариант", "Парк 40 шт.", "Парк 80 шт.", "Один мастер",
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

    def box(self, left, top, right, bottom, fill=PANEL, border=EDGE, radius=8):
        self.draw.rounded_rectangle((left, top, right, bottom), radius, fill, border)

    def text(self, left, top, content, size=18, color=INK, bold=False, anchor="la"):
        self.draw.text((left, top), str(content), font=font(size, bold), fill=color, anchor=anchor)

    def render(self, page, waiting=False):
        self.image = Image.new("RGB", (WIDTH, HEIGHT), "#091827")
        self.draw = ImageDraw.Draw(self.image)
        self.text(28, 17, "ПРОКАТ   /   РАДИОСВЯЗЬ", 22, SKY, True)
        for index, name in enumerate(NAV):
            left = 397 + index * 148
            self.box(left, 12, left + 140, 55, "#1a3c58" if index == page else PANEL)
            self.text(left + 70, 21, name, 17, SKY if index == page else INK, True, "ma")
        self.box(862, 12, 1040, 55, MINT)
        self.text(951, 21, "Расчёт…" if waiting else "Параметры", 17, "#102e34", True, "ma")
        self.box(1052, 12, 1172, 55)
        self.text(1112, 21, "Экспорт", 17, INK, True, "ma")
        self.text(28, 77, ["Состояние парка на конец прогона",
                           "Разброс оценок по повторам", "Сравнение семи вариантов"][page], 25, INK, True)
        self.text(1172, 83, f"{self.title}    /    {self.cfg.fleet} шт.    /    мастеров: "
                  f"{self.cfg.staff}    /    {fmt(self.cfg.rate, 1)} заявки в час", 17, MUTED, False, "ra")
        [self.fleet, self.analytics, self.compare][page]()
        return self.image

    def cards(self, values):
        for index, (label, value, color) in enumerate(values):
            left = 28 + index * 289
            self.box(left, 524, left + 277, 616)
            self.text(left + 16, 535, label, 16, MUTED)
            self.text(left + 16, 559, value, 29, color, True)

    def fleet(self):
        self.box(28, 133, 761, 503)
        self.box(775, 133, 1172, 503)
        self.text(49, 151, "РАДИОСТАНЦИИ    /    № прибора", 17, SKY, True)
        self.text(741, 151, f"t = {self.cfg.stop} ч", 17, MUTED, False, "ra")
        palette = {"G": MINT, "E": SKY, "Qr": RED, "R": AMBER, "Qc": "#cca3ff", "C": "#eb9ed0"}
        names = ["Готовы к выдаче", "У арендатора", "Ожидают ремонта", "В ремонте",
                 "Ожидают проверки", "На проверке"]
        counts = Counter(radio.state for radio in self.sim.radios)
        for idx, radio in enumerate(self.sim.radios):
            left = 50 + idx % 10 * 70
            top = 195 + idx // 10 * 37
            self.box(left, top, left + 59, top + 29, "#0b1c2f", palette[radio.state], 4)
            self.text(left + 29, top + 2, f"{idx+1:02d}", 16, palette[radio.state], True, "ma")
        self.text(797, 151, "СОСТОЯНИЯ    /    шт.", 17, SKY, True)
        for idx, key in enumerate(palette):
            top = 194 + idx * 40
            self.text(797, top, key, 18, palette[key], True)
            self.text(847, top, names[idx], 18)
            self.text(1148, top, counts[key], 18, palette[key], True, "ra")
        self.text(798, 456, "Активных договоров", 19, MUTED)
        self.text(1148, 456, len(self.sim.active), 19, INK, True, "ra")
        row = self.result
        self.cards([("Заявки", row["arrivals"], INK), ("Отклонено", row["losses"], RED),
                    ("Потери", pct(row["p_loss"]), AMBER), ("Простой в аренде", pct(row["d_active"]), SKY)])
        self.text(28, 626, f"Повтор 1   /   seed {self.rows[0]['seed']}   /   показатели за часы [336, 2160)   /   состояние до событий на правой границе", 16, MUTED)

    def analytics(self):
        for panel, (key, name, limit, color) in enumerate([("p_loss","Потери заявок",5, SKY),
                                                         ("d_active","Простой в аренде",3, MINT)]):
            left = 28 + panel * 578
            self.box(left, 133, left + 566, 503)
            self.text(left + 20, 149, name + ", %", 20, INK, True)
            values = [num(row, key) * 100 for row in self.rows]
            ceiling = max(max(values), limit) * 1.15
            def ypos(value):
                return 409 - value * 194 / ceiling
            for value in (0, ceiling / 2, ceiling):
                self.draw.line([left+65, ypos(value), left+538, ypos(value)], EDGE, 1)
                self.text(left+56, ypos(value)-10, fmt(value, 1), 15, MUTED, False, "ra")
            for idx, value in enumerate(values):
                start = left + 66 + idx * 15.7
                self.draw.rectangle((start, ypos(value), start+10, 409), color)
            self.draw.line([left+65, ypos(limit), left+538, ypos(limit)], RED, 2)
            self.text(left+536, 153, f"Порог {limit} %", 16, RED, False, "ra")
            for idx in (1, 5, 10, 15, 20, 25, 30):
                self.text(left+71+(idx-1)*15.7, 412, idx, 15, MUTED, False, "ma")
            self.text(left+20, 454, "Среднее   " + pct(num(self.summary, key)), 18, color, True)
            bounds = [fmt(num(self.summary, key + end)*100) for end in ("_lo", "_hi")]
            self.text(left+542, 455, "95 % ДИ   ["+"; ".join(bounds)+"]", 17, MUTED, False, "ra")
        self.cards([(label,pct(num(self.summary, key)),color) for label,key,color in
                    [("Эксплуатация","u_E",SKY),("Готовый резерв","u_G",MINT),
                     ("Исправность","a_tech",INK),("Загрузка мастеров","rho",AMBER)]])
        self.text(28, 626, "По горизонтали — номер повтора. Красная линия — ограничение на среднее, а не на каждый отдельный прогон.", 16, MUTED)

    def compare(self):
        self.box(28,133,1172,545)
        positions = [50,305,453,608,765,914,1046]
        for left, label in zip(positions, ["Вариант","Потери","Верх. ДИ","Простой","Верх. ДИ","Загрузка","Итог"]):
            self.text(left,151,label,17,MUTED,True)
        for index, row in enumerate(self.scenarios):
            top = 196 + index * 49
            if self.title == LABELS[index]:
                self.box(38,top-9,1162,top+34,"#193851","#193851",4)
            self.text(50,top,LABELS[index],18,INK,True)
            for left, key in zip(positions[1:], ["p_loss","p_loss_hi","d_active","d_active_hi","rho"]):
                value = num(row,key)
                color = INK
                if key.endswith("_hi"):
                    color = MINT if value < (.05 if key.startswith("p") else .03) else RED
                self.text(left,top,pct(value),18,color)
            ok = int(row["ok"])
            self.text(1046,top,"Проходит" if ok else "Нет",18,MINT if ok else RED,True)
        self.text(28,569,"Критерий отбора",18,SKY,True)
        self.text(210,569,"Верхние границы 95 % ДИ ниже 5 % по потерям и 3 % по простою.",18)
        self.text(28,615,"Нажмите на строку, чтобы открыть парк и аналитику выбранного сценария. Для каждого варианта выполнено 30 повторов.",16,MUTED)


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
    view = tk.Label(root, borderwidth=0, cursor="hand2")
    view.pack()
    root.resizable(False, False)
    page = 0
    waiting = False

    def refresh():
        image = panel.render(page, waiting)
        view.image = ImageTk.PhotoImage(image.resize((int(WIDTH*scale),int(HEIGHT*scale)), Image.Resampling.LANCZOS))
        view.configure(image=view.image)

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

    def click(event):
        nonlocal page, waiting
        if waiting:
            return
        left, top = event.x/scale, event.y/scale
        if 12 <= top <= 55:
            if 397 <= left < 841:
                page = int((left-397)//148)
            elif 862 <= left <= 1040:
                fleet = simpledialog.askinteger("Радиостанции", "Размер парка (1–80)", minvalue=1,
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
            elif 1052 <= left <= 1172:
                target = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("Экран","*.png"), ("Прогоны","*.csv")])
                if target:
                    from pathlib import Path
                    path = Path(target)
                    if path.suffix.lower() == ".csv":
                        save(path, panel.rows)
                    else:
                        panel.image.save(path, format="PNG")
        elif page == 2 and 38 <= left <= 1162 and 187 <= top < 530:
            panel.select(int((top-187)//49))
            page = 0
        refresh()

    view.bind("<Button-1>",click)
    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
