"""Подключение к MariaDB в XAMPP, авторизация и операции с данными."""

import mysql.connector as mysql  # Подключение к MariaDB из XAMPP.


ROLES = ("Пользователь", "Оператор", "Администратор")
VIEWER, OPERATOR, ADMIN = ROLES
DIRECTIONS = ("С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ", "Штиль")
DATE_FORMAT = "%d.%m.%Y %H:%M"


class ValidationError(ValueError):
    pass


def settings(host, port, database, user, password):
    # Проверяем поля формы до подключения к серверу.
    if not all(s.strip() for s in (host, database, user)):
        raise ValidationError("Укажите сервер, имя базы и пользователя MySQL.")
    port = str(port).strip()
    if not port.isdecimal() or len(port) > 5 or not 1 <= int(port) <= 65535:
        raise ValidationError("Порт должен быть числом от 1 до 65535.")
    return dict(host=host.strip(), port=int(port), database=database.strip(),
                user=user.strip(), password=password)


def required(value, label, limit=100):
    value = value.strip()
    if not value or len(value) > limit:
        raise ValidationError(f"Поле «{label}» должно содержать от 1 до {limit} символов.")
    return value


class Database:
    def __init__(self, settings):
        self.settings = settings

    def connect(self):
        # with закрывает соединение. Без commit изменения не сохраняются.
        return mysql.connect(**self.settings, charset="utf8mb4", use_pure=True,
                             connection_timeout=4, read_timeout=5, write_timeout=5)

    # Общий запрос для чтения. Каждая строка возвращается как словарь.
    def query(self, sql, params=()):
        with self.connect() as db, db.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
