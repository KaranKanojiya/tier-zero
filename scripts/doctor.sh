#!/usr/bin/env bash
# Checks every prerequisite for Tier Zero and says how to fix what is missing.
# Safe to run any time; it changes nothing.
set -uo pipefail

cd "$(dirname "$0")/.."
ok=0; warn=0; fail=0
pass() { printf '  \033[32m✓\033[0m %s\n' "$1"; ok=$((ok+1)); }
soft() { printf '  \033[33m!\033[0m %s\n      → %s\n' "$1" "$2"; warn=$((warn+1)); }
hard() { printf '  \033[31m✗\033[0m %s\n      → %s\n' "$1" "$2"; fail=$((fail+1)); }

echo "System"
if [[ "$(uname -s)" == "Darwin" ]]; then
  pass "macOS $(sw_vers -productVersion) on $(uname -m)"
  mem_gb=$(( $(sysctl -n hw.memsize) / 1073741824 ))
  if [[ $mem_gb -ge 16 ]]; then pass "${mem_gb} GB RAM"; else soft "${mem_gb} GB RAM" "16 GB recommended (everything running uses about 4.8 GB); try TZ_MODEL=qwen3:1.7b"; fi
else soft "Not macOS ($(uname -s))" "Linux works too; the docs assume macOS + Homebrew"; fi
free_gb=$(df -g . 2>/dev/null | awk 'NR==2 {print $4}')
if [[ -n "$free_gb" && "$free_gb" -ge 8 ]]; then pass "${free_gb} GB free disk"; elif [[ -n "$free_gb" ]]; then soft "${free_gb} GB free disk" "about 8 GB is needed (images, models, dependencies)"; fi

echo "Python (agent)"
PY=""
for candidate in "${PYTHON:-}" python3.13 python3.12 python3.11; do
  [[ -z "$candidate" ]] && continue
  if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
done
if [[ -n "$PY" ]]; then pass "$($PY --version 2>&1)"; else hard "Python 3.11+ not found" "brew install python@3.12"; fi
if [[ -x agent/.venv/bin/tierzero ]]; then pass "agent installed in agent/.venv"; else soft "agent not installed yet" "make setup"; fi

echo "Java (backend)"
if command -v java >/dev/null 2>&1; then
  jv=$(java -version 2>&1 | head -1 | sed -E 's/.*version "([0-9]+).*/\1/')
  if [[ "$jv" =~ ^[0-9]+$ && "$jv" -ge 21 ]]; then pass "Java $jv"; else hard "Java $jv is too old" "brew install openjdk@21 (then follow brew's PATH hint)"; fi
else hard "java not found" "brew install openjdk@21"; fi
if command -v mvn >/dev/null 2>&1; then pass "$(mvn -v 2>/dev/null | head -1)"; else hard "mvn not found" "brew install maven"; fi
if [[ -f backend/target/backend.jar ]]; then pass "backend built"; else soft "backend not built yet" "make build-backend (make backend builds it too)"; fi
if [[ -f .env ]]; then pass ".env with the token signing key"; else soft "no .env yet" "make backend creates it with a random key"; fi

echo "Node (web UI)"
if command -v node >/dev/null 2>&1; then
  nv=$(node --version | sed -E 's/v([0-9]+).*/\1/')
  if [[ "$nv" -ge 20 ]]; then pass "Node $(node --version)"; else hard "Node $(node --version) is too old" "brew install node"; fi
else hard "node not found" "brew install node"; fi
if [[ -f web/dist/index.html ]]; then pass "web UI built"; else soft "web UI not built yet" "make web"; fi

echo "Docker (Postgres + Jaeger)"
if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    pass "Docker engine running"
    if docker compose version >/dev/null 2>&1; then pass "Compose v2"; else hard "docker compose not available" "update Docker Desktop"; fi
  else hard "Docker engine not running" "start Docker Desktop"; fi
else hard "docker not found" "install Docker Desktop (brew install --cask docker)"; fi

echo "Ollama and models"
CHAT="${TZ_MODEL:-qwen3:4b-instruct}"
EMBED="${TZ_EMBED_MODEL:-nomic-embed-text}"
if command -v ollama >/dev/null 2>&1; then
  host="${OLLAMA_HOST:-http://localhost:11434}"; [[ "$host" == http* ]] || host="http://$host"
  if tags=$(curl -s --max-time 3 "$host/api/tags"); then
    pass "Ollama answering at $host"
    if grep -q "\"$CHAT\"" <<<"$tags"; then pass "chat model $CHAT"; else hard "chat model $CHAT not downloaded" "ollama pull $CHAT"; fi
    if grep -q "\"$EMBED\(:latest\)\?\"" <<<"$tags"; then pass "embedding model $EMBED"; else hard "embedding model $EMBED not downloaded" "ollama pull $EMBED"; fi
  else hard "Ollama is not running" "brew services start ollama   (or run: ollama serve)"; fi
else hard "ollama not found" "brew install ollama"; fi

echo "Ports (free, or already used by Tier Zero)"
for p in 5434 8091 8092 4318 16686; do
  owner=$(lsof -nP -iTCP:$p -sTCP:LISTEN 2>/dev/null | awk 'NR==2 {print $1}')
  if [[ -z "$owner" ]]; then pass "port $p free"
  elif [[ "$owner" == java || "$owner" == Python || "$owner" == python* || "$owner" == com.docke* || "$owner" == docker* ]]; then pass "port $p in use by $owner (probably Tier Zero)"
  else soft "port $p in use by $owner" "stop it, or change the port in infra/docker-compose.yml / application.yml / Makefile"; fi
done

echo
echo "Result: $ok ok, $warn to do, $fail blocking"
[[ $fail -eq 0 ]]
