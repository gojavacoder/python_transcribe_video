#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# VideoComment AI — Server Control Script
# Usage:  ./bin/server.sh start | stop | restart | status
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuration ────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
PID_FILE="$PROJECT_ROOT/bin/.server.pid"
LOG_FILE="$PROJECT_ROOT/bin/server.log"
PORT="${PORT:-5500}"
HOST="${HOST:-0.0.0.0}"
VENV_DIR="$PROJECT_ROOT/.venv"
APP_MODULE="src.app"

# ─── Colors ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

banner() {
    echo -e "${CYAN}"
    echo "  ╔═══════════════════════════════════════════════╗"
    echo "  ║       🎬  VideoComment AI  Server             ║"
    echo "  ╚═══════════════════════════════════════════════╝"
    echo -e "${NC}"
}

log_info()    { echo -e "  ${GREEN}✔${NC}  $1"; }
log_warn()    { echo -e "  ${YELLOW}⚠${NC}  $1"; }
log_error()   { echo -e "  ${RED}✖${NC}  $1"; }
log_status()  { echo -e "  ${CYAN}ℹ${NC}  $1"; }

# ─── Virtual Environment ─────────────────────────────────────────────────────
activate_venv() {
    if [[ -d "$VENV_DIR" ]]; then
        source "$VENV_DIR/bin/activate"
        log_info "Using virtual environment: ${BOLD}$VENV_DIR${NC}"
    else
        log_warn "No virtual environment found at $VENV_DIR"
        log_status "Creating virtual environment..."
        python3 -m venv "$VENV_DIR"
        source "$VENV_DIR/bin/activate"
        pip install --quiet --upgrade pip
        log_info "Virtual environment created."
    fi
}

install_deps() {
    if [[ -f "$PROJECT_ROOT/requirements.txt" ]]; then
        log_status "Installing dependencies..."
        pip install --quiet -r "$PROJECT_ROOT/requirements.txt"
        log_info "Dependencies installed."
    fi
}

# ─── Process helpers ──────────────────────────────────────────────────────────
get_pid() {
    if [[ -f "$PID_FILE" ]]; then
        cat "$PID_FILE"
    else
        echo ""
    fi
}

is_running() {
    local pid
    pid=$(get_pid)
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
        return 0
    fi
    return 1
}

# ─── Commands ─────────────────────────────────────────────────────────────────
do_start() {
    banner
    if is_running; then
        log_warn "Server is already running (PID $(get_pid))."
        log_status "URL: ${BOLD}http://localhost:${PORT}${NC}"
        return 0
    fi

    activate_venv
    install_deps

    log_status "Starting server on ${BOLD}http://${HOST}:${PORT}${NC} ..."

    cd "$PROJECT_ROOT"
    nohup python -m $APP_MODULE > "$LOG_FILE" 2>&1 &
    local pid=$!
    echo "$pid" > "$PID_FILE"

    # Wait briefly and verify
    sleep 1.5
    if kill -0 "$pid" 2>/dev/null; then
        log_info "Server started successfully! (PID ${BOLD}$pid${NC})"
        log_status "URL: ${BOLD}http://localhost:${PORT}${NC}"
        log_status "Logs: ${BOLD}$LOG_FILE${NC}"
    else
        log_error "Server failed to start. Check logs:"
        echo ""
        tail -20 "$LOG_FILE" 2>/dev/null || true
        rm -f "$PID_FILE"
        return 1
    fi
}

do_stop() {
    banner
    if ! is_running; then
        log_warn "Server is not running."
        rm -f "$PID_FILE"
        return 0
    fi

    local pid
    pid=$(get_pid)
    log_status "Stopping server (PID ${BOLD}$pid${NC}) ..."

    kill "$pid" 2>/dev/null
    # Wait for graceful shutdown
    for i in {1..10}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            break
        fi
        sleep 0.5
    done

    # Force-kill if still alive
    if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null
        log_warn "Force-killed process."
    fi

    rm -f "$PID_FILE"
    log_info "Server stopped."
}

do_restart() {
    do_stop
    echo ""
    do_start
}

do_status() {
    banner
    if is_running; then
        local pid
        pid=$(get_pid)
        log_info "Server is ${GREEN}RUNNING${NC} (PID ${BOLD}$pid${NC})"
        log_status "URL: ${BOLD}http://localhost:${PORT}${NC}"
    else
        log_warn "Server is ${RED}STOPPED${NC}"
        rm -f "$PID_FILE"
    fi
}

# ─── Entry Point ──────────────────────────────────────────────────────────────
case "${1:-}" in
    start)   do_start   ;;
    stop)    do_stop    ;;
    restart) do_restart ;;
    status)  do_status  ;;
    *)
        banner
        echo -e "  ${BOLD}Usage:${NC}  $0 {start|stop|restart|status}"
        echo ""
        echo -e "  ${CYAN}start${NC}     Start the server"
        echo -e "  ${CYAN}stop${NC}      Stop the server"
        echo -e "  ${CYAN}restart${NC}   Restart the server"
        echo -e "  ${CYAN}status${NC}    Check server status"
        echo ""
        exit 1
        ;;
esac
