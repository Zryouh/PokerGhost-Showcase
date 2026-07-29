# 🃏 PokerGhost

**A web app that turns raw online-poker hand histories into clear, actionable performance insights.**

> This repository is a **public showcase** of the project (backend + frontend). Private components are not published.

🔗 **Live demo:** [poker-ghost.pages.dev](https://poker-ghost.pages.dev)

---

## What it does

Online poker generates huge amounts of data that most players never analyze. PokerGhost automates the whole pipeline — from importing hand histories to visualizing performance — so players can understand their game and improve.

- **Automated data ingestion** — import and parse hand histories, no manual work
- **Player statistics** — key poker metrics computed automatically (VPIP, PFR, C-bet, and more)
- **Interactive dashboards** — visualize your results at a glance
- **Win/loss analysis** — track profit and loss over time
- **Data matrix & session insights** — spot patterns across tables and time slots

---

## Tech stack

**Frontend** — Vue.js 3 (Composition API) · TypeScript · Vite
Reactive dashboards, interactive charts, responsive UI.

**Backend** — Python · FastAPI
Hand-history parsing, statistics engine, REST API.

**Database** — PostgreSQL (Supabase)

**Infrastructure** — Railway (API) · Cloudflare Pages (frontend) · Docker · CI/CD

---

## Architecture

```
┌─────────────┐      REST API      ┌──────────────┐      ┌────────────┐
│  Vue.js 3   │  ───────────────►  │   FastAPI    │ ───► │ PostgreSQL │
│  Frontend   │  ◄───────────────  │   Backend    │      │ (Supabase) │
└─────────────┘      JSON          └──────────────┘      └────────────┘
   Cloudflare                          Railway
```

---

## Getting started

### Backend
```bash
cd backend
cp .env.example .env        # fill in your own values
pip install -r requirements.txt
uvicorn main:app --reload
```

### Frontend
```bash
cd frontend
cp .env.example .env        # fill in your own values
npm install
npm run dev
```

---

## About this project

PokerGhost is a personal SaaS project built end to end — from product design and data pipeline to frontend and deployment. It reflects how I like to work: taking an idea to production autonomously, with a focus on clean architecture and real usability.

*Built by [Youssef Zriouh](https://github.com/Zryouh).*
