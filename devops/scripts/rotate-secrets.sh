#!/bin/bash
# ─── rotate-secrets.sh ─────────────────────────────────────────────────────────
# Rotación programada de JWT_SECRET para RonSys Manager.
#
# Uso:
#   ./scripts/rotate-secrets.sh              # Rotar ahora
#   ./scripts/rotate-secrets.sh --dry-run     # Solo mostrar qué haría
#   ./scripts/rotate-secrets.sh --help        # Esta ayuda
#
# Este script:
#   1. Genera un nuevo JWT_SECRET con openssl rand -hex 32
#   2. Lo escribe en secrets/jwt_secret.txt
#   3. Registra la rotación en el audit_log (curl al endpoint interno)
#   4. Notifica a los admins configurados
#   5. Reinicia el contenedor manager para aplicar el nuevo secret
# ───────────────────────────────────────────────────────────────────────────────

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
SECRETS_DIR="$PROJECT_DIR/secrets"
SECRET_FILE="$SECRETS_DIR/jwt_secret.txt"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"
MANAGER_CONTAINER="manager-manager-1"

# Configuración
MANAGER_URL="${MANAGER_URL:-http://localhost:5000}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@ronsyserp.com}"
AUDIT_API="${MANAGER_URL}/api/audit/log"
NOTIFY_API="${MANAGER_URL}/api/notifications/send"
API_TOKEN="${API_TOKEN:-}"  # Opcional: API token para autenticar las llamadas

# Colores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

log_info()  { echo -e "${GREEN}[INFO]${NC}  $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

show_help() {
    cat <<EOF
rotate-secrets.sh — Rotar JWT_SECRET para RonSys Manager

Uso: $0 [--dry-run] [--help]

Opciones:
  --dry-run   Mostrar qué se haría sin ejecutar cambios
  --help      Mostrar esta ayuda

Variables de entorno:
  MANAGER_URL     URL base del manager (default: http://localhost:5000)
  ADMIN_EMAIL     Email del admin que ejecuta la rotación
  API_TOKEN       Token opcional para autenticar llamadas API
EOF
    exit 0
}

# Parse arguments
DRY_RUN=false
for arg in "$@"; do
    case "$arg" in
        --help|-h) show_help ;;
        --dry-run) DRY_RUN=true ;;
        *) log_error "Argumento desconocido: $arg"; show_help ;;
    esac
done

# ─── Pre-flight checks ────────────────────────────────────────────────────────

if [ ! -f "$DOCKER_COMPOSE_FILE" ]; then
    log_error "No se encuentra docker-compose.yml en $PROJECT_DIR"
    exit 1
fi

if ! command -v openssl &>/dev/null; then
    log_error "openssl no está instalado"
    exit 1
fi

if ! command -v curl &>/dev/null; then
    log_error "curl no está instalado"
    exit 1
fi

# ─── Step 1: Generate new secret ──────────────────────────────────────────────

log_info "Generando nuevo JWT_SECRET..."
NEW_SECRET=$(openssl rand -hex 32)

if [ -z "$NEW_SECRET" ]; then
    log_error "Fallo al generar el secret"
    exit 1
fi

log_info "Nuevo JWT_SECRET: ${NEW_SECRET:0:16}...${NEW_SECRET: -16}"
log_info "Longitud: ${#NEW_SECRET} caracteres hex"

if [ "$DRY_RUN" = true ]; then
    log_warn "[DRY-RUN] Se escribiría a $SECRET_FILE"
else
    # ─── Step 2: Write secret file ───────────────────────────────────────────
    mkdir -p "$SECRETS_DIR"
    echo -n "$NEW_SECRET" > "$SECRET_FILE"
    chmod 600 "$SECRET_FILE"
    log_info "Secret escrito en $SECRET_FILE"
fi

# ─── Step 3: Register in audit_log ────────────────────────────────────────────

ROTATION_TIMESTAMP=$(date -u +"%Y-%m-%d %H:%M UTC")
AUDIT_PAYLOAD=$(cat <<EOF
{
    "action": "jwt_secret_rotation",
    "target_type": "system",
    "target_name": "jwt_secret",
    "details": "JWT_SECRET rotado el ${ROTATION_TIMESTAMP} por script rotate-secrets.sh"
}
EOF
)

