import atexit
import hashlib
import hmac
import os
import sqlite3
from datetime import datetime


def hash_password(password: str) -> str:
    """Хэширование пароля с солью через hashlib (PBKDF2-SHA256)."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Проверка пароля против сохраненного хэша."""
    if "$" not in stored_hash:
        return False
    salt, hex_hash = stored_hash.split("$", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(dk.hex(), hex_hash)


class Database:
    def __init__(self, db_name: str = "terra.db"):
        self.db_name = db_name
        self.conn = sqlite3.connect(self.db_name, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.cur = self.conn.cursor()
        atexit.register(self.close)
        self.create_tables()
        self.seed_dishes()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def create_tables(self):
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                avatar TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS dishes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                category_name TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price INTEGER NOT NULL,
                is_featured INTEGER DEFAULT 0
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS cart (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                dish_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                UNIQUE(user_id, dish_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (dish_id) REFERENCES dishes(id) ON DELETE CASCADE
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                dish_id INTEGER NOT NULL,
                UNIQUE(user_id, dish_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (dish_id) REFERENCES dishes(id) ON DELETE CASCADE
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                guest_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                booking_time TEXT NOT NULL,
                guests INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        """)
        self.conn.commit()

    def seed_dishes(self):
        count = self.cur.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        if count > 0:
            return
        initial_dishes = [
            (1, "Тіскебасарлар", "Теңіз тарақшасы, кольраби, бузина", "нәзік теңіз тарақшасы · ақ шарап соусы · асқөк майы", 8500, 1),
            (1, "Тіскебасарлар", "Сиыр еті тартары, сморчок", "сиырдың жұмсақ еті · сморчок кремі · қара бидай наны", 6800, 0),
            (1, "Тіскебасарлар", "Пісірілген қызылша, ешкі ірімшігі", "жас қызылша · фермерлік ірімшік · қара қарақат", 4900, 0),
            (2, "Негізгі тағамдар", "Үйрек төсі, шие, қызылша", "фермерлік үйрек · ысталған қызылша · жу соусы", 10500, 1),
            (2, "Негізгі тағамдар", "Палтус, жасыл бұршақ, жалбыз", "Мурманск палтусы · жас бұршақ · жалбыз майы", 9800, 1),
            (2, "Негізгі тағамдар", "Қозы еті, баялды, жабайы сарымсақ", "қозы қабырғасы · пісірілген баялды · жабайы сарымсақ соусы", 12500, 0),
            (3, "Десерттер", "Рауғаш, құлпынай, бузина", "рауғаш сорбеті · балғын құлпынай · дипломат кремі", 4500, 1),
            (3, "Десерттер", "Бал, қарақұмық, шырғанақ", "бал муссы · қарақұмық пралинесі · шырғанақ сорбеті", 4200, 0),
        ]
        self.cur.executemany(
            "INSERT INTO dishes (category_id, category_name, name, description, price, is_featured) VALUES (?, ?, ?, ?, ?, ?)",
            initial_dishes,
        )
        self.conn.commit()

    # ---------- Блюда и поиск ----------
    def get_all_dishes(self):
        rows = self.cur.execute("SELECT * FROM dishes ORDER BY category_id, id").fetchall()
        return [dict(r) for r in rows]

    def get_featured_dishes(self):
        rows = self.cur.execute("SELECT * FROM dishes WHERE is_featured = 1 ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def get_dish_by_id(self, dish_id: int):
        row = self.cur.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
        return dict(row) if row else None

    def search_dishes(self, query: str = "", category_id: int | None = None, max_price: int | None = None):
        sql = "SELECT * FROM dishes WHERE 1=1"
        params = []
        if query:
            like = f"%{query.strip()}%"
            sql += " AND (LOWER(name) LIKE LOWER(?) OR LOWER(description) LIKE LOWER(?) OR LOWER(category_name) LIKE LOWER(?))"
            params.extend([like, like, like])
        if category_id:
            sql += " AND category_id = ?"
            params.append(category_id)
        if max_price is not None:
            sql += " AND price <= ?"
            params.append(max_price)
        sql += " ORDER BY category_id, price"
        rows = self.cur.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    # ---------- Пользователи ----------
    def insert_user(self, username: str, email: str, password: str) -> bool:
        try:
            created_at = datetime.now().strftime("%d.%m.%Y %H:%M")
            self.cur.execute(
                "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (username.strip(), email.strip().lower(), hash_password(password), created_at),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def get_user_by_email(self, email: str):
        row = self.cur.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int):
        row = self.cur.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def authenticate_user(self, email: str, password: str):
        user = self.get_user_by_email(email)
        if user and verify_password(password, user["password_hash"]):
            return user
        return None

    def update_user_profile(self, user_id: int, username: str, email: str) -> bool:
        try:
            self.cur.execute(
                "UPDATE users SET username = ?, email = ? WHERE id = ?",
                (username.strip(), email.strip().lower(), user_id),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def update_user_avatar(self, user_id: int, avatar_path: str):
        self.cur.execute("UPDATE users SET avatar = ? WHERE id = ?", (avatar_path, user_id))
        self.conn.commit()

    # ---------- Корзина (Лаб 14-15) ----------
    def add_to_cart(self, user_id: int, dish_id: int):
        existing = self.cur.execute(
            "SELECT id, quantity FROM cart WHERE user_id = ? AND dish_id = ?",
            (user_id, dish_id),
        ).fetchone()
        if existing:
            self.cur.execute(
                "UPDATE cart SET quantity = quantity + 1 WHERE id = ?",
                (existing["id"],),
            )
        else:
            self.cur.execute(
                "INSERT INTO cart (user_id, dish_id, quantity) VALUES (?, ?, 1)",
                (user_id, dish_id),
            )
        self.conn.commit()

    def decrease_cart_item(self, user_id: int, dish_id: int):
        existing = self.cur.execute(
            "SELECT id, quantity FROM cart WHERE user_id = ? AND dish_id = ?",
            (user_id, dish_id),
        ).fetchone()
        if not existing:
            return
        if existing["quantity"] <= 1:
            self.cur.execute("DELETE FROM cart WHERE id = ?", (existing["id"],))
        else:
            self.cur.execute("UPDATE cart SET quantity = quantity - 1 WHERE id = ?", (existing["id"],))
        self.conn.commit()

    def remove_from_cart(self, user_id: int, dish_id: int):
        self.cur.execute("DELETE FROM cart WHERE user_id = ? AND dish_id = ?", (user_id, dish_id))
        self.conn.commit()

    def clear_cart(self, user_id: int):
        self.cur.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
        self.conn.commit()

    def get_cart_items(self, user_id: int):
        rows = self.cur.execute("""
            SELECT d.id, d.name, d.description, d.price, d.category_name, c.quantity, (d.price * c.quantity) AS subtotal
            FROM cart c
            JOIN dishes d ON c.dish_id = d.id
            WHERE c.user_id = ?
            ORDER BY c.id DESC
        """, (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_cart_count(self, user_id: int) -> int:
        row = self.cur.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS total FROM cart WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["total"]) if row else 0

    # ---------- Избранное ----------
    def toggle_favorite(self, user_id: int, dish_id: int):
        existing = self.cur.execute(
            "SELECT id FROM favorites WHERE user_id = ? AND dish_id = ?",
            (user_id, dish_id),
        ).fetchone()
        if existing:
            self.cur.execute("DELETE FROM favorites WHERE id = ?", (existing["id"],))
        else:
            self.cur.execute("INSERT INTO favorites (user_id, dish_id) VALUES (?, ?)", (user_id, dish_id))
        self.conn.commit()

    def get_favorite_ids(self, user_id: int) -> set[int]:
        rows = self.cur.execute("SELECT dish_id FROM favorites WHERE user_id = ?", (user_id,)).fetchall()
        return {r["dish_id"] for r in rows}

    def get_favorite_dishes(self, user_id: int):
        rows = self.cur.execute("""
            SELECT d.*
            FROM favorites f
            JOIN dishes d ON f.dish_id = d.id
            WHERE f.user_id = ?
            ORDER BY f.id DESC
        """, (user_id,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- Бронирования ----------
    def add_booking(self, user_id: int | None, guest_name: str, phone: str, booking_date: str, booking_time: str, guests: int):
        created_at = datetime.now().strftime("%d.%m.%Y %H:%M")
        self.cur.execute(
            """INSERT INTO bookings (user_id, guest_name, phone, booking_date, booking_time, guests, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, guest_name.strip(), phone.strip(), booking_date, booking_time, guests, created_at),
        )
        self.conn.commit()

    def get_user_bookings(self, user_id: int):
        rows = self.cur.execute(
            "SELECT * FROM bookings WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_booking(self, user_id: int, booking_id: int):
        self.cur.execute("DELETE FROM bookings WHERE id = ? AND user_id = ?", (booking_id, user_id))
        self.conn.commit()
