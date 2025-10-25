# sync_manager.py

import requests
import base64
import numpy as np
from db.local_database import LocalDatabase

# ==============================================================================
# --- CONFIGURACIÓN PRINCIPAL ---
#
# URL de la API desplegada en Render.
#
API_BASE_URL = "https://servidor-api-sioma.onrender.com"
# ==============================================================================

class SyncManager:
    """
    Controlador que gestiona TODA la comunicación entre el APK y la API en Render.
    Esta versión está diseñada para ser llamada por eventos (ej. cambio de red,
    guardado de datos) en lugar de ejecutarse en un ciclo de tiempo fijo.
    """

    def __init__(self, db_local: LocalDatabase):
        self.db_local = db_local
        # Esta variable es un "cerrojo" para evitar que se inicien dos
        # procesos de sincronización al mismo tiempo.
        self.is_syncing = False
        print(f"SyncManager inicializado. Apuntando a la API en: {API_BASE_URL}")

    def _hay_conexion(self, timeout=5):
        """
        Verifica si el dispositivo tiene conexión a Internet.
        Es una última comprobación antes de intentar enviar datos.
        """
        try:
            # Hacemos una petición ligera para confirmar la conectividad.
            requests.get("http://www.google.com", timeout=timeout)
            return True
        except requests.RequestException:
            return False

    def ejecutar_sincronizacion_completa(self):
        """
        Realiza el proceso completo de subir todos los datos locales pendientes.
        Esta es la función principal que será llamada por la app cuando sea necesario.
        """
        if self.is_syncing:
            print("Sincronización ya en progreso. Omitiendo nueva solicitud.")
            return

        # Una última comprobación de red antes de empezar.
        if not self._hay_conexion():
            print("Sincronización omitida (sin internet).")
            return

        self.is_syncing = True
        print("--- INICIANDO CICLO DE SINCRONIZACIÓN COMPLETA ---")
        try:
            # --- TAREAS DE SUBIDA ---
            # Sube nuevos trabajadores creados localmente.
            self.sincronizar_nuevos_trabajadores()

            # Sube nuevos registros de asistencia creados localmente.
            self.sincronizar_registros_asistencia()

        except Exception as e:
            print(f"ERROR: Ocurrió un error inesperado durante la sincronización: {e}")
        finally:
            # Es CRUCIAL liberar el cerrojo, incluso si hubo un error.
            self.is_syncing = False
            print("--- FIN DEL CICLO DE SINCRONIZACIÓN ---")

    def iniciar_sesion(self, usuario, password):
        """
        Contacta a la API para validar al operario. Si tiene éxito, guarda
        la información de la sesión en la base de datos local.
        """
        if not self._hay_conexion():
            print("Error de Login: No hay conexión a internet.")
            return None

        try:
            url = f"{API_BASE_URL}/login"
            payload = {"usuario": usuario, "password": password}
            response = requests.post(url, json=payload, timeout=20)

            if response.status_code == 200:
                operario_data = response.json()
                print(f"Login exitoso para {operario_data['nombre']}. Sede: {operario_data['sede_id']}")
                self.db_local.save_session_info(
                    operario_id=operario_data['id'],
                    sede_id=operario_data['sede_id']
                )
                return operario_data
            else:
                print(f"Fallo el login. Servidor respondió: {response.status_code} - {response.text}")
                return None

        except requests.RequestException as e:
            print(f"Error de red durante el login: {e}")
            return None

    def descargar_y_actualizar_trabajadores(self):
        """
        Descarga la lista de trabajadores de la API y reconstruye la base de datos local.
        Se usa principalmente después del login para tener los datos más recientes.
        """
        session = self.db_local.get_session_info()
        sede_id = session.get('sede_id')
        if not sede_id:
            print("No se puede descargar trabajadores, no hay sesión activa.")
            return False

        if not self._hay_conexion():
            print("No se puede descargar trabajadores, no hay internet.")
            return False

        try:
            url = f"{API_BASE_URL}/sede/{sede_id}/trabajadores"
            print(f"Descargando trabajadores desde {url}...")
            response = requests.get(url, timeout=45)

            if response.status_code == 200:
                trabajadores_servidor = response.json()
                print(f"Se descargaron {len(trabajadores_servidor)} perfiles.")
                self.db_local.clear_all_workers()  # Borramos los datos viejos
                for trab in trabajadores_servidor:
                    if trab.get('embedding_b64'):
                        embedding_bytes = base64.b64decode(trab['embedding_b64'])
                        embedding_vector = np.frombuffer(embedding_bytes, dtype=np.float32)
                        self.db_local.add_worker(
                            cedula=trab['cedula'],
                            full_name=trab['nombre_completo'],
                            embedding_vector=embedding_vector,
                            is_synced=1  # Ya está en el servidor
                        )
                print("Base de datos local de trabajadores actualizada.")
                return True
            else:
                print(f"Error al descargar trabajadores. Servidor respondió: {response.status_code}")
                return False

        except requests.RequestException as e:
            print(f"Error de red al descargar trabajadores: {e}")
            return False

    def sincronizar_nuevos_trabajadores(self):
        """Busca trabajadores no sincronizados en la DB local y los sube a la API."""
        trabajadores_pendientes = self.db_local.get_unsynced_workers()
        if not trabajadores_pendientes:
            return  # No hay nada que hacer

        session = self.db_local.get_session_info()
        sede_id = session.get('sede_id')
        if not sede_id:
            print("No se pueden sincronizar nuevos trabajadores, no hay sesión activa.")
            return

        print(f"Enviando {len(trabajadores_pendientes)} nuevos trabajadores a la API...")
        for worker in trabajadores_pendientes:
            try:
                embedding_bytes = np.frombuffer(worker['embedding'], dtype=np.float32).tobytes()
                embedding_b64 = base64.b64encode(embedding_bytes).decode('utf-8')
                payload = {
                    "cedula": worker['cedula'],
                    "nombre_completo": worker['full_name'],
                    "sede_id": int(sede_id),
                    "embedding_b64": embedding_b64
                }
                url = f"{API_BASE_URL}/trabajador/sincronizar"
                response = requests.post(url, json=payload, timeout=30)
                if response.status_code == 201:  # 201 Created
                    print(f"Trabajador {worker['cedula']} sincronizado con éxito.")
                    self.db_local.mark_worker_as_synced(worker['id'])
                elif response.status_code == 409:  # Conflicto (cédula ya existe)
                    print(f"Trabajador {worker['cedula']} ya existía en el servidor. Marcando como sincronizado.")
                    self.db_local.mark_worker_as_synced(worker['id'])
                else:
                    print(f"Error al sincronizar trabajador {worker['cedula']}. Servidor: {response.status_code} - {response.text}")
            except requests.RequestException as e:
                print(f"Error de red al sincronizar trabajador {worker['cedula']}: {e}")
                break  # Si falla la red, detenemos el intento para no sobrecargar
            except Exception as e:
                print(f"Error inesperado al procesar trabajador {worker['cedula']}: {e}")

    def sincronizar_registros_asistencia(self):
        """Sube los registros de entrada/salida pendientes a la API."""
        registros_pendientes = self.db_local.get_unsynced_records()
        if not registros_pendientes:
            return  # No hay nada que hacer

        print(f"Enviando {len(registros_pendientes)} registros de asistencia a la API...")
        payload = [{"cedula": r["cedula"], "timestamp": r["timestamp"], "tipo_evento": r["event_type"]} for r in registros_pendientes]
        try:
            url = f"{API_BASE_URL}/asistencia/sincronizar"
            response = requests.post(url, json=payload, timeout=30)
            if response.status_code == 200:
                resumen = response.json().get('resumen', {})
                if resumen.get("guardados_exitosamente", 0) > 0:
                    ids_para_marcar = [r['id'] for r in registros_pendientes]
                    self.db_local.mark_records_as_synced(ids_para_marcar)
                    print("Registros de asistencia sincronizados con éxito.")
            else:
                print(f"Error al sincronizar asistencia. Servidor: {response.status_code} - {response.text}")
        except requests.RequestException as e:
            print(f"Error de red al sincronizar asistencia: {e}")