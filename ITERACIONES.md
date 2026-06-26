# 🔐 Manager RonSys — Documentación de Arquitectura

> **Panel de Administración Central del ecosistema RonSys**
> Gestor de proyectos, deploys, whitelist y reverse proxy global
>
> **URL:** https://manager.ronsyserp.com
> **Carpeta:** `~/docker/manager/`
> **Propósito:** Este VPS es el entorno de **pruebas como producción (pre-prod)**.
> El servidor local funciona como **QA** con esta misma estructura replicable.

---

## Esquema General de la Infraestructura

```
Internet → Cloudflare (SSL/TLS Flexible) → VPS :80 → manager-nginx-1 (host)
                                                          │
                                                          ├── manager.ronsyserp.com        → :5000 (Flask App)
                                                          ├── ronsyserp.com                → :8081 (IaaS Frontend)
                                                          ├── cevicheriaelsegoviano...     → :3000 (Segoviano Next.js)
                                                          ├── transformacionesdigitales... → :8080 (Web Landing)
                                                          ├── stratify.ronsyserp.com       → :8082 (Stratify Frontend)
                                                          └── gestion-examenes...          → :3099 (Extractor)
```

---

## 🔷 Iteración 1: Manager App (Flask + PostgreSQL)

### Propósito
Servicio central para gestionar el ecosistema: autenticación, CRUD de proyectos, logs de contenedores, whitelist dinámica.

### Stack
| Componente | Tecnología |
|---|---|
| Backend | Python + Flask + SQLAlchemy (async) |
| Base de datos | PostgreSQL 16 (autenticación y sesiones) |
| Autenticación | JWT + bcrypt |
| Docker SDK | `docker-py` — control de contenedores desde la app |
| Frontend | Jinja2 Templates + TailwindCSS |

### Archivos clave
```
manager/
├── app.py              # Aplicación Flask principal
├── auth.py             # Login, registro, JWT
├── db.py               # Modelos SQLAlchemy
├── docker_client.py    # Integración con Docker SDK
├── seed.py             # Datos iniciales
├── Dockerfile          # Imagen del manager
├── docker-compose.yml  # Orquestación completa
├── requirements.txt    # Dependencias Python
├── templates/          # Jinja2 views (login, dashboard, admin)
├── static/             # CSS, JS, assets
├── secrets/            # JWT secret (gitignored)
├── scripts/            # init-secrets.sh, rotate-secrets.sh, etc.
├── logs/               # Logs de acceso
└── tests/              # Tests unitarios
```

### Cómo desplegar (QA o Producción)

```bash
# 1. Ir a la carpeta
cd ~/docker/manager

# 2. Crear secrets iniciales
bash scripts/init-secrets.sh

# 3. Levantar servicios
docker compose up -d

# 4. Verificar
curl http://localhost:5000/health

# 5. Sembrar datos iniciales (admin y proyectos)
docker compose exec manager python seed.py
```

### Puertos
| Servicio | Puerto Host | Uso |
|---|---|---|
| manager | `5000` | Flask backend |
| postgres-auth | `127.0.0.1:5433` | Base de datos (solo localhost) |

---

## 🔷 Iteración 2: Nginx Reverse Proxy Global (manager-nginx-1)

### Propósito
Único punto de entrada al VPS. Enruta cada subdominio al contenedor correcto usando `network_mode: host`.

### Archivo clave
```
manager/nginx/conf.d/ronsyserp.com.conf
```

### Subdominios enrutados

