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
