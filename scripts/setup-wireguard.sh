#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# setup-wireguard.sh — WireGuard VPN via wg-easy (Fase 3 Seguridad)
# ═══════════════════════════════════════════════════════════════════════════════
# Uso:
#   ./setup-wireguard.sh install                    — Despliega wg-easy
#   ./setup-wireguard.sh create-profile <nombre>   — Crea perfil VPN
#   ./setup-wireguard.sh list                       — Lista perfiles
#   ./setup-wireguard.sh status                     — Verifica salud
#   ./setup-wireguard.sh uninstall                  — Elimina wg-easy
#
# Escenarios cubiertos: 01 (VPN WireGuard), 03 (Health check)
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuración ────────────────────────────────────────────────────────────
CONTAINER_NAME="wg-easy"
WG_HOST="${WG_HOST:-vpn.ronsyserp.com}"
WG_PORT="${WG_PORT:-51820}"
WG_UI_PORT="${WG_UI_PORT:-51821}"
WG_NETWORK="${WG_NETWORK:-10.0.0}"
WG_DNS="${WG_DNS:-1.1.1.1}"
WG_DATA_DIR="${WG_DATA_DIR:-$HOME/.wg-easy}"

# ⚠️  CAMBIA ESTE PASSWORD: Genera un hash bcrypt con:
#     docker run --rm -it ghcr.io/wg-easy/wg-easy wgpw 'tu_password_segura'
#     O usa: htpasswd -bnBC 10 "" 'tu_password' | tr -d ':\n'
WG_PASSWORD_HASH="${WG_PASSWORD_HASH:-}"

# API de wg-easy (para create-profile)
WG_API="http://localhost:${WG_UI_PORT}"

