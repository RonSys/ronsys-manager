# RonSys Manager 🔐

> **Panel de Administración Central del ecosistema RonSys**
> Gestor de proyectos, deploys, whitelist y reverse proxy global

**URL:** https://manager.ronsyserp.com

---

## Stack

| Capa | Tecnología |
|------|-----------|
| Backend | **FastAPI** (Python 3.12 + SQLAlchemy async) |
| Frontend | **React 18** + Vite + TypeScript + TailwindCSS 4 🆕 |
| Legacy | ~~Jinja2 Templates~~ (en migración) |
| Base de datos | **PostgreSQL 16** |
| Auth | JWT + bcrypt + **TOTP 2FA** + Recovery Codes |
| Docker SDK | `docker-py` — control de contenedores |
| Proxy | **Nginx** (host network, reverse proxy global) |

---

## Estructura

```
manager/
├── backend/                 ← 🧠 FastAPI API
│   ├── src/
│   │   ├── main.py         ← Rutas (45 endpoints)
│   │   ├── auth.py         ← JWT, TOTP, bcrypt
│   │   ├── db.py           ← Modelos SQLAlchemy
│   │   ├── docker_client.py← Docker SDK wrapper
│   │   ├── templates/      ← 🚧 Jinja2 legacy
│   │   └── static/         ← CSS legacy
│   ├── tests/               ← 🧪 41 tests (pytest)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                ← ⚛️ React SPA (nuevo)
│   ├── src/
│   │   ├── components/     ← Sidebar, AppLayout
│   │   ├── pages/          ← Login, Dashboard, Admin, Whitelist, Audit
│   │   ├── contexts/       ← AuthContext
│   │   └── services/       ← API client
│   ├── dist/               ← Build estático
│   └── package.json
├── devops/                  ← 🔧 Infraestructura
│   ├── nginx/              ← conf.d, html, ssl (en no-git/)
│   ├── postgres/           ← Docker compose de BD
│   └── scripts/            ← WireGuard, fail2ban, rotate-secrets
├── docs/                    ← 📚 Documentación
│   ├── ITERACIONES.md      ← Arquitectura completa
│   └── stories/            ← Gherkin (10 historias)
├── no-git/                  ← ⛔ Local (no subir)
├── docker-compose.yml       ← Orquestación
├── .env.example
└── .gitignore
```

---

## Inicio rápido

```bash
# 1. Clonar
git clone https://github.com/RonSys/ronsys-manager.git
cd ronsys-manager

# 2. Configurar entorno
cp no-git/.env .env 2>/dev/null || cp .env.example .env

# 3. Construir frontend React
cd frontend && npm ci && npm run build && cd ..

# 4. Construir backend
docker compose build manager

# 5. Levantar todo
docker compose up -d

# 6. Sembrar datos (solo primera vez)
docker compose exec manager python src/seed.py
```

---

## Tests

```bash
cd backend
pip install -r requirements.txt
PYTHONPATH=src python3 -m pytest tests/ -v
```

---

## Documentación

- [`docs/ITERACIONES.md`](docs/ITERACIONES.md) — Arquitectura completa
- [`docs/stories/gherkin-manager.md`](docs/stories/gherkin-manager.md) — 10 historias Gherkin

---

## Desarrollado por

[RonSysERP](https://transformacionesdigitales.ronsyserp.com)
