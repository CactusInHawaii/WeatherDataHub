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
