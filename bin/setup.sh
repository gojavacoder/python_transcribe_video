#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# VideoComment AI — Environment Setup Script (Linux / macOS)
# Usage:  chmod +x bin/setup.sh && ./bin/setup.sh
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Configuration ────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
VENV_DIR="$PROJECT_ROOT/.venv"
PYTHON_MIN_MAJOR=3
PYTHON_MIN_MINOR=9
OLLAMA_MODEL="llama3.2:3b"

# ─── Colors ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

banner() {
    echo -e "${CYAN}"
    echo "  ╔═══════════════════════════════════════════════╗"
    echo "  ║     🎬  VideoComment AI — Setup               ║"
    echo "  ╚═══════════════════════════════════════════════╝"
    echo -e "${NC}"
}

log_info()  { echo -e "  ${GREEN}✔${NC}  $1"; }
log_warn()  { echo -e "  ${YELLOW}⚠${NC}  $1"; }
log_error() { echo -e "  ${RED}✖${NC}  $1"; }
log_step()  { echo -e "\n  ${CYAN}━━━${NC} ${BOLD}$1${NC}"; }

# ─── Detect OS ────────────────────────────────────────────────────────────────
detect_os() {
    case "$(uname -s)" in
        Linux*)  OS="linux"  ;;
        Darwin*) OS="macos"  ;;
        *)       OS="unknown" ;;
    esac
    echo "$OS"
}

# ─── Detect package manager (Linux) ──────────────────────────────────────────
detect_pkg_manager() {
    if command -v apt-get &>/dev/null; then
        echo "apt"
    elif command -v dnf &>/dev/null; then
        echo "dnf"
    elif command -v yum &>/dev/null; then
        echo "yum"
    elif command -v pacman &>/dev/null; then
        echo "pacman"
    elif command -v zypper &>/dev/null; then
        echo "zypper"
    else
        echo "unknown"
    fi
}

# ─── 1. Check Python ─────────────────────────────────────────────────────────
check_python() {
    log_step "Checking Python"

    local python_cmd=""
    for cmd in python3 python; do
        if command -v "$cmd" &>/dev/null; then
            local version
            version=$("$cmd" --version 2>&1 | grep -oP '\d+\.\d+\.\d+')
            local major minor
            major=$(echo "$version" | cut -d. -f1)
            minor=$(echo "$version" | cut -d. -f2)
            if [[ "$major" -ge "$PYTHON_MIN_MAJOR" && "$minor" -ge "$PYTHON_MIN_MINOR" ]]; then
                python_cmd="$cmd"
                log_info "Found ${BOLD}$cmd${NC} ($version)"
                break
            fi
        fi
    done

    if [[ -z "$python_cmd" ]]; then
        log_error "Python ${PYTHON_MIN_MAJOR}.${PYTHON_MIN_MINOR}+ is required but not found."
        local os
        os=$(detect_os)
        if [[ "$os" == "linux" ]]; then
            local pkg
            pkg=$(detect_pkg_manager)
            case "$pkg" in
                apt)    echo -e "     Install with: ${CYAN}sudo apt update && sudo apt install python3 python3-venv python3-pip${NC}" ;;
                dnf)    echo -e "     Install with: ${CYAN}sudo dnf install python3 python3-pip${NC}" ;;
                yum)    echo -e "     Install with: ${CYAN}sudo yum install python3 python3-pip${NC}" ;;
                pacman) echo -e "     Install with: ${CYAN}sudo pacman -S python python-pip${NC}" ;;
                zypper) echo -e "     Install with: ${CYAN}sudo zypper install python3 python3-pip${NC}" ;;
                *)      echo -e "     Please install Python ${PYTHON_MIN_MAJOR}.${PYTHON_MIN_MINOR}+ from ${CYAN}https://www.python.org${NC}" ;;
            esac
        elif [[ "$os" == "macos" ]]; then
            echo -e "     Install with: ${CYAN}brew install python3${NC}"
            echo -e "     Or download from: ${CYAN}https://www.python.org${NC}"
        fi
        exit 1
    fi

    # Check venv module availability (some distros ship without it)
    if ! "$python_cmd" -m venv --help &>/dev/null; then
        log_warn "Python venv module not found. Attempting to install..."
        local os
        os=$(detect_os)
        if [[ "$os" == "linux" ]]; then
            local pkg
            pkg=$(detect_pkg_manager)
            case "$pkg" in
                apt)    sudo apt-get install -y python3-venv ;;
                dnf)    sudo dnf install -y python3-libs ;;
                *)      log_error "Please install the python3-venv package manually."; exit 1 ;;
            esac
        fi
    fi

    PYTHON_CMD="$python_cmd"
}

# ─── 2. Check FFmpeg ─────────────────────────────────────────────────────────
check_ffmpeg() {
    log_step "Checking FFmpeg"

    if command -v ffmpeg &>/dev/null; then
        local version
        version=$(ffmpeg -version 2>&1 | head -1 | grep -oP 'version \K[\d.]+' || echo "unknown")
        log_info "FFmpeg found (version $version)"
        return 0
    fi

    log_warn "FFmpeg not found. Attempting to install..."
    local os
    os=$(detect_os)

    if [[ "$os" == "linux" ]]; then
        local pkg
        pkg=$(detect_pkg_manager)
        case "$pkg" in
            apt)    sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg ;;
            dnf)    sudo dnf install -y ffmpeg ;;
            yum)    sudo yum install -y ffmpeg ;;
            pacman) sudo pacman -S --noconfirm ffmpeg ;;
            zypper) sudo zypper install -y ffmpeg ;;
            *)      log_error "Could not install FFmpeg automatically."
                    echo -e "     Please install FFmpeg manually: ${CYAN}https://ffmpeg.org/download.html${NC}"
                    exit 1 ;;
        esac
    elif [[ "$os" == "macos" ]]; then
        if command -v brew &>/dev/null; then
            brew install ffmpeg
        else
            log_error "Homebrew not found. Install FFmpeg manually:"
            echo -e "     ${CYAN}https://ffmpeg.org/download.html${NC}"
            exit 1
        fi
    else
        log_error "Unsupported OS. Please install FFmpeg manually."
        exit 1
    fi

    if command -v ffmpeg &>/dev/null; then
        log_info "FFmpeg installed successfully."
    else
        log_error "FFmpeg installation failed. Please install it manually."
        exit 1
    fi
}

