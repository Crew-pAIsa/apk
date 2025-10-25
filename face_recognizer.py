# face_recognizer.py (Versión final con las correcciones de Colab)

import cv2
import numpy as np
import os
import logging

try:
    import tflite_runtime.interpreter as tflite
except ImportError:
    import tensorflow.lite as tflite

class FaceRecognizer:
    """
    Controlador para la lógica de reconocimiento facial usando los modelos
    face_detector.tflite y facenet_512.tflite.
    """
    def __init__(self, detector_path="assets/face_detector.tflite", 
                 embedder_path="assets/facenet_512.tflite"):
        """
        Inicializa el reconocedor cargando los modelos TFLite en memoria.
        """
        if not os.path.exists(detector_path) or not os.path.exists(embedder_path):
            raise FileNotFoundError("Error: Asegúrate de que 'face_detector.tflite' y 'facenet_512.tflite' estén en la carpeta 'assets'.")

        # --- Cargar el modelo DETECTOR de rostros ---
        self.detector = tflite.Interpreter(model_path=detector_path)
        self.detector.allocate_tensors()
        self.detector_input_details = self.detector.get_input_details()
        self.detector_output_details = self.detector.get_output_details()
        logging.info(f"✓ Modelo detector cargado desde '{detector_path}'")

        # --- Cargar el modelo EXTRACTOR de embeddings ---
        self.embedder = tflite.Interpreter(model_path=embedder_path)
        self.embedder.allocate_tensors()
        self.embedder_input_details = self.embedder.get_input_details()
        self.embedder_output_details = self.embedder.get_output_details()
        logging.info(f"✓ Modelo embedder cargado desde '{embedder_path}'")

    def _preprocess_image(self, image, target_size, normalize_to_minus_one=True):
        """Prepara una imagen para ser usada por un modelo TFLite."""
        # CORREGIDO: Comprobar si la imagen de entrada no está vacía
        if image is None or image.size == 0:
            return None
        h, w = target_size
        processed_image = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
        processed_image = np.expand_dims(processed_image, axis=0)
        
        if normalize_to_minus_one:
            processed_image = (processed_image.astype(np.float32) - 127.5) / 127.5
        else:
            processed_image = processed_image.astype(np.float32) / 255.0
        return processed_image

    def get_embedding(self, image_path):
        """Genera el embedding para el rostro más prominente en una imagen."""
        try:
            original_image = cv2.imread(image_path)
            if original_image is None: return None
            
            original_h, original_w, _ = original_image.shape
            image_rgb = cv2.cvtColor(original_image, cv2.COLOR_BGR2RGB)

            # --- PASO 1: DETECCIÓN DEL ROSTRO ---
            input_shape = self.detector_input_details[0]['shape'][1:3]
            processed_for_detector = self._preprocess_image(image_rgb, input_shape, normalize_to_minus_one=True)

            self.detector.set_tensor(self.detector_input_details[0]['index'], processed_for_detector)
            self.detector.invoke()
            
            boxes = np.squeeze(self.detector.get_tensor(self.detector_output_details[0]['index']))
            scores = np.squeeze(self.detector.get_tensor(self.detector_output_details[1]['index']))

            best_score_index = np.argmax(scores)
            raw_confidence = scores[best_score_index]

            confidence_prob = 1 / (1 + np.exp(-raw_confidence))
            
            # NUEVO (OPCIONAL): Este log te ayudará a calibrar. Siempre mostrará la confianza.
            logging.info(f"Puntuación de confianza detectada (probabilidad): {confidence_prob:.4f}")

            # --- CORRECCIÓN CLAVE: AJUSTE DEL UMBRAL ---
            # El umbral original de 0.85 es demasiado estricto para este modelo.
            # Lo bajamos a 0.50 como un punto de partida más razonable.
            if confidence_prob < 0.50: 
                logging.warning(f"Confianza de detección baja ({confidence_prob:.2f}). No se generará embedding.")
                return None
            
            # El resto del código para decodificar y recortar sigue igual...
            box_data = boxes[best_score_index]
            y_center, x_center, h, w = box_data[0], box_data[1], box_data[2], box_data[3]
            y_min = y_center - h / 2
            x_min = x_center - w / 2
            y_max = y_center + h / 2
            x_max = x_center + w / 2

            x1, y1 = int(x_min * original_w), int(y_min * original_h)
            x2, y2 = int(x_max * original_w), int(y_max * original_h)
            
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(original_w - 1, x2), min(original_h - 1, y2)
            if x1 >= x2 or y1 >= y2:
                logging.error("Error: Coordenadas de rostro inválidas después del recorte.")
                return None

            cropped_face = image_rgb[y1:y2, x1:x2]
            
            # --- PASO 2: EXTRACCIÓN DEL EMBEDDING ---
            embedder_input_size = (160, 160)
            
            processed_for_embedder = self._preprocess_image(cropped_face, embedder_input_size, normalize_to_minus_one=True)
            
            if processed_for_embedder is None:
                logging.error("Error: El rostro recortado estaba vacío, no se puede procesar.")
                return None

            self.embedder.set_tensor(self.embedder_input_details[0]['index'], processed_for_embedder)
            self.embedder.invoke()
            
            embedding = self.embedder.get_tensor(self.embedder_output_details[0]['index'])[0]
            
            # --- PASO 3: NORMALIZACIÓN L2 ---
            embedding = embedding / np.linalg.norm(embedding)
            
            logging.info(f"✓ Embedding generado (confianza de detección: {confidence_prob:.2f})")
            return embedding.astype(np.float32)

        except Exception as e:
            logging.error(f"✗ Error durante la generación del embedding: {e}", exc_info=True)
            return None

    def find_best_match(self, target_embedding, known_workers, threshold=0.8):
        """Compara un embedding con una lista. Usamos distancia coseno."""
        if target_embedding is None or not known_workers:
            return None, float('inf')

        best_match_id = None
        min_distance = float('inf')
        
        for worker in known_workers:
            known_embedding = worker["embedding"]
            distance = 1 - np.dot(target_embedding, known_embedding)
            
            if distance < min_distance:
                min_distance = distance
                best_match_id = worker["id"]
        
        if min_distance > threshold:
            return None, min_distance

        return best_match_id, min_distance