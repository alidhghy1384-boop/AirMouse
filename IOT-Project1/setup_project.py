import os

folders = [
    "core", "features", "iot", "database",
    "dashboard/templates", "dashboard/static/css",
    "dashboard/static/js", "data/custom_gestures",
    "tests", "docs",
]
files = [
    "main.py", "config.py", "requirements.txt", "README.md",
    "core/camera.py", "core/hand_tracker.py", "core/gestures.py",
    "core/mouse_control.py", "core/calibration.py",
    "features/neon_cursor.py", "features/air_draw.py",
    "features/presentation.py", "features/radial_menu.py",
    "features/depth_zoom.py",
    "iot/mqtt_client.py", "iot/sensor_phone.py", "iot/sensor_fusion.py",
    "database/db.py", "database/models.py",
    "dashboard/app.py", "dashboard/templates/index.html",
]

root = "AirMouse"
for f in folders:
    os.makedirs(os.path.join(root, f), exist_ok=True)
for f in files:
    open(os.path.join(root, f), "a", encoding="utf-8").close()

# __init__.py ?? ??????? ???? import ????
for pkg in ["core", "features", "iot", "database"]:
    open(os.path.join(root, pkg, "__init__.py"), "a").close()

print("Created Project")