# ─── 3. Check Ollama ─────────────────────────────────────────────────────────
check_ollama() {
    log_step "Checking Ollama"

    if command -v ollama &>/dev/null; then
        log_info "Ollama found."
    else
        log_warn "Ollama not found. Attempting to install..."
        curl -fsSL https://ollama.com/install.sh | sh

        if command -v ollama &>/dev/null; then
            log_info "Ollama installed successfully."
        else
            log_error "Ollama installation failed."
            echo -e "     Install manually from: ${CYAN}https://ollama.com/download${NC}"
            exit 1
        fi
    fi

    # Ensure ollama service is running
    log_step "Starting Ollama service"
    if curl -sf http://localhost:11434/api/tags &>/dev/null; then
        log_info "Ollama service is already running."
    else
        log_warn "Ollama service is not running. Starting it..."
        nohup ollama serve &>/dev/null &
        sleep 3
        if curl -sf http://localhost:11434/api/tags &>/dev/null; then
            log_info "Ollama service started."
        else
            log_warn "Could not auto-start Ollama. You may need to run: ${CYAN}ollama serve${NC}"
        fi
    fi

    # Pull the model
    log_step "Pulling LLM model: $OLLAMA_MODEL"
    if ollama list 2>/dev/null | grep -q "${OLLAMA_MODEL%%:*}"; then
        log_info "Model ${BOLD}$OLLAMA_MODEL${NC} is already available."
    else
        log_warn "Downloading model ${BOLD}$OLLAMA_MODEL${NC} (this may take a few minutes)..."
        ollama pull "$OLLAMA_MODEL"
        log_info "Model downloaded successfully."
    fi
}

# ─── 4. Create virtual environment & install dependencies ────────────────────
setup_venv() {
    log_step "Setting up Python virtual environment"

    if [[ -d "$VENV_DIR" ]]; then
        log_info "Virtual environment already exists at ${BOLD}.venv/${NC}"
    else
        "$PYTHON_CMD" -m venv "$VENV_DIR"
        log_info "Created virtual environment at ${BOLD}.venv/${NC}"
    fi

    # Activate
    source "$VENV_DIR/bin/activate"
    log_info "Activated virtual environment."

    # Upgrade pip
    pip install --quiet --upgrade pip

    # Install dependencies
    log_step "Installing Python dependencies"
    if [[ -f "$PROJECT_ROOT/requirements.txt" ]]; then
        pip install --quiet -r "$PROJECT_ROOT/requirements.txt"
        log_info "All Python packages installed from ${BOLD}requirements.txt${NC}"
    else
        log_error "requirements.txt not found!"
        exit 1
    fi
}

# ─── 5. Create project directories ───────────────────────────────────────────
create_dirs() {
    log_step "Creating project directories"
    mkdir -p "$PROJECT_ROOT/input"
    mkdir -p "$PROJECT_ROOT/output"
    log_info "Created ${BOLD}input/${NC} and ${BOLD}output/${NC} directories."
}

# ─── 6. Make scripts executable ──────────────────────────────────────────────
set_permissions() {
    log_step "Setting file permissions"
    chmod +x "$PROJECT_ROOT/bin/server.sh" 2>/dev/null && log_info "Made ${BOLD}bin/server.sh${NC} executable." || true
    chmod +x "$PROJECT_ROOT/bin/setup.sh" 2>/dev/null && log_info "Made ${BOLD}bin/setup.sh${NC} executable." || true
}

# ─── Summary ──────────────────────────────────────────────────────────────────
print_summary() {
    echo ""
    echo -e "  ${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "  ${GREEN}${BOLD}  ✅  Setup complete!${NC}"
    echo -e "  ${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo -e "  ${BOLD}Quick Start:${NC}"
    echo ""
    echo -e "    ${CYAN}1.${NC} Drop a video file into the ${BOLD}input/${NC} folder."
    echo ""
    echo -e "    ${CYAN}2a.${NC} Run the CLI pipeline:"
    echo -e "        ${CYAN}source .venv/bin/activate${NC}"
    echo -e "        ${CYAN}python transcribe_and_comment.py${NC}"
    echo ""
    echo -e "    ${CYAN}2b.${NC} Or start the web UI:"
    echo -e "        ${CYAN}./bin/server.sh start${NC}"
    echo ""
    echo -e "    ${CYAN}3.${NC} Check results in the ${BOLD}output/${NC} folder."
    echo ""
}

# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════
main() {
    banner
    echo -e "  ${BOLD}OS:${NC} $(uname -s) $(uname -m)"
    echo ""

    check_python
    check_ffmpeg
    check_ollama
    setup_venv
    create_dirs
    set_permissions
    print_summary
}

main "$@"
