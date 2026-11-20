#!/usr/bin/env bash
# ============================================================================
# b00k5 - 1-Click Interactive Quickstart & Provisioning Engine
# Validates environment, generates secure secrets, spins stack,
# and provisions initial administrative credentials without defaults.
# ============================================================================

set -eo pipefail

BOLD='\033[1m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

print_header() {
    clear 2>/dev/null || true
    echo -e "${CYAN}"
    echo "  ██████╗  ██████╗  ██████╗ ██╗  ██╗███████╗"
    echo "  ██╔══██╗██╔═████╗██╔═████╗██║ ██╔╝██╔════╝"
    echo "  ██████╔╝██║██╔██║██║██╔██║█████╔╝ ███████╗"
    echo "  ██╔══██╗████╔╝██║████╔╝██║██╔═██╗ ╚════██║"
    echo "  ██████╔╝╚██████╔╝╚██████╔╝██║  ██╗███████║"
    echo "  ╚═════╝  ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚══════╝"
    echo -e "${NC}"
    echo -e "${BOLD}${BLUE}========================================================================${NC}"
    echo -e "${BOLD}${BLUE}  b00k5 Quickstart Engine: Indian Startup Financial OS & ERP            ${NC}"
    echo -e "${BOLD}${BLUE}========================================================================${NC}\n"
}

log_info() {
    echo -e "  ${BLUE}ℹ${NC} $1"
}

log_ok() {
    echo -e "  ${GREEN}✓${NC} $1"
}

log_warn() {
    echo -e "  ${YELLOW}⚠${NC} $1"
}

log_err() {
    echo -e "  ${RED}✗${NC} $1" >&2
}

print_header

# 1. Check Docker & Compose
echo -e "${BOLD}[1/5] Verifying System Prerequisites...${NC}"
if ! command -v docker >/dev/null 2>&1; then
    log_err "Docker is not installed or not in PATH. Please install Docker Desktop or Engine first."
    exit 1
fi
log_ok "Docker daemon found: $(docker --version)"

if docker compose version >/dev/null 2>&1; then
    COMPOSE_CMD="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE_CMD="docker-compose"
else
    log_err "Docker Compose (v2 or v1) is required but not installed."
    exit 1
fi
log_ok "Docker Compose found: $($COMPOSE_CMD version)"

# 2. Check & Generate Secrets in .env
echo -e "\n${BOLD}[2/5] Hardening Cryptographic Secrets & Configuration...${NC}"
if [ ! -f .env ]; then
    log_info "No .env found. Generating sovereign production-grade secrets..."
    cp .env.example .env 2>/dev/null || touch .env
    
    RAND_JWT_SECRET=$(openssl rand -hex 32 2>/dev/null || python3 -c 'import secrets; print(secrets.token_hex(32))')
    RAND_PG_PASS=$(openssl rand -hex 16 2>/dev/null || python3 -c 'import secrets; print(secrets.token_hex(16))')
    RAND_MINIO_PASS=$(openssl rand -hex 16 2>/dev/null || python3 -c 'import secrets; print(secrets.token_hex(16))')

    cat <<EOF > .env
# b00k5 Sovereign Production Environment Configuration
APP_ENV=production
SECRET_KEY=${RAND_JWT_SECRET}

POSTGRES_USER=b00k5_admin
POSTGRES_PASSWORD=${RAND_PG_PASS}
POSTGRES_DB=b00k5_db
POSTGRES_PORT=5432

MINIO_ROOT_USER=b00k5_minio_admin
MINIO_ROOT_PASSWORD=${RAND_MINIO_PASS}
MINIO_API_PORT=9000
MINIO_CONSOLE_PORT=9001

MINIO_BUCKET_VAULT=b00k5-vault
MINIO_BUCKET_RECEIPTS=b00k5-receipts
MINIO_BUCKET_STATEMENTS=b00k5-statements
MINIO_BUCKET_SIGNED=b00k5-signed
MINIO_BUCKET_STATUTORY=b00k5-statutory

DSC_BRIDGE_URL=http://127.0.0.1:28045
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_BRIDGE_URL=http://localhost:28045
EOF
    log_ok "Generated high-entropy credentials in .env (Zero default passwords)."
else
    log_ok "Found existing .env configuration."
fi

# 3. Launch Docker Compose Stack
echo -e "\n${BOLD}[3/5] Starting b00k5 Containerized Services...${NC}"
$COMPOSE_CMD up -d

# 4. Wait for Health Checks
echo -e "\n${BOLD}[4/5] Awaiting Core Service Healthchecks...${NC}"
echo -n "  Waiting for b00k5_postgres & b00k5_api to be ready"
MAX_TRIES=30
TRIES=0
while [ $TRIES -lt $MAX_TRIES ]; do
    if curl -s -f http://localhost:8000/docs >/dev/null 2>&1; then
        echo ""
        log_ok "FastAPI Backend is healthy on http://localhost:8000"
        break
    fi
    echo -n "."
    sleep 2
    ((TRIES++))
done

if [ $TRIES -eq $MAX_TRIES ]; then
    echo ""
    log_warn "API did not report ready within 60s. Continuing setup..."
fi

# 5. Admin Account Provisioning
echo -e "\n${BOLD}[5/5] Administrator Account Provisioning...${NC}"
USER_COUNT=$(docker exec b00k5_postgres psql -U b00k5_admin -d b00k5_db -t -c "SELECT COUNT(*) FROM users;" 2>/dev/null | tr -d ' ' || echo "0")

if [ "$USER_COUNT" = "0" ] || [ -z "$USER_COUNT" ]; then
    echo -e "${YELLOW}  Zero user accounts detected. Please provision your primary admin account:${NC}"
    docker exec -it b00k5_api python /app/scripts/create_admin.py || {
        log_warn "Interactive provisioning skipped or interrupted. You can run it manually at any time:"
        echo -e "    ${CYAN}docker exec -it b00k5_api python /app/scripts/create_admin.py${NC}"
    }
else
    log_ok "Active administrative account detected (${USER_COUNT} user(s) in system)."
fi

# Print Final Operational Dashboard
echo -e "\n${BOLD}${GREEN}========================================================================${NC}"
echo -e "${BOLD}${GREEN}  b00k5 Financial OS Ready for Operations!                              ${NC}"
echo -e "${BOLD}${GREEN}========================================================================${NC}\n"

echo -e "${BOLD}Access Endpoints:${NC}"
echo -e "  • Web Dashboard:       ${CYAN}http://localhost:3000${NC}"
echo -e "  • REST API Docs:       ${CYAN}http://localhost:8000/docs${NC}"
echo -e "  • S3 Document Vault:   ${CYAN}http://localhost:9001${NC}"
echo -e "  • Hardware DSC Bridge: ${CYAN}http://localhost:28045/status${NC}"

echo -e "\n${BOLD}Helpful Operations Commands:${NC}"
echo -e "  • View Live Logs:      ${BOLD}$COMPOSE_CMD logs -f api${NC}"
echo -e "  • Run Test Suite:      ${BOLD}docker exec b00k5_api pytest tests/integration -v${NC}"
echo -e "  • Stop Services:       ${BOLD}$COMPOSE_CMD down${NC}\n"