if [ "$DRY_RUN" = true ]; then
    log_warn "[DRY-RUN] Se registraría en audit_log:"
    echo "    POST $AUDIT_API"
    echo "    Payload: $AUDIT_PAYLOAD"
else
    log_info "Registrando rotación en audit_log..."
    AUDIT_RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" \
        -X POST "$AUDIT_API" \
        -H "Content-Type: application/json" \
        ${API_TOKEN:+-H "Authorization: Bearer $API_TOKEN"} \
        -d "$AUDIT_PAYLOAD" 2>/dev/null || echo "fail")

    if [ "$AUDIT_RESPONSE" = "200" ] || [ "$AUDIT_RESPONSE" = "201" ]; then
        log_info "Rotación registrada en audit_log (HTTP $AUDIT_RESPONSE)"
    else
        log_warn "No se pudo registrar en audit_log (HTTP $AUDIT_RESPONSE). Continuando..."
    fi
fi

# ─── Step 4: Notify admins ───────────────────────────────────────────────────

NOTIFY_PAYLOAD=$(cat <<EOF
{
    "title": "🔐 Rotación de JWT_SECRET",
    "message": "JWT_SECRET rotado el ${ROTATION_TIMESTAMP}.\\nEjecutado por: ${ADMIN_EMAIL}\\nTodos los tokens existentes han sido invalidados — los usuarios deben iniciar sesión de nuevo.",
    "channel": "telegram"
}
EOF
)

if [ "$DRY_RUN" = true ]; then
    log_warn "[DRY-RUN] Se notificaría a admins:"
    echo "    POST $NOTIFY_API"
    echo "    Payload: $NOTIFY_PAYLOAD"
else
    log_info "Notificando a admins..."
    NOTIFY_RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" \
        -X POST "$NOTIFY_API" \
        -H "Content-Type: application/json" \
        ${API_TOKEN:+-H "Authorization: Bearer $API_TOKEN"} \
        -d "$NOTIFY_PAYLOAD" 2>/dev/null || echo "fail")

    if [ "$NOTIFY_RESPONSE" = "200" ] || [ "$NOTIFY_RESPONSE" = "201" ]; then
        log_info "Notificación enviada (HTTP $NOTIFY_RESPONSE)"
    else
        log_warn "No se pudo notificar a admins (HTTP $NOTIFY_RESPONSE). Continuando..."
    fi
fi

# ─── Step 5: Restart manager container ────────────────────────────────────────

if [ "$DRY_RUN" = true ]; then
    log_warn "[DRY-RUN] Se reiniciaría el contenedor manager: docker compose -f $DOCKER_COMPOSE_FILE restart manager"
else
    log_info "Reiniciando contenedor manager..."

    # Try docker compose first, then docker-compose
    if command -v docker &>/dev/null; then
        if docker compose version &>/dev/null; then
            log_info "Usando 'docker compose'..."
            docker compose -f "$DOCKER_COMPOSE_FILE" restart manager
        elif docker-compose --version &>/dev/null; then
            log_info "Usando 'docker-compose'..."
            docker-compose -f "$DOCKER_COMPOSE_FILE" restart manager
        else
            log_error "docker compose no disponible. Reinicia manualmente."
            exit 1
        fi
    else
        log_error "Docker no está disponible. Reinicia manualmente el contenedor."
        exit 1
    fi

    # Wait for container to be healthy
    log_info "Esperando que el contenedor manager esté listo..."
    sleep 3

    for i in $(seq 1 10); do
        if curl -s -o /dev/null -w "" "$MANAGER_URL/" 2>/dev/null; then
            log_info "✅ Manager reiniciado y respondiendo correctamente"
            break
        fi
        if [ "$i" -eq 10 ]; then
            log_warn "Manager no responde después de 10 intentos. Verifica manualmente."
        fi
        sleep 2
    done

    log_info "✅ Rotación completada exitosamente"
    echo ""
    echo -e "${CYAN}┌─────────────────────────────────────────────────────────────┐${NC}"
    echo -e "${CYAN}│${NC}  🔐 JWT_SECRET rotado: ${ROTATION_TIMESTAMP}"
    echo -e "${CYAN}│${NC}  ⚡ Todos los tokens anteriores han sido invalidados"
    echo -e "${CYAN}│${NC}  👤 Los usuarios deben iniciar sesión de nuevo"
    echo -e "${CYAN}└─────────────────────────────────────────────────────────────┘${NC}"
fi
