"""
app_v2.py — Attendance Management System v2 (Full Upgrade)

Improvements over v1:
  ✔ Alphanumeric Student ID  (e.g. 2023D2R029)
  ✔ SQLite database           (database.py)
  ✔ Auto-mark absent          (on session stop)
  ✔ Admin login               (login screen before app)
  ✔ Liveness detection        (eye-blink anti-spoofing)
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import os, threading, datetime, re
import cv2, numpy as np
from PIL import Image, ImageTk

import database as db
from liveness import LivenessChecker

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR       = os.path.dirname(os.path.abspath(__file__))
STUDENT_IMAGES = os.path.join(BASE_DIR, "StudentImages")
TRAINING_DATA  = os.path.join(BASE_DIR, "TrainingData")
MODEL_FILE     = os.path.join(TRAINING_DATA, "Trainingimagelabel.yml")
CASCADE_PATH   = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"

for d in [STUDENT_IMAGES, TRAINING_DATA]:
    os.makedirs(d, exist_ok=True)

# ── Theme ──────────────────────────────────────────────────────────────────────
BG       = "#0D1117"
CARD     = "#161B22"
BORDER   = "#21262D"
ACCENT   = "#238636"
ACCENT2  = "#1F6FEB"
DANGER   = "#DA3633"
WARNING  = "#E3B341"
TEXT     = "#C9D1D9"
TEXT_DIM = "#8B949E"
WHITE    = "#F0F6FC"


class LoginWindow:
    """Blocks until admin authenticates."""

    def __init__(self, root: tk.Tk):
        self.root       = root
        self.success    = False
        self.username   = tk.StringVar()
        self.password   = tk.StringVar()
        self._build()
        root.wait_window(self.win)

    def _build(self):
        self.win = tk.Toplevel(self.root)
        self.win.title("Admin Login")
        self.win.geometry("400x420")
        self.win.configure(bg=BG)
        self.win.resizable(False, False)
        self.win.grab_set()
        self.win.protocol("WM_DELETE_WINDOW", self._on_close)

        # Centre on screen
        self.win.update_idletasks()
        x = (self.win.winfo_screenwidth()  - 400) // 2
        y = (self.win.winfo_screenheight() - 420) // 2
        self.win.geometry(f"400x420+{x}+{y}")

        tk.Label(self.win, text="🔐", font=("Segoe UI", 36),
                 bg=BG, fg=ACCENT).pack(pady=(40, 6))
        tk.Label(self.win, text="Attendance System",
                 font=("Segoe UI", 16, "bold"), bg=BG, fg=WHITE).pack()
        tk.Label(self.win, text="Admin Login",
                 font=("Segoe UI", 11), bg=BG, fg=TEXT_DIM).pack(pady=(2, 24))

        for label, var, show in [("Username", self.username, ""),
                                  ("Password", self.password, "•")]:
            tk.Label(self.win, text=label, font=("Segoe UI", 10),
                     bg=BG, fg=TEXT_DIM, anchor=tk.W).pack(
                     fill=tk.X, padx=50)
            e = tk.Entry(self.win, textvariable=var, show=show,
                         font=("Segoe UI", 12), bg=CARD, fg=WHITE,
                         insertbackground=WHITE, relief=tk.FLAT,
                         bd=0, highlightthickness=1,
                         highlightbackground=BORDER,
                         highlightcolor=ACCENT2)
            e.pack(fill=tk.X, padx=50, ipady=8, pady=(2, 14))

        self.err_label = tk.Label(self.win, text="", font=("Segoe UI", 9),
                                   bg=BG, fg=DANGER)
        self.err_label.pack()

        tk.Button(self.win, text="Login", command=self._login,
                  bg=ACCENT, fg=WHITE, font=("Segoe UI", 11, "bold"),
                  relief=tk.FLAT, bd=0, cursor="hand2",
                  activebackground="#2EA043", activeforeground=WHITE,
                  padx=20, pady=10).pack(pady=16)

        tk.Label(self.win,
                 text="Default: admin / admin123",
                 font=("Segoe UI", 8), bg=BG, fg=TEXT_DIM).pack()

        self.win.bind("<Return>", lambda e: self._login())

    def _login(self):
        u = self.username.get().strip()
        p = self.password.get()
        if db.verify_admin(u, p):
            self.success  = True
            self.username_val = u
            self.win.destroy()
        else:
            self.err_label.configure(text="❌  Incorrect username or password.")

    def _on_close(self):
        self.win.destroy()


# ═══════════════════════════════════════════════════════════════════════════════
class AttendanceApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.withdraw()          # hide until login succeeds

        login = LoginWindow(root)
        if not login.success:
            root.destroy()
            return

        self.admin_user = login.username_val

        self.root.deiconify()
        self.root.title("Attendance Management System v2.0")
        self.root.geometry("1180x720")
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        # State
        self.cap              = None
        self.is_capturing     = False
        self.recognizer       = cv2.face.LBPHFaceRecognizer_create()
        self.detector         = cv2.CascadeClassifier(CASCADE_PATH)
        self.id_var           = tk.StringVar()
        self.name_var         = tk.StringVar()
        self.status_var       = tk.StringVar(value="Ready")
        self.sample_count     = tk.IntVar(value=0)
        self.liveness_enabled = tk.BooleanVar(value=True)
        self._session_present = set()   # roll_ids marked present this session
        self._liveness_map    = {}      # int_id → LivenessChecker

        self._build_ui()
        self._load_model_if_exists()

    # ── UI ─────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.root, bg=CARD, height=60)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="🎓  Attendance Management System  v2.0",
                 font=("Segoe UI", 17, "bold"), bg=CARD, fg=WHITE).pack(
                 side=tk.LEFT, padx=20, pady=14)
        tk.Label(hdr, text=f"👤 {self.admin_user}",
                 font=("Segoe UI", 10), bg=CARD, fg=TEXT_DIM).pack(
                 side=tk.RIGHT, padx=20)
        tk.Button(hdr, text="🔑 Change Password", command=self._change_password,
                  bg=BORDER, fg=TEXT, font=("Segoe UI", 9),
                  relief=tk.FLAT, bd=0, cursor="hand2",
                  padx=8, pady=4).pack(side=tk.RIGHT, padx=8, pady=14)

        # Body
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        left = tk.Frame(body, bg=CARD, width=330)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        left.pack_propagate(False)
        self._build_left(left)

        right = tk.Frame(body, bg=BG)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._build_right(right)

        # Status bar
        sb = tk.Frame(self.root, bg=CARD, height=26)
        sb.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Label(sb, textvariable=self.status_var,
                 font=("Segoe UI", 9), bg=CARD, fg=TEXT_DIM).pack(
                 side=tk.LEFT, padx=12, pady=4)
        tk.Label(sb, text="MIET | BCA Group 12 | 2025-26",
                 font=("Segoe UI", 9), bg=CARD, fg=TEXT_DIM).pack(
                 side=tk.RIGHT, padx=12)

    def _build_left(self, p):
        pad = dict(padx=16, pady=4)

        self._section(p, "REGISTER STUDENT")

        tk.Label(p, text="Roll ID  (e.g. 2023D2R029)",
                 font=("Segoe UI", 9), bg=CARD, fg=TEXT_DIM).pack(
                 anchor=tk.W, **pad)
        tk.Entry(p, textvariable=self.id_var, font=("Segoe UI", 11),
                 bg=BG, fg=WHITE, insertbackground=WHITE,
                 relief=tk.FLAT, bd=0, highlightthickness=1,
                 highlightbackground=BORDER,
                 highlightcolor=ACCENT2).pack(
                 fill=tk.X, padx=16, ipady=7, pady=(0, 6))

        tk.Label(p, text="Student Name",
                 font=("Segoe UI", 9), bg=CARD, fg=TEXT_DIM).pack(
                 anchor=tk.W, **pad)
        tk.Entry(p, textvariable=self.name_var, font=("Segoe UI", 11),
                 bg=BG, fg=WHITE, insertbackground=WHITE,
                 relief=tk.FLAT, bd=0, highlightthickness=1,
                 highlightbackground=BORDER,
                 highlightcolor=ACCENT2).pack(
                 fill=tk.X, padx=16, ipady=7, pady=(0, 4))

        self.sample_lbl = tk.Label(p, text="Samples: 0",
                                    font=("Segoe UI", 9), bg=CARD, fg=TEXT_DIM)
        self.sample_lbl.pack(**pad)

        self._btn(p, "📸  Capture Face Samples", self.start_capture,  ACCENT)
        self._btn(p, "⏹  Stop Capture",          self.stop_capture,   DANGER)

        self._sep(p)
        self._section(p, "MODEL")
        self._btn(p, "🧠  Train LBPH Model",     self.train_model,    ACCENT2)

        self._sep(p)
        self._section(p, "ATTENDANCE")

        ck = tk.Checkbutton(p, text="Enable Liveness (Anti-Spoof)",
                             variable=self.liveness_enabled,
                             font=("Segoe UI", 9), bg=CARD, fg=TEXT,
                             selectcolor=BG, activebackground=CARD,
                             cursor="hand2")
        ck.pack(anchor=tk.W, padx=16, pady=2)

        self._btn(p, "▶  Start Recognition",     self.start_recognition, ACCENT)
        self._btn(p, "⏹  Stop + Mark Absent",    self.stop_recognition,  DANGER)

        self._sep(p)
        self._section(p, "REPORTS")
        self._btn(p, "📊  Today's Attendance",   self.view_today,        ACCENT2)
        self._btn(p, "📅  Attendance by Date",    self.view_by_date,      ACCENT2)
        self._btn(p, "📈  Summary / Percentage",  self.view_summary,      ACCENT2)
        self._btn(p, "📋  All Students",          self.view_students,     ACCENT2)

    def _build_right(self, p):
        self.cam_label = tk.Label(p, bg="#000",
                                   text="Camera feed will appear here",
                                   font=("Segoe UI", 13), fg=TEXT_DIM)
        self.cam_label.pack(fill=tk.BOTH, expand=True)

        log_frame = tk.Frame(p, bg=CARD)
        log_frame.pack(fill=tk.X, pady=(8, 0))
        tk.Label(log_frame, text="Activity Log",
                 font=("Segoe UI", 9, "bold"), bg=CARD, fg=TEXT_DIM).pack(
                 anchor=tk.W, padx=10, pady=(6, 2))
        self.log_text = tk.Text(log_frame, height=7, bg=BG, fg=TEXT,
                                 font=("Consolas", 9), state=tk.DISABLED,
                                 relief=tk.FLAT, bd=4)
        self.log_text.pack(fill=tk.X, padx=10, pady=(0, 8))
        self.log_text.tag_configure("ok",   foreground="#3FB950")
        self.log_text.tag_configure("warn", foreground=WARNING)
        self.log_text.tag_configure("err",  foreground=DANGER)

    # ── Helpers ────────────────────────────────────────────────────────────────
    def _section(self, p, text):
        tk.Label(p, text=text, font=("Segoe UI", 9, "bold"),
                 bg=CARD, fg=TEXT_DIM).pack(anchor=tk.W, padx=16, pady=(10, 2))

    def _sep(self, p):
        tk.Frame(p, bg=BORDER, height=1).pack(fill=tk.X, padx=16, pady=6)

    def _btn(self, p, text, cmd, color):
        tk.Button(p, text=text, command=cmd,
                  bg=color, fg=WHITE, font=("Segoe UI", 10, "bold"),
                  relief=tk.FLAT, bd=0, cursor="hand2",
                  activebackground=BG, activeforeground=WHITE,
                  padx=8, pady=7).pack(fill=tk.X, padx=16, pady=2)

    def _log(self, msg: str, tag: str = ""):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{ts}] {msg}\n", tag)
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _set_status(self, msg):
        self.status_var.set(msg)

    def _update_sample_label(self, n):
        self.sample_lbl.configure(text=f"Samples: {n}")

    # ── Camera ─────────────────────────────────────────────────────────────────
    def _open_camera(self):
        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            messagebox.showerror("Camera Error",
                                  "Could not open webcam. "
                                  "Check it is connected and not in use.")
            return False
        return True

    def _release_camera(self):
        self.is_capturing = False
        if self.cap and self.cap.isOpened():
            self.cap.release()
        self.cap = None
        self.cam_label.configure(image="",
                                  text="Camera feed will appear here",
                                  font=("Segoe UI", 13), fg=TEXT_DIM)

    def stop_capture(self):
        self._release_camera()
        self._set_status("Ready")
        self._log("Camera stopped.")

    # ── Face Capture ───────────────────────────────────────────────────────────
    def start_capture(self):
        roll = self.id_var.get().strip().upper()
        name = self.name_var.get().strip()

        # Alphanumeric validation — letters, digits, hyphens allowed
        if not roll or not re.match(r'^[A-Z0-9\-]+$', roll):
            messagebox.showwarning("Input Error",
                                    "Roll ID must contain only letters, digits, "
                                    "or hyphens (e.g. 2023D2R029).")
            return
        if not name:
            messagebox.showwarning("Input Error", "Please enter the student name.")
            return
        if self.is_capturing:
            return
        if not self._open_camera():
            return

        self.is_capturing = True
        self._update_sample_label(0)
        self._set_status(f"Capturing samples for {name} ({roll})…")
        self._log(f"Starting capture: {name}  [{roll}]")
        threading.Thread(target=self._capture_loop,
                          args=(roll, name), daemon=True).start()

    def _capture_loop(self, roll: str, name: str):
        # Register in DB → get internal int_id for file naming
        int_id  = db.add_student(roll, name)
        count   = 0
        target  = 60

        while self.is_capturing and count < target:
            ret, frame = self.cap.read()
            if not ret:
                break
            gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.detector.detectMultiScale(gray, 1.3, 5, minSize=(80, 80))
            for (x, y, w, h) in faces:
                count += 1
                face_img = gray[y:y+h, x:x+w]
                path = os.path.join(STUDENT_IMAGES, f"Student.{int_id}.{count}.jpg")
                cv2.imwrite(path, face_img)
                cv2.rectangle(frame, (x, y), (x+w, y+h), (35, 134, 54), 2)
                cv2.putText(frame, f"{roll}  {count}/{target}",
                             (x, y-8), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                             (35, 200, 80), 2)
            self.root.after(0, self._update_sample_label, count)
            self._update_frame(frame)

        self._release_camera()
        if count > 0:
            self._log(f"✔ {count} samples saved  [{roll}] {name}", "ok")
            self._set_status(f"Capture done — {count} samples. Train the model next.")
            messagebox.showinfo("Capture Complete",
                                 f"Saved {count} face samples for {name}.\n"
                                 f"Now click 'Train LBPH Model'.")
        else:
            self._log("No face detected. Check lighting.", "warn")
            self._set_status("No face detected.")

    # ── Train ──────────────────────────────────────────────────────────────────
    def train_model(self):
        imgs = [f for f in os.listdir(STUDENT_IMAGES) if f.endswith(".jpg")]
        if not imgs:
            messagebox.showwarning("No Images",
                                    "No student images found. Register students first.")
            return
        self._set_status("Training… please wait.")
        self._log("Training LBPH model…")
        threading.Thread(target=self._train_thread, daemon=True).start()

    def _train_thread(self):
        faces, ids = [], []
        for fname in os.listdir(STUDENT_IMAGES):
            if not fname.endswith(".jpg"):
                continue
            int_id = int(fname.split(".")[1])
            img    = Image.open(os.path.join(STUDENT_IMAGES, fname)).convert("L")
            faces.append(np.array(img))
            ids.append(int_id)

        rec = cv2.face.LBPHFaceRecognizer_create()
        rec.train(faces, np.array(ids))
        rec.write(MODEL_FILE)
        self.recognizer = rec

        n = len(set(ids))
        self._log(f"✔ Model trained: {len(faces)} images, {n} students.", "ok")
        self._set_status("Model trained. Ready to take attendance.")
        messagebox.showinfo("Training Complete",
                             f"Model trained on {len(faces)} images ({n} students).")

    def _load_model_if_exists(self):
        if os.path.exists(MODEL_FILE):
            try:
                self.recognizer.read(MODEL_FILE)
                self._log("✔ Saved model loaded.", "ok")
                self._set_status("Model loaded. Ready.")
            except Exception:
                self._log("⚠ Could not load model — train first.", "warn")

    # ── Recognition ────────────────────────────────────────────────────────────
    def start_recognition(self):
        if not os.path.exists(MODEL_FILE):
            messagebox.showwarning("No Model", "Train the model first.")
            return
        if self.is_capturing:
            messagebox.showinfo("Info", "Camera already in use.")
            return
        if not self._open_camera():
            return
        self.is_capturing      = True
        self._session_present  = set()
        self._liveness_map     = {}
        self._set_status("Recognition running… students, look at the camera.")
        self._log("Attendance session started.", "ok")
        threading.Thread(target=self._recognition_loop, daemon=True).start()

    def _recognition_loop(self):
        name_map = db.get_name_map()   # {int_id: (roll_id, name)}
        use_live = self.liveness_enabled.get()

        while self.is_capturing:
            ret, frame = self.cap.read()
            if not ret:
                break

            gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.detector.detectMultiScale(gray, 1.3, 5, minSize=(80, 80))

            for (x, y, w, h) in faces:
                roi = gray[y:y+h, x:x+w]
                try:
                    int_id, conf = self.recognizer.predict(roi)
                except Exception:
                    continue

                if conf >= 65:
                    cv2.rectangle(frame, (x, y), (x+w, y+h), (218, 54, 51), 2)
                    cv2.putText(frame, "Unknown", (x, y-8),
                                 cv2.FONT_HERSHEY_SIMPLEX, 0.6, (218, 54, 51), 2)
                    continue

                roll_id, name = name_map.get(int_id, (f"ID-{int_id}", "?"))

                # ── Liveness check
                liveness_status = "LIVE"
                if use_live:
                    if int_id not in self._liveness_map:
                        self._liveness_map[int_id] = LivenessChecker()
                    checker = self._liveness_map[int_id]
                    liveness_status = checker.check(roi)

                color = (35, 134, 54) if liveness_status == "LIVE" else \
                        (227, 179, 65) if liveness_status == "CHECKING" else \
                        (218, 54, 51)

                label = f"{name}  ({round(100-conf)}%)"
                if use_live and liveness_status != "LIVE":
                    blinks = self._liveness_map[int_id].blink_count
                    label += f"  👁 {blinks} blinks"
                elif use_live and liveness_status == "SPOOF":
                    label = "⚠ SPOOF DETECTED"

                cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
                cv2.putText(frame, label, (x, y-8),
                             cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

                # Mark attendance only if live (or liveness disabled)
                if liveness_status == "LIVE":
                    if roll_id not in self._session_present:
                        newly = db.mark_present(roll_id, name)
                        if newly:
                            self._session_present.add(roll_id)
                            self._log(f"✔ Present: {name}  [{roll_id}]", "ok")
                elif liveness_status == "SPOOF":
                    self._log(f"⚠ Spoof attempt for {name} [{roll_id}]", "warn")

            self._update_frame(frame)

        self._release_camera()

    def stop_recognition(self):
        """Stop camera and auto-mark absent."""
        if not self.is_capturing and not self._session_present:
            self.stop_capture()
            return
        self._release_camera()
        # Mark absent
        n = db.mark_absent_all(self._session_present)
        self._log(f"Session ended. {len(self._session_present)} present, "
                   f"{n} marked absent.", "ok")
        self._set_status(f"Session complete — {n} students marked absent.")
        messagebox.showinfo("Session Complete",
                             f"✔ {len(self._session_present)} students marked Present\n"
                             f"✔ {n} students marked Absent automatically")

    # ── Reports ────────────────────────────────────────────────────────────────
    def view_today(self):
        rows = db.get_attendance_today()
        if not rows:
            messagebox.showinfo("No Records",
                                 f"No attendance for today ({datetime.date.today()}).")
            return
        self._show_table("Today's Attendance", rows,
                          ["roll_id", "name", "status", "time"])

    def view_by_date(self):
        date = simpledialog.askstring("Date",
                                       "Enter date (YYYY-MM-DD):",
                                       parent=self.root)
        if not date:
            return
        rows = db.get_attendance_by_date(date)
        if not rows:
            messagebox.showinfo("No Records", f"No attendance found for {date}.")
            return
        self._show_table(f"Attendance — {date}", rows,
                          ["roll_id", "name", "status", "time"])

    def view_summary(self):
        rows = db.get_attendance_summary()
        if not rows:
            messagebox.showinfo("No Data", "No attendance data yet.")
            return
        self._show_table("Attendance Summary", rows,
                          ["roll_id", "name", "present", "absent",
                           "total_days", "percentage"])

    def view_students(self):
        rows = db.get_all_students()
        if not rows:
            messagebox.showinfo("No Students", "No students registered.")
            return
        self._show_table("Registered Students", rows,
                          ["roll_id", "name", "created_at"])

    def _show_table(self, title: str, rows: list, columns: list):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry("820x440")
        win.configure(bg=BG)

        tk.Label(win, text=title, font=("Segoe UI", 13, "bold"),
                 bg=BG, fg=WHITE).pack(pady=10)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("T.Treeview",
                          background=CARD, foreground=TEXT,
                          rowheight=26, fieldbackground=CARD,
                          font=("Segoe UI", 10))
        style.configure("T.Treeview.Heading",
                          background=BORDER, foreground=WHITE,
                          font=("Segoe UI", 10, "bold"))
        style.map("T.Treeview",
                   background=[("selected", ACCENT2)])

        frame = tk.Frame(win, bg=BG)
        frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 10))

        tree = ttk.Treeview(frame, columns=columns, show="headings",
                             style="T.Treeview")
        col_widths = {"roll_id": 130, "name": 160, "status": 80,
                       "time": 80, "date": 100, "present": 70,
                       "absent": 70, "total_days": 80, "percentage": 90,
                       "created_at": 160}
        for col in columns:
            tree.heading(col, text=col.replace("_", " ").title())
            tree.column(col, width=col_widths.get(col, 110), anchor=tk.CENTER)

        for row in rows:
            vals = [row.get(c, "") for c in columns]
            tag  = ""
            if "status" in row:
                tag = "present" if row["status"] == "Present" else "absent"
            tree.insert("", tk.END, values=vals, tags=(tag,))

        tree.tag_configure("present", foreground="#3FB950")
        tree.tag_configure("absent",  foreground=DANGER)

        sb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(win, text=f"{len(rows)} record(s)",
                 font=("Segoe UI", 9), bg=BG, fg=TEXT_DIM).pack(pady=4)

    # ── Admin ──────────────────────────────────────────────────────────────────
    def _change_password(self):
        win = tk.Toplevel(self.root)
        win.title("Change Password")
        win.geometry("340x280")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.grab_set()

        cur_var = tk.StringVar()
        new_var = tk.StringVar()
        cfm_var = tk.StringVar()

        tk.Label(win, text="Change Password", font=("Segoe UI", 13, "bold"),
                 bg=BG, fg=WHITE).pack(pady=14)

        for label, var in [("Current Password", cur_var),
                             ("New Password",     new_var),
                             ("Confirm New",      cfm_var)]:
            tk.Label(win, text=label, font=("Segoe UI", 9),
                     bg=BG, fg=TEXT_DIM).pack(anchor=tk.W, padx=30)
            tk.Entry(win, textvariable=var, show="•", font=("Segoe UI", 11),
                     bg=CARD, fg=WHITE, insertbackground=WHITE,
                     relief=tk.FLAT, bd=0).pack(
                     fill=tk.X, padx=30, ipady=7, pady=(2, 10))

        err = tk.Label(win, text="", font=("Segoe UI", 9), bg=BG, fg=DANGER)
        err.pack()

        def _save():
            if not db.verify_admin(self.admin_user, cur_var.get()):
                err.configure(text="Current password incorrect.")
                return
            if new_var.get() != cfm_var.get():
                err.configure(text="New passwords do not match.")
                return
            if len(new_var.get()) < 6:
                err.configure(text="Password must be at least 6 characters.")
                return
            db.change_password(self.admin_user, new_var.get())
            messagebox.showinfo("Success", "Password changed successfully.")
            win.destroy()

        tk.Button(win, text="Save", command=_save,
                  bg=ACCENT, fg=WHITE, font=("Segoe UI", 10, "bold"),
                  relief=tk.FLAT, bd=0, cursor="hand2",
                  padx=20, pady=8).pack(pady=6)

    # ── Camera frame → Tkinter label ───────────────────────────────────────────
    def _update_frame(self, frame):
        rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img   = Image.fromarray(rgb)
        w, h  = self.cam_label.winfo_width(), self.cam_label.winfo_height()
        if w > 10 and h > 10:
            img = img.resize((w, h), Image.LANCZOS)
        imgtk = ImageTk.PhotoImage(image=img)
        self.cam_label.configure(image=imgtk, text="")
        self.cam_label.image = imgtk
