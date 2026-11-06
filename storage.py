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


def observation_values(city, date, temperature, humidity, pressure, speed, direction):
    if not isinstance(city, int) or city < 1:
        raise ValidationError("Выберите город из списка.")
    observed_at = date.strip()
    # Все четыре величины проверяем одинаково, меняются только границы.
    measurements = []
    for raw, label, low, high in (
        (temperature, "Температура", -100, 70),
        (humidity, "Влажность", 0, 100),
        (pressure, "Давление", 1, 1000),
        (speed, "Скорость ветра", 0, 150),
    ):
        try:
            text = raw.strip().replace(",", ".")
            number = float(text)
            if not low <= number <= high or len(text.partition(".")[2]) > 2 or "e" in text.lower() or "_" in text:
                raise ValueError
        except ValueError as exc:
            raise ValidationError(f"{label}: введите число от {low} до {high}, до двух знаков после запятой.") from exc
        measurements.append(number)
    if direction not in DIRECTIONS:
        raise ValidationError("Выберите направление ветра из списка.")
    return city, observed_at, *measurements, direction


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

    def current_date(self):
        return self.query("SELECT NOW() AS dt")[0]["dt"].strftime(DATE_FORMAT)

    # LIMIT 0 проверяет структуру без загрузки строк.
    def check(self):
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            for table in ("users", "cities", "weather_observations"):
                cursor.execute(f"SELECT id FROM {table} LIMIT 0")
            cursor.execute("SELECT created_by FROM weather_observations LIMIT 0")

            cursor.execute("SELECT user_id, password_text FROM user_passwords LIMIT 0")
            cursor.execute("SELECT role_name FROM user_roles LIMIT 0")
            cursor.execute("SELECT code FROM wind_directions LIMIT 0")

    # Только для новой базы. Создаём таблицы и первого администратора.
    def initialize(self, login, password):
        login = required(login, "Логин", 64)
        if not 1 <= len(password) <= 256:
            raise ValidationError("Укажите пароль администратора от 1 до 256 символов.")
        lock_name = "weather-bootstrap:" + self.settings["database"].lower()[:40]
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("SELECT GET_LOCK(%s, 5) AS acquired", (lock_name,))
            if cursor.fetchone()["acquired"] != 1:
                raise ValidationError("База уже настраивается. Повторите попытку.")
            # Именованная блокировка автоматически снимается после закрытия соединения.
            cursor.execute("SELECT COUNT(*) AS n FROM information_schema.tables "
                           "WHERE table_schema = DATABASE() AND table_name = 'users'")
            if cursor.fetchone()["n"]:
                cursor.execute("SELECT id FROM users LIMIT 1")
                if cursor.fetchone():
                    raise ValidationError("Используйте подключение к готовой базе или новую пустую базу.")
            for statement in SCHEMA:
                cursor.execute(statement)
            cursor.execute("SELECT created_by FROM weather_observations LIMIT 0")
            cursor.execute(
                "INSERT INTO users (login, role) VALUES (%s, %s)",
                (login, ADMIN),
            )
            self.add_password(cursor, password)
            db.commit()

    @staticmethod
    def add_password(cursor, password):
        # lastrowid – номер только что созданного пользователя.
        cursor.execute("INSERT INTO user_passwords VALUES (%s, %s)", (cursor.lastrowid, password))

    def login(self, login, password):
        rows = self.query("SELECT id, login, role, active, password_text FROM users "
                          "JOIN user_passwords ON user_id = id WHERE login = %s", (login.strip(),))
        user = rows[0] if rows else None
        if not user or not user["active"] or password != user["password_text"]:
            raise ValidationError("Неверный логин или пароль либо учётная запись заблокирована.")
        return user["id"], user["login"], user["role"]

    def cities(self):
        return self.query("SELECT id, name FROM cities ORDER BY name")

    def years(self):
        rows = self.query("SELECT YEAR(CURDATE()) AS y UNION "
                          "SELECT YEAR(observed_at) FROM weather_observations ORDER BY y DESC")
        return [str(row["y"]) for row in rows]

    def weather(self, city_id, month, year):
        if month == 0:
            return self.query("SELECT * FROM weather_observations WHERE city_id = %s "
                              "AND observed_at >= CURDATE() - INTERVAL 29 DAY "
                              "AND observed_at < CURDATE() + INTERVAL 1 DAY "
                              "ORDER BY observed_at, id", (city_id,))
        return self.query("SELECT * FROM weather_observations WHERE city_id = %s "
                          "AND MONTH(observed_at) = %s AND YEAR(observed_at) = %s "
                          "ORDER BY observed_at, id", (city_id, month, year))

    def users(self, actor):
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            self.require_role(cursor, actor, (ADMIN,))
            cursor.execute("SELECT id, login, role, active FROM users ORDER BY login")
            return cursor.fetchall()

    # Проверяем роль в базе даже при открытом окне программы.
    @staticmethod
    def require_role(cursor, actor, roles, lock=False):
        query = "SELECT role, active FROM users WHERE id = %s"
        cursor.execute(query + (" FOR UPDATE" if lock else ""), (actor,))
        user = cursor.fetchone()
        if not user or not user["active"] or user["role"] not in roles:
            raise ValidationError("У вашей учётной записи больше нет доступа к этой операции.")

    # Без номера записи выполняем INSERT, с номером – UPDATE.
    def save_observation(self, actor, record_id, values):
        values = observation_values(*values)
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            self.require_role(cursor, actor, (OPERATOR, ADMIN), lock=True)
            # Проверяем дату по часам сервера и числу дней в месяце.
            cursor.execute("SELECT STR_TO_DATE(%s, '%d.%m.%Y %H:%i') AS dt", (values[1],))
            dt = cursor.fetchone()["dt"]
            if not dt or dt.year < 1000 or dt.strftime(DATE_FORMAT) != values[1]:
                raise ValidationError("Введите существующую дату в формате ДД.ММ.ГГГГ ЧЧ:ММ.")
            cursor.execute("SELECT %s > NOW() AS future", (dt,))
            if cursor.fetchone()["future"]:
                raise ValidationError("Будущая дата недопустима.")
            values = (values[0], dt, *values[2:])
            if record_id is None:
                cursor.execute(
                    "INSERT INTO weather_observations "
                    "(city_id, observed_at, temperature, humidity, pressure, wind_speed, wind_direction, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (*values, actor),
                )
            else:
                cursor.execute(
                    "UPDATE weather_observations SET city_id=%s, observed_at=%s, temperature=%s, "
                    "humidity=%s, pressure=%s, wind_speed=%s, wind_direction=%s WHERE id=%s",
                    (*values, record_id),
                )
            db.commit()

    def save_city(self, actor, city_id, name):
        name = required(name, "Название города")
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            self.require_role(cursor, actor, (OPERATOR, ADMIN), lock=True)
            if city_id is None:
                cursor.execute("INSERT INTO cities (name) VALUES (%s)", (name,))
            else:
                cursor.execute("UPDATE cities SET name=%s WHERE id=%s", (name, city_id))
            db.commit()

    def delete_record(self, actor, tab, row):
        roles = (ADMIN,) if tab == "Пользователи" else (OPERATOR, ADMIN)
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            self.require_role(cursor, actor, roles, lock=True)
            if tab == "Пользователи":
                if actor == row["id"]:
                    raise ValidationError("Нельзя удалить свою учётную запись.")
                cursor.execute("DELETE FROM users WHERE id=%s AND login=%s", (row["id"], row["login"]))
            elif tab == "Города":
                cursor.execute("DELETE FROM cities WHERE id=%s AND name=%s", (row["id"], row["name"]))
            elif tab == "Погода":
                cursor.execute("DELETE FROM weather_observations WHERE id=%s AND city_id=%s AND observed_at=%s",
                               (row["id"], row["city_id"], row["observed_at"]))
            if cursor.rowcount != 1:
                raise ValidationError("Запись изменилась. Обновите список.")
            db.commit()

    def save_user(self, actor, user_id, login, password, role, active=True):
        login = required(login, "Логин", 64)
        if role not in ROLES:
            raise ValidationError("Выберите роль из списка.")
        if (user_id is None and not password) or len(password) > 256:
            raise ValidationError("Для новой учётной записи укажите пароль длиной от 1 до 256 символов.")
        with self.connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            # Берём блокировки в одном порядке, чтобы параллельные изменения не сняли обоих администраторов.
            cursor.execute("SELECT id, role, active FROM users FORCE INDEX (PRIMARY) ORDER BY id FOR UPDATE")
            users = {record["id"]: record for record in cursor.fetchall()}
            if actor not in users or not users[actor]["active"] or users[actor]["role"] != ADMIN:
                raise ValidationError("У вашей учётной записи больше нет прав администратора.")
            if user_id is None:
                cursor.execute(
                    "INSERT INTO users (login, role, active) VALUES (%s, %s, %s)",
                    (login, role, active),
                )
                self.add_password(cursor, password)
                db.commit()
                return
            target = users.get(user_id)
            if target is None:
                raise ValidationError("Учётная запись больше не существует.")
            if actor == user_id and not active:
                raise ValidationError("Нельзя заблокировать собственную учётную запись.")
            if target["role"] == ADMIN and target["active"] and (role != ADMIN or not active):
                if not any(user["id"] != user_id and user["role"] == ADMIN and user["active"] for user in users.values()):
                    raise ValidationError("В системе должен остаться хотя бы один активный администратор.")
            cursor.execute(
                "UPDATE users SET login=%s, role=%s, active=%s WHERE id=%s",
                (login, role, active, user_id),
            )
            # Пустое поле при редактировании сохраняет прежний пароль.
            if password:
                cursor.execute("UPDATE user_passwords SET password_text=%s WHERE user_id=%s",
                               (password, user_id))
            db.commit()


