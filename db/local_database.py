# db/local_database.py

import sqlite3
import numpy as np
from datetime import datetime

class LocalDatabase:
    """
    Controlador para todas las operaciones de la base de datos local SQLite.
    """

    def __init__(self, db_file="data/sioma_local.db"):
        self.db_file = db_file
        self.conn = self._create_connection()
        self.setup_database()

    def _create_connection(self):
        try:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error as e:
            print(f"Error al conectar con la base de datos: {e}")
            return None

    def setup_database(self):
        """
        Crea o verifica todas las tablas necesarias, incluyendo la nueva tabla de sesión.
        """
        # MODIFICADO: Añadimos is_synced a la tabla de trabajadores
        sql_create_workers_table = """
            CREATE TABLE IF NOT EXISTS workers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cedula TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                embedding BLOB NOT NULL,
                is_synced INTEGER NOT NULL DEFAULT 0
            );
        """
        sql_create_attendance_table = """
            CREATE TABLE IF NOT EXISTS attendance_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                worker_id INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                is_synced INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (worker_id) REFERENCES workers (id) ON DELETE CASCADE
            );
        """
        # NUEVO: Tabla para guardar la información de la sesión del operario
        sql_create_session_table = """
            CREATE TABLE IF NOT EXISTS session_info (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql_create_workers_table)
            cursor.execute(sql_create_attendance_table)
            cursor.execute(sql_create_session_table) # <-- Ejecutamos la creación de la nueva tabla
            self.conn.commit()
            print("Base de datos y tablas (incluyendo sesión) verificadas/creadas con éxito.")
        except sqlite3.Error as e:
            print(f"Error al crear las tablas: {e}")

    # --- NUEVOS MÉTODOS DE SESIÓN ---

    def save_session_info(self, operario_id, sede_id):
        """Guarda los datos de la sesión en la tabla session_info."""
        cursor = self.conn.cursor()
        # Usamos REPLACE para insertar o actualizar si la clave ya existe
        cursor.execute("REPLACE INTO session_info (key, value) VALUES ('operario_id', ?)", (str(operario_id),))
        cursor.execute("REPLACE INTO session_info (key, value) VALUES ('sede_id', ?)", (str(sede_id),))
        self.conn.commit()
        print(f"Sesión guardada para la sede_id: {sede_id}")

    def get_session_info(self):
        """Recupera los datos de la sesión de la tabla session_info."""
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT key, value FROM session_info")
            # Convierte la lista de tuplas en un diccionario fácil de usar
            data = {row['key']: row['value'] for row in cursor.fetchall()}
            return data
        except sqlite3.Error:
            return {} # Devuelve un diccionario vacío si la tabla no existe o hay un error


    # --- MÉTODOS DE TRABAJADORES ---
    
    def add_worker(self, cedula, full_name, embedding_vector, is_synced=0):
        """Añade un nuevo trabajador a la base de datos."""
        sql = "INSERT INTO workers (cedula, full_name, embedding, is_synced) VALUES (?, ?, ?, ?)"
        try:
            embedding_bytes = embedding_vector.tobytes()
            cursor = self.conn.cursor()
            cursor.execute(sql, (cedula, full_name, embedding_bytes, is_synced))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            print(f"Error: La cédula '{cedula}' ya existe en la base de datos.")
            return None
        except sqlite3.Error as e:
            print(f"Error al añadir trabajador: {e}")
            return None
            
    def clear_all_workers(self):
        """Borra todos los registros de la tabla de trabajadores. Crucial para la sincronización."""
        try:
            cursor = self.conn.cursor()
            cursor.execute("DELETE FROM workers")
            self.conn.commit()
            print("Tabla de trabajadores locales limpiada para la actualización.")
        except sqlite3.Error as e:
            print(f"Error al limpiar la tabla de trabajadores: {e}")

    def get_unsynced_workers(self):
        """Obtiene todos los trabajadores que no han sido sincronizados (is_synced = 0)."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, cedula, full_name, embedding FROM workers WHERE is_synced = 0")
        workers = []
        for row in cursor.fetchall():
            workers.append(dict(row))
        return workers
    
    def mark_worker_as_synced(self, worker_id):
        """Marca a un trabajador específico como sincronizado."""
        try:
            cursor = self.conn.cursor()
            cursor.execute("UPDATE workers SET is_synced = 1 WHERE id = ?", (worker_id,))
            self.conn.commit()
            return cursor.rowcount > 0
        except sqlite3.Error as e:
            print(f"Error al marcar trabajador {worker_id} como sincronizado: {e}")
            return False


    def get_all_workers_with_embeddings(self):
        """Recupera todos los trabajadores y sus embeddings."""
        sql = "SELECT id, cedula, embedding FROM workers"
        cursor = self.conn.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        
        workers_data = []
        for row in rows:
            embedding_vector = np.frombuffer(row['embedding'], dtype=np.float32)
            workers_data.append({
                "id": row['id'],
                "cedula": row['cedula'],
                "embedding": embedding_vector
            })
        return workers_data

    # --- MÉTODOS DE ASISTENCIA ---

    def add_attendance_record(self, worker_id, event_type):
        """Añade un nuevo registro de asistencia."""
        sql = "INSERT INTO attendance_records (worker_id, timestamp, event_type) VALUES (?, ?, ?)"
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql, (worker_id, timestamp, event_type))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.Error as e:
            print(f"Error al añadir registro de asistencia: {e}")
            return None

    def get_unsynced_records(self):
        """Obtiene todos los registros de asistencia que no han sido sincronizados."""
        sql = """
            SELECT
                ar.id, w.cedula, ar.timestamp, ar.event_type
            FROM attendance_records ar
            JOIN workers w ON ar.worker_id = w.id
            WHERE ar.is_synced = 0
        """
        cursor = self.conn.cursor()
        cursor.execute(sql)
        records = [dict(row) for row in cursor.fetchall()]
        return records

    def mark_records_as_synced(self, record_ids):
        """Marca una lista de registros de asistencia como sincronizados."""
        if not record_ids: return
        placeholders = ', '.join('?' for _ in record_ids)
        sql = f"UPDATE attendance_records SET is_synced = 1 WHERE id IN ({placeholders})"
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql, record_ids)
            self.conn.commit()
            print(f"{cursor.rowcount} registros de asistencia marcados como sincronizados.")
        except sqlite3.Error as e:
            print(f"Error al marcar registros como sincronizados: {e}")

    def close_connection(self):
        """Cierra la conexión a la base de datos."""
        if self.conn:
            self.conn.close()