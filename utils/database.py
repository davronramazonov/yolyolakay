import sqlite3
import os
from datetime import datetime

class Database:
    def __init__(self, db_file="data/taxi_bot.db"):
        db_dir = os.path.dirname(db_file)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir)
        self.conn = sqlite3.connect(db_file)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS ads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                type TEXT,
                from_loc TEXT,
                to_loc TEXT,
                date TEXT,
                time TEXT,
                phone TEXT,
                comment TEXT,
                status INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                joined_at DATE DEFAULT CURRENT_DATE
            )
        """)
        self.conn.commit()

    def add_user(self, user_id):
        self.cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        self.conn.commit()

    def add_ad(self, user_id, ad_type, from_loc, to_loc, date, time, phone, comment):
        self.cursor.execute(
            "INSERT INTO ads (user_id, type, from_loc, to_loc, date, time, phone, comment) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, ad_type, from_loc.strip().lower(), to_loc.strip().lower(), date, time, phone, comment)
        )
        self.conn.commit()

    def get_matches(self, my_type, from_loc, to_loc, date, time_str):
        search_type = 'driver' if my_type == 'passenger' else 'passenger'
        f_prefix = from_loc.strip().lower()[:3] + "%"
        t_prefix = to_loc.strip().lower()[:3] + "%"
        
        def to_minutes(t):
            try:
                h, m = map(int, t.split(':'))
                return h * 60 + m
            except: return -1000

        target_mins = to_minutes(time_str)

        self.cursor.execute("""
            SELECT * FROM ads 
            WHERE type = ? AND from_loc LIKE ? AND to_loc LIKE ? 
            AND date = ? AND status = 1 
            ORDER BY created_at DESC
        """, (search_type, f_prefix, t_prefix, date))
        
        candidates = self.cursor.fetchall()
        matches = []
        for ad in candidates:
            if abs(to_minutes(ad[6]) - target_mins) <= 45:
                matches.append(ad)
        return matches

    def cleanup_old_ads(self):
        """Vaqti o'tgan e'lonlarni statusini 0 qilish"""
        now = datetime.now()
        current_date = now.strftime("%Y-%m-%d")
        current_time = now.strftime("%H:%M")
        
        self.cursor.execute("""
            UPDATE ads SET status = 0 
            WHERE status = 1 AND (date < ? OR (date = ? AND time < ?))
        """, (current_date, current_date, current_time))
        self.conn.commit()

    # --- ESKI STATISTIKA (Xatolik bermasligi uchun saqlab qolindi) ---
    def get_daily_stats(self):
        self.cursor.execute("SELECT COUNT(*) FROM users")
        total = self.cursor.fetchone()[0]
        self.cursor.execute("SELECT COUNT(*) FROM ads WHERE type='driver' AND status=1")
        dr = self.cursor.fetchone()[0]
        self.cursor.execute("SELECT COUNT(*) FROM ads WHERE type='passenger' AND status=1")
        ps = self.cursor.fetchone()[0]
        return total, dr, ps

    # --- YANGI PROFESSIONAL STATISTIKA ---
    def get_detailed_stats(self):
        # 1. Jami foydalanuvchilar
        self.cursor.execute("SELECT COUNT(*) FROM users")
        total_users = self.cursor.fetchone()[0]

        # 2. Jami e'lonlar (hamma vaqtdagi)
        self.cursor.execute("SELECT COUNT(*) FROM ads")
        total_ads = self.cursor.fetchone()[0]

        # 3. Hozirgi faol e'lonlar
        self.cursor.execute("SELECT COUNT(*) FROM ads WHERE status = 1")
        active_ads = self.cursor.fetchone()[0]

        # 4. Yakunlangan (o'chirilgan yoki vaqti o'tgan) e'lonlar
        self.cursor.execute("SELECT COUNT(*) FROM ads WHERE status = 0")
        finished_ads = self.cursor.fetchone()[0]

        # 5. Bugun qo'shilgan yangi e'lonlar
        today = datetime.now().strftime("%Y-%m-%d")
        self.cursor.execute("SELECT COUNT(*) FROM ads WHERE date = ?", (today,))
        today_ads = self.cursor.fetchone()[0]

        return total_users, total_ads, active_ads, finished_ads, today_ads

    def get_all_users(self):
        self.cursor.execute("SELECT user_id FROM users")
        return [row[0] for row in self.cursor.fetchall()]

    def get_my_ads(self, user_id):
        self.cursor.execute("SELECT * FROM ads WHERE user_id = ? AND status = 1", (user_id,))
        return self.cursor.fetchall()

    def delete_ad(self, ad_id):
        self.cursor.execute("UPDATE ads SET status = 0 WHERE id = ?", (ad_id,))
        self.conn.commit()