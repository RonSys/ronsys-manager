# 🔐 Manager RonSys — Documentación de Arquitectura

> **Panel de Administración Central del ecosistema RonSys**
> Gestor de proyectos, deploys, whitelist y reverse proxy global
>
> **URL:** https://manager.ronsyserp.com
> **Carpeta:** `~/docker/manager/`
> **Estado:** ✅ Migrando de Jinja2 a React (SPA)

---

## Esquema General de la Infraestructura

```
Internet → Cloudflare (SSL/TLS Flexible) → VPS :80 → manager-nginx-1 (host)
 │
 ├── manager.ronsyserp.com    → :5000 → FastAPI + React SPA 🆕
 ├── ronsyserp.com            → :8081 → IaaS Frontend (React)
 ├── cevicheriaelsegoviano... → :3000 → Segoviano (Next.js)
 ├── transformacionesdigitales... → :8080 → Web Landing
 ├── stratify.ronsyserp.com   → :8082 → Stratify Frontend
 └── gestion-examenes...      → :3099 → Extractor
```

---

## Stack Tecnológico

| Componente | Tecnología | Estado |
|---|---|---|
| **Backend** | **FastAPI** (Python 3.12 + SQLAlchemy async) | ✅ Producción |
| **Frontend** | **React 18 + Vite + TypeScript + TailwindCSS 4** | ✅ Nueva SPA |
| ~~Frontend legacy~~ | ~~Jinja2 Templates~~ | 🚧 En migración |
| **Base de datos** | PostgreSQL 16 | ✅ Producción |
| **Auth** | JWT + bcrypt + TOTP 2FA + Recovery Codes | ✅ |
| **Docker SDK** | `docker-py` — control de contenedores | ✅ |
| **Nginx** | Reverse proxy global (host network) | ✅ |
| **Monitoreo** | Health checks + Logs | ✅ |

---

## 🗂️ Estructura del Proyecto

```
manager/
├── backend/                   ← 🧠 FastAPI API
│   ├── src/
│   │   ├── main.py           ← Rutas y lógica (FastAPI)
│   │   ├── auth.py           ← JWT, TOTP, bcrypt
│   │   ├── db.py             ← Modelos SQLAlchemy
│   │   ├── docker_client.py  ← Docker SDK wrapper
│   │   ├── seed.py           ← Datos iniciales
│   │   ├── templates/        ← 🚧 Jinja2 (legacy, migrando)
│   │   └── static/           ← CSS legacy
│   ├── tests/                ← Tests pytest
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                  ← ⚛️ React SPA (nuevo)
│   ├── src/
│   │   ├── components/       ← Sidebar, AppLayout
│   │   ├── pages/            ← Login, Dashboard, Admin, Whitelist, Audit
│   │   ├── contexts/         ← AuthContext
│   │   ├── services/         ← API client
│   │   └── types/            ← TypeScript interfaces
│   ├── dist/                 ← Build estático (servido por nginx)
│   ├── package.json
│   └── vite.config.ts
├── devops/                    ← 🔧 Infraestructura
│   ├── nginx/
│   │   ├── conf.d/           ← ronsyserp.com.conf (reverse proxy)
│   │   └── html/             ← Páginas estáticas
│   ├── postgres/             ← Docker compose de BD
│   └── scripts/              ← WireGuard, fail2ban, rotate-secrets
├── docker-compose.yml         ← Orquestación principal
├── .env.example
├── .gitignore
└── README.md
```

---

## 🔷 Componentes del Sistema

### Backend (FastAPI)

45 endpoints organizados en:

