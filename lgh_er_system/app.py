"""
LGH ER System - Flask app with JSON storage and greedy algorithms.

Greedy algorithms used:
  1. Triage scheduling: lowest triage level first; ties broken by waiting time.
  2. Bed allocation: first-fit per department.
  3. Doctor assignment: greedy load-balancing (least patients on duty).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (
    Flask, flash, jsonify, redirect, render_template, request, session, url_for
)

APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data"
DATA_FILE = DATA_DIR / "store.json"

DEFAULT_DOCTOR_PASSWORD = "Pass123"

app = Flask(__name__)
app.secret_key = "lgh-er-system-secret-key-change-me"

TRIAGE_LEVELS = {
    1: ("Critical", "level-1"),
    2: ("Emergent", "level-2"),
    3: ("Urgent", "level-3"),
    4: ("Less Urgent", "level-4"),
    5: ("Non-Urgent", "level-5"),
}

# Complaint keyword suggestions per triage level
TRIAGE_KEYWORDS = {
    1: ["Cardiac arrest", "Severe trauma", "Unconscious", "Severe bleeding", "Stroke symptoms", "Respiratory failure"],
    2: ["Chest pain", "Difficulty breathing", "Severe headache", "High fever", "Severe abdominal pain", "Confusion"],
    3: ["Moderate pain", "Persistent vomiting", "Minor fracture", "Asthma attack", "Deep cut", "Migraine"],
    4: ["Fever", "Cough", "Sprain", "Mild infection", "Earache", "Vomiting"],
    5: ["Sore throat", "Rash", "Common cold", "Minor cut", "Prescription refill", "Routine checkup"],
}

# ---------- storage ----------------------------------------------------------

def _seed():
    doctors = [
        {"id": "DOC-001", "name": "Dr. Juan dela Cruz", "department": "Emergency Room",   "status": "On Duty"},
        {"id": "DOC-002", "name": "Dr. Maria Santos",   "department": "Pediatrics",       "status": "On Duty"},
        {"id": "DOC-003", "name": "Dr. Pedro Reyes",    "department": "Cardiology",       "status": "On Duty"},
        {"id": "DOC-004", "name": "Dr. Ana Garcia",     "department": "Orthopedics",      "status": "On Duty"},
        {"id": "DOC-005", "name": "Dr. Luis Mendoza",   "department": "General Surgery",  "status": "On Duty"},
        {"id": "DOC-006", "name": "Dr. Mark Tan",       "department": "Internal Medicine","status": "On Duty"},
    ]
    users = {"admin": {"password": "admin123", "role": "Administrator", "name": "Admin User", "must_change_password": False}}
    for d in doctors:
        users[d["id"].lower()] = {
            "password": DEFAULT_DOCTOR_PASSWORD,
            "role": "Doctor",
            "name": d["name"],
            "must_change_password": True,
            "doctor_id": d["id"],
        }
    return {
        "users": users,
        "doctors": doctors,
        "patients": [
            {"id": "P-2024-001", "name": "Juan Dela Cruz", "age": 45, "gender": "Male",   "department": "Emergency Room", "status": "Confined",   "phone": "0912 345 6789", "address": "Sta. Cruz, Laguna", "complaint": "Chest pain, difficulty breathing", "doctor": "Dr. Juan dela Cruz", "triage": 1, "admitted": "2024-05-12 08:30"},
            {"id": "P-2024-002", "name": "Maria Santos",   "age": 30, "gender": "Female", "department": "Pediatrics",      "status": "Confined",   "phone": "0917 222 3344", "address": "Bay, Laguna",      "complaint": "Severe headache, vomiting",         "doctor": "Dr. Maria Santos",  "triage": 2, "admitted": "2024-05-12 09:10"},
            {"id": "P-2024-003", "name": "Pedro Reyes",    "age": 50, "gender": "Male",   "department": "Cardiology",      "status": "Confined",   "phone": "0918 555 1212", "address": "Calamba, Laguna",  "complaint": "Abdominal pain",                    "doctor": "Dr. Pedro Reyes",   "triage": 3, "admitted": "2024-05-12 09:45"},
            {"id": "P-2024-004", "name": "Anna Garcia",    "age": 25, "gender": "Female", "department": "Orthopedics",     "status": "Appointed",  "phone": "0920 999 8888", "address": "Los Banos, Laguna","complaint": "Fever, cough",                      "doctor": "Dr. Ana Garcia",    "triage": 4, "admitted": "2024-05-12 10:15"},
            {"id": "P-2024-005", "name": "Luis Mendoza",   "age": 60, "gender": "Male",   "department": "General Surgery", "status": "Discharged", "phone": "0921 666 7777", "address": "Binan, Laguna",    "complaint": "Sore throat",                       "doctor": "Dr. Luis Mendoza",  "triage": 5, "admitted": "2024-05-11 14:00"},
        ],
        "queues": [
            {"id": "ER-2024-128", "name": "Juan Dela Cruz", "age": 45, "triage": 1, "complaint": "Chest pain, difficulty breathing", "waiting_min": 5,  "status": "Waiting", "arrived": "2024-05-12 10:55"},
            {"id": "ER-2024-127", "name": "Maria Santos",   "age": 30, "triage": 2, "complaint": "Severe headache, vomiting",        "waiting_min": 12, "status": "Waiting", "arrived": "2024-05-12 10:48"},
            {"id": "ER-2024-126", "name": "Pedro Reyes",    "age": 50, "triage": 3, "complaint": "Abdominal pain",                   "waiting_min": 25, "status": "Waiting", "arrived": "2024-05-12 10:35"},
            {"id": "ER-2024-125", "name": "Anna Garcia",    "age": 25, "triage": 4, "complaint": "Fever, cough",                     "waiting_min": 45, "status": "Waiting", "arrived": "2024-05-12 10:15"},
            {"id": "ER-2024-124", "name": "Luis Mendoza",   "age": 60, "triage": 5, "complaint": "Sore throat",                      "waiting_min": 80, "status": "Waiting", "arrived": "2024-05-12 09:40"},
        ],
        "rooms": [
            {"id": "ER-1",   "department": "Emergency Room",  "total_beds": 6, "occupied": 4, "available": 2},
            {"id": "ER-2",   "department": "Emergency Room",  "total_beds": 6, "occupied": 5, "available": 1},
            {"id": "PED-1",  "department": "Pediatrics",      "total_beds": 4, "occupied": 2, "available": 2},
            {"id": "CAR-1",  "department": "Cardiology",      "total_beds": 4, "occupied": 4, "available": 0},
            {"id": "ORTH-1", "department": "Orthopedics",     "total_beds": 4, "occupied": 1, "available": 3},
            {"id": "SURG-1", "department": "General Surgery", "total_beds": 6, "occupied": 3, "available": 3},
        ],
        "notifications": [
            {"id": str(uuid4()), "level": "Critical", "patient": "P-2024-128", "message": "Patient Juan Dela Cruz (ER-2024-128) needs immediate attention.", "ago": "1 min ago", "status": "Unacknowledged"},
            {"id": str(uuid4()), "level": "Warning",  "patient": "ER-2",       "message": "Bed in ER-2 will be available in 15 minutes.",                  "ago": "10 min ago","status": "Unacknowledged"},
            {"id": str(uuid4()), "level": "Info",     "patient": "P-2024-002", "message": "Dr. Maria Santos has acknowledged patient Maria Santos.",       "ago": "15 min ago","status": "Unacknowledged"},
        ],
        "history": [
            {"time": "2024-05-13 10:30", "user": "Admin User",      "action": "Discharged Patient", "details": "Patient Juan Dela Cruz (P-2024-001) discharged.", "ref": "P-2024-001"},
            {"time": "2024-05-13 10:15", "user": "Dr. Maria Santos","action": "Confined Patient",   "details": "Patient Maria Santos (P-2024-002) marked as confined.", "ref": "P-2024-002"},
            {"time": "2024-05-13 09:45", "user": "Admin User",      "action": "Added Doctor",       "details": "Added new doctor Dr. Mark Tan (Internal Medicine).", "ref": "DOC-006"},
            {"time": "2024-05-13 09:20", "user": "Nurse Joy",       "action": "Attended Patient",   "details": "Attended ER patient Pedro Reyes (ER-2024-126).",     "ref": "ER-2024-126"},
            {"time": "2024-05-13 08:50", "user": "Admin User",      "action": "Added Bed",          "details": "Added new bed ER-2B to room ER-2.",                  "ref": "ER-2B"},
        ],
    }

def load_data():
    if not DATA_FILE.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        save_data(_seed())
    with open(DATA_FILE) as f:
        return json.load(f)

def save_data(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

def log_history(action, details, ref=""):
    data = load_data()
    user = session.get("name", "System")
    data["history"].insert(0, {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "user": user, "action": action, "details": details, "ref": ref,
    })
    save_data(data)

# ---------- greedy algorithms ------------------------------------------------

def greedy_sort_queue(queue):
    return sorted(queue, key=lambda q: (q["triage"], -q["waiting_min"]))

def greedy_assign_bed(rooms, department):
    for r in rooms:
        if r["department"] == department and r["available"] > 0:
            return r
    return None

def greedy_assign_doctor(patients, doctors, department):
    candidates = [d for d in doctors if d["department"] == department and d["status"] == "On Duty"]
    if not candidates:
        return None
    counts = {d["name"]: 0 for d in candidates}
    for p in patients:
        if p.get("doctor") in counts and p.get("status") != "Discharged":
            counts[p["doctor"]] += 1
    return min(candidates, key=lambda d: counts[d["name"]])

# ---------- auth -------------------------------------------------------------

def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get("user"):
            return redirect(url_for("login"))
        if session.get("must_change_password"):
            return redirect(url_for("force_change_password"))
        return f(*a, **kw)
    return wrapper

def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get("user"):
            return redirect(url_for("login"))
        if session.get("role") != "Administrator":
            flash("Admin access only.", "error")
            return redirect(url_for("dashboard"))
        return f(*a, **kw)
    return wrapper

@app.context_processor
def inject_globals():
    data = load_data() if session.get("user") else {"notifications": []}
    unack = sum(1 for n in data.get("notifications", []) if n["status"] == "Unacknowledged")
    return {
        "current_user": session.get("name"),
        "current_role": session.get("role"),
        "unack_count": unack,
        "triage_levels": TRIAGE_LEVELS,
        "triage_keywords": TRIAGE_KEYWORDS,
    }

# ---------- routes -----------------------------------------------------------

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username", "").strip().lower()
        p = request.form.get("password", "")
        data = load_data()
        user = data["users"].get(u)
        if user and user["password"] == p:
            session["user"] = u
            session["name"] = user["name"]
            session["role"] = user["role"]
            session["must_change_password"] = bool(user.get("must_change_password"))
            if session["must_change_password"]:
                flash("You are using the default password. Please set a new one.", "warning")
                return redirect(url_for("force_change_password"))
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/first-login", methods=["GET", "POST"])
def force_change_password():
    if not session.get("user"):
        return redirect(url_for("login"))
    if request.method == "POST":
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if len(new) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif new != confirm:
            flash("Passwords do not match.", "error")
        elif new == DEFAULT_DOCTOR_PASSWORD:
            flash("You cannot reuse the default password.", "error")
        else:
            data = load_data()
            u = session["user"]
            if u in data["users"]:
                data["users"][u]["password"] = new
                data["users"][u]["must_change_password"] = False
                save_data(data)
                session["must_change_password"] = False
                flash("Password updated. Welcome!", "success")
                return redirect(url_for("dashboard"))
    return render_template("force_change_password.html")

@app.route("/dashboard")
@login_required
def dashboard():
    data = load_data()
    patients = data["patients"]
    doctors = data["doctors"]
    queues = greedy_sort_queue(data["queues"])
    rooms = data["rooms"]

    triage_counts = {i: 0 for i in range(1, 6)}
    for q in queues:
        triage_counts[q["triage"]] = triage_counts.get(q["triage"], 0) + 1
    total_q = max(sum(triage_counts.values()), 1)
    triage_pct = {i: round(triage_counts[i] * 100 / total_q) for i in triage_counts}

    dept_counts = {}
    for p in patients:
        dept_counts[p["department"]] = dept_counts.get(p["department"], 0) + 1

    week = [{"day": d, "count": c} for d, c in zip(
        ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"], [18, 22, 28, 34, 40, 38, 25])]

    available_beds = sum(r["available"] for r in rooms)
    er_attention = sum(1 for q in queues if q["triage"] <= 2)

    stats = {
        "total_patients": len(patients),
        "patients_delta": "+12 today",
        "total_doctors": len(doctors),
        "doctors_delta": "+2 this month",
        "er_attention": er_attention,
        "available_beds": available_beds,
        "appointments": sum(1 for p in patients if p["status"] == "Appointed") + 26,
    }
    return render_template("dashboard.html",
        stats=stats, week=week, triage_counts=triage_counts, triage_pct=triage_pct,
        dept_counts=dept_counts, queues=queues[:5], doctors=doctors[:5],
        notifications=data["notifications"][:3])

# ---- doctors ----
@app.route("/doctors")
@login_required
def doctors():
    data = load_data()
    counts = {}
    for p in data["patients"]:
        if p.get("status") != "Discharged":
            counts[p.get("doctor","")] = counts.get(p.get("doctor",""), 0) + 1
    rows = []
    for d in data["doctors"]:
        u = data["users"].get(d["id"].lower(), {})
        rows.append({**d, "patients": counts.get(d["name"], 0),
                     "must_change": bool(u.get("must_change_password"))})
    return render_template("doctors.html", doctors=rows,
                           default_password=DEFAULT_DOCTOR_PASSWORD)

@app.route("/doctors/add", methods=["POST"])
@admin_required
def add_doctor():
    data = load_data()
    new_id = f"DOC-{len(data['doctors'])+1:03d}"
    doc = {
        "id": new_id,
        "name": request.form["name"],
        "department": request.form["department"],
        "status": request.form.get("status", "On Duty"),
    }
    data["doctors"].append(doc)
    data["users"][new_id.lower()] = {
        "password": DEFAULT_DOCTOR_PASSWORD,
        "role": "Doctor",
        "name": doc["name"],
        "must_change_password": True,
        "doctor_id": new_id,
    }
    save_data(data)
    log_history("Added Doctor",
                f"Added new doctor {doc['name']} ({doc['department']}). "
                f"Account: {new_id.lower()} / default password '{DEFAULT_DOCTOR_PASSWORD}'.", new_id)
    flash(f"Doctor added. Login: {new_id.lower()} / {DEFAULT_DOCTOR_PASSWORD} (must be changed on first login).", "success")
    return redirect(url_for("doctors"))

@app.route("/doctors/<doc_id>/delete", methods=["POST"])
@admin_required
def delete_doctor(doc_id):
    data = load_data()
    data["doctors"] = [d for d in data["doctors"] if d["id"] != doc_id]
    data["users"].pop(doc_id.lower(), None)
    save_data(data)
    log_history("Removed Doctor", f"Removed doctor {doc_id} and their account.", doc_id)
    return redirect(url_for("doctors"))

@app.route("/doctors/<doc_id>/reset-password", methods=["POST"])
@admin_required
def reset_doctor_password(doc_id):
    data = load_data()
    u = data["users"].get(doc_id.lower())
    if u:
        u["password"] = DEFAULT_DOCTOR_PASSWORD
        u["must_change_password"] = True
        save_data(data)
        log_history("Reset Password",
                    f"Reset password for {doc_id} to default. "
                    f"They must change it on next login.", doc_id)
        flash(f"Password reset to '{DEFAULT_DOCTOR_PASSWORD}'. Doctor must change it on next login.", "success")
    else:
        flash("No account found for this doctor.", "error")
    return redirect(url_for("doctors"))

# ---- patients ----
@app.route("/patients")
@login_required
def patients():
    data = load_data()
    return render_template("patients.html", patients=data["patients"])

@app.route("/patients/add", methods=["POST"])
@login_required
def add_patient():
    data = load_data()
    new_id = f"P-2024-{len(data['patients'])+1:03d}"
    dept = request.form["department"]
    doc = greedy_assign_doctor(data["patients"], data["doctors"], dept)
    p = {
        "id": new_id,
        "name": request.form["name"],
        "age": int(request.form.get("age", 0)),
        "gender": request.form.get("gender", "Male"),
        "department": dept,
        "status": request.form.get("status", "Appointed"),
        "phone": request.form.get("phone", ""),
        "address": request.form.get("address", ""),
        "complaint": request.form.get("complaint", ""),
        "doctor": doc["name"] if doc else "Unassigned",
        "triage": int(request.form.get("triage", 3)),
        "admitted": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    data["patients"].append(p)
    save_data(data)
    log_history("Added Patient", f"Added patient {p['name']} ({new_id}); assigned to {p['doctor']} via greedy load balance.", new_id)
    flash(f"Patient added and assigned to {p['doctor']}.", "success")
    return redirect(url_for("patients"))

@app.route("/patients/<pid>")
@login_required
def patient_detail(pid):
    data = load_data()
    p = next((x for x in data["patients"] if x["id"] == pid), None)
    if not p:
        flash("Patient not found.", "error")
        return redirect(url_for("patients"))
    return render_template("patient_detail.html", p=p)

@app.route("/patients/<pid>/discharge", methods=["POST"])
@login_required
def discharge_patient(pid):
    data = load_data()
    for p in data["patients"]:
        if p["id"] == pid:
            p["status"] = "Discharged"
            for r in data["rooms"]:
                if r["department"] == p["department"] and r["occupied"] > 0:
                    r["occupied"] -= 1
                    r["available"] += 1
                    break
            log_history("Discharged Patient", f"Patient {p['name']} ({pid}) discharged.", pid)
            break
    save_data(data)
    flash("Patient discharged.", "success")
    return redirect(url_for("patients"))

@app.route("/patients/<pid>/confine", methods=["POST"])
@login_required
def confine_patient(pid):
    data = load_data()
    for p in data["patients"]:
        if p["id"] == pid:
            room = greedy_assign_bed(data["rooms"], p["department"])
            if not room:
                flash(f"No available beds in {p['department']}.", "error")
                return redirect(url_for("patient_detail", pid=pid))
            room["occupied"] += 1
            room["available"] -= 1
            p["status"] = "Confined"
            log_history("Confined Patient", f"Patient {p['name']} ({pid}) assigned to {room['id']} via greedy first-fit.", pid)
            break
    save_data(data)
    flash("Patient confined.", "success")
    return redirect(url_for("patient_detail", pid=pid))

# ---- ER queues ----
@app.route("/queues")
@login_required
def queues():
    data = load_data()
    sorted_q = greedy_sort_queue(data["queues"])
    return render_template("queues.html", queues=sorted_q)

@app.route("/queues/add", methods=["POST"])
@login_required
def add_queue():
    data = load_data()
    new_id = f"ER-2024-{129 + len(data['queues']):03d}"
    q = {
        "id": new_id,
        "name": request.form["name"],
        "age": int(request.form.get("age", 0)),
        "triage": int(request.form.get("triage", 3)),
        "complaint": request.form.get("complaint", ""),
        "waiting_min": 0,
        "status": "Waiting",
        "arrived": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    data["queues"].append(q)
    save_data(data)
    log_history("Added ER Queue", f"Added ER patient {q['name']} ({new_id}) Triage Level {q['triage']}.", new_id)
    flash("ER patient added to queue.", "success")
    return redirect(url_for("queues"))

@app.route("/queues/<qid>/attend", methods=["POST"])
@login_required
def attend_queue(qid):
    data = load_data()
    for q in data["queues"]:
        if q["id"] == qid:
            q["status"] = "Attended"
            log_history("Attended Patient", f"Attended ER patient {q['name']} ({qid}).", qid)
            break
    save_data(data)
    return redirect(url_for("queues"))

# ---- beds & rooms ----
@app.route("/beds")
@login_required
def beds():
    data = load_data()
    view = request.args.get("view", "rooms")
    # Build virtual bed list from rooms
    beds_list = []
    for r in data["rooms"]:
        for i in range(1, r["total_beds"] + 1):
            occupied = i <= r["occupied"]
            beds_list.append({
                "id": f"{r['id']}-B{i}",
                "room": r["id"],
                "department": r["department"],
                "status": "Occupied" if occupied else "Available",
            })
    return render_template("beds.html", rooms=data["rooms"], beds=beds_list, view=view)

@app.route("/beds/add-room", methods=["POST"])
@login_required
def add_room():
    data = load_data()
    rid = request.form["id"]
    total = int(request.form.get("total_beds", 4))
    data["rooms"].append({"id": rid, "department": request.form["department"],
                          "total_beds": total, "occupied": 0, "available": total})
    save_data(data)
    log_history("Added Room", f"Added room {rid}.", rid)
    return redirect(url_for("beds"))

@app.route("/beds/add-bed", methods=["POST"])
@login_required
def add_bed():
    data = load_data()
    rid = request.form["room_id"]
    for r in data["rooms"]:
        if r["id"] == rid:
            r["total_beds"] += 1
            r["available"] += 1
            log_history("Added Bed", f"Added new bed to room {rid}.", rid)
            break
    save_data(data)
    return redirect(url_for("beds"))

# ---- notifications ----
@app.route("/notifications")
@login_required
def notifications():
    data = load_data()
    tab = request.args.get("tab", "unack")
    items = data["notifications"]
    if tab == "unack":
        items = [n for n in items if n["status"] == "Unacknowledged"]
    elif tab == "ack":
        items = [n for n in items if n["status"] == "Acknowledged"]
    return render_template("notifications.html", notifications=items, tab=tab,
                           total=len(data["notifications"]))

@app.route("/notifications/<nid>/ack", methods=["POST"])
@login_required
def ack_notification(nid):
    data = load_data()
    for n in data["notifications"]:
        if n["id"] == nid:
            n["status"] = "Acknowledged"
            # Mark referenced ER queue patient as attended (if applicable)
            ref = n.get("patient", "")
            for q in data["queues"]:
                if q["id"] == ref:
                    q["status"] = "Attended"
                    break
            break
    save_data(data)
    log_history("Acknowledged Notification", f"Acknowledged notification {nid}.", nid)
    return redirect(url_for("notifications"))

# ---- history ----
@app.route("/history")
@admin_required
def history():
    data = load_data()
    q = request.args.get("q", "").lower()
    items = data["history"]  # already newest-first
    if q:
        items = [h for h in items if q in (h["user"] + h["action"] + h["details"]).lower()]
    page = max(int(request.args.get("page", 1)), 1)
    per_page = 10
    total_pages = max((len(items) + per_page - 1) // per_page, 1)
    if page > total_pages:
        page = total_pages
    start = (page - 1) * per_page
    return render_template("history.html",
        history=items[start:start + per_page],
        page=page, total_pages=total_pages,
        total=len(items), q=q)

if __name__ == "__main__":
    load_data()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