# ─── Colores ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# ─── Funciones auxiliares ─────────────────────────────────────────────────────
info()  { echo -e "${CYAN}[INFO]${NC} $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}   $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
fail()  { echo -e "${RED}[FAIL]${NC} $*"; exit 1; }

check_root() {
    if [[ $EUID -ne 0 ]] && ! command -v sudo &>/dev/null; then
        fail "Este script necesita sudo o ejecutarse como root."
    fi
}

cmd_exists() {
    command -v "$1" &>/dev/null
}

# ─── Comandos ─────────────────────────────────────────────────────────────────

cmd_install() {
    info "=== Instalando WireGuard VPN (wg-easy) ==="

    # Validar que tenemos password hash
    if [[ -z "$WG_PASSWORD_HASH" ]]; then
        warn "No se definió WG_PASSWORD_HASH. Usando password por defecto."
        warn "Se recomienda generar un hash bcrypt y configurarlo:"
        warn "  export WG_PASSWORD_HASH=\$(docker run --rm -it ghcr.io/wg-easy/wg-easy wgpw 'mi_password_segura')"
        WG_PASSWORD_HASH='$2a$12$5GJ/6VpDJy8Vz5M7ZrW8Oez0jD5ZV2BpFRhX5q3X5n5q7u6tKvVy'  # foobar123
    fi

    # Verificar Docker
    if ! cmd_exists docker; then
        fail "Docker no está instalado. Instálalo primero."
    fi

    # Verificar que wg-easy no esté ya corriendo
    if docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        ok "wg-easy ya está corriendo (container: ${CONTAINER_NAME})"
        cmd_status
        return 0
    fi

    # Verificar si existe un contenedor detenido
    if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        info "Eliminando contenedor anterior..."
        docker rm "${CONTAINER_NAME}" >/dev/null
    fi

    # Crear directorio de datos
    mkdir -p "${WG_DATA_DIR}"

    # Habilitar IP forwarding en el host (persistente)
    info "Habilitando IP forwarding..."
    sudo sysctl -w net.ipv4.conf.all.src_valid_mark=1 >/dev/null 2>&1 || true
    sudo sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true
    # Hacer persistente
    if ! grep -q "^net.ipv4.ip_forward=1" /etc/sysctl.conf 2>/dev/null; then
        echo "net.ipv4.ip_forward=1" | sudo tee -a /etc/sysctl.conf >/dev/null
    fi
    if ! grep -q "^net.ipv4.conf.all.src_valid_mark=1" /etc/sysctl.conf 2>/dev/null; then
        echo "net.ipv4.conf.all.src_valid_mark=1" | sudo tee -a /etc/sysctl.conf >/dev/null
    fi

    # Cargar módulo WireGuard si es necesario
    if ! lsmod | grep -q "^wireguard"; then
        info "Cargando módulo WireGuard..."
        sudo modprobe wireguard 2>/dev/null || warn "No se pudo cargar wireguard módulo (puede estar en el kernel)"
    fi

    # Desplegar wg-easy
    info "Desplegando wg-easy container..."
    docker run -d \
        --name="${CONTAINER_NAME}" \
        --restart=unless-stopped \
        -e WG_HOST="${WG_HOST}" \
        -e PASSWORD_HASH="${WG_PASSWORD_HASH}" \
        -e WG_DEFAULT_ADDRESS="${WG_NETWORK}.x" \
        -e WG_DEFAULT_DNS="${WG_DNS}" \
        -e WG_ALLOWED_IPS="${WG_NETWORK}.0/24" \
        -v "${WG_DATA_DIR}:/etc/wireguard" \
        -p "${WG_PORT}:51820/udp" \
        -p "${WG_UI_PORT}:51821/tcp" \
        --cap-add NET_ADMIN \
        --cap-add SYS_MODULE \
        --sysctl net.ipv4.conf.all.src_valid_mark=1 \
        --sysctl net.ipv4.ip_forward=1 \
        weejewel/wg-easy

    info "Esperando que wg-easy se inicie..."
    sleep 3

    if docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        ok "wg-easy desplegado correctamente"
        echo ""
        echo "  🌐 UI Web:       http://localhost:${WG_UI_PORT} (o http://${WG_HOST}:${WG_UI_PORT})"
        echo "  📡 Puerto UDP:   ${WG_PORT}"
        echo "  🌍 Red VPN:      ${WG_NETWORK}.0/24"
        echo ""
        echo "  Para crear perfiles de administradores:"
        echo "    ./setup-wireguard.sh create-profile admin_principal"
        echo "    ./setup-wireguard.sh create-profile admin_secundario"
        echo ""
        echo "  📋 Nginx ya tiene allow 10.0.0.0/24 configurado en Fase 1."
    else
        fail "wg-easy no se inició. Revisa los logs: docker logs ${CONTAINER_NAME}"
    fi
}

cmd_create_profile() {
    local profile_name="${1:-}"
    if [[ -z "$profile_name" ]]; then
        fail "Especifica un nombre para el perfil: ./setup-wireguard.sh create-profile <nombre>"
    fi

    # Sanitizar nombre
    profile_name="${profile_name//[^a-zA-Z0-9_-]/_}"
    local session_id
    session_id="$(date +%s)$(shuf -i 1000-9999 -n 1)"

    info "Creando perfil VPN: ${profile_name}..."

    # Verificar que wg-easy esté corriendo
    if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        fail "wg-easy no está corriendo. Ejecuta primero: ./setup-wireguard.sh install"
    fi

    # Usar la API interna de wg-easy para crear cliente
    # wg-easy expone una API REST en el puerto 51821 (dentro del container)
    local response
    response="$(docker exec "${CONTAINER_NAME}" sh -c "
        curl -s -X POST http://localhost:51821/api/wireguard/client \
          -H 'Content-Type: application/json' \
          -d '{\"name\":\"${profile_name}\"}' 2>/dev/null || echo 'API_ERROR'
    ")" || true

    if [[ "$response" == "API_ERROR" ]] || [[ -z "$response" ]]; then
        warn "API REST no disponible. Usando método alternativo (wg CLI dentro del container)..."
        # Alternativa: ejecutar wg dentro del container (wg-easy no expone API fácilmente)
        # Mejor: usar el comando interno add-client
        local client_conf
        client_conf="$(docker exec "${CONTAINER_NAME}" sh -c "
            cd /app && node -e '
                const wg = require(\"./lib/wireguard.js\");
                wg.addClient(\"${profile_name}\").then(c => {
                    console.log(JSON.stringify({name: c.name, address: c.address, privateKey: c.privateKey, publicKey: c.publicKey, config: wg.getClientConfig(c)}));
                }).catch(e => console.error(e));
            ' 2>/dev/null
        ")" || true

        if [[ -z "$client_conf" ]]; then
            warn "No se pudo crear perfil via CLI interna. Intentando con la API HTTP local..."
            # Último recurso: usar curl dentro del container
            docker exec "${CONTAINER_NAME}" sh -c "
                curl -s -X POST http://localhost:51821/api/wireguard/client \
                  -H 'Content-Type: application/json' \
                  -d '{\"name\":\"${profile_name}\"}'
            " 2>/dev/null || fail "No se pudo crear perfil. Verifica wg-easy: docker logs ${CONTAINER_NAME}"
        fi
    fi

    # Extraer la configuración del cliente
    local config_file="${WG_DATA_DIR}/clients/${profile_name}.conf"
    local config_dir="${WG_DATA_DIR}/clients"
    mkdir -p "${config_dir}"

    # Buscar en logs o en la API
    info "Extrayendo configuración del cliente..."
    docker exec "${CONTAINER_NAME}" sh -c "
        find /etc/wireguard -name '*.conf' -newer /etc/wireguard -o -name '${profile_name}*' 2>/dev/null
    " 2>/dev/null || true

    # Intentar obtener config desde API
    local api_config
    api_config="$(docker exec "${CONTAINER_NAME}" sh -c "
        curl -s http://localhost:51821/api/wireguard/client/${profile_name}/config 2>/dev/null || echo ''
    ")" || true

    if [[ -n "$api_config" ]]; then
        echo "$api_config" > "${config_file}"
        ok "Perfil ${profile_name} creado → ${config_file}"
        echo ""
        echo "  📱 Para conectar desde tu dispositivo:"
        echo "    1. Copia el archivo: cat ${config_file}"
        echo "    2. Importa en tu cliente WireGuard"
        echo "    3. Conéctate a la VPN"
        echo ""
        echo "  🔍 Luego verifica: curl -I http://manager.ronsyserp.com/admin"
    else
        warn "No se pudo extraer la configuración automáticamente."
        warn "Accede a la UI web: http://localhost:${WG_UI_PORT}"
        warn "Busca el perfil '${profile_name}' y descarga su configuración."
        echo ""
        echo "  Sugerencia: Puedes ver los clientes activos desde la UI web."
    fi

    # Registrar en audit_log de manager
    local audit_log="/home/rony/docker/manager/logs/audit.log"
    mkdir -p "$(dirname "${audit_log}")"
    echo "[$(date -Iseconds)] VPN: Perfil creado — ${profile_name}" | sudo tee -a "${audit_log}" >/dev/null 2>&1 || true
}

cmd_list() {
    info "=== Perfiles WireGuard ==="
    echo ""

    if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        fail "wg-easy no está corriendo."
    fi

    # Intentar listar desde API
    local api_clients
    api_clients="$(docker exec "${CONTAINER_NAME}" sh -c "
        curl -s http://localhost:51821/api/wireguard/client 2>/dev/null || echo '[]'
    ")" || true

    if [[ "$api_clients" != "[]" ]] && [[ -n "$api_clients" ]]; then
        # Parsear JSON
        echo "$api_clients" | python3 -c "
import json, sys
try:
    clients = json.load(sys.stdin)
    if not clients:
        print('  No hay perfiles creados.')
        print('  Crea uno: ./setup-wireguard.sh create-profile admin_principal')
    else:
        print(f'  {'Nombre':<25} {'Dirección':<15} {'Estado':<10}')
        print(f'  {'─'*25} {'─'*15} {'─'*10}')
        for c in clients:
            name = c.get('name', '?')
            addr = c.get('address', '?')
            enabled = '🟢' if c.get('enabled', True) else '🔴'
            print(f'  {name:<25} {addr:<15} {enabled:<10}')
except:
    print('  Error parseando respuesta')
" 2>/dev/null || echo "  (no se pudo parsear la respuesta)"
    else
        # Fallback: buscar archivos de configuración
        local config_dir="${WG_DATA_DIR}/clients"
        if [[ -d "${config_dir}" ]]; then
            local files
            files="$(ls -1 "${config_dir}"/*.conf 2>/dev/null | wc -l)"
            if [[ "$files" -gt 0 ]]; then
                echo "  Archivos de configuración encontrados en ${config_dir}:"
                for f in "${config_dir}"/*.conf; do
                    local name
                    name="$(basename "${f}" .conf)"
                    echo "  • ${name}"
                done
            else
                echo "  No hay perfiles creados."
                echo "  Crea uno: ./setup-wireguard.sh create-profile admin_principal"
            fi
        else
            echo "  No hay perfiles creados."
            echo "  Crea uno: ./setup-wireguard.sh create-profile admin_principal"
        fi
    fi
}

cmd_status() {
    echo "=== Estado de WireGuard VPN ==="
    echo ""

    if docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        ok "Container wg-easy: 🟢 CORRIENDO"
        docker ps --filter "name=${CONTAINER_NAME}" --format "  Container: {{.Names}} | Estado: {{.Status}} | Puerto: {{.Ports}}"
        echo ""

        # Mostrar interfaces WireGuard
        info "Interfaces WireGuard en el host:"
        ip link show type wireguard 2>/dev/null || echo "  (no hay interfaces wireguard visibles desde host — wg-easy usa red interna)"
        echo ""

        # Mostrar clientes conectados
        info "Clientes conectados (desde wg-easy):"
        docker exec "${CONTAINER_NAME}" sh -c "
            wg show 2>/dev/null | head -40
        " 2>/dev/null || echo "  (no se pudo ejecutar wg show dentro del container)"
        echo ""

        # Probar UI
        info "Probando UI web..."
        if curl -s -o /dev/null -w "  HTTP %{http_code}" "http://localhost:${WG_UI_PORT}/" 2>/dev/null; then
            echo " — UI Web: 🟢 RESPONDE"
        else
            echo " — UI Web: 🔴 NO RESPONDE"
        fi
    else
        if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
            warn "Container wg-easy: DETENIDO"
            echo "  Ejecuta: docker start ${CONTAINER_NAME}"
        else
            warn "Container wg-easy: NO EXISTE"
            echo "  Ejecuta: ./setup-wireguard.sh install"
        fi
    fi
}

cmd_uninstall() {
    info "=== Desinstalando WireGuard VPN ==="
    if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}\$"; then
        docker stop "${CONTAINER_NAME}" >/dev/null 2>&1 || true
        docker rm "${CONTAINER_NAME}" >/dev/null 2>&1 || true
        ok "Container ${CONTAINER_NAME} eliminado."
    else
        info "No hay container ${CONTAINER_NAME}."
    fi

    if [[ -d "${WG_DATA_DIR}" ]]; then
        read -p "¿Eliminar datos de WireGuard (${WG_DATA_DIR})? [y/N] " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            sudo rm -rf "${WG_DATA_DIR}"
            ok "Datos eliminados."
        else
            info "Datos conservados en ${WG_DATA_DIR}"
        fi
    fi
    ok "WireGuard desinstalado."
}

# ─── Main ─────────────────────────────────────────────────────────────────────

usage() {
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║  setup-wireguard.sh — WireGuard VPN (wg-easy)               ║"
    echo "╠══════════════════════════════════════════════════════════════╣"
    echo "║  Uso:                                                       ║"
    echo "║    $0 install                    Desplegar wg-easy           ║"
    echo "║    $0 create-profile <nombre>    Crear perfil VPN            ║"
    echo "║    $0 list                       Listar perfiles             ║"
    echo "║    $0 status                     Verificar estado            ║"
    echo "║    $0 uninstall                  Eliminar wg-easy            ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
}

case "${1:-help}" in
    install)
        cmd_install
        ;;
    create-profile|create_profile)
        cmd_create_profile "${2:-}"
        ;;
    list|ls)
        cmd_list
        ;;
    status|health)
        cmd_status
        ;;
    uninstall)
        cmd_uninstall
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        fail "Comando desconocido: $1\n$(usage)"
        ;;
esac
