"""Журнал погоды для Windows и XAMPP."""
import sys
from pathlib import Path
import customtkinter as ct  # Окна, кнопки, таблица и график.
import storage  # Наш файл с проверками и запросами к базе.


# Файл лежит рядом с main.py или собранным EXE.
ENV = Path(sys.argv[0]).resolve().with_name(".env")
KEYS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")


def read_connection():
    defaults = ("127.0.0.1", "13306", "weather_mvp", "root", "")
    data = {}
    if ENV.is_file():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            data[key] = value
    return [data.get(key, default) for key, default in zip(KEYS, defaults)]


MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
          "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]

ct.set_appearance_mode("light")
BLUE, NAVY, BG = "#12696F", "#18344A", "#EFF4F7"


def panel(parent, **kw):
    return ct.CTkFrame(parent, fg_color="white", corner_radius=12, **kw)


def button(parent, text, action, secondary=False):
    return ct.CTkButton(parent, text=text, command=action, height=35, width=94,
        font=("Segoe UI", 14), fg_color="#E2EFF0" if secondary else BLUE,
        text_color=NAVY if secondary else "white",
        hover_color="#C9E2E3" if secondary else "#0C5359")


def title(parent, text):
    ct.CTkLabel(parent, text=text, font=("Segoe UI", 22, "bold"),
                text_color=NAVY).pack(anchor="w", padx=22, pady=(16, 10))


# Для списка вариантов создаём меню, для остальных полей – строку ввода.
def fields(parent, specs):
    result = []
    for label, value, *choices in specs:
        line = ct.CTkFrame(parent, fg_color="transparent")
        line.pack(fill="x", padx=22, pady=5)
        ct.CTkLabel(line, text=label, anchor="w", width=181,
                    text_color=NAVY).pack(side="left")
        if choices:
            item = ct.CTkOptionMenu(line, values=list(choices[0]),
                    fg_color=BLUE, button_color=NAVY, dynamic_resizing=False)
            item.set(value)
        else:
            item = ct.CTkEntry(line, height=34, border_width=1)
            item.insert(0, str(value))
        item.pack(side="right", fill="x", expand=True)
        result.append(item)
    return result


