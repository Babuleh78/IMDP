"""Окно автономного демонстратора. Только стандартная библиотека Python и Tk."""
import os
import math
import csv
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont
from playback import Playback, Scenario, Config, CASES, SEED, clock, pct, decimal, message

W, H = 1300, 774
INK, DIM, RULE = "#203245", "#556A7F", "#D5DEE7"
BG, WHITE, BRAND, BLUE = "#EFF3F7", "#FFFFFF", "#244964", "#336B94"
PINE, AMBER, RED = "#236956", "#97541D", "#A63837"
# Цвет текста, фон, контур и заголовок каждой области.
ZONES = {
    "G": ("#245D53","#E2F1EB","#BADACD","Готовы к выдаче"),
    "E": ("#285B81","#E3EEF9","#BDD4E9","У арендаторов"),
    "Qr":("#8F423C","#F9E8E6","#E8C8C5","Очередь на ремонт"),
    "R": ("#91511A","#FAEBD9","#EAD1B2","Ремонт"),
    "Qc":("#685487","#F0EBF6","#D9D0E6","Очередь на проверку"),
    "C": ("#3B6170","#E4EFF0","#C0D8DC","Проверка"),
}
PANELS = dict(G=(22,272,438,520), E=(450,272,866,520),
              Qr=(22,532,438,626), R=(450,532,866,626),
              Qc=(22,638,438,732), C=(450,638,866,732))
EMPTY = dict(G="Нет готовых станций", E="В аренде нет станций",
             Qr="Нет ожидающих", Qc="Нет ожидающих",
             R="Нет работ", C="Нет работ")
KIND = dict(issue="Выдача", loss="Отказ", fail="Поломка", deadline="Возврат",
            R_start="Начало ремонта", R_end="Конец ремонта", C_start="Начало проверки",
            C_end="Конец проверки")
EVENT_COLOR = dict(issue=BLUE, loss=RED, fail=RED, deadline="#776596",
                   R_start=AMBER, R_end=PINE, C_start="#467581", C_end=PINE)
SPEEDS = [(0,"По событиям"), (.25,"0,25 ч/с"), (1,"1 ч/с"), (6,"6 ч/с"),
          (24,"24 ч/с"), (72,"72 ч/с")]
LOGROWS = 10

CONTROL_NOTES = (
    (0, "Две станции выданы", "Договор № 1 действует до 13 ч.", "Договор № 2 действует до 12 ч."),
    (10, "Станция № 01 сломалась", "Мастер начал ремонт на 4 ч.", "По договору № 1 начался простой."),
    (11, "Клиенту отказано", "Все станции заняты. Новая заявка", "покидает систему без ожидания."),
    (12, "Станция № 02 возвращена", "Мастер занят ремонтом. Станция № 02", "ожидает проверки в очереди Qc."),
    (13, "Договор № 1 закрыт", "Ремонт продлится ещё час, но простой", "по этому договору уже не растёт."),
    (14, "Станция № 01 выдана повторно", "Ремонт завершён до обработки заявки.", "Мастер начал проверять станцию № 02."),
    (14.25, "Новая поломка станции № 01", "Ремонт приоритетнее, но мастер сначала", "завершит начатую проверку станции № 02."),
    (14.5, "Мастер начал ремонт", "Станция № 02 готова к выдаче.", "Мастер освободился и принял № 01."),
    (15, "Конец контрольного примера", "Из четырёх заявок одна отклонена.", "Простой — 3,75 из 26 приборо-часов."),
)

def shorten(n):
    return f"{n:g}".replace(".",",")

def remaining(t):
    m = max(0, math.ceil(t*60-1e-8))
    return f"{m//60}:{m%60:02}"

def small_id(index):
    return f"{index+1:02d}"

def mix(a, b, q):
    return "#" + "".join(f"{round(int(a[i:i+2],16)*(1-q)+int(b[i:i+2],16)*q):02x}" for i in (1,3,5))


