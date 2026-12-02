# 🎨 AtelierAI — AI-Powered Art Learning Platform

An intelligent web app that helps aspiring artists learn drawing fundamentals through
personalized learning paths, an AI mentor, interactive drawing demos, and sketch evaluation.

Built for the Major Project at **Tribhuvan University, Institute of Engineering —
National College of Engineering**.

---

## ✨ Features

- **AI Art Mentor (RAG)** — answers grounded in a curated art knowledge base, with
  automatic Gemini general-knowledge fallback when the corpus has no match
  (and graceful local fallback when no API key is set).
- **Personalized Roadmaps** — skill-based progression through drawing fundamentals.
- **Interactive Drawing Lab** — step-by-step canvas animation + free-draw tools.
- **Sketch Comparison & Evaluation** — free local OpenCV comparison against a
  reference image. It reports a fixed visual-match score plus a separate
  beginner/intermediate/advanced mastery score against published component
  targets; hand-drawing tolerance stays fixed across levels. It checks silhouette,
  contour, interior details, proportions, page placement, tone, and stroke density;
  rectifies visible paper, suppresses repeated notebook rules, and only marks
  stable differences. Page-placement criteria are excluded when photo frames are
  not comparable. This is reference similarity, not artistic ability. No paid AI
  call is used for comparisons.
- **Progress & Analytics** — charts, activity timeline, streaks, and achievement badges.

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Django 6 · Django REST Framework |
| Auth | JWT (`djangorestframework-simplejwt`) |
| Frontend | HTML5 · CSS3 (modular) · Vanilla JS (ES6+) |
| Charts / Icons | Chart.js · Font Awesome 6 |
| AI | Google Gemini API |
| Image analysis | OpenCV (local, free) · Pillow |
| Database | SQLite (dev) · PostgreSQL-ready |

> Note: the mid-term report proposed React + FastAPI; the implemented stack is
> Django REST + vanilla JS. The final report/SRS should reflect this.

## 🗂 Project Structure

```
major-lajor-/
├── backend/                     # Django REST API
│   ├── atelierai/               # settings & root URLs
│   ├── accounts/                # register / login / profile
│   ├── knowledge_base/          # art resource management + RAG corpus
│   │   ├── data/                # atelierai_kb_*.md knowledge base
│   │   └── management/commands/ # ingest_kb.py
│   ├── learning/                # modules, lessons, exercises, animations
│   │   └── management/commands/ # seed_data.py
│   ├── mentor/                  # AI mentor chat + sketch evaluation
│   │   ├── services.py          # RAG pipeline + Gemini integration
│   │   └── vision.py            # OpenCV sketch-vs-reference comparison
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
GEMINI_MODEL=gemini-3.5-flash-lite         # optional; Gemini model to use
RAG_MIN_SCORE=0.35                         # optional; lower = use corpus more
```

If the primary Gemini model is overloaded or retired, the backend retries the
models in `GEMINI_FALLBACK_MODELS` (comma-separated) before giving up. When the
knowledge base has no chunk above `RAG_MIN_SCORE`, the mentor asks Gemini to
answer from general knowledge instead of forcing an unrelated citation. Without
a Gemini key it uses the local corpus answer / canned tip.

> `.env` is loaded from the **repo root** (and optionally `backend/.env`).

### 3. Database

```bash
cd backend
python manage.py migrate
python manage.py seed_data        # sample modules, lessons, exercises
python manage.py ingest_kb        # embed the art knowledge base for the AI mentor
```

`ingest_kb` reads `backend/knowledge_base/data/atelierai_kb_*.md`, creates one
`ArtResource` + embedded `ResourceChunk` per entry, and is safe to re-run
(use `--rebuild` to replace previously ingested entries, `--no-embed` to skip
embedding generation).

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
| `/api/mentor/evaluate-sketch/` | POST | Upload `image` (+ optional `reference`) for local OpenCV comparison and marked feedback |
| `/api/tutorials/generate/` | POST | Generate a drawing tutorial |
| `/api/progress/dashboard/` | GET | Aggregated dashboard |

## 👥 Team

- Abaddha Bhandari (NCE079BCT003)
- Sahil Bam Malla (NCE079BCT030)
- Subigya Ghimire (NCE079BCT038)
- Sujalpa Chapagain (NCE079BCT041)

---

**Tribhuvan University · Institute of Engineering · National College of Engineering**
