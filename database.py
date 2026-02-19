import sqlite3
from datetime import datetime, timedelta
import time

def init_db():
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    # таблица голосовых сообщений
    c.execute('''CREATE TABLE IF NOT EXISTS voices
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  file_id TEXT NOT NULL,
                  user_id INTEGER NOT NULL,
                  duration INTEGER NOT NULL,
                  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    # таблица прослушиваний
    c.execute('''CREATE TABLE IF NOT EXISTS listens
                 (user_id INTEGER NOT NULL,
                  voice_id INTEGER NOT NULL,
                  FOREIGN KEY(voice_id) REFERENCES voices(id),
                  PRIMARY KEY (user_id, voice_id))''')
    # таблица для отслеживания отправленных сообщений
    c.execute('''CREATE TABLE IF NOT EXISTS sent_messages
                 (message_id INTEGER PRIMARY KEY,
                  voice_id INTEGER NOT NULL,
                  user_id INTEGER NOT NULL,
                  FOREIGN KEY(voice_id) REFERENCES voices(id))''')
    conn.commit()
    conn.close()

def add_voice(file_id, user_id, duration):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    
    # проверяем количество записей
    c.execute("SELECT COUNT(*) FROM voices")
    count = c.fetchone()[0]
    
    # если достигнут лимит в 50 записей, удаляем самую старую
    if count >= 50:
        c.execute("SELECT id, user_id FROM voices ORDER BY timestamp ASC LIMIT 1")
        oldest = c.fetchone()
        if oldest:
            oldest_id, oldest_user_id = oldest
            # удаляем связанные записи из listens и sent_messages
            c.execute("DELETE FROM listens WHERE voice_id = ?", (oldest_id,))
            c.execute("DELETE FROM sent_messages WHERE voice_id = ?", (oldest_id,))
            # удаляем само голосовое
            c.execute("DELETE FROM voices WHERE id = ?", (oldest_id,))
    
    # добавляем новое голосовое
    c.execute("INSERT INTO voices (file_id, user_id, duration) VALUES (?, ?, ?)", 
              (file_id, user_id, duration))
    voice_id = c.lastrowid
    conn.commit()
    conn.close()
    return voice_id

def get_random_unheard_voice(user_id):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    # выбираем одно случайное голосовое, которое пользователь ещё не слушал 
    # и которое не принадлежит самому пользователю
    c.execute('''SELECT id, file_id FROM voices 
                 WHERE id NOT IN (SELECT voice_id FROM listens WHERE user_id = ?)
                 AND user_id != ?
                 ORDER BY RANDOM() LIMIT 1''', (user_id, user_id))
    row = c.fetchone()
    conn.close()
    return row  # (voice_id, file_id) или None

def mark_as_listened(user_id, voice_id):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    try:
        c.execute("INSERT INTO listens (user_id, voice_id) VALUES (?, ?)", (user_id, voice_id))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()

def add_sent_message(message_id, voice_id, user_id):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    c.execute("INSERT INTO sent_messages (message_id, voice_id, user_id) VALUES (?, ?, ?)",
              (message_id, voice_id, user_id))
    conn.commit()
    conn.close()

def get_voice_by_sent_message(message_id):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    c.execute('''SELECT voice_id, user_id FROM sent_messages WHERE message_id = ?''', (message_id,))
    row = c.fetchone()
    conn.close()
    return row

def get_voice_author(voice_id):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    c.execute("SELECT user_id FROM voices WHERE id = ?", (voice_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def get_total_voices():
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM voices")
    count = c.fetchone()[0]
    conn.close()
    return count
    
def is_voice_duplicate(file_id, user_id=None):
    conn = sqlite3.connect('voices.db')
    c = conn.cursor()
    
    if user_id is not None:
        c.execute("SELECT COUNT(*) FROM voices WHERE file_id = ? AND user_id = ?", 
                  (file_id, user_id))
    else:
        c.execute("SELECT COUNT(*) FROM voices WHERE file_id = ?", (file_id,))
    
    count = c.fetchone()[0]
    conn.close()
    return count > 0