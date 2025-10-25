# ui/screens.py

import os
from kivy.app import App
from kivy.uix.screenmanager import Screen
from kivy.clock import Clock
import logging

# ==============================================================================
# --- PANTALLA DE LOGIN ---
# ==============================================================================
class LoginScreen(Screen):
    def validar_credenciales(self):
        # Accedemos a los widgets a través de 'self.ids'
        usuario = self.ids.usuario_input.text
        password = self.ids.password_input.text
        self.ids.status_label.text = "Validando, por favor espere..."
        
        App.get_running_app().intentar_login(usuario, password)

# ==============================================================================
# --- PANTALLA PRINCIPAL ---
# ==============================================================================
class HomeScreen(Screen):
    pass

# ==============================================================================
# --- PANTALLA DE REGISTRO (CON LÓGICA DE CÁMARA MEJORADA) ---
# ==============================================================================
class EnrollmentScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.new_embedding = None
        self.captured_image_path = None # Ruta a la foto capturada

    def on_enter(self, *args):
        """Se llama al entrar. Resetea el formulario pero NO enciende la cámara."""
        self.reset_form()
        # Nos aseguramos de que la cámara esté apagada al entrar.
        self.toggle_camera(False)

        # Verificamos si el reconocedor ya fue instanciado en la app.
        app = App.get_running_app()
        if app.face_recognizer is None:
            # Si no ha sido cargado, mostramos un mensaje y programamos la carga.
            self.ids.status_label.text = "Cargando modelo de reconocimiento..."
            # Usamos Clock.schedule_once para permitir que la UI actualice la etiqueta
            # ANTES de empezar la tarea pesada que congelará la app.
            Clock.schedule_once(self._load_recognizer, 0.1)
        else:
            # Si ya estaba cargado, simplemente ponemos el mensaje por defecto.
            self.ids.status_label.text = 'Modelo listo. Llene los datos y active la cámara.'
    
    def _load_recognizer(self, dt):
        """
        Esta función es llamada por el Clock. Ejecuta la carga del modelo
        y actualiza el estado cuando termina.
        """
        app = App.get_running_app()
        try:
            # Esta línea es la que dispara la inicialización de FaceRecognizer y la carga del modelo.
            # La lógica de "cargar solo una vez" ya está en get_face_recognizer().
            app.get_face_recognizer()
            
            # Si llegamos aquí, el modelo se cargó con éxito.
            self.ids.status_label.text = "¡Modelo listo! Llene los datos y active la cámara."
            logging.info("FaceRecognizer cargado exitosamente desde EnrollmentScreen.")
        
        except Exception as e:
            # En caso de un error catastrófico durante la carga.
            self.ids.status_label.text = "Error CRÍTICO al cargar el modelo. Ver logs."
            logging.critical(f"No se pudo cargar el FaceRecognizer: {e}", exc_info=True)

    def on_leave(self, *args):
        """Se llama al salir. Garantiza que la cámara se apague."""
        self.toggle_camera(False)

    def toggle_camera(self, state):
        """Método centralizado para encender o apagar la cámara de forma segura."""
        try:
            # state es un booleano (True para encender, False para apagar)
            self.ids.camera_view.play = state
            logging.info(f"Cámara puesta en estado: {'ENCENDIDA' if state else 'APAGADA'}")
            if state:
                # Verificamos si el modelo está listo antes de permitir el uso de la cámara
                if App.get_running_app().face_recognizer:
                    self.ids.status_label.text = "Cámara activada. ¡Sonría!"
                else:
                    self.ids.status_label.text = "Aún cargando modelo, espere..."
                    self.ids.camera_view.play = False # No permitir encender si el modelo no está listo
            else:
                # No cambiamos el texto si el modelo todavía se está cargando
                if "Cargando modelo" not in self.ids.status_label.text:
                     self.ids.status_label.text = "Cámara desactivada."

        except Exception as e:
            # Si hay un error al intentar acceder a la cámara, lo capturamos aquí.
            logging.error(f"Error al intentar cambiar el estado de la cámara: {e}")
            self.ids.status_label.text = "Error: No se pudo acceder al hardware de la cámara."
            self.ids.camera_view.play = False # Forzar apagado

    def capturar_y_procesar(self, *args):
        """
        Captura la imagen y apaga la cámara INMEDIATAMENTE.
        Luego, programa el procesamiento.
        """
        camera = self.ids.camera_view
        if not camera.play:
            self.ids.status_label.text = "Error: La cámara no está activa."
            return

        self.captured_image_path = os.path.join("temp", "last_capture.png")
        try:
            camera.export_to_png(self.captured_image_path)
            logging.info(f"Foto guardada en: {self.captured_image_path}")

            # --- ¡CLAVE! APAGAMOS LA CÁMARA JUSTO DESPUÉS DE LA CAPTURA ---
            self.toggle_camera(False)
            
            self.ids.status_label.text = "Foto capturada. Procesando rostro..."
            # Programamos la verificación y procesamiento para el siguiente frame
            Clock.schedule_once(self.verificar_y_procesar, 0.1)

        except Exception as e:
            self.ids.status_label.text = f"Error al guardar la foto: {e}"
            logging.error(f"Fallo en export_to_png: {e}")
            self.toggle_camera(False) # Apagar en caso de error también

    def verificar_y_procesar(self, dt):
        """Verifica que la imagen exista y llama al procesamiento de DeepFace."""
        if not os.path.exists(self.captured_image_path) or os.path.getsize(self.captured_image_path) == 0:
            self.ids.status_label.text = "Error: La foto no se guardó correctamente."
            return
        
        logging.info(f"Archivo '{self.captured_image_path}' listo para procesar.")
        self.procesar_imagen(self.captured_image_path)

    def procesar_imagen(self, image_path):
        """Orquesta el procesamiento. La cámara ya debería estar apagada."""
        self._ejecutar_reconocimiento(image_path)

    def _ejecutar_reconocimiento(self, image_path):
        """
        Función auxiliar que ejecuta la lógica de DeepFace.
        Se llama después de que la cámara ha sido detenida.
        """
        app = App.get_running_app()
        try:
            logging.info("Intentando obtener la instancia de FaceRecognizer...")
            recognizer = app.get_face_recognizer()
            logging.info("FaceRecognizer obtenido. Generando embedding...")
            embedding = recognizer.get_embedding(image_path)
            
            if embedding is not None:
                self.new_embedding = embedding
                self.ids.status_label.text = "¡Rostro detectado! Listo para guardar."
                self.ids.save_button.disabled = False
                logging.info(f"Embedding generado para {image_path}")
            else:
                self.new_embedding = None
                self.ids.status_label.text = "No se detectó un rostro. Active la cámara e intente de nuevo."
                self.ids.save_button.disabled = True
                logging.warning(f"No se detectó rostro en {image_path}.")

        except Exception as e:
            logging.critical(f"Error CRÍTICO durante el reconocimiento facial: {e}", exc_info=True)
            self.ids.status_label.text = "Error grave en reconocimiento. Ver logs."
            self.ids.save_button.disabled = True

    def guardar_trabajador(self):
        app = App.get_running_app()
        cedula = self.ids.cedula_input.text.strip()
        nombre = self.ids.nombre_input.text.strip()

        if not cedula or not nombre:
            self.ids.status_label.text = "Error: Cédula y nombre son obligatorios."
            return
            
        if self.new_embedding is None:
            self.ids.status_label.text = "Error: No se ha procesado una foto válida."
            return

        worker_id = app.db_manager.add_worker(
            cedula=cedula,
            full_name=nombre,
            embedding_vector=self.new_embedding,
            is_synced=0
        )
        
        if worker_id:
            self.ids.status_label.text = f"¡Éxito! Trabajador '{nombre}' guardado."
            self.reset_form()
        else:
            self.ids.status_label.text = f"Error: La cédula '{cedula}' ya existe."

    def reset_form(self):
        """Limpia el formulario para el siguiente registro."""
        self.ids.cedula_input.text = ""
        self.ids.nombre_input.text = ""
        self.ids.save_button.disabled = True
        self.ids.status_label.text = ''
        self.new_embedding = None
        self.captured_image_path = None