| Grupo | Rutas | Función |
|---|---|---|
| Auth | `/login`, `/login/2fa`, `/register`, `/logout` | Autenticación + 2FA |
| Dashboard | `/dashboard` | Panel principal con proyectos |
| Containers | `/containers/{name}/{start\|stop\|restart\|logs}` | Control Docker |
| Projects | `/projects/{name}/{start\|stop\|restart}` | Control de proyectos |
| Admin | `/admin`, `/admin/users/*`, `/admin/projects/*` | Gestión de usuarios y proyectos |
| Whitelist | `/admin/whitelist/*` | IP whitelist dinámica |
| 2FA | `/admin/2fa/*` | Configuración 2FA |
| Audit | `/admin/audit` | Log de auditoría |

### Frontend (React SPA) 🆕

| Página | Ruta | Estado |
|---|---|---|
| Login | `/login` | ✅ |
| 2FA | `/login/2fa` | ✅ |
| Registro | `/register` | ✅ |
| Dashboard | `/dashboard` | ✅ |
| Admin | `/admin` | ✅ |
| Whitelist | `/admin/whitelist` | ✅ |
| Auditoría | `/admin/audit` | ✅ |
| Container Logs | `/containers/{name}/logs` | 🚧 Pendiente |
| Configuración 2FA | `/admin/2fa` | 🚧 Pendiente |

---

## 🔐 Seguridad

| Medida | Implementación |
|---|---|
| **Autenticación** | JWT con cookies HttpOnly + SameSite=Lax |
| **2FA** | TOTP (Google Authenticator) + Recovery Codes |
| **CSRF** | HMAC + Referer check (backend) |
| **IP Whitelist** | Doble capa: nginx (hard block) + app (whitelist.json) |
| **Rate Limit** | 10 intentos / 60s por IP |
| **Fail2Ban** | Script `setup-fail2ban.sh` |
| **WireGuard VPN** | Script `setup-wireguard.sh` |
| **HSTS** | Cabecera activa |
| **Modo degradado** | Bloquea todo acceso no crítico ante ataques |
| **Notificaciones** | Telegram + Email (alertas de seguridad) |

### Capa 1: Nginx (hard block)
```nginx
allow 181.66.176.7;      # Rony — laptop IPv4
allow 2001:1388:1761:...  # Rony — rango IPv6
deny all;                  # Resto bloqueado
```

### Capa 2: App (whitelist.json)
Panel `/admin/whitelist` en la UI. Persiste en `/api/whitelist/whitelist.json`.

---

## 🚀 Despliegue

```bash
# 1. Ir a la carpeta
cd ~/docker/manager

# 2. Copiar .env desde no-git/
cp no-git/.env .env

# 3. Construir frontend React
cd frontend && npm ci && npm run build && cd ..

# 4. Construir backend
docker compose build manager

# 5. Levantar todo
docker compose up -d

# 6. Sembrar datos (solo primera vez)
docker compose exec manager python src/seed.py
```

### Actualizar frontend (React) solo
```bash
cd ~/docker/manager/frontend
npm run build
sudo docker exec manager-nginx-1 nginx -s reload
```

---

## 🔁 Flujo de Replicación: QA → Producción

```bash
# En servidor local:
rsync -avz rony@VPS:~/docker/manager/ ~/docker/manager/ \
  --exclude=no-git --exclude=.env --exclude=node_modules

# Ajustar .env y levantar
cd ~/docker/manager && cp no-git/.env .env
docker compose up -d
```

### Checklist de replicación

- [ ] PostgreSQL 16 accesible
- [ ] JWT_SECRET generado
- [ ] Puerto `5000` libre
- [ ] Docker socket montado (`/var/run/docker.sock`)
- [ ] Carpeta `~/docker` accesible
- [ ] DNS configurado
- [ ] Whitelist actualizada

---

## 📌 Notas importantes

### Puerto 80 en modo host
`manager-nginx-1` usa `network_mode: host`. Escucha directo en puerto 80 del VPS.

### Cloudflare modo Flexible
SSL termina en Cloudflare → VPS en HTTP. Para Full Strict: generar cert en `no-git/ssl/`.

### Logs
```bash
docker exec manager-nginx-1 tail -f /var/log/nginx/manager.access.log
docker logs manager-manager-1 -f
```