| Subdominio | Proxy Pass | Contenedor Destino |
|---|---|---|
| `manager.ronsyserp.com` → `/` | `127.0.0.1:5000` | manager-manager-1 |
| `manager.ronsyserp.com` → `/api/iaas/` | `127.0.0.1:8000` | iaas-backend-prod |
| `manager.ronsyserp.com` → `/api/segoviano/` | `127.0.0.1:3000` | segoviano-frontend-1 |
| `ronsyserp.com` / `www.ronsyserp.com` | `127.0.0.1:8081` | iaas-frontend-prod |
| `cevicheriaelsegoviano.ronsyserp.com` → `/` | `127.0.0.1:3000` | segoviano-frontend-1 |
| `cevicheriaelsegoviano.ronsyserp.com` → `/api/` | `127.0.0.1:8085` | devops-nginx-1 → devops-backend-1 |
| `segoviano.ronsyserp.com` | `127.0.0.1:3000` | segoviano-frontend-1 |
| `transformacionesdigitales.ronsyserp.com` → `/` | `127.0.0.1:8080` | pagina_web_frontend |
| `transformacionesdigitales.ronsyserp.com` → `/api/` | `127.0.0.1:8001` | pagina_web_backend |
| `gestion-examenes.ronsyserp.com` | `127.0.0.1:3099` | emo-gestion-examenes |
| `stratify.ronsyserp.com` | `127.0.0.1:8082` | stratify-frontend |

### Cómo desplegar

```bash
# 1. El contenedor ya se levanta con docker compose up -d (servicio nginx)
# 2. Para recargar configuración tras cambios:
docker exec manager-nginx-1 nginx -s reload

# 3. Para probar la sintaxis antes de recargar:
docker exec manager-nginx-1 nginx -t
```

### ⚠️ Regla de oro para agregar un nuevo proyecto

Cada vez que despliegues un nuevo proyecto en este VPS:

1. El contenedor debe exponer un puerto único en `127.0.0.1`
2. Agregar un bloque `server` en `ronsyserp.com.conf` con el subdominio
3. Agregar el registro DNS tipo A en Cloudflare apuntando a la IP del VPS
4. Recargar nginx: `docker exec manager-nginx-1 nginx -s reload`

---

## 🔷 Iteración 3: IP Whitelist y Seguridad

### Propósito
Restringir el acceso a `manager.ronsyserp.com` solo a IPs autorizadas (Rony y co-admin futuro).

### Implementación

La whitelist se aplica en **dos capas**:

#### Capa 1: Nginx (hard block)
```nginx
# En manager/nginx/conf.d/ronsyserp.com.conf
allow 181.66.176.7;              # Rony — laptop IPv4
allow 2001:1388:1761:1cdf::/64;  # Rony — rango IPv6
allow 10.0.0.0/24;               # VPN futura
deny all;                         # Resto del mundo bloqueado
```

#### Capa 2: App (whitelist.json)
- Panel `/admin/whitelist` en la app de manager
- Persiste en `/api/whitelist/whitelist.json`

### Cloudflare Integration

```nginx
# Las IPs reales del cliente se restauran así:
set_real_ip_from 173.245.48.0/20;
...
real_ip_header CF-Connecting-IP;
```

Esto evita que nginx vea las IPs de Cloudflare en lugar de la IP real del cliente.

### Cómo actualizar la whitelist

#### Opción 1 — Manual (nginx)
```bash
# 1. Editar el archivo
nano ~/docker/manager/nginx/conf.d/ronsyserp.com.conf

# 2. Buscar el bloque "IP Whitelist" y cambiar las IPs

# 3. Verificar sintaxis y recargar
docker exec manager-nginx-1 nginx -t
docker exec manager-nginx-1 nginx -s reload
```

#### Opción 2 — Desde el panel web
- Ir a `https://manager.ronsyserp.com/admin/whitelist`
- Agregar/quitar IPs desde la UI
- El panel ejecuta el reload automáticamente

#### Opción 3 — Script rápido (emergencia)
```bash
# Backup automático con timestamp
cp ~/docker/manager/nginx/conf.d/ronsyserp.com.conf{,.bak.$(date +%Y%m%d_%H%M%S)}

# Editar in-place
sed -i 's/allow OLD_IP;/allow NEW_IP;/' ~/docker/manager/nginx/conf.d/ronsyserp.com.conf

# Recargar
docker exec manager-nginx-1 nginx -t && docker exec manager-nginx-1 nginx -s reload
```

### Seguridad adicional

