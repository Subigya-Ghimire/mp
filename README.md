# 🎨 AtelierAI — AI-Powered Art Learning Platform

An intelligent web app that helps aspiring artists learn drawing fundamentals through
personalized learning paths, an AI mentor, interactive drawing demos, and sketch evaluation.

Built for the Major Project at **Tribhuvan University, Institute of Engineering —
National College of Engineering**.

---

## ✨ Features

- **AI Art Mentor (RAG)** — context-aware drawing answers grounded in curated material
  (Gemini API, with graceful fallback when no key is set).
- **Personalized Roadmaps** — skill-based progression through drawing fundamentals.
- **Interactive Drawing Lab** — step-by-step canvas animation + free-draw tools.
- **AI Sketch Evaluation** — Gemini Vision scores proportions, perspective, shading, and line quality.
- **Progress & Analytics** — charts, activity timeline, streaks, and achievement badges.

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Django 6 · Django REST Framework |
| Auth | JWT (`djangorestframework-simplejwt`) |
| Frontend | HTML5 · CSS3 (modular) · Vanilla JS (ES6+) |
| Charts / Icons | Chart.js · Font Awesome 6 |
| AI | Google Gemini API |
| Database | SQLite (dev) · PostgreSQL-ready |

> Note: the mid-term report proposed React + FastAPI; the implemented stack is
> Django REST + vanilla JS. The final report/SRS should reflect this.

## 🗂 Project Structure

```
major-lajor-/
├── backend/                     # Django REST API
│   ├── atelierai/               # settings & root URLs
│   ├── accounts/                # register / login / profile
│   ├── knowledge_base/          # art resource management
│   ├── learning/                # modules, lessons, exercises, animations
│   │   └── management/commands/ # seed_data.py
│   ├── mentor/                  # AI mentor chat + sketch evaluation
│   │   └── services.py          # RAG pipeline + Gemini integration
│   ├── progress/                # stats, activity, achievements
│   ├── tutorials/               # generated & saved tutorials
│   ├── media/                   # user-uploaded files
│   ├── manage.py
│   └── requirements.txt
├── frontend/                    # static client
│   ├── index.html               # landing page
│   ├── pages/                   # app pages (10)
│   ├── assets/                  # images, icons, fonts
│   ├── css/                     # modular styles (loaded in order)
│   │   ├── tokens.css           # design tokens / variables
│   │   ├── base.css             # reset, typography, utilities
│   │   ├── components.css       # buttons, cards, nav, sidebar, ...
│   │   ├── landing.css          # landing page sections
│   │   ├── pages.css            # app page layouts
│   │   └── responsive.css       # media queries
│   └── js/
│       ├── api.js  auth.js  main.js  camera.js  canvas-draw.js  3d.js  svg-animator.js
│       └── pages/               # page-specific logic
├── docs/                        # reports & diagrams (PDF)
├── .env.example
├── .gitignore
└── README.md
```

## 🚀 Getting Started

### 1. Environment

```bash
# from the repo root
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r backend/requirements.txt
```

### 2. Configure

```bash
copy .env.example .env        # Windows
# cp .env.example .env        # macOS/Linux
```

Then edit `.env`:

```ini
SECRET_KEY=change-me-to-a-long-random-string
DEBUG=True
GEMINI_API_KEY=your-google-ai-studio-key   # optional; fallback works without it
```

> `.env` is loaded from the **repo root** (and optionally `backend/.env`).

### 3. Database

```bash
cd backend
python manage.py migrate
python manage.py seed_data        # sample modules, lessons, exercises
```

### 4. Run

Backend (terminal 1):

```bash
cd backend
python manage.py runserver 8000
```

Frontend (terminal 2):

```bash
cd frontend
python -m http.server 5500
```

Open <http://localhost:5500/pages/login.html> (or `/index.html` for the landing page).

## 📡 API Overview

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/auth/register/` | POST | Register |
| `/api/auth/login/` | POST | Login → JWT tokens |
| `/api/auth/profile/` | GET/PUT | Profile |
| `/api/auth/token/refresh/` | POST | Refresh access token |
| `/api/learning/modules/` | GET | Learning modules |
| `/api/learning/exercises/` | GET | Exercises (filterable) |
| `/api/learning/roadmap/` | GET | User roadmap |
| `/api/mentor/sessions/` | GET/POST | Chat sessions |
| `/api/mentor/sessions/:id/chat/` | POST | Message the AI mentor |
| `/api/mentor/evaluate-sketch/` | POST | Upload drawing for evaluation |
| `/api/tutorials/generate/` | POST | Generate a drawing tutorial |
| `/api/progress/dashboard/` | GET | Aggregated dashboard |

## 👥 Team

- Abaddha Bhandari (NCE079BCT003)
- Sahil Bam Malla (NCE079BCT030)
- Subigya Ghimire (NCE079BCT038)
- Sujalpa Chapagain (NCE079BCT041)

---

**Tribhuvan University · Institute of Engineering · National College of Engineering**
