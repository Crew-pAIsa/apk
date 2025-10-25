# =================================================================================
#  Archivo buildozer.spec para la aplicación SIOMA (VERSIÓN CORREGIDA)
# =================================================================================

[app]

# --- Información Básica de la App ---
title = SIOMA
package.name = sioma
package.domain = org.tech.sioma
source.dir = .
source.main_py = main.py
source.include_exts = py,png,jpg,jpeg,kv,atlas,tflite  # <-- AÑADIDO .tflite
version = 0.1

# --- Dependencias de Python (SECCIÓN CORREGIDA Y MÁS IMPORTANTE) ---
requirements = python3,kivy==2.3.0,plyer,requests,numpy,pillow,opencv,tensorflow-lite,pyjnius==1.5.0

# --- Configuración de la Ventana ---
orientation = portrait
android.wakelock = True

# --- Iconos y Pantalla de Carga ---
# icon.filename = %(source.dir)s/assets/icon.png
# presplash.filename = %(source.dir)s/assets/splash.png

# ---------------------------------------------------------------------------------

[android]

# --- Permisos de Android ---
android.permissions = INTERNET,CAMERA,ACCESS_NETWORK_STATE

# --- Arquitecturas del Procesador ---
android.archs = arm64-v8a #, armeabi-v7a  <-- Comentado para builds más rápidos y modernos

# --- Requisitos de Android ---
android.api = 31
android.minapi = 23
# NO necesitas especificar SDK y NDK, Buildozer los descarga automáticamente.
# android.sdk = 24
# android.ndk = 25b

# --- Optimización ---
# Genera un APK para pruebas. Para la Play Store, descomenta la línea de aab.
# android.release_artifact = aab

# ---------------------------------------------------------------------------------

[buildozer]
log_level = 2
clean_build = 1