| Medida | Implementación |
|---|---|
| Fail2Ban | `scripts/setup-fail2ban.sh` — monitorea access.log |
| VPN | WireGuard preparado (`scripts/setup-wireguard.sh`) |
| SSL/TLS | Cloudflare maneja SSL externamente (modo Flexible) |
| HSTS | Cabecera activa: `Strict-Transport-Security` |
| IP bloqueada | Página `vpn-required.html` con instrucciones |

---

## 🔁 Flujo de Replicación: QA → Producción

### Escenario: Desplegar en servidor local (QA)

```bash
# En el servidor local:
# 1. Clonar la estructura
scp -r rony@VPS:~/docker/manager ~/docker/

# 2. Ajustar dominios locales (ej: manager.qa.ronsyserp.com)
#    o usar IP directa

# 3. Cambiar en docker-compose.yml:
#    - PostgreSQL passwords
#    - JWT_SECRET
#    - Puerto expuesto si hay conflicto

# 4. Crear secrets
bash ~/docker/manager/scripts/init-secrets.sh

# 5. Levantar
cd ~/docker/manager && docker compose up -d

# 6. Sembrar datos
docker compose exec manager python seed.py
```

### Checklist de replicación

- [ ] PostgreSQL 16 corriendo y accesible
- [ ] JWT_SECRET generado y montado como secreto Docker
- [ ] Puerto `5000` libre en el host
- [ ] Docker socket montado (`/var/run/docker.sock`)
- [ ] Carpeta `~/docker` montada para acceso a proyectos
- [ ] Nginx config validado (`nginx -t`)
- [ ] DNS apuntando (si aplica)
- [ ] Whitelist actualizada con IPs del entorno QA

---

## 📁 Estructura completa del proyecto

```
manager/
├── app.py                     # Flask app principal
├── auth.py                    # Login, JWT, registro
├── db.py                      # Modelos SQLAlchemy
├── docker_client.py           # Docker SDK wrapper
├── seed.py                    # Seed data
├── Dockerfile                 # Imagen Docker
├── docker-compose.yml         # Orquestación
├── requirements.txt           # Python deps
├── .dockerignore
├── ITERACIONES.md             # Este archivo 📄
│
├── app/                       # Módulos adicionales
│   └── whitelist/
│       └── whitelist.json     # IPs autorizadas (app-level)
│
├── nginx/
│   ├── conf.d/
│   │   └── ronsyserp.com.conf # ✅ Config principal (editame)
│   ├── html/                  # Páginas estáticas
│   │   ├── vpn-required.html
│   │   └── cevicheriaelsegoviano/
│   ├── ssl/                   # Certs (futuro Full Strict)
│   └── docker-compose.yml     # Nginx standalone (si aplica)
│
├── templates/                 # Jinja2 templates
├── static/                    # Assets frontend
├── secrets/                   # JWT secret (gitignored)
├── scripts/                   # Utilidades
│   ├── init-secrets.sh
│   ├── rotate-secrets.sh
│   ├── setup-fail2ban.sh
│   ├── setup-wireguard.sh
│   └── emergency-token.sh
├── logs/                      # Manager access logs
├── postgres-auth/             # Init scripts DB
└── tests/                     # Tests
```

---

## 📌 Notas importantes

### Puerto 80 en modo host
El contenedor `manager-nginx-1` usa `network_mode: host`, lo que significa que **escucha directamente en el puerto 80 del VPS**. No hay port mapping. Esto permite que nginx vea las IPs reales de los clientes y funcione como reverse proxy global.

### Cloudflare modo Flexible
Actualmente SSL termina en Cloudflare y la conexión Cloudflare → VPS va en HTTP plano. Para cambiar a **Full Strict**:
1. Generar certificado SSL local en `nginx/ssl/`
2. Descomentar el bloque SSL en la config
3. Cambiar modo en dashboard Cloudflare

### Logs de acceso
```bash
# Ver intentos de conexión al manager (útil para debug)
docker exec manager-nginx-1 tail -f /var/log/nginx/manager.access.log

# Ver errores de nginx
docker logs manager-nginx-1
```
