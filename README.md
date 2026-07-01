# SIE — Sports Intelligence Engine

Multi-camera motion-capture sports analytics. Captures synchronized video from
local webcams and/or phones (via the Android **IP Webcam** app), runs **MediaPipe**
pose detection with live skeleton overlay and joint-angle metrics, supports
**ChArUco** camera calibration, and records sessions for assessment.

**Stack:** FastAPI (Python) · Next.js 16 (React/TypeScript) · PostgreSQL · Redis ·
MinIO · MediaPipe · OpenCV

---

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| **Python** | 3.11 (3.10–3.13 work) | Backend runtime |
| **Node.js** | 18+ (20 LTS recommended) | Frontend |
| **Docker + Docker Compose** | any recent | Runs Postgres/Redis/MinIO (easiest). Or install Postgres yourself. |
| **A camera** | — | Built-in/USB webcam, and/or an Android phone running the free **IP Webcam** app on the same Wi-Fi |

> **Performance:** pose detection is CPU-heavy. A machine with a strong multi-core
> CPU (and ideally a GPU) runs multiple camera streams much more smoothly than a
> thin laptop. If frames stutter, that's the CPU, not a bug.

---

## Quick start

```bash
git clone <your-repo-url> sie
cd sie
```

### 1. Start infrastructure (Postgres / Redis / MinIO)

```bash
docker compose -f infrastructure/docker-compose.yml up -d
```

This exposes **Postgres on host port 5434**, Redis on 6379, MinIO on 9000/9001.
(No Docker? Install PostgreSQL 15 locally, create a `sie` database and a
`sie_user`, and point `DATABASE_URL*` at it.)

### 2. Backend

```bash
cd backend

# create & activate a virtualenv
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt

# configure env
#   Windows -> copy to .env.win     macOS/Linux -> copy to .env
cp .env.example .env          # (Windows: copy .env.example .env.win)
# edit the file: set DATABASE_URL* (port 5434 if using docker-compose) and
# FRONTEND_BASE_URL to this machine's LAN IP if using phones.

# run database migrations
alembic upgrade head

# (optional) seed reference data if seeds are provided
#   python -m alembic ... / see backend/alembic/seeds

# start the API (http://localhost:8000)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> The MediaPipe model `backend/pose_landmarker_lite.task` is included in the repo,
> so no separate download is needed.

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
# edit .env.local if the backend isn't on localhost:8000
npm run dev            # http://localhost:3000
```

Open **http://localhost:3000** and go to **Sessions → New**.

> If port 3000 is taken by another app, run `npm run dev -- -p 3001` and update
> `NEXT_PUBLIC_API_URL` consumers accordingly (the backend URL is unaffected).

---

## Using the app

1. **New Session** → pick an athlete + assessment (e.g. Squat).
2. **Capture Mode → "This device's webcam(s)"** for local cameras.
3. **Cameras:** each detected camera shows a live thumbnail. **Select the one
   whose thumbnail shows real video.** A single physical webcam should only be
   selected once — Windows often lists the same camera several times (phantom /
   virtual entries).
4. **IP Webcam phones:** install the free **IP Webcam** Android app, tap *Start
   server*, and enter the shown `192.168.x.x` IP in the "IP Webcam Phones" box →
   **Test** → it should connect.
5. **Start** → the capture dashboard shows each camera with live pose skeleton
   and joint angles. Optionally run **ChArUco calibration** (print the board PDF
   at 100% scale) before **Start Assessment**.

---

## Ports

| Service | Port |
|---------|------|
| Frontend (Next.js) | 3000 |
| Backend (FastAPI) | 8000 |
| PostgreSQL (docker) | 5434 → 5432 |
| Redis | 6379 |
| MinIO API / Console | 9000 / 9001 |

---

## Camera notes (important on Windows)

Windows exposes cameras through two OpenCV backends — **MSMF** (default) and
**DSHOW** — which enumerate devices in different orders, and often list phantom /
virtual devices that *open* but never deliver a frame. This app handles that by:

- **Validating actual frame delivery** during detection and open (not just
  `isOpened()`), so phantom devices are filtered out.
- **Falling back MSMF → DSHOW** per camera, time-boxed so a slow phantom can't
  stall startup.
- **Tolerating transient empty reads** (DSHOW webcams stall ~1s and recover)
  instead of dropping the feed.

If a local camera won't start: close other apps using the webcam, and prefer the
camera thumbnail that shows real video (MSMF-backed cameras are usually the most
stable).

---

## Project layout

```
sie/
├── backend/            FastAPI app, MediaPipe/OpenCV services, Alembic migrations
│   ├── app/            API routes, services (camera_manager, local_camera_capture,
│   │                   pose_processing, charuco_calibration, session_hub)
│   ├── alembic/        DB migrations
│   ├── requirements.txt
│   └── pose_landmarker_lite.task
├── frontend/           Next.js 16 app (sessions, capture dashboard, athletes)
├── infrastructure/     docker-compose.yml (Postgres/Redis/MinIO)
├── mobile/             (mobile assets)
└── docs/
```

---

## Troubleshooting

- **"No cameras detected" / "No signal":** grant camera permission (Windows →
  Privacy → Camera → allow desktop apps), close other camera apps, click Rescan.
- **Front camera stuck "Starting local camera…":** the device may be held by a
  previous run — restart the backend to release handles; pick the MSMF camera.
- **Frontend 404 on a page:** make sure you're on the correct port (the SIE app,
  not another app on 3000).
- **DB errors on startup:** confirm Postgres is up and `alembic upgrade head` ran
  against the URL in your `.env`/`.env.win`.