class Window:
    def __init__(self, root):
        self.root = root
        root.title("Прокат радиостанций   ·   Анимация")
        root.configure(bg=BG)
        sw, sh = root.winfo_screenwidth(),root.winfo_screenheight()
        start_scale = min(1.17,(sw-36)/W,(sh-108)/H)
        w,h = int(W*start_scale), int(H*start_scale)
        root.geometry(f"{w}x{h}+{max(0,(sw-w)//2)}+{max(0,(sh-h-60)//2)}")
        root.minsize(min(930,w),min(554,h))
        self.c = tk.Canvas(root, bg=BG, bd=0, highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.scale = start_scale
        self.dx=self.dy=0
        self.items=[]
        self.hover = None
        self.drag = None
        self.dialog = None
        self.playing = False
        self.speed=1
        self.moves={}
        self.targets={}
        self.fonts={}
        self.scene=[]
        self.tag="base"
        self.last_log=0
        self.changed_at=0.
        self.menu=None
        self.timer=None
        self.current=Playback()
        self.c.bind("<Configure>",self.resize)
        self.c.bind("<Button-1>",self.press)
        self.c.bind("<ButtonRelease-1>",self.release)
        self.c.bind("<B1-Motion>",self.slide)
        self.c.bind("<Motion>",self.motion)
        self.c.bind("<Leave>",self.leave)
        self.c.bind("<MouseWheel>",self.wheel)
        root.bind("<space>",lambda e:self.key(e,self.toggle))
        root.bind("<Right>",lambda e:self.key(e,self.step))
        root.bind("<Left>",lambda e:self.key(e,self.prev))
        root.bind("<Home>",lambda e:self.key(e,self.reset))
        root.bind("<End>",lambda e:self.key(e,self.finish))
        root.bind("<F11>",lambda e:self.key(e,self.fullscreen))
        root.bind("<Escape>",self.escape)
        root.protocol("WM_DELETE_WINDOW",self.close)
        self.change(CASES[0])
        self.timer=root.after(25,self.tick)

    def close(self):
        if self.timer: self.root.after_cancel(self.timer)
        self.timer=None
        self.root.destroy()

    def key(self,e,fn):
        if self.dialog is None and self.drag is None and e.widget in (self.root,self.c):
            fn()
            return "break"

    def escape(self, e=None):
        if self.dialog is not None:
            self.dialog.destroy()
        elif self.root.attributes("-fullscreen"):
            self.fullscreen()
        elif self.playing:
            self.toggle()

    def fullscreen(self):
        self.root.attributes("-fullscreen",not self.root.attributes("-fullscreen"))

    def resize(self,e):
        self.scale=min(e.width/W,e.height/H)
        self.dx=(e.width-self.scale*W)/2
        self.dy=(e.height-self.scale*H)/2
        self.hover=None
        self.refresh()

    def point(self,e):
        return (e.x-self.dx)/self.scale,(e.y-self.dy)/self.scale

    def coords(self, *arr):
        return tuple(self.scale*v+(self.dy if i%2 else self.dx) for i,v in enumerate(arr))

    def paint(self,kind,*xy,**opts):
        """Повторно используем объекты Tk. Неизменные элементы не перерисовываются."""
        n=self.draw_index
        self.draw_index+=1
        if n<len(self.scene) and self.scene[n][0]!=kind:
            self.trim_scene(n)
        if n<len(self.scene):
            _,item,prev_xy,prev_opts=self.scene[n]
            if xy!=prev_xy:self.c.coords(item,*xy)
            if opts!=prev_opts:self.c.itemconfigure(item,**opts)
            self.scene[n]=(kind,item,xy,opts)
        else:
            item=getattr(self.c,"create_"+kind)(*xy,**opts)
            self.scene.append((kind,item,xy,opts))

    def trim_scene(self,n):
        if n<len(self.scene):
            self.c.delete(*(elem[1] for elem in self.scene[n:]))
            del self.scene[n:]

    def rect(self,x,y,r,b,fill,line="",width=1):
        self.paint("rectangle",*self.coords(x,y,r,b),fill=fill,outline=line,
                                width=max(1,round(width*self.scale)),tags=self.tag)

    def box(self,x,y,r,b,fill=WHITE,line=RULE,rad=8,width=1):
        rad=min(rad,(b-y)/2,(r-x)/2)
        pts=(x+rad,y,r-rad,y,r,y,r,y+rad,r,b-rad,r,b,r-rad,b,x+rad,b,x,b,x,b-rad,x,y+rad,x,y)
        self.paint("polygon",*self.coords(*pts),smooth=True,splinesteps=8,outline=line,
                              fill=fill,width=max(1,round(width*self.scale)),tags=self.tag)

    def dot(self,x,y,r,color,outline=""):
        self.paint("oval",*self.coords(x-r,y-r,x+r,y+r),fill=color,outline=outline,tags=self.tag)

    def line(self,*arr,fill=RULE,w=1):
        self.paint("line",*self.coords(*arr),fill=fill,width=max(1,round(self.scale*w)),
                           capstyle="round",joinstyle="round",tags=self.tag)

    def label(self,x,y,text,size=15,color=INK,bold=False,anchor="w",mono=False):
        face=("Consolas" if mono else "Segoe UI") if not bold else ("Consolas" if mono else "Segoe UI Semibold")
        font=(face,-max(8,round(size*self.scale)))
        if font not in self.fonts:
            self.fonts[font]=tkfont.Font(root=self.root,family=font[0],size=font[1])
        self.paint("text",*self.coords(x,y),anchor=anchor,text=text,fill=color,font=self.fonts[font],tags=self.tag)

    def triangle(self,x,y,s,col):
        self.paint("polygon",*self.coords(x-s*.45,y-s*.57,x+s*.54,y,x-s*.45,y+s*.57),fill=col,outline="",tags=self.tag)

    def glyph(self,kind,x,y,col=INK):
        if kind=="run":
            self.triangle(x,y,12,col)
        elif kind=="pause":
            for k in [-5,1]: self.rect(x+k,y-7,x+k+4,y+7,col)
        elif kind in ("next","prev","end"):
            d=1 if kind!="prev" else -1
            self.line(x+6*d,y-6,x+6*d,y+6,fill=col,w=2)
            self.line(x-6*d,y-6,x+1*d,y,x-6*d,y+6,fill=col,w=2)
        elif kind=="return":
            self.paint("arc",*self.coords(x-7,y-7,x+7,y+7),start=144,extent=298,
                              style="arc",outline=col,width=max(1.5,2*self.scale),tags=self.tag)
            self.line(x-8,y-7,x-8,y-1,x-2,y-2,fill=col,w=2)
        elif kind=="down":
            self.line(x-4,y-2,x,y+2,x+4,y-2,fill=col,w=1.6)
        elif kind=="params":
            for k,off in [(-5,3),(4,-3)]:
                self.line(x-8,y+k,x+8,y+k,fill=col,w=1.5)
                self.dot(x+off,y+k,3,col)
        elif kind=="zoom":
            for a in [-1,1]:
                for b in [-1,1]:
                    self.line(x+a*3,y+b*8,x+a*8,y+b*8,x+a*8,y+b*3,fill=col,w=1.6)
        elif kind=="radio":
            self.box(x-7,y-6,x+7,y+12,"",col,2,2)
            self.line(x-5,y-12,x-5,y-6,fill=col,w=2)
            self.line(x+2,y-8,x+4,y-8,fill=col,w=2)
            self.line(x-3,y-1,x+3,y-1,fill=col,w=2)
            for k in [3,6]:self.line(x-3,y+k,x+2,y+k,fill=col,w=1)
        elif kind=="arrow":
            self.line(x-6,y,x+6,y,fill=col,w=1.5)
            self.line(x+2,y-4,x+6,y,x+2,y+4,fill=col,w=1.5)

    def hit(self,name,x,y,r,b,func):
        self.items.append((name,(x,y,r,b),func))

    def button(self,name,x,y,w,h,title,fn,icon=None,main=False,drop=False):
        focused=self.hover==name
        fill=("#305F7F" if focused else BRAND) if main else ("#E7EFF7" if focused else WHITE)
        col=WHITE if main else INK
        self.box(x,y,x+w,y+h,fill,fill if main else ("#93ABC1" if focused else "#C6D3DF"),7)
        if icon: self.glyph(icon,x+19 if title else x+w/2,y+h/2,col)
        if title:
            if drop:
                self.label(x+13,y+h/2-1,title,15,col,True)
                self.glyph("down",x+w-17,y+h/2,col)
            else:
                self.label(x+w/2+(9 if icon else 0),y+h/2-1,title,15,col,True,"center")
        self.hit(name,x,y,x+w,y+h,fn)

    def change(self,case):
        self.playing=False
        self.current=Playback(case)
        self.speed=0 if case.control else 1
        if case.cfg.warm: self.current.seek(case.cfg.warm)
        self.rebuild()

    def rebuild(self):
        self.moves={}
        self.targets={}
        self.changed_at=0
        self.log_pos=0
        self.flash=set()
        self.prepare(False)
        self.refresh()

    def reset(self):
        self.playing=False
        self.current.reset()
        self.rebuild()

    def jump(self,t):
        self.playing=False
        self.current.seek(t)
        self.rebuild()

    def finish(self):
        self.jump(self.current.cfg.stop)

    def prev(self):
        self.playing=False
        self.current.back()
        self.rebuild()

    def step(self):
        self.playing=False
        if not self.current.finished:
            self.current.step()
            self.log_pos=0
            self.prepare(True)
        self.refresh()

    def toggle(self):
        if self.playing:
            self.playing=False
        else:
            if self.current.finished:self.reset()
            self.log_pos=0
            self.playing=True
            self.last_tick=time.perf_counter()
            self.next_step=self.last_tick
        self.refresh()

    def set_speed(self,n):
        self.speed=n
        self.last_tick=time.perf_counter()
        self.next_step=self.last_tick+.8
        self.refresh()

    def tick(self):
        now=time.perf_counter()
        if self.playing:
            old_count=len(self.current.sim.log)
            if self.speed:
                self.current.advance(self.current.time+self.speed*min(now-self.last_tick,.18))
            elif now>=self.next_step:
                self.current.step()
                self.next_step=now+1.9
            self.last_tick=now
            if len(self.current.sim.log)!=old_count:
                self.prepare(True)
            if self.current.finished:
                self.playing=False
            self.refresh()
        elif self.moves or self.flash:
            self.refresh()
        self.timer=self.root.after(25 if self.playing or self.moves else 55,self.tick)

    def base(self):
        run=self.current
        cfg=run.cfg
        self.rect(0,0,W,68,WHITE)
        self.line(0,68,W,68)
        self.box(22,14,62,54,BRAND,"",9)
        self.glyph("radio",42,34,WHITE)
        self.label(76,32,"Прокат радиостанций",25,INK,True)
        self.line(350,19,350,49)
        self.label(370,33,f"Станций: {cfg.fleet}     Мастеров: {cfg.staff}     "+("Заявки по расписанию" if run.case.control else f"Заявок в час: {shorten(cfg.rate)}"),15,DIM)
        self.button("case",823,14,239,40,run.case.name,self.choose_case,drop=True)
        self.button("params",1073,14,151,40,"Параметры",self.parameters,"params")
        self.button("full",1236,14,42,40,"",self.fullscreen,"zoom")
        self.box(22,82,1278,158)
        icon="pause" if self.playing else "run"
        text="Пауза" if self.playing else "Повтор" if run.finished else "Старт"
        self.button("toggle",37,100,111,40,text,self.toggle,icon,True)
        self.button("prev",157,100,40,40,"",self.prev,"prev")
        self.button("step",203,100,78,40,"Шаг",self.step,"next")
        self.button("reset",288,100,40,40,"",self.reset,"return")
        self.button("speed",344,100,146,40,dict(SPEEDS)[self.speed],self.choose_speed,drop=True)
        self.line(509,99,509,141)
        self.label(531,106,clock(run.time,True),18,INK,True,mono=True)
        self.label(641,106,f"из {cfg.stop:g} ч",14,DIM)
        if self.drag is not None: status="Перемотка"
        elif run.finished: status="Прогон завершён"
        elif run.ready: status="До первого события"
        elif run.time<cfg.warm: status="Разогрев"
        elif run.case.control:status="Контрольный пример"
        else: status="Сбор статистики"
        if not self.playing and not run.finished and not run.ready and self.drag is None:status+="   ·   пауза"
        self.label(1049,106,status,14,DIM,False,"e")
        self.line(533,133,1047,133,fill="#D9E3EC",w=6)
        if cfg.warm:
            edge=533+514*cfg.warm/cfg.stop
            self.line(533,133,edge,133,fill="#D6C7AB",w=6)
            self.line(edge,125,edge,141,fill="#978661",w=1)
        if run.case.control:
            for t in (0,10,11,12,13,14,14.25,14.5,15):
                self.dot(533+514*t/15,133,2.4,"#9DB1C3")
        u=self.drag if self.drag is not None else run.time
        px=533+514*u/cfg.stop
        if px>534:self.line(533,133,px,133,fill=BLUE,w=6)
        self.dot(px,133,7,BRAND)
        self.dot(px,133,3,WHITE)
        self.hit("scale",525,119,1056,149,None)
        self.button("warm",1067,100,96,40,"К 10 ч" if run.case.control else "К 336 ч",lambda:self.jump(10 if run.case.control else cfg.warm))
        self.button("finish",1173,100,90,40,"Итог",self.finish,"end")
        if self.drag is not None:
            cx=max(585,min(990,px))
            self.box(cx-53,89,cx+53,119,BRAND,"",5)
            self.label(cx,103,clock(u,True),14,WHITE,True,"center",True)
        s=run.stats()
        observe=run.time>=cfg.warm
        self.box(22,172,1278,258)
        attrs=[("Договоры", s["active"], INK),
               ("Простаивают сейчас", s["offline"], AMBER if s["offline"] else INK),
               ("Заявки", s["arrivals"] if observe else "—", INK),
               ("Отказы в аренде", s["losses"] if observe else "—", INK),
               ("Потери заявок",pct(s["p_loss"]),RED if (s["p_loss"] or 0)>.05 else INK),
               ("Простой в аренде",pct(s["d_active"]),RED if (s["d_active"] or 0)>.03 else INK)]
        for i,(label,n,color) in enumerate(attrs):
            x=[22,195,404,560,758,1014][i]
            if i:self.line(x,188,x,242)
            self.label(x+19,195,label,15,DIM)
            self.label(x+19,228,str(n),27,color,True)
            if i>3:self.label(x+231,227,"≤ 5 %" if i==4 else "≤ 3 %",14,DIM,False,"e")
        self.hit("stats",22,172,1278,258,self.totals)
        bottom = ("Пример из таблицы 3.2   ·   15 ч" if run.case.control else
                  f"Один прогон    ·    seed {run.case.seed}    ·    "+("Учёт начнётся с 336 ч" if not observe else "Учёт с 336 ч"))
        self.label(24,754,bottom,14,DIM)
        self.label(489,754,f"Мастера заняты: {len(run.sim.busy)} из {cfg.staff}     Загрузка: {pct(s['rho'])}",14,INK,True)
        hints={"toggle":"Пробел — запустить или приостановить прогон",
               "prev":"К предыдущей группе событий   ·   ←",
               "step":"Обработать следующую группу событий   ·   →",
               "reset":"К началу прогона до выдачи станций   ·   Home",
               "speed":"Скорость в модельных часах за одну секунду",
               "full":"На весь экран и обратно   ·   F11",
               "scale":"Нажми или перетащи ползунок для перемотки",
               "stats":"Открыть время простоя, договоров и загрузку мастеров",
               "finish":"Перейти к результату этого прогона   ·   End",
               "log":"Колесо — листать, щелчок — подробности и экспорт",
               "params":"Задать число станций, число мастеров и спрос",
               "case":"Выбрать сценарий или контрольный пример из § 3.3"}
        hint=hints.get(self.hover,"Пробел — пуск / пауза     ←  → — шаг     F11 — экран")
        if self.hover in PANELS:hint="Показать полный список станций в этом состоянии"
        elif self.hover and self.hover[0]=="s" and self.hover[1:].isdigit():
            hint="Открыть сведения о станции № "+small_id(int(self.hover[1:]))
        self.label(1276,754,hint,14,DIM,False,"e")

    def layout(self):
        sim=self.current.sim
        result={}
        self.visible={}
        self.members={}
        self.owner={idx:m for m,idx in sim.busy.items()}
        for state,(x,y,r,b) in PANELS.items():
            if state.startswith("Q"):
                order=list(sim.queues[state[1].upper()])
            elif state in ("R","C"):
                order=sorted(sim.groups[state],key=self.owner.get)
            else:
                order=sorted(sim.groups[state])
            self.members[state]=order
            count=len(order)
            if state in ("G","E"):
                total=sim.cfg.fleet
                large=total<=4
                cols=2 if large else 5 if total<=20 else 8 if total<=40 else 10
                rows=max(2 if large else 4,math.ceil(total/cols))
                w,h=386/cols,181/rows
                limit=count
                # Закрепляем номера на прежних местах и заполняем освободившиеся ячейки.
                kept={}
                others=[]
                for idx in order:
                    old=self.targets.get(idx)
                    if old and old[0]==state and old[5]<count: kept[old[5]]=idx
                    else: others.append(idx)
                itr=iter(others)
                order=[kept[k] if k in kept else next(itr) for k in range(count)]
                for k,idx in enumerate(order):
                    result[idx]=(state,x+15+(k%cols+.5)*w,y+52+(k//cols+.5)*h,w-4,h-4,k,'fleet')
            elif state.startswith("Q"):
                cols=10 if count>6 else 7
                rows=2 if count>10 else 1
                w,h=386/cols,47/rows
                limit=min(count,cols*rows)
                for k,idx in enumerate(order[:limit]):
                    result[idx]=(state,x+15+(k%cols+.5)*w,y+39+(k//cols+.5)*h,w-4,h-4,k,'queue')
            else:
                limit=min(count,3)
                w=390/max(1,limit)
                for k,idx in enumerate(order[:limit]):
                    result[idx]=(state,x+13+(k+.5)*w,y+62,w-6,43,k,'job')
            self.visible[state]=limit
        return result

    def position(self,idx,now):
        state,x,y,w,h,k,kind=self.targets[idx]
        start=self.moves.get(idx)
        if start is None:return (x,y,w,h,1.)
        ax,ay,at,duration=start
        t=min(1.,max(0.,(now-at)/duration))
        if t>=1:
            self.moves.pop(idx,None)
            return (x,y,w,h,1.)
        u=t*t*(3-2*t)
        bend=math.sin(math.pi*u)
        dx,dy=x-ax,y-ay
        dist=max(1.,math.hypot(dx,dy))
        curve=min(dist*.12,28)*(-1 if idx%2 else 1)
        return (ax+u*dx-curve*bend*dy/dist,ay+u*dy+curve*bend*dx/dist,40,28,u)

    def prepare(self,animate):
        now=time.perf_counter()
        before=self.targets
        updated=self.layout()
        moving={}
        if animate:
            for i,(state,x,y,w,h,slot,kind) in updated.items():
                was=before.get(i)
                if was and was[:3]==(state,x,y):
                    if i in self.moves:moving[i]=self.moves[i]
                    continue
                if was:
                    ax,ay,*_=self.position(i,now)
                else:
                    ax,ay=x,y-17
                seconds=.43 if not self.playing or self.speed in (0,.25,1) else .27 if self.speed<=6 else .14
                if was and was[0]==state:seconds*=.65
                moving[i]=(ax,ay,now,seconds)
            delta=self.current.sim.log[self.last_log:]
            self.flash={row[2]-1 for row in delta if row[2]}
            self.changed_at=now
        self.last_log=len(self.current.sim.log)
        self.moves=moving
        self.targets=updated

    def panels(self):
        for state,(x,y,r,b) in PANELS.items():
            ink,shade,border,title=ZONES[state]
            count=len(self.members[state])
            self.box(x,y,r,b,WHITE,"#95ACBF" if self.hover==state else RULE)
            cy=y+(26 if state in ("G","E") else 20)
            self.box(x+15,cy-12,x+48,cy+12,shade,"",5)
            self.label(x+31.5,cy-1,state,15,ink,True,"center")
            self.label(x+58,cy-1,title,17,INK,True)
            if count>self.visible[state]:
                self.label(r-56,cy-1,f"ещё {count-self.visible[state]}",13,DIM,False,"e")
            elif state in ("Qr","Qc"):
                self.glyph("arrow",r-59,cy,DIM)
            self.label(r-17,cy-1,str(count),21,ink,True,"e")
            self.hit(state,x,y,r,b,lambda z=state:self.details(z))
            if not count:
                if state=="G" and self.current.case.control and not self.current.ready:
                    self.label((x+r)/2,y+78,EMPTY[state],15,DIM,False,"center")
                elif state in ("G","E"):
                    self.label((x+r)/2,y+139,EMPTY[state],16,"#788B9E",False,"center")
                else:
                    self.label(x+17,y+61,EMPTY[state],14,"#788B9E")
        if self.current.case.control and not self.current.ready:
            t,headline,msg1,msg2=next(row for row in reversed(CONTROL_NOTES) if row[0]<=self.current.time)
            self.line(40,415,420,415)
            self.label(40,437,clock(t),15,BLUE,True,mono=True)
            self.label(104,437,headline,16,INK,True)
            self.label(40,466,msg1,15,DIM)
            self.label(40,488,msg2,15,DIM)

    def draw_units(self,now):
        sim=self.current.sim
        if now-self.changed_at>1.0:self.flash.clear()
        points={idx:self.position(idx,now) for idx in self.targets}
        for idx in sorted(points,key=lambda k:points[k][4]<1):
            x,y,w,h,p=points[idx]
            state,tx,ty,tw,th,slot,kind=self.targets[idx]
            ink,shade,border,title=ZONES[state]
            if p<1:
                self.box(tx-tw/2,ty-th/2,tx+tw/2,ty+th/2,"#F5F8FA","#E6EBF0",4)
                self.box(x-w/2+1,y-h/2+2,x+w/2+1,y+h/2+2,"#CDD7E2","",5)
                self.box(x-w/2,y-h/2,x+w/2,y+h/2,ink,"",5)
                self.label(x,y-1,small_id(idx),15,WHITE,True,"center")
                continue
            left,top=x-w/2,y-h/2
            right,bottom=x+w/2,y+h/2
            focus=self.hover==f"s{idx}"
            hot=idx in self.flash
            q=max(0.,1.-(now-self.changed_at)/1.) if hot else 0
            self.box(left,top,right,bottom,mix(shade,border,q) if hot else shade,
                     ink if hot or focus else border,5,2 if hot or focus else 1)
            radio=sim.radios[idx]
            if kind=="job":
                master=self.owner[idx]
                start,end=sim.work[master]
                part=min(1,max(0,(self.current.time-start)/(end-start)))
                text=f"№ {small_id(idx)}    ·    Мастер {master+1}" if w>160 else f"№ {small_id(idx)}   М{master+1}"
                self.label(left+10,y-5,text,15,ink,True)
                if w>250:
                    if state=="R":
                        self.label(left+157,y-5,"Простой" if radio.contract else "Договор закрыт",13,ink,True)
                    self.label(right-10,y-4,"осталось "+remaining(end-self.current.time),14,ink,False,"e")
                elif w>160:
                    self.label(right-7,y-4,remaining(end-self.current.time),13,ink,False,"e")
                self.line(left+11,bottom-9,right-11,bottom-9,fill=border,w=4)
                if part>0:
                    self.line(left+11,bottom-9,left+11+part*(w-22),bottom-9,fill=ink,w=4)
            elif w>150:
                self.label(x,y-14,f"№ {small_id(idx)}",24,ink,True,"center")
                desc="до "+clock(radio.deadline) if radio.contract else "Готова к выдаче"
                self.label(x,y+14,desc,15,ink,False,"center")
            else:
                self.label(x,y-.8,small_id(idx),14 if h<25 else 16,ink,True,"center")
            self.hit(f"s{idx}",left,top,right,bottom,lambda i=idx:self.inspect(i))

    def journal(self):
        x=878
        self.box(x,272,1278,732)
        self.label(x+17,298,"Журнал событий",18,INK,True)
        self.button("all",1161,283,103,30,"Открыть",self.all_events)
        self.line(x+16,323,1262,323)
        log=self.current.sim.log
        end=len(log)-self.log_pos
        lines=log[max(0,end-LOGROWS):end][::-1]
        if not lines:
            self.label(1078,483,"Событий пока нет",17,DIM,True,"center")
            self.label(1078,513,"Нажми «Старт» или «Шаг»",14,DIM,False,"center")
        for i,row in enumerate(lines):
            y=344+i*35
            if row[0]==lines[0][0] and self.log_pos==0:
                self.rect(879,y-16,1277,y+16,"#F0F5F9")
            self.label(x+14,y,clock(row[0]),14,DIM,False,"w",True)
            self.dot(x+81,y,3.3,EVENT_COLOR[row[1]])
            self.label(x+95,y-1,message(row),14,INK if row[1] not in ("loss","fail") else RED)
        self.hit("log",879,323,1277,679,self.all_events)
        self.line(895,681,1261,681)
        self.label(895,706,"Время от начала, ч:мин",13,DIM)
        self.label(1260,706,f"{max(0,end-len(lines)+1) if lines else 0}–{end} из {len(log)}",14,DIM,False,"e")

    def refresh(self):
        if self.scale<=0:return
        self.draw_index=0
        self.items=[]
        self.base()
        self.panels()
        self.journal()
        self.draw_units(time.perf_counter())
        self.trim_scene(self.draw_index)

    def at(self,x,y):
        for name,(l,t,r,b),f in reversed(self.items):
            if l<=x<=r and t<=y<=b:
                return name,f
        return None,None

    def motion(self,e):
        if self.drag is not None:return
        name,_=self.at(*self.point(e))
        if self.hover!=name:
            self.hover=name
            self.c.configure(cursor="hand2" if name else "")
            self.refresh()

    def leave(self,e):
        self.hover=None
        if self.drag is None:self.refresh()

    def press(self,e):
        if self.dialog is not None:return
        self.c.focus_set()
        name,func=self.at(*self.point(e))
        if name=="scale":
            self.playing=False
            self.drag=self.current.time
            self.slide(e)
        elif func:func()

    def slide(self,e):
        if self.drag is not None:
            pos=(self.point(e)[0]-533)/514
            self.drag=max(0,min(self.current.cfg.stop,pos*self.current.cfg.stop))
            self.refresh()

    def release(self,e):
        if self.drag is not None:
            self.slide(e)
            val=self.drag
            self.drag=None
            self.jump(val)

    def wheel(self,e):
        if self.dialog is not None:return
        x,y=self.point(e)
        if 878<=x<=1278 and 322<=y<=680:
            self.playing=False
            self.log_pos=max(0,min(len(self.current.sim.log)-LOGROWS,self.log_pos+(3 if e.delta>0 else -3)))
            self.refresh()

    def popup(self,choices,x,y):
        if self.menu is not None:self.menu.destroy()
        self.menu=tk.Menu(self.root,tearoff=False,font=("Segoe UI",11),bg=WHITE,fg=INK,
                          activebackground=BRAND,activeforeground=WHITE,borderwidth=1)
        for label,cmd in choices:
            self.menu.add_command(label=label,command=cmd)
        a,b=self.coords(x,y)
        try:self.menu.tk_popup(self.c.winfo_rootx()+round(a), self.c.winfo_rooty()+round(b))
        finally:self.menu.grab_release()

    def choose_case(self):
        self.playing=False
        self.refresh()
        self.popup([(c.name,lambda k=c:self.change(k)) for c in CASES],823,56)

    def choose_speed(self):
        self.popup([(s,lambda v=n:self.set_speed(v)) for n,s in SPEEDS],344,142)

    def panel(self,title,w,h):
        self.playing=False
        self.refresh()
        dlg=tk.Toplevel(self.root)
        dlg.title(title)
        dlg.transient(self.root)
        dlg.configure(bg=WHITE)
        k=min(1., (self.root.winfo_screenwidth()-60)/w, (self.root.winfo_screenheight()-120)/h)
        w,h=int(w*k),int(h*k)
        x=max(0,self.root.winfo_rootx()+(self.root.winfo_width()-w)//2)
        y=max(0,self.root.winfo_rooty()+(self.root.winfo_height()-h)//2)
        dlg.geometry(f"{w}x{h}+{x}+{y}")
        dlg.minsize(min(w,430),min(h,285))
        dlg.bind("<Escape>",lambda e:dlg.destroy())
        self.dialog=dlg
        def closed(event):
            if event.widget==dlg:
                self.dialog=None
                self.c.focus_set()
        dlg.bind("<Destroy>",closed)
        dlg.grab_set()
        dlg.focus_set()
        inner=tk.Frame(dlg,bg=WHITE)
        inner.pack(fill="both",expand=True,padx=19,pady=14)
        self.title(inner,title,18).pack(anchor="w",pady=(0,9))
        return inner

    def title(self,parent,txt,size=15,color=INK):
        return tk.Label(parent,text=txt,bg=WHITE,fg=color,font=("Segoe UI Semibold" if size>=16 else "Segoe UI",-size),anchor="w")

    def action(self,parent,title,func):
        return tk.Button(parent,text=title,command=func,bg=BRAND,fg=WHITE,activebackground=BLUE,
                         activeforeground=WHITE,relief="flat",bd=0,padx=15,pady=6,cursor="hand2",font=("Segoe UI Semibold",-15))

    def parameters(self):
        f=self.panel("Параметры нового прогона",505,420)
        cfg=self.current.cfg if not self.current.case.control else CASES[0].cfg
        panel=tk.Frame(f,bg=WHITE)
        panel.pack(fill="x")
        entries=[]
        for i,(label,v) in enumerate([("Радиостанции  ·  1–80",cfg.fleet),
                                     ("Мастера  ·  1–N",cfg.staff),
                                     ("Заявки в час  ·  0–3",shorten(cfg.rate)),
                                     ("Начальное число  ·  0–999999999",self.current.case.seed)]):
            self.title(panel,label).grid(row=i,column=0,pady=10,sticky="w")
            e=ttk.Entry(panel,font=("Segoe UI",-16),width=13)
            e.grid(row=i,column=1,padx=(12,0),ipady=4,sticky="e")
            e.insert(0,str(v))
            entries.append(e)
        panel.columnconfigure(0,weight=1)
        self.title(f,"90 суток, из них 14 суток разогрева. Один прогон.",14,DIM).pack(anchor="w",pady=(7,5))
        err=self.title(f,"",14,RED)
        err.pack(anchor="w")
        buttons=tk.Frame(f,bg=WHITE)
        buttons.pack(side="bottom",fill="x",pady=4)
        dlg=self.dialog
        def accept(e=None):
            try:
                n=int(entries[0].get())
                m=int(entries[1].get())
                r=float(entries[2].get().strip().replace(",","."))
                seed=int(entries[3].get())
                if not (1<=m<=n<=80 and 0<=r<=3 and 0<=seed<=999999999):
                    raise ValueError
            except ValueError:
                err.config(text="Проверь диапазоны. Мастеров не может быть больше N.")
                return
            dlg.destroy()
            self.change(Scenario("Свой вариант",Config(n,m,r),seed))
        self.action(buttons,"Применить",accept).pack(side="right")
        ttk.Button(buttons,text="Отмена",command=dlg.destroy).pack(side="right",padx=12,ipady=3)
        dlg.bind("<Return>",accept)
        entries[0].focus_set()
        entries[0].selection_range(0,"end")

    def pairs(self,title,rows,foot):
        f=self.panel(title,554,155+len(rows)*32)
        for key,value in rows:
            row=tk.Frame(f,bg=WHITE)
            row.pack(fill="x",pady=4)
            self.title(row,key,15,DIM).pack(side="left")
            self.title(row,str(value),16).pack(side="right")
        self.title(f,foot,14,DIM).pack(anchor="w",pady=(9,0))
        self.action(f,"Закрыть",self.dialog.destroy).pack(side="bottom",anchor="e")

    def inspect(self,index):
        sim=self.current.sim
        r=sim.radios[index]
        rows=[("Состояние",ZONES[r.state][3]),("Договор",f"№ {r.contract}" if r.contract else "Нет действующего")]
        if r.contract:
            rows.extend([("Окончание аренды",clock(r.deadline,True)),
                         ("До окончания, ч:мин",remaining(r.deadline-self.current.time))])
        if r.state in ("Qr","Qc"):
            queue=sim.queues[r.state[1].upper()]
            rows.extend([("Место в очереди",queue.index(index)+1),("В очереди с",clock(r.queued,True))])
        if index in self.owner:
            master=self.owner[index]
            a,b=sim.work[master]
            rows.extend([("Мастер",master+1),("Начало обслуживания",clock(a,True)),("Окончание обслуживания",clock(b,True))])
        rows.append(("Учитывается в простое","Да" if r.contract and r.state in ("R","Qr") else "Нет"))
        self.pairs("Радиостанция № "+small_id(index),rows,"Время от начала прогона в часах, минутах и секундах.")

    def totals(self):
        s=self.current.stats()
        self.pairs("Итоги одного прогона" if self.current.finished else "Текущая статистика",[
            ("Период наблюдения, ч",decimal(s["hours"])),("Заявки / отказы",f"{s['arrivals']} / {s['losses']}"),
            ("Доля отказов",pct(s["p_loss"])),("Время договоров, приборо-ч",decimal(s['active_h'])),
            ("Простой, приборо-ч",decimal(s['downtime_h'])),("Доля простоя",pct(s["d_active"])),
            ("Загрузка мастеров",pct(s["rho"])),("Поломки",self.current.sim.failures)],
            "Прочерк означает, что показатель пока нельзя вычислить.")

    def table(self,f,columns,lines):
        panel=tk.Frame(f,bg=WHITE)
        panel.pack(expand=True,fill="both",pady=(0,7))
        style=ttk.Style(self.root)
        style.configure("Events.Treeview",font=("Segoe UI",-14),rowheight=27,foreground=INK)
        style.configure("Events.Treeview.Heading",font=("Segoe UI Semibold",-14))
        headers=[title for title,width in columns]
        tree=ttk.Treeview(panel,columns=headers,show="headings",style="Events.Treeview")
        for title,width in columns:
            tree.column(title,width=width,minwidth=38)
            tree.heading(title,text=title,anchor="w")
        sb=ttk.Scrollbar(panel,orient="vertical",command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y")
        tree.pack(side="left",expand=True,fill="both")
        tree.tag_configure("odd",background="#F1F6FA")
        for j,row in enumerate(lines):
            tree.insert("","end",values=row,tags=("odd",) if j%2 else ())
        return tree

    def details(self,state):
        f=self.panel(ZONES[state][3]+"   ·   "+str(len(self.members[state])),780,480)
        queue=[]
        for n,i in enumerate(self.members[state],1):
            radio=self.current.sim.radios[i]
            master=self.owner.get(i)
            threshold=clock(radio.deadline,True) if radio.contract else "—"
            waiting=clock(radio.queued,True) if state in ("Qr","Qc") else "—"
            queue.append((n,small_id(i),radio.contract or "—",threshold,waiting,1+master if master is not None else "—"))
        self.table(f,[("Порядок",81),("Станция",86),("Договор",90),("Конец аренды",135),("В очереди с",125),("Мастер",88)],queue)
        self.title(f,"Время от начала моделирования, ч:мин:с",14,DIM).pack(anchor="w")

    def all_events(self):
        f=self.panel("Журнал событий",908,564)
        data=self.current.sim.log
        cols=[("Время",97),("Событие",350),("Договор",86),("Мастер",85),("Период",120)]
        def phase(row):
            return "Разогрев" if row[0]<self.current.cfg.warm else "Наблюдение"
        visible=data[-800:][::-1]
        rows=[(clock(row[0],True),message(row),row[4] or "—",row[5] or "—",phase(row)) for row in visible]
        self.table(f,cols,rows)
        row=tk.Frame(f,bg=WHITE)
        row.pack(fill="x")
        self.title(row,f"Последние записи: {len(rows)} из {len(data)}. Время в формате ч:мин:с.",14,DIM).pack(side="left")
        dlg=self.dialog
        def export():
            p=filedialog.asksaveasfilename(parent=dlg,defaultextension=".csv",initialfile="Журнал анимации.csv",filetypes=[("CSV","*.csv")])
            if not p:return
            try:
                with open(p,"w",encoding="utf-8-sig",newline="") as out:
                    w=csv.writer(out,delimiter=";")
                    w.writerow(["Время, ч","Время, ч:мин:с","Период","Событие","Станция","Состояние","Договор при событии","Мастер","Готовы","Договоры до закрытия","Пояснение"])
                    for e in data:
                        w.writerow([str(e[0]).replace(".",","),clock(e[0],True),phase(e),KIND[e[1]],*e[2:],message(e)])
            except OSError as err:
                messagebox.showerror("Сохранение",str(err),parent=dlg)
        self.action(row,"Все события в CSV",export).pack(side="right")


def main():
    if os.name=="nt":
        import ctypes
        try:ctypes.windll.user32.SetProcessDPIAware()
        except OSError:pass
    root=tk.Tk()
    app=Window(root)
    def failed(exc,val,tb):
        app.playing=False
        import traceback
        traceback.print_exception(exc,val,tb)
        messagebox.showerror("Ошибка воспроизведения",str(val),parent=root)
    root.report_callback_exception=failed
    root.mainloop()


if __name__=="__main__":
    main()