def database_error(exc):
    return {
        1044: "У пользователя MySQL нет доступа к этой базе.",
        1045: "MySQL отклонила вход. Проверьте имя пользователя и пароль базы.",
        1049: "База с указанным именем не найдена. Создайте её перед запуском.",
        1054: "Проверьте структуру таблиц и наличие поля created_by.",
        1062: "Запись с таким названием или логином уже существует.",
        1142: "У пользователя MySQL не хватает прав для этой операции.",
        1146: "Таблицы приложения не найдены. Выполните начальную настройку базы.",
        1451: "У города есть наблюдения. Удалить его вместе с историей нельзя.",
        1452: "Проверьте город, направление ветра и учётную запись автора.",
        2002: "MySQL недоступна. Проверьте сервер и порт.",
        2003: "MySQL недоступна. Проверьте сервер и порт.",
        2005: "Имя сервера MySQL не найдено.",
        2006: "Соединение с MySQL прервалось. Повторите запрос.",
        2013: "Соединение с MySQL прервалось. Повторите запрос.",
    }.get(exc.errno, f"Ошибка MySQL ({exc.errno}). Проверьте подключение и права пользователя базы.")


# Таблицы создаются после тех справочников, на которые они ссылаются.
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS user_roles (
        role_name VARCHAR(32) PRIMARY KEY,
        description VARCHAR(120) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS wind_directions (
        code VARCHAR(16) PRIMARY KEY,
        full_name VARCHAR(40) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """INSERT IGNORE INTO user_roles (role_name, description) VALUES
        ('Пользователь', 'Просмотр погоды'),
        ('Оператор', 'Ведение городов и наблюдений'),
        ('Администратор', 'Полный доступ и управление пользователями')""",
    """INSERT IGNORE INTO wind_directions (code, full_name) VALUES
        ('С', 'Северный'), ('СВ', 'Северо-восточный'),
        ('В', 'Восточный'), ('ЮВ', 'Юго-восточный'),
        ('Ю', 'Южный'), ('ЮЗ', 'Юго-западный'),
        ('З', 'Западный'), ('СЗ', 'Северо-западный'),
        ('Штиль', 'Штиль')""",
    """CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        login VARCHAR(64) NOT NULL UNIQUE,
        role VARCHAR(32) NOT NULL,
        active BOOLEAN NOT NULL DEFAULT TRUE,
        FOREIGN KEY (role) REFERENCES user_roles(role_name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS user_passwords (
        user_id INT PRIMARY KEY,
        password_text VARCHAR(256) NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS cities (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(100) NOT NULL UNIQUE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS weather_observations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        city_id INT NOT NULL,
        created_by INT NULL DEFAULT NULL,
        observed_at DATETIME NOT NULL,
        temperature DECIMAL(5,2) NOT NULL CHECK (temperature BETWEEN -100 AND 70),
        humidity DECIMAL(5,2) NOT NULL CHECK (humidity BETWEEN 0 AND 100),
        pressure DECIMAL(6,2) NOT NULL CHECK (pressure BETWEEN 1 AND 1000),
        wind_speed DECIMAL(5,2) NOT NULL CHECK (wind_speed BETWEEN 0 AND 150),
        wind_direction VARCHAR(16) NOT NULL,
        INDEX city_time (city_id, observed_at),
        FOREIGN KEY (city_id) REFERENCES cities(id),
        CONSTRAINT fk_obs_creator FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (wind_direction) REFERENCES wind_directions(code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
)
