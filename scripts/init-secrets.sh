#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# init-secrets.sh — Generación inicial de secrets para Docker Compose
# ═══════════════════════════════════════════════════════════════════════════════
#
# Escenario 02: JWT_SECRET como Docker secret seguro
#
# Este script genera los secrets necesarios para el proyecto manager:
#   - JWT_SECRET:  Clave HMAC para firmar tokens JWT (64 chars hex = 256 bits)
#
# Los secrets se almacenan en ./secrets/ con permisos 400 (solo lectura owner).
# Docker compose los monta como /run/secrets/<nombre> dentro del contenedor.
#
# Uso:
#   ./scripts/init-secrets.sh          # Genera secrets (si no existen, no sobrescribe)
#   ./scripts/init-secrets.sh --force  # Genera secrets (sobrescribe existentes)
#   ./scripts/init-secrets.sh show     # Muestra los secrets actuales
#
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuración ───────────────────────────────────────────────────────────
SECRETS_DIR="$(cd "$(dirname "$0")/.." && pwd)/secrets"
FORCE="${FORCE:-false}"

# ─── Colores para output ─────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# ─── Funciones ────────────────────────────────────────────────────────────────

info()    { echo -e "${GREEN}[INFO]${NC} $1"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
error()   { echo -e "${RED}[ERROR]${NC} $1"; }

usage() {
    echo "Uso: $0 [--force|show]"
    echo ""
    echo "  --force    Sobrescribe secrets existentes"
    echo "  show       Muestra los secrets actuales (sin --force)"
    exit 1
}

generate_secret() {
    local name="$1"
    local length="$2"
    local file="${SECRETS_DIR}/${name}.txt"

    if [[ -f "${file}" ]] && [[ "${FORCE}" != "true" ]]; then
        warn "Secret '${name}' ya existe en ${file} (usa --force para sobrescribir)"
        return 0
    fi

    # Si el archivo existe con permisos restrictivos (400), hay que eliminarlo primero
    # para poder sobrescribirlo (bash > redirection necesita write permiso en el archivo)
    if [[ -f "${file}" ]]; then
        chmod 600 "${file}" 2>/dev/null || true
        rm -f "${file}"
    fi

    openssl rand -hex "${length}" > "${file}"
    chmod 400 "${file}"

    info "✅ Secret '${name}' generado: ${file} ($(( length * 8 )) bits)"
}

show_secrets() {
    echo "📂 Secrets en ${SECRETS_DIR}:"
    echo "──────────────────────────────────────────────"
    for file in "${SECRETS_DIR}"/*.txt; do
        if [[ -f "${file}" ]]; then
            local name
            name="$(basename "${file}" .txt)"
            local value
            value="$(cat "${file}")"
            echo "  ${name}: ${value:0:16}... (${#value} chars)"
        fi
    done
    echo "──────────────────────────────────────────────"

    # Mostrar estado de permisos
    echo ""
    echo "🔒 Permisos:"
    for file in "${SECRETS_DIR}"/*.txt; do
        if [[ -f "${file}" ]]; then
            local perms
            perms="$(stat -c '%a' "${file}")"
            echo "  ${file}: ${perms}"
        fi
    done
}

# ─── Main ─────────────────────────────────────────────────────────────────────

case "${1:-}" in
    --force|-f)
        FORCE="true"
        ;;
    show)
        show_secrets
        exit 0
        ;;
    --help|-h)
        usage
        ;;
esac

# Crear directorio de secrets si no existe
mkdir -p "${SECRETS_DIR}"
info "📁 Directorio de secrets: ${SECRETS_DIR}"

# ─── Generar secrets ─────────────────────────────────────────────────────────
# JWT_SECRET: 32 bytes → 64 chars hex (256 bits HMAC)
generate_secret "jwt_secret" 32

echo ""
info "✅ Inicialización de secrets completada."
info "👉 Ejecuta 'docker compose up -d --build' para aplicar los cambios."
echo ""
echo "📋 Resumen:"
for file in "${SECRETS_DIR}"/*.txt; do
    if [[ -f "${file}" ]]; then
        name="$(basename "${file}" .txt)"
        echo "  /run/secrets/${name} ← ${file}"
    fi
done
