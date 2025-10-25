# main.py

import os
import sys
from kivy.app import App
from kivy.lang import Builder
from kivy.uix.screenmanager import ScreenManager
from kivy.clock import Clock
from kivy.utils import platform

# --- LÓGICA DE IMPORTACIÓN DE PLYER ---
# Intentamos importar plyer. Si falla (porque estamos en un PC de escritorio),
# creamos una clase 'dummy' para que la aplicación no se bloquee durante el desarrollo.
try:
    from plyer import netstatus
except ImportError:
    print("Advertencia: No se pudo importar 'plyer'. La detección de red estará desactivada (normal en escritorio).")
    # La clase 'dummy' asegura que las llamadas a 'netstatus' no fallen.
    class DummyNetStatus:
        def bind(self, **kwargs):
            # En escritorio, no hacemos nada cuando se intenta vincular un evento.
            pass
        @property
        def is_connected(self):
            # En escritorio, siempre asumimos que hay conexión.
            return True
    netstatus = DummyNetStatus()

# Importamos nuestras clases de lógica de negocio (Modelo)
from db.local_database import LocalDatabase
from sync_manager import SyncManager
from ui.screens import LoginScreen, HomeScreen, EnrollmentScreen

Builder.load_file('sioma.kv')

class SiomaApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(LoginScreen(name='login'))
        sm.add_widget(HomeScreen(name='home'))
        sm.add_widget(EnrollmentScreen(name='enrollment'))
        return sm

    def on_start(self):
        print("Iniciando aplicación SIOMA...")

        for folder in ['data', 'assets', 'temp']:
            if not os.path.exists(folder):
                os.makedirs(folder)

        self.db_manager = LocalDatabase()
        self.sync_manager = SyncManager(self.db_manager)
        self.face_recognizer = None

        # --- VINCULACIÓN AL EVENTO DE RED ---
        # Nos suscribimos a los cambios de red del sistema operativo.
        # Esto es mucho más eficiente que comprobar la red cada X segundos.
        if platform in ('android', 'ios'):
            netstatus.bind(on_change=self.on_network_change)
            print("Vinculado al detector de cambios de red de plyer.")
        else:
            print("Plataforma de escritorio detectada, se asume conexión constante.")

        session = self.db_manager.get_session_info()
        if session.get('sede_id'):
            self.root.current = 'home'
        else:
            self.root.current = 'login'

    def on_network_change(self, *args, **kwargs):
        """
        Esta función es llamada AUTOMÁTICAMENTE por el sistema operativo (vía plyer)
        cada vez que el estado de la red cambia.
        """
        is_connected = netstatus.is_connected
        print(f"EVENTO DE RED: Estado de conexión cambiado a: {is_connected}")

        # Si nos acabamos de conectar Y hay datos pendientes, iniciamos la sincronización.
        if is_connected and self.db_manager.has_unsynced_data():
            print("Conexión detectada y hay datos pendientes. Iniciando sincronización automática.")
            self.attempt_immediate_sync()

    def attempt_immediate_sync(self):
        """
        Inicia un intento de sincronización. Se llama justo después de crear nuevos datos
        o cuando se recupera la conexión a la red.
        No bloquea la interfaz de usuario.
        """
        print("Intento de sincronización solicitado.")
        # Usamos Clock.schedule_once para ejecutar la sincronización en el siguiente frame,
        # asegurando que la UI permanezca fluida.
        Clock.schedule_once(lambda dt: self.sync_manager.ejecutar_sincronizacion_completa())

    def get_face_recognizer(self):
        """
        Carga el módulo FaceRecognizer la primera vez que se necesita ("Lazy Importing").
        """
        if self.face_recognizer is None:
            from face_recognizer import FaceRecognizer
            print("Importando y cargando FaceRecognizer por primera vez...")
            self.face_recognizer = FaceRecognizer()
            print("FaceRecognizer listo.")
        return self.face_recognizer

    def intentar_login(self, usuario, password):
        print(f"Intentando login para el usuario: {usuario}...")
        Clock.schedule_once(lambda dt: self._procesar_login(usuario, password))

    def _procesar_login(self, usuario, password):
        operario_data = self.sync_manager.iniciar_sesion(usuario, password)
        login_screen = self.root.get_screen('login')

        if operario_data:
            login_screen.ids.status_label.text = "Login exitoso. Descargando datos..."
            if self.sync_manager.descargar_y_actualizar_trabajadores():
                print("Datos descargados. Yendo a la pantalla principal.")
                self.root.current = 'home'
                # Después del login, comprobamos si hay datos que se quedaron pendientes
                # de una sesión anterior y los intentamos sincronizar.
                if self.db_manager.has_unsynced_data():
                    print("Datos pendientes de sesión anterior encontrados. Intentando sincronizar.")
                    self.attempt_immediate_sync()
            else:
                login_screen.ids.status_label.text = "Error: No se pudieron descargar los datos."
        else:
            login_screen.ids.status_label.text = "Error: Usuario/contraseña incorrectos o no hay red."

    def on_stop(self):
        print("Cerrando la aplicación SIOMA...")
        if hasattr(self, 'db_manager') and self.db_manager:
            self.db_manager.close_connection()
        print("Conexión a la base de datos local cerrada.")

if __name__ == '__main__':
    SiomaApp().run()