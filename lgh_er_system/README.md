# LGH ER System

A Flask-based hospital ER management system using JSON file storage and
greedy algorithms for triage scheduling, bed allocation, and doctor
assignment. Implements the high-fidelity design provided.

## Greedy algorithms

1. **Triage scheduling** (`greedy_sort_queue`) — always serve the lowest
   triage level first (1 = critical), tie-broken by longest waiting time.
2. **Bed allocation** (`greedy_assign_bed`) — first-fit: assign the first
   room in the requested department with an available bed.
3. **Doctor assignment** (`greedy_assign_doctor`) — load-balancing: assign
   the on-duty doctor in the department who currently has the fewest
   active patients.

## Run

```bash
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000

**Login:** `admin` / `admin123`

## Storage

All data lives in `data/store.json`. Delete the file to reset to seed data.

## Pages

- Login / Change password
- Dashboard (stats, weekly chart, triage donut, department bars)
- Doctors (CRUD)
- Patients (CRUD + detail view, confine/discharge)
- ER Queues (greedy-sorted, add + attend)
- Beds & Rooms (rooms/beds overview)
- Notifications (acknowledge)
- History Log (search + paginate)