class App(ct.CTk):
    def __init__(self):
        super().__init__()
        self.title("Погода в городах")
        self.geometry("990x680")
        self.minsize(910, 630)
        self.configure(fg_color=BG)
        self.screen = None
        self.connection()

    def clear(self):
        for widget in self.winfo_children():
            if widget is not self.screen:
                widget.destroy()
        self.unbind("<Return>")

    def notice(self, text, parent=None):
        # Если проверка не пройдена, оставляем введённые данные в форме.
        owner = parent or self
        win = ct.CTkToplevel(owner)
        win.title("Погода")
        win.transient(owner)
        ct.CTkLabel(win, text=text, wraplength=360).pack(padx=24, pady=20)
        button(win, "Закрыть", win.destroy).pack(pady=(0, 15))
        win.grab_set()
        self.wait_window(win)
        if parent and parent.winfo_exists():
            parent.grab_set()

    def guard(self, task, parent=None):
        try:
            task()
        except storage.ValidationError as exc:
            self.notice(str(exc), parent)
        except storage.mysql.Error as exc:
            self.notice(storage.database_error(exc), parent)

    def loading(self, submit, *values):
        # Пустой экран на время подключения или входа. При ошибке форма остаётся.
        self.screen = ct.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.screen.place(relwidth=1, relheight=1)
        self.update_idletasks()
        try:
            submit(*values)
            self.screen.tkraise()
            self.update_idletasks()
        finally:
            self.screen.destroy()
            self.screen = None

    def form(self, heading, specs, submit, caption):
        self.clear()
        box = panel(self, width=525)
        box.place(relx=.5, rely=.5, anchor="center", relwidth=.56)
        title(box, heading)
        inputs = fields(box, specs)
        inputs[0].focus_set()
        run = lambda: self.guard(lambda: self.loading(submit, *[i.get() for i in inputs]))
        button(box, caption, run).pack(fill="x", padx=22, pady=(15, 8))
        self.bind("<Return>", lambda e: run())
        return box, inputs

    def connection(self):
        self.session = None
        labels = ("Сервер", "Порт", "База данных", "Пользователь БД", "Пароль БД")
        try:
            specs = list(zip(labels, read_connection()))
        except (OSError, UnicodeError):
            self.notice("Не удалось прочитать .env. Введите параметры вручную.")
            specs = [(label, "") for label in labels]
        box, self.settings = self.form("Подключение к XAMPP", specs,
                                       self.connect, "Подключиться")
        button(box, "Настроить новую базу", self.setup, True).pack(
            fill="x", padx=22, pady=(0, 20))

    def remember(self, values):
        # Сохраняем только подключение к MariaDB после успешной проверки.
        text = "".join(f"{key}={value}\n" for key, value in zip(KEYS, values))
        try:
            ENV.write_text(text, encoding="utf-8")
        except OSError:
            self.notice("Подключение установлено, но не удалось записать .env.")

    def connect(self, *values):
        self.db = storage.Database(storage.settings(*values))
        self.db.check()
        self.remember(values)
        self.login()

    def setup(self):
        def create(name, password):
            values = [i.get() for i in self.settings]
            db = storage.Database(storage.settings(*values))
            db.initialize(name, password)
            self.db = db
            self.remember(values)
        self.dialog("Первый администратор", [("Логин", ""), ("Пароль", "")],
                    create, self.login)

    def login(self):
        self.session = None
        self.city = ""
        self.period = None
        box, _ = self.form("Вход в журнал погоды", [("Логин", ""),
                            ("Пароль", "")], self.enter, "Войти")
        button(box, "Изменить подключение", self.connection, True).pack(
            fill="x", padx=22, pady=(0, 20))

    def enter(self, name, password):
        self.session = self.db.login(name, password)
        self.clear()
        _, name, role = self.session
        # Набор вкладок зависит от роли вошедшего сотрудника.
        tabs = ["Погода"]
        if role in (storage.OPERATOR, storage.ADMIN):
            tabs.append("Города")
        if role == storage.ADMIN:
            tabs.append("Пользователи")
        bar = ct.CTkFrame(self, fg_color=NAVY, corner_radius=0)
        bar.pack(fill="x")
        self.tabs = ct.CTkSegmentedButton(bar, values=tabs, height=36,
            selected_color=BLUE, command=self.open_tab)
        self.tabs.pack(side="left", padx=18, pady=13)
        self.tabs.set("Погода")
        button(bar, "Выйти", self.login).pack(side="right", padx=18)
        ct.CTkLabel(bar, text=f"{name}  ·  {role}", text_color="white").pack(
            side="right")
        # Белый фон остаётся на месте, пока под ним строится вкладка.
        self.area = ct.CTkFrame(self, fg_color="transparent")
        self.area.pack(fill="both", expand=True, padx=18, pady=16)
        self.body = panel(self.area)
        self.body.place(relwidth=1, relheight=1)
        self.background = panel(self.area)
        self.background.place(relwidth=1, relheight=1)
        self.area.bind("<Configure>", self.on_resize)
        if self.screen:
            self.screen.tkraise()
        self.open_tab("Погода")

    def on_resize(self, event):
        # При разворачивании ждём, пока таблица и график примут новый размер.
        if self.state() == "zoomed":
            self.background.tkraise()
            self.body.update_idletasks()
            self.body.tkraise()

    def open_tab(self, tab):
        self.background.tkraise()
        self.background.update_idletasks()
        self.tab = tab
        self.rows = []
        for child in self.body.winfo_children():
            child.destroy()
        line = ct.CTkFrame(self.body, fg_color="transparent")
        line.pack(fill="x", padx=16, pady=14)
        if tab == "Погода":
            def menu(values, width, command):
                item = ct.CTkOptionMenu(line, values=values, width=width, height=35,
                    command=command, dynamic_resizing=False, fg_color=BLUE, button_color=NAVY)
                item.pack(side="left", padx=(0, 6))
                return item
            self.selector = menu(["Нет городов"], 172, self.choose)
            self.year = menu(["Год"], 94, self.change_period)
            self.month = menu(["30 дней"] + MONTHS, 128, self.change_period)
            columns = ["Дата и время", "°C", "Влажность, %",
                       "мм рт. ст.", "Ветер, м/с", "Направление"]
        elif tab == "Города":
            columns = ["Название города"]
        else:
            columns = ["Логин", "Роль", "Статус"]
        button(line, "Обновить", self.refresh, True).pack(side="left", padx=9)
        if self.session[2] in (storage.ADMIN, storage.OPERATOR):
            remove = button(line, "Удалить", lambda: self.guard(self.delete_selected))
            remove.configure(fg_color="#AB3540", hover_color="#882633")
            remove.pack(side="right", padx=(9, 0))
            button(line, "Добавить", lambda: self.edit(False)).pack(side="right")
            button(line, "Изменить", lambda: self.edit(True), True).pack(
                side="right", padx=9)
        if tab == "Погода":
            self.canvas = ct.CTkCanvas(self.body, bg="white", height=160,
                                    highlightthickness=0)
            self.canvas.pack(side="bottom", fill="x", padx=16)
            self.canvas.bind("<Configure>", self.chart)
            ct.CTkLabel(self.body, text="Средняя температура по дням, °C",
                        text_color=NAVY, font=("Segoe UI", 15, "bold")).pack(
                            side="bottom", anchor="w", padx=18, pady=(10, 0))
        else:
            self.status = ct.CTkLabel(self.body, text="", text_color=NAVY)
            self.status.pack(side="bottom", anchor="w", padx=18, pady=6)
        # Все строки помещаем в одну прокручиваемую область.
        self.table = ct.CTkScrollableFrame(self.body, fg_color="white")
        self.table.pack(fill="both", expand=True, padx=16)
        # Заголовки создаём один раз при открытии вкладки.
        for col, name in enumerate(columns):
            self.table.grid_columnconfigure(col, weight=1)
            ct.CTkLabel(self.table, text=name, fg_color="#E2EFF0",
                        text_color=NAVY).grid(row=0, column=col, sticky="ew")
        self.refresh()
        self.body.update_idletasks()
        self.body.tkraise()

    def select(self, index):
        # Номер строки совпадает с позицией записи в self.rows.
        for i in (self.selected, index):
            if i is not None:
                color = "#C4E7E6" if i == index else "white"
                for cell in self.table.grid_slaves(row=i+1):
                    cell.configure(fg_color=color)
        self.selected = index

    def show_rows(self, data):
        for i, row in enumerate(data):
            for col, value in enumerate(row):
                cell = ct.CTkButton(self.table, text=str(value), width=1,
                    fg_color="white", hover_color="#E2EFF0", text_color=NAVY,
                    corner_radius=0, command=lambda n=i: self.select(n))
                cell.grid(row=i+1, column=col, sticky="ew")

    def choose(self, city):
        self.city = city
        self.refresh()

    def change_period(self, value):
        self.period = ((["30 дней"] + MONTHS).index(self.month.get()), self.year.get())
        self.refresh()

    def refresh(self):
        self.rows = []
        self.selected = None
        for cell in self.table.winfo_children():
            if isinstance(cell, ct.CTkButton):
                cell.destroy()
        if self.tab != "Погода":
            self.status.configure(text="Данные недоступны")
        else:
            self.canvas.delete("all")
        self.guard(self.load)

    # Загружаем данные текущей вкладки. Журнал и график используют одни строки.
    def load(self):
        if self.tab == "Пользователи":
            self.rows = self.db.users(self.session[0])
            data = [(r["login"], r["role"], "Активна" if r["active"]
                     else "Заблокирована") for r in self.rows]
        elif self.tab == "Города":
            self.rows = self.db.cities()
            data = [(c["name"],) for c in self.rows]
        else:
            self.load_weather()
            data = [(r["observed_at"].strftime(storage.DATE_FORMAT), r["temperature"],
                     r["humidity"], r["pressure"], r["wind_speed"],
                     r["wind_direction"]) for r in self.rows]
            self.chart()
        self.show_rows(data)
        if self.tab != "Погода":
            self.status.configure(text=f"Записей: {len(data)}")

    def load_weather(self):
        cities = self.db.cities()
        self.cities = {c["name"]: c["id"] for c in cities}
        if self.city not in self.cities:
            self.city = next(iter(self.cities), "")
        if not self.period:
            today = self.db.current_date()
            self.period = (0, today[6:10])
        month, year = self.period
        self.selector.configure(values=list(self.cities) or ["Нет городов"])
        self.selector.set(self.city or "Нет городов")
        self.month.set((["30 дней"] + MONTHS)[month])
        self.year.configure(values=self.db.years(), state="normal" if month else "disabled")
        self.year.set(year)
        if self.city:
            self.rows = self.db.weather(self.cities[self.city], month, year)

    def chart(self, event=None):
        if self.tab != "Погода":
            return
        c = self.canvas
        c.delete("all")
        if not self.rows:
            text = "Нет наблюдений за выбранный период" if self.city else "Сначала добавьте город"
            c.create_text(c.winfo_width() / 2, 68, text=text, fill=NAVY, font=("Segoe UI", 12))
            return
        w = max(100, c.winfo_width() - 55)
        # Для графика объединяем измерения за один день. Журнал не меняем.
        groups = {}
        for row in self.rows:
            day = row["observed_at"].date()
            groups.setdefault(day, []).append(float(row["temperature"]))
        days = sorted(groups)
        # Убираем погрешность float перед округлением границ.
        temps = [round(sum(groups[day]) / len(groups[day]), 10) for day in days]
        low = int(min(temps) // 1)
        high = -int(-max(temps) // 1)

        def position(temp):
            # Если все значения равны одному целому, линия идёт по центру.
            return 68 if high == low else 120 - (temp - low) * 104 / (high - low)

        def label(x, y, text, anchor="w"):
            c.create_text(x, y, text=text, fill=NAVY, anchor=anchor,
                          font=("Segoe UI", 10))
        # Одна и та же шкала для отметок и точек графика.
        for tick in sorted({high, (high + low) // 2, low}, reverse=True):
            y = position(tick)
            c.create_line(65, y, w, y, fill="#DCE6EB")
            label(57, y, str(tick), "e")
        # Каждому дню с измерениями выделяем одинаковую ширину.
        step_x = (w - 65) / len(days)
        last = None
        for i, day in enumerate(days):
            x = 65 + (i + 0.5) * step_x
            y = position(temps[i])
            if last:
                c.create_line(*last, x, y, fill=BLUE, width=2)
            c.create_oval(x-3, y-3, x+3, y+3, fill=BLUE, outline="")
            label(x, 141, day.strftime("%d"), "center")
            last = (x, y)

    def delete_selected(self):
        if self.selected is None:
            return self.notice("Выберите строку в таблице.")
        self.db.delete_record(self.session[0], self.tab, self.rows[self.selected])
        self.refresh()

    def dialog(self, heading, specs, save, after):
        win = ct.CTkToplevel(self)
        win.title(heading)
        win.transient(self)
        win.geometry(f"545x{165+46*len(specs)}")
        box = panel(win)
        box.pack(fill="both", expand=True, padx=10, pady=10)
        title(box, heading)
        inputs = fields(box, specs)
        def apply():
            save(*[i.get() for i in inputs])
            win.destroy()
            after()
        run = lambda: self.guard(apply, win)
        actions = ct.CTkFrame(box, fg_color="transparent")
        actions.pack(fill="x", padx=20, pady=14)
        button(actions, "Сохранить", run).pack(side="right")
        button(actions, "Отмена", win.destroy, True).pack(side="left")
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
        if inputs:
            win.bind("<Return>", lambda e: run())
            inputs[0].focus_set()

    # Одна форма обслуживает и новую запись, и изменение выбранной.
    def edit(self, editing):
        if editing and self.selected is None:
            return self.notice("Выберите строку в таблице.")
        r = self.rows[self.selected] if editing else {}
        actor, key = self.session[0], r.get("id")
        after = self.refresh
        if self.tab == "Города":
            specs = [("Название города", r.get("name", ""))]
            def save(name):
                self.db.save_city(actor, key, name)
                self.city = name.strip()
        elif self.tab == "Пользователи":
            specs = [("Логин", r.get("login", "")),
                     ("Новый пароль" if key else "Пароль", ""),
                     ("Роль", r.get("role", storage.ROLES[0]), storage.ROLES)]
            # Новая запись сразу активна. Статус меняют при редактировании.
            if editing:
                status = "Активна" if r["active"] else "Заблокирована"
                specs.append(("Статус", status, ["Активна", "Заблокирована"]))
            def save(name, password, role, status="Активна"):
                self.db.save_user(actor, key, name, password, role,
                                  status == "Активна")
            if actor == key:
                after = self.login
        else:
            if not getattr(self, "cities", {}) or self.city not in self.cities:
                return self.notice("Сначала добавьте город.")
            specs = [("Город", self.city, self.cities),
                     ("Дата (ДД.ММ.ГГГГ ЧЧ:ММ)",
                      r["observed_at"].strftime(storage.DATE_FORMAT) if r else self.db.current_date()),
                     ("Температура, °C", r.get("temperature", "")),
                     ("Влажность, %", r.get("humidity", "")),
                     ("Давление, мм рт. ст.", r.get("pressure", "")),
                     ("Скорость ветра, м/с", r.get("wind_speed", "")),
                     ("Направление", r.get("wind_direction", "С"), storage.DIRECTIONS)]
            def save(city, *values):
                self.db.save_observation(actor, key, (self.cities[city], *values))
                self.city = city
                # После сохранения показываем месяц введённой записи.
                date = values[0].strip()
                self.period = (int(date[3:5]), date[6:10])
        self.dialog(("Изменить" if editing else "Добавить") + " · " + self.tab,
                    specs, save, after)


# Точка запуска. mainloop ждёт действий пользователя.
if __name__ == "__main__":
    App().mainloop()
