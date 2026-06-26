#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# setup-fail2ban.sh — Fail2Ban para manager (Fase 3 Seguridad)
# ═══════════════════════════════════════════════════════════════════════════════
# Uso:
#   ./setup-fail2ban.sh install       — Instala y configura fail2ban para manager
#   ./setup-fail2ban.sh status        — Verifica estado de los jails
#   ./setup-fail2ban.sh unban <ip>    — Desbanea una IP específica
#   ./setup-fail2ban.sh reload        — Recarga configuración
#   ./setup-fail2ban.sh whitelist <ip> [--reload] — Agrega IP a ignoreip y recarga
#
# Escenarios cubiertos: 04 (Fail2Ban para manager), 05 (Whitelist de IPs)
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuración ────────────────────────────────────────────────────────────
JAIL_NAME="manager-login"
FILTER_NAME="manager-login"
ACTION_NAME="nginx-manager"
NGINX_LOG_DIR="/var/log/nginx"
MANAGER_LOG="${NGINX_LOG_DIR}/manager.access.log"
FAIL2BAN_DIR="/etc/fail2ban"

# IPs de administradores (whitelist) — configurar según corresponda
ADMIN_IPS=(
    "127.0.0.1/8"      # localhost
    "190.232.218.103"   # Rony — laptop principal (España)
    "10.0.0.0/24"       # VPN WireGuard
)

# ─── Colores ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

