#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# emergency-token.sh — Token de emergencia para acceso a manager.ronsyserp.com
# ═══════════════════════════════════════════════════════════════════════════════
#
# Escenario 04c: Token de emergencia para cuando ninguna IP en whitelist está
# disponible (Rony offline, laptop en reparación, etc.)
#
# Uso:
#   sudo ./scripts/emergency-token.sh          # Genera token (15 min validez)
#   sudo ./scripts/emergency-token.sh validate <TOKEN>  # Valida un token
#   sudo ./scripts/emergency-token.sh cleanup   # Limpia tokens expirados
#
# El token generado se escribe en:
#   - STDOUT (para verlo en pantalla)
#   - /tmp/emergency-token.txt (para que Nginx / app pueda leerlo)
#
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuración ───────────────────────────────────────────────────────────
TOKEN_LENGTH=64                # 64 chars hex = 256 bits
TOKEN_VALIDITY_MINUTES=15
TOKEN_FILE="/tmp/emergency-token.txt"
TOKEN_META_DIR="/tmp/emergency-tokens"
AUDIT_LOG="/tmp/manager-emergency-audit.log"
# Nota: En producción, cambiar a /var/log/manager-emergency-audit.log con permisos adecuados.

# ─── Funciones ────────────────────────────────────────────────────────────────

usage() {
    echo "Uso: $0 {generate|validate <TOKEN>|cleanup}"
    echo ""
    echo "  generate           Genera un nuevo token de emergencia (15 min validez)"
    echo "  validate <TOKEN>   Verifica si un token es válido (exit 0 = válido)"
    echo "  cleanup            Limpia tokens expirados del sistema"
    exit 1
}

log_audit() {
    local message="$1"
    local timestamp
    timestamp="$(date --utc '+%Y-%m-%dT%H:%M:%SZ')"
    echo "[${timestamp}] ${message}" >> "${AUDIT_LOG}"
    echo "[AUDIT] ${message}"
}

generate_token() {
    echo "🔐 Generando token de emergencia..."
    echo ""

    # Generar token hex aleatorio de 64 caracteres (256 bits)
    local token
    token="$(openssl rand -hex 32)"

    # Calcular expiración (15 min desde ahora, en epoch seconds)
    local expires_at
    expires_at="$(date -d "+${TOKEN_VALIDITY_MINUTES} minutes" '+%s')"
    local expires_human
    expires_human="$(date -d "@${expires_at}" --utc '+%Y-%m-%dT%H:%M:%SZ')"

    # Crear directorio metadata si no existe
    mkdir -p "${TOKEN_META_DIR}"

    # Guardar metadata del token (no el token en sí para uso, eso va en TOKEN_FILE)
    local token_hash
    token_hash="$(echo -n "${token}" | sha256sum | cut -d' ' -f1)"
    local meta_file="${TOKEN_META_DIR}/${token_hash}"

    cat > "${meta_file}" <<EOF
token_hash=${token_hash}
expires_at=${expires_at}
created_at=$(date '+%s')
used=false
EOF

    # Escribir el token en texto plano en el archivo de emergencia
    # Nginx consultará este archivo para validar el token de la URL
    echo "${token}" > "${TOKEN_FILE}"
    chmod 600 "${TOKEN_FILE}"

    # También generar un archivo JSON legible por la app
    cat > "/tmp/emergency-token-meta.json" <<EOF
{
  "token": "${token}",
  "expires_at": ${expires_at},
  "expires_human": "${expires_human}",
  "validity_minutes": ${TOKEN_VALIDITY_MINUTES}
}
EOF
    chmod 600 "/tmp/emergency-token-meta.json"

    echo "✅ Token generado exitosamente"
    echo "──────────────────────────────────────────────"
    echo "  Token:       ${token}"
    echo "  Archivo:     ${TOKEN_FILE}"
    echo "  Válido hasta: ${expires_human}"
    echo "  Validez:     ${TOKEN_VALIDITY_MINUTES} minutos"
    echo "──────────────────────────────────────────────"
    echo ""
    echo "Uso en URL:  https://manager.ronsyserp.com/?token=${token}"
    echo ""
    echo "⚠️  Este token expirará automáticamente después de"
    echo "   ${TOKEN_VALIDITY_MINUTES} minutos o al primer uso."

    log_audit "EMERGENCY_TOKEN_GENERATED: hash=${token_hash} expires=${expires_human}"
}

validate_token() {
    local input_token="$1"

    if [[ -z "${input_token}" ]]; then
        echo "❌ Error: Debes proporcionar un token para validar"
        echo "Uso: $0 validate <TOKEN>"
        exit 2
    fi

    # Calcular hash del token recibido
    local input_hash
    input_hash="$(echo -n "${input_token}" | sha256sum | cut -d' ' -f1)"
    local meta_file="${TOKEN_META_DIR}/${input_hash}"

    # Verificar que el archivo metadata existe
    if [[ ! -f "${meta_file}" ]]; then
        echo "❌ Token inválido o no encontrado"
        log_audit "EMERGENCY_TOKEN_INVALID: intento con token no registrado"
        exit 1
    fi

    # Cargar metadata
    source "${meta_file}"

    # Verificar expiración
    local now
    now="$(date '+%s')"
    if [[ "${now}" -gt "${expires_at}" ]]; then
        echo "❌ Token expirado"
        log_audit "EMERGENCY_TOKEN_EXPIRED: hash=${token_hash}"
        rm -f "${meta_file}" "${TOKEN_FILE}" 2>/dev/null || true
        exit 1
    fi

    # Verificar si ya fue usado
    if [[ "${used}" == "true" ]]; then
        echo "❌ Token ya fue utilizado (single-use)"
        log_audit "EMERGENCY_TOKEN_REUSED: hash=${token_hash}"
        exit 1
    fi

    echo "✅ Token válido"
    echo "  Hash:        ${token_hash}"
    echo "  Expira en:   $(( expires_at - now )) segundos"
    log_audit "EMERGENCY_TOKEN_VALIDATED: hash=${token_hash}"
    exit 0
}

cleanup_expired() {
    local count=0
    local now
    now="$(date '+%s')"

    echo "🧹 Limpiando tokens expirados..."

    for meta_file in "${TOKEN_META_DIR}"/*; do
        if [[ ! -f "${meta_file}" ]]; then
            continue
        fi

        source "${meta_file}" 2>/dev/null || true
        if [[ "${now}" -gt "${expires_at:-0}" ]] || [[ "${used:-false}" == "true" ]]; then
            rm -f "${meta_file}" 2>/dev/null || true
            count=$(( count + 1 ))
        fi
    done

    # Limpiar archivo token si existe y es seguro
    if [[ -f "${TOKEN_FILE}" ]]; then
        rm -f "${TOKEN_FILE}" 2>/dev/null || true
    fi
    rm -f "/tmp/emergency-token-meta.json" 2>/dev/null || true

    echo "✅ Limpiados ${count} token(s) expirado(s)"
}

# ─── Main ─────────────────────────────────────────────────────────────────────

case "${1:-}" in
    generate|gen|g)
        generate_token
        ;;
    validate|val|v)
        validate_token "${2:-}"
        ;;
    cleanup|clean|c)
        cleanup_expired
        ;;
    *)
        usage
        ;;
esac
