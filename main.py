"""
Attendance Management System v2.0 — Full Upgrade
MIET Institute of Engineering & Technology | BCA Group 12

Improvements in v2:
  ✔ Alphanumeric Student ID (e.g. 2023D2R029)
  ✔ SQLite database (no more fragile CSV)
  ✔ Auto-mark absent students at session end
  ✔ Admin login / password protection
  ✔ Liveness detection (eye-blink anti-spoofing)
"""

import subprocess, sys

def install(pkg):
    subprocess.check_call([sys.executable, "-m", "pip", "install", pkg, "-q"])

# Auto-install dependencies
for pkg in ["opencv-contrib-python", "numpy", "pandas", "Pillow"]:
    try:
        if pkg == "opencv-contrib-python":
            import cv2
        elif pkg == "numpy":
            import numpy
        elif pkg == "pandas":
            import pandas
        elif pkg == "Pillow":
            import PIL
    except ImportError:
        print(f"Installing {pkg}...")
        install(pkg)

import tkinter as tk
from app_v2 import AttendanceApp

if __name__ == "__main__":
    root = tk.Tk()
    app  = AttendanceApp(root)
    root.mainloop()