info()  { echo -e "${CYAN}[INFO]${NC} $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}   $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
fail()  { echo -e "${RED}[FAIL]${NC} $*"; exit 1; }

# ─── Instalación ──────────────────────────────────────────────────────────────

cmd_install() {
    info "=== Instalando Fail2Ban para manager ==="

    # 1. Instalar fail2ban
    if ! command -v fail2ban-client &>/dev/null; then
        info "Instalando fail2ban..."
        sudo apt-get update -qq
        sudo apt-get install -y -qq fail2ban
        ok "fail2ban instalado."
    else
        ok "fail2ban ya está instalado."
    fi

    # 2. Asegurar que el directorio de logs de nginx existe
    info "Configurando log de manager..."
    sudo mkdir -p "${NGINX_LOG_DIR}"

    # 3. Crear filter
    info "Creando filter: ${FILTER_NAME}..."
    sudo tee "${FAIL2BAN_DIR}/filter.d/${FILTER_NAME}.conf" > /dev/null << 'FILTEREOF'
[Definition]
# Detecta intentos fallidos de login (POST /login con código 401)
failregex = ^<HOST> - - \[.*\] "POST /login HTTP/.*" 401
            ^<HOST> - - \[.*\] "POST /api/login HTTP/.*" 401
            ^<HOST> - - \[.*\] "POST /auth/login HTTP/.*" 401
            ^<HOST> - - \[.*\] "GET /admin HTTP/.*" 403$
# Ignora todos los demás (se usan los regex de arriba)
ignoreregex =
FILTEREOF
    ok "Filter creado: ${FAIL2BAN_DIR}/filter.d/${FILTER_NAME}.conf"

    # 4. Crear jail
    info "Creando jail: ${JAIL_NAME}..."
    local ignoreip_str
    ignoreip_str="$(IFS=' '; echo "${ADMIN_IPS[*]}")"

    sudo tee "${FAIL2BAN_DIR}/jail.d/manager.conf" > /dev/null << JAILCONF
# ═══════════════════════════════════════════════════════════════════════════════
# Jail para manager.ronsyserp.com — Fase 3 Seguridad
# ═══════════════════════════════════════════════════════════════════════════════
# Monitorea SOLO el access_log de manager, sin afectar otros dominios.
#
# Directivas:
#   maxretry = 5   — 5 intentos fallidos
#   findtime = 600 — en 10 minutos
#   bantime  = 3600 — baneo de 1 hora
# ═══════════════════════════════════════════════════════════════════════════════

[${JAIL_NAME}]
enabled   = true
filter    = ${FILTER_NAME}
logpath   = ${MANAGER_LOG}
maxretry  = 5
bantime   = 3600
findtime  = 600
ignoreip  = ${ignoreip_str}
action    = ${ACTION_NAME}
JAILCONF
    ok "Jail creado: ${FAIL2BAN_DIR}/jail.d/manager.conf"

    # 5. Crear action personalizada (usa iptables con chain dedicada)
    info "Creando action: ${ACTION_NAME}..."
    sudo tee "${FAIL2BAN_DIR}/action.d/${ACTION_NAME}.conf" > /dev/null << 'ACTIONEOF'
[Definition]

# Chain dedicada para manager (no afecta otros servicios)
actionstart = iptables -N fail2ban-manager 2>/dev/null || true
              iptables -A fail2ban-manager -j RETURN 2>/dev/null || true
              iptables -I INPUT -p tcp --dport 80 -j fail2ban-manager 2>/dev/null || true

actionstop = iptables -D INPUT -p tcp --dport 80 -j fail2ban-manager 2>/dev/null || true
             iptables -F fail2ban-manager 2>/dev/null || true
             iptables -X fail2ban-manager 2>/dev/null || true

actioncheck = iptables -n -L INPUT | grep -q "fail2ban-manager"

actionban = iptables -I fail2ban-manager 1 -s <ip> -j DROP

actionunban = iptables -D fail2ban-manager -s <ip> -j DROP

[Init]
ACTIONEOF
    ok "Action creada: ${FAIL2BAN_DIR}/action.d/${ACTION_NAME}.conf"

    # 6. Configurar logrotate para manager.access.log
    info "Configurando logrotate para manager.access.log..."
    sudo tee /etc/logrotate.d/manager-nginx > /dev/null << 'LOGROTATEEOF'
/var/log/nginx/manager.access.log {
    weekly
    rotate 12
    compress
    delaycompress
    missingok
    notifempty
    create 640 www-data adm
    postrotate
        if [ -f /var/run/fail2ban/fail2ban.pid ]; then
            fail2ban-client reload manager-login > /dev/null 2>&1 || true
        fi
    endscript
}
LOGROTATEEOF
    ok "Logrotate configurado."

    # 7. Iniciar/recargar fail2ban
    info "Iniciando fail2ban..."
    sudo systemctl enable fail2ban 2>/dev/null || true
    sudo systemctl restart fail2ban
    sleep 2

    # 8. Verificar
    if sudo fail2ban-client status "${JAIL_NAME}" &>/dev/null; then
        ok "Fail2Ban jail '${JAIL_NAME}' activo."
        cmd_status
    else
        fail "El jail '${JAIL_NAME}' no se activó. Revisa: sudo fail2ban-client status"
    fi

    # 9. Aviso sobre Nginx
    echo ""
    info "⚠️  IMPORTANTE: Asegúrate de que Nginx tenga configurado access_log para manager:"
    echo ""
    echo "  En el server block de manager.ronsyserp.com, agrega:"
    echo "    access_log /var/log/nginx/manager.access.log;"
    echo ""
    echo "  Luego recarga: docker exec manager-nginx-1 nginx -s reload"
    echo ""

    # 10. Registrar en audit log
    local audit_log="/home/rony/docker/manager/logs/audit.log"
    mkdir -p "$(dirname "${audit_log}")"
    echo "[$(date -Iseconds)] Fail2Ban: Instalado y configurado — jail=${JAIL_NAME}" | sudo tee -a "${audit_log}" >/dev/null 2>&1 || true
}

# ─── Estado ──────────────────────────────────────────────────────────────────

cmd_status() {
    info "=== Estado de Fail2Ban ==="
    echo ""

    if ! command -v fail2ban-client &>/dev/null; then
        fail "fail2ban no está instalado."
    fi

    if systemctl is-active --quiet fail2ban 2>/dev/null; then
        ok "Servicio fail2ban: 🟢 ACTIVO"
    else
        warn "Servicio fail2ban: 🔴 INACTIVO"
        echo "  Ejecuta: sudo systemctl start fail2ban"
        return
    fi
    echo ""

    # Estado del jail
    info "Jail: ${JAIL_NAME}"
    sudo fail2ban-client status "${JAIL_NAME}" 2>/dev/null || echo "  (jail no encontrado)"
    echo ""

    # Reglas iptables
    info "Reglas iptables (fail2ban-manager chain):"
    sudo iptables -n -L fail2ban-manager 2>/dev/null || echo "  (no hay reglas — chain no existe)"
    echo ""

    # Verificar log
    info "Log de manager:"
    if [[ -f "${MANAGER_LOG}" ]]; then
        local log_size
        log_size="$(sudo wc -l < "${MANAGER_LOG}" 2>/dev/null || echo "0")"
        echo "  Archivo: ${MANAGER_LOG}"
        echo "  Líneas:  ${log_size}"
        echo "  Últimas entradas:"
        sudo tail -3 "${MANAGER_LOG}" 2>/dev/null | sed 's/^/    /'
    else
        warn "  Archivo ${MANAGER_LOG} no existe."
        warn "  Asegúrate de configurar access_log en Nginx."
    fi
}

# ─── Desbaneo ────────────────────────────────────────────────────────────────

cmd_unban() {
    local ip="${1:-}"
    if [[ -z "$ip" ]]; then
        fail "Especifica una IP: ./setup-fail2ban.sh unban <ip>"
    fi
    info "Desbaneando IP: ${ip}..."
    sudo fail2ban-client set "${JAIL_NAME}" unbanip "${ip}" 2>/dev/null || {
        warn "No se pudo desbanear de ${JAIL_NAME}. Intentando en todos los jails..."
        sudo fail2ban-client unban "${ip}" 2>/dev/null || fail "No se pudo desbanear ${ip}"
    }
    ok "IP ${ip} desbaneada."
}

# ─── Recarga ─────────────────────────────────────────────────────────────────

cmd_reload() {
    info "Recargando configuración de fail2ban..."
    sudo fail2ban-client reload 2>/dev/null || sudo systemctl restart fail2ban
    sleep 2
    ok "Fail2Ban recargado."
    cmd_status
}

# ─── Agregar IP a whitelist ─────────────────────────────────────────────────

cmd_whitelist() {
    local ip="${1:-}"
    local do_reload="${2:-}"

    if [[ -z "$ip" ]]; then
        fail "Especifica una IP: ./setup-fail2ban.sh whitelist <ip> [--reload]"
    fi

    local jail_conf="${FAIL2BAN_DIR}/jail.d/manager.conf"

    if [[ ! -f "${jail_conf}" ]]; then
        fail "Archivo de configuración no encontrado: ${jail_conf}. Ejecuta install primero."
    fi

    info "Agregando IP ${ip} a ignoreip en ${JAIL_NAME}..."

    # Agregar IP a la línea ignoreip (si no está ya)
    if grep -q "${ip}" "${jail_conf}" 2>/dev/null; then
        warn "La IP ${ip} ya está en ignoreip."
    else
        sudo sed -i "s/^ignoreip  = /ignoreip  = ${ip} /" "${jail_conf}"
        ok "IP ${ip} agregada a ignoreip."
    fi

    # Registrar
    local audit_log="/home/rony/docker/manager/logs/audit.log"
    mkdir -p "$(dirname "${audit_log}")"
    echo "[$(date -Iseconds)] Fail2Ban: Whitelist agregada — ${ip}" | sudo tee -a "${audit_log}" >/dev/null 2>&1 || true

    if [[ "$do_reload" == "--reload" ]]; then
        cmd_reload
    else
        info "Ejecuta --reload para aplicar: sudo fail2ban-client reload"
    fi
}

# ─── Main ─────────────────────────────────────────────────────────────────────

usage() {
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║  setup-fail2ban.sh — Fail2Ban para manager                  ║"
    echo "╠══════════════════════════════════════════════════════════════╣"
    echo "║  Uso:                                                       ║"
    echo "║    $0 install              Instalar y configurar fail2ban   ║"
    echo "║    $0 status               Verificar estado                 ║"
    echo "║    $0 unban <ip>           Desbanear una IP                 ║"
    echo "║    $0 reload               Recargar configuración           ║"
    echo "║    $0 whitelist <ip>       Agregar IP a whitelist           ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
}

case "${1:-help}" in
    install)
        cmd_install
        ;;
    status)
        cmd_status
        ;;
    unban)
        cmd_unban "${2:-}"
        ;;
    reload)
        cmd_reload
        ;;
    whitelist)
        cmd_whitelist "${2:-}" "${3:-}"
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        fail "Comando desconocido: $1\n$(usage)"
        ;;
esac
