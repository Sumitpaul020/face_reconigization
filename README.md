# Attendance Management System v2.0
**MIET Institute of Engineering & Technology — BCA Mini Project (Group 12)**  
Session: 2025–2026 | Guide: Dr. Archana Sharma

---

## 🆕 What's New in v2.0

| Feature | v1 | v2 |
|---------|----|----|
| Student ID | Numbers only (e.g. `1001`) | **Alphanumeric** (e.g. `2023D2R029`) |
| Storage | CSV files (fragile) | **SQLite database** (reliable) |
| Absent marking | Manual | **Automatic** on session stop |
| Security | None | **Admin login + password** |
| Anti-spoofing | None | **Eye-blink liveness detection** |

---

## 📁 Project Structure

```
attendance_system_v2/
├── main.py          ← Entry point (run this)
├── app_v2.py        ← Full GUI application
├── database.py      ← SQLite database layer
├── liveness.py      ← Eye-blink anti-spoofing
├── requirements.txt
├── RUN.bat          ← Windows double-click launcher
├── attendance.db    ← Auto-created SQLite database
├── StudentImages/   ← Auto-created face images
└── TrainingData/
    └── Trainingimagelabel.yml  ← Trained LBPH model
```

---

## ⚙️ Setup

### 1. Install Python 3.10 or 3.11
https://www.python.org/downloads/  
✅ Check **"Add Python to PATH"**

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

> ⚠️ Must use `opencv-contrib-python` (NOT `opencv-python`).  
> Fix: `pip uninstall opencv-python && pip install opencv-contrib-python`

### 3. Run
```bash
python main.py
```
Or double-click **RUN.bat**

---

## 🔐 Admin Login

Default credentials:
- **Username:** `admin`
- **Password:** `admin123`

Change the password from inside the app (top-right button).

---

## 🖥️ How to Use

### Step 1 — Register Students
1. Enter **Roll ID** — alphanumeric allowed: `2023D2R029`, `BCA001`, etc.
2. Enter **Student Name**
3. Click **📸 Capture Face Samples** — 60 images captured automatically
4. Repeat for each student

### Step 2 — Train Model
- Click **🧠 Train LBPH Model**
- Takes 5–20 seconds depending on number of students
- Re-train whenever new students are added

### Step 3 — Take Attendance
1. Click **▶ Start Recognition**
2. Students stand in front of the camera one by one
3. With liveness ON: student must **blink twice** to be marked Present (anti-spoof)
4. Click **⏹ Stop + Mark Absent** — unrecognised students auto-marked Absent

### Step 4 — View Reports
| Button | Shows |
|--------|-------|
| 📊 Today's Attendance | Present/Absent list for today |
| 📅 Attendance by Date | Enter any past date |
| 📈 Summary / Percentage | Per-student attendance % |
| 📋 All Students | All registered students |

---

## 👁️ Liveness Detection (Anti-Spoofing)

- Uses OpenCV's eye cascade to detect eye open/close transitions
- Requires **2 blinks within 90 frames** (~3 seconds) to pass
- A printed photo or phone screen **cannot blink** → rejected
- Toggle it on/off with the checkbox before starting recognition

---

## 🗄️ Database Schema

```sql
students   (roll_id TEXT PK, name, int_id, created_at)
attendance (id, roll_id, name, status, date, time)
admins     (username PK, password [SHA-256 hash])
```

---

## 🔧 Troubleshooting

| Error | Fix |
|-------|-----|
| `cv2.face` not found | `pip uninstall opencv-python && pip install opencv-contrib-python` |
| Camera won't open | Close other apps using webcam |
| Face not detected | Better lighting; face the camera directly |
| Liveness never passes | Blink clearly and slowly; ensure eyes are visible |
| `sqlite3` error | Delete `attendance.db` and restart (fresh database) |

---

## 🚀 Future Enhancements
- FaceNet / ArcFace deep learning model for higher accuracy
- Cloud sync (Firebase / AWS)
- Mobile app for remote monitoring
- Email alerts for low attendance
- Export reports to Excel/PDF
