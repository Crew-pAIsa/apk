# download_models.py (Versión final usando la fuente de shubham0204)

import os
import urllib.request
import sys

# --- URLs DE LOS MODELOS (FUENTES VERIFICADAS Y ESTABLES) ---
MODELS = {
    # 1. Detector de rostros (Fuente: Google - Oficial)
    "face_detector.tflite": "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
    
    # 2. Reconocimiento facial (Fuente: Tu hallazgo - Proyecto Android en GitHub)
    # El archivo original se llama facenet_512.tflite, pero lo guardamos con el nombre que la app espera.
    "mobile_face_net.tflite": "https://github.com/shubham0204/FaceRecognition_With_FaceNet_Android/raw/master/app/src/main/assets/facenet_512.tflite"
}

def download_file(url, destination):
    """Descarga un archivo con barra de progreso."""
    try:
        print(f"\n📥 Descargando: {os.path.basename(destination)}")
        print(f"   Desde: {url}")
        
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})

        def progress_hook(count, block_size, total_size):
            if total_size > 0:
                percent = int(count * block_size * 100 / total_size)
                sys.stdout.write(f"\r   Progreso: [{'=' * (percent // 2)}{' ' * (50 - percent // 2)}] {percent}%")
                sys.stdout.flush()
        
        with urllib.request.urlopen(req) as response, open(destination, 'wb') as out_file:
            total_size = int(response.info().get('Content-Length', -1))
            
            block_num = 0
            block_size = 8192
            while True:
                buffer = response.read(block_size)
                if not buffer: break
                out_file.write(buffer)
                block_num += 1
                progress_hook(block_num, block_size, total_size)

        file_size = os.path.getsize(destination) / (1024 * 1024)
        print(f"\n   ✓ Descarga completa ({file_size:.2f} MB)")
        return True
        
    except Exception as e:
        print(f"\n   ✗ Error: {e}")
        return False

def main():
    print("="*60)
    print("  DESCARGA DE MODELOS TFLITE (VERSIÓN FINAL)")
    print("="*60)
    
    assets_dir = "assets"
    os.makedirs(assets_dir, exist_ok=True)
    
    success_count = 0
    for filename, url in MODELS.items():
        destination = os.path.join(assets_dir, filename)
        
        if os.path.exists(destination):
            response = input(f"\n⚠️  '{filename}' ya existe. ¿Descargar de nuevo? (s/n): ")
            if response.lower() != 's':
                print(f"   ⏭️  Omitiendo {filename}")
                success_count += 1
                continue
        
        if download_file(url, destination):
            success_count += 1
            
    print("\n" + "="*60)
    print(f"  RESUMEN: {success_count}/{len(MODELS)} modelos listos")
    print("="*60)
    
    if success_count == len(MODELS):
        print("\n✅ ¡Fantástico! Todos los modelos están en su sitio.")
        print("   Ya puedes ejecutar 'python main.py' o compilar tu APK.")
        return 0
    else:
        print("\n❌ Falló la descarga de uno o más modelos.")
        print("   Verifica tu conexión a internet y vuelve a intentarlo.")
        return 1

if __name__ == "__main__":
    exit(main())