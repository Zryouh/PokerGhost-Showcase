# PokerGhost

Tracker de statistiques de poker en ligne : import et parsing d'historiques de mains, calcul de stats joueur/villains, et dashboard de visualisation.

Ce dépôt est une **version vitrine** du projet : il contient le backend et le frontend. Les composants privés ne sont pas publiés.

## Stack

**Backend** — Python / FastAPI
- Parsing d'historiques de mains, calcul de stats (VPIP, PFR, C-bet, etc.)
- Auth JWT + clé API, PostgreSQL (Supabase) ou SQLite en local
- Worker de recalcul asynchrone des stats

**Frontend** — Vue 3 / Vite
- Tailwind CSS, ApexCharts, Axios

## Démarrage rapide

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows  (source .venv/bin/activate sous Linux/macOS)
pip install -r requirements.txt
cp .env.example .env        # puis renseigner les valeurs
uvicorn main:app --reload
```

API disponible sur `http://127.0.0.1:8000` (docs : `/docs`).

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local  # puis renseigner VITE_API_URL et VITE_GHOST_API_KEY
npm run dev
```

## Configuration

Aucun secret n'est versionné. Chaque partie fournit un `.env.example` listant les variables attendues :

- `backend/.env.example` — base de données, Supabase, secrets JWT / API, CORS
- `frontend/.env.example` — URL de l'API et clé Ghost

## Structure

```
backend/    API FastAPI, parser, services de stats, migrations
frontend/   application Vue 3
```
