#!/usr/bin/env bash
# Безопасное обновление production (без затирания .env).
# Вызывайте после: git pull origin main
#   bash scripts/update-prod.sh
#
# Не трогает: .env, hosting.config
# nginx.prod.conf пересобирается ТОЛЬКО если файл пустой/placeholder/без ADMIN_HOST
# После build frontend/admin — всегда force-recreate nginx (иначе 502 на /thread)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE="docker compose -f docker-compose.prod.yml"
PROXY_PORT="${PROXY_PORT:-18080}"
API_HOST_CHECK="${API_HOST:-api.glosix.ru}"
APP_HOST_CHECK="${APP_HOST:-glosix.ru}"
ADMIN_HOST_CHECK="${ADMIN_HOST:-admin.glosix.ru}"

if [ -f hosting.config ]; then
  # shellcheck disable=SC1091
  source hosting.config
  PROXY_PORT="${PROXY_PORT:-18080}"
  API_HOST_CHECK="${API_HOST:-$API_HOST_CHECK}"
  APP_HOST_CHECK="${APP_HOST:-$APP_HOST_CHECK}"
  ADMIN_HOST_CHECK="${ADMIN_HOST:-$ADMIN_HOST_CHECK}"
fi

_wait_backend_health() {
  local label="$1"
  local max_attempts="${2:-45}"
  echo "    ${label}: ждём backend /health (до $((max_attempts * 2)) с)…"
  for i in $(seq 1 "$max_attempts"); do
    if $COMPOSE exec -T backend curl -sf --max-time 5 http://127.0.0.1:8000/health >/dev/null 2>&1; then
      echo "    ${label}: backend /health OK (~$((i * 2)) с)"
      return 0
    fi
    if [ $((i % 5)) -eq 0 ]; then
      local st
      st="$($COMPOSE ps backend --format '{{.Status}}' 2>/dev/null | head -1 || echo unknown)"
      echo "    … ${label}: попытка ${i}/${max_attempts}, статус: ${st}"
    fi
    if [ "$i" -eq "$max_attempts" ]; then
      echo "    ${label}: backend /health FAIL"
      $COMPOSE logs backend --tail 50
      return 1
    fi
    sleep 2
  done
}

_backend_health_ok() {
  $COMPOSE exec -T backend curl -sf --max-time 5 http://127.0.0.1:8000/health >/dev/null 2>&1
}

echo "==> Glosix update-prod (main) @ $(pwd)"

if [ ! -f .env ]; then
  echo "ERROR: нет .env — создайте вручную (cp .env.production.example .env && nano .env)"
  exit 1
fi

if grep -q '^POSTGRES_PASSWORD=$' .env 2>/dev/null || grep -q 'CHANGE_ME' .env 2>/dev/null; then
  echo "WARN: в .env есть пустые секреты или CHANGE_ME — проверьте перед продом"
fi

_nginx_needs_render() {
  [ ! -f nginx/nginx.prod.conf ] && return 0
  grep -q "make configure" nginx/nginx.prod.conf 2>/dev/null && return 0
  grep -q 'server_name ${' nginx/nginx.prod.conf 2>/dev/null && return 0
  if ! grep -qF "server_name ${ADMIN_HOST_CHECK};" nginx/nginx.prod.conf 2>/dev/null; then
    return 0
  fi
  if ! grep -q "resolver 127.0.0.11" nginx/nginx.prod.conf 2>/dev/null; then
    return 0
  fi
  if ! grep -q 'yandex_[a-f0-9]' nginx/nginx.prod.conf 2>/dev/null; then
    return 0
  fi
  return 1
}

_nginx_pass_real_ip() {
  local conf="nginx/nginx.prod.conf"
  [ -f "$conf" ] || return 0
  if grep -q 'glosix_client_ip' "$conf"; then
    return 0
  fi
  if ! grep -q 'proxy_set_header X-Real-IP $remote_addr;' "$conf"; then
    return 0
  fi
  echo "==> nginx.prod.conf: передаём реальный IP посетителя, а не адрес прокси"
  python3 - "$conf" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
text = path.read_text()
needle = "resolver 127.0.0.11 valid=10s ipv6=off;\n"
insert = needle + """
map $http_x_real_ip $glosix_client_ip {
    default $http_x_real_ip;
    ""      $remote_addr;
}
"""
if "map $http_x_real_ip $glosix_client_ip" not in text:
    if needle in text:
        text = text.replace(needle, insert, 1)
    else:
        text = insert + "\n" + text
text = text.replace("proxy_set_header X-Real-IP $remote_addr;", "proxy_set_header X-Real-IP $glosix_client_ip;")
path.write_text(text)
PY
}

_nginx_pass_real_ip

if _nginx_needs_render; then
  if [ -f hosting.config ]; then
    echo "==> nginx.prod.conf: render from hosting.config"
    bash scripts/render-nginx.sh
  else
    echo "WARN: nginx.prod.conf неполный, hosting.config нет — не перезаписываем (правьте вручную)"
  fi
else
  echo "==> nginx.prod.conf: OK (не перезаписываем)"
fi

export GIT_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "==> GIT_COMMIT=${GIT_COMMIT}"
export GIT_COMMIT

echo "==> Backup DB (optional)"
bash scripts/backup-db.sh 2>/dev/null || echo "    backup skipped"

echo "==> Build: backend, frontend, admin, worker"
$COMPOSE build --pull backend frontend admin worker

echo "==> Start stack"
$COMPOSE up -d --remove-orphans

if grep -qE '^(ANTHROPIC_API_KEY|DEEPSEEK_API_KEY|GIGACHAT_CREDENTIALS|PERPLEXITY_API_KEY)=.+' .env 2>/dev/null; then
  echo "==> API keys в .env — пересоздаём backend/worker (подхват ключей LLM)"
  $COMPOSE up -d --force-recreate backend worker
fi

if ! _backend_health_ok; then
  if ! _wait_backend_health "backend startup" 45; then
    exit 1
  fi
fi

echo "==> Alembic migrations"
$COMPOSE exec -T backend alembic upgrade head

echo "==> Recreate frontend, admin, nginx (новый JS и upstream IP; иначе 502 на admin)"
$COMPOSE up -d --force-recreate frontend admin nginx

if ! _backend_health_ok; then
  if ! _wait_backend_health "after nginx recreate" 30; then
    exit 1
  fi
fi

echo "==> Cleanup expired uploads (optional)"
$COMPOSE exec -T backend python scripts/cleanup_uploads.py 2>/dev/null || true

if grep -qE '^DEEPSEEK_API_KEY=.+' .env 2>/dev/null; then
  echo "==> DeepSeek: синхронизация answer-промптов в БД"
  $COMPOSE exec -T backend python scripts/sync_provider_answer_prompts.py deepseek --apply || true
fi
if grep -qE '^ANTHROPIC_API_KEY=.+' .env 2>/dev/null; then
  echo "==> Claude: синхронизация answer-промптов в БД (отдельно от DeepSeek)"
  $COMPOSE exec -T backend python scripts/sync_provider_answer_prompts.py anthropic_claude --apply || true
fi

_check_proxy_api_health() {
  local host="$1"
  curl -sf "http://127.0.0.1:${PROXY_PORT}/api/health" -H "Host: ${host}" >/dev/null 2>&1
}

echo "==> Health checks (127.0.0.1:${PROXY_PORT})"
for i in $(seq 1 30); do
  if _check_proxy_api_health "${API_HOST_CHECK}"; then
    echo "    API OK (Host: ${API_HOST_CHECK})"
    break
  fi
  if _check_proxy_api_health "${APP_HOST_CHECK}"; then
    echo "    API OK (Host: ${APP_HOST_CHECK})"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "    API FAIL через nginx (пробовали Host: ${API_HOST_CHECK}, ${APP_HOST_CHECK})"
    echo "    Прямой backend:"
    $COMPOSE exec -T backend curl -sS -m 5 http://127.0.0.1:8000/health 2>&1 | head -c 200 || true
    echo ""
    echo "    nginx:"
    $COMPOSE logs nginx --tail 20
    echo "    backend:"
    $COMPOSE logs backend --tail 40
    echo "    Диагностика: bash scripts/verify-deploy.sh"
    exit 1
  fi
  sleep 2
done

APP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:${PROXY_PORT}/" -H "Host: ${APP_HOST_CHECK}" || echo "000")
ADMIN_CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:${PROXY_PORT}/login" -H "Host: ${ADMIN_HOST_CHECK}" || echo "000")
ADMIN_TITLE=$(curl -s "http://127.0.0.1:${PROXY_PORT}/login" -H "Host: ${ADMIN_HOST_CHECK}" | grep -oi '<title>[^<]*</title>' | head -1 || true)

_frontend_bundle_has_attach_menu() {
  # Тело бандла приходит через stdin: _frontend_bundle_has_attach_menu <<<"$body"
  grep -q 'composer-attach-dropdown'
}

_check_frontend_bundle_in_container() {
  $COMPOSE exec -T frontend sh -c 'grep -q composer-attach-dropdown /usr/share/nginx/html/assets/*.js' 2>/dev/null
}

_check_frontend_bundle_via_proxy() {
  local app_html app_js
  app_html=$(curl -sf "http://127.0.0.1:${PROXY_PORT}/" -H "Host: ${APP_HOST_CHECK}" 2>/dev/null || true)
  app_js=$(echo "$app_html" | grep -oE '/assets/index-[^"[:space:]]+\.js' | head -1 || true)
  if [ -z "$app_js" ]; then
    echo "    app bundle (proxy): не найден /assets/index-*.js в index.html"
    return 1
  fi
  local body
  body=$(curl -sf "http://127.0.0.1:${PROXY_PORT}${app_js}" -H "Host: ${APP_HOST_CHECK}" 2>/dev/null || true)
  if [ -z "$body" ]; then
    echo "    app bundle (proxy): не удалось скачать ${app_js}"
    return 1
  fi
  if _frontend_bundle_has_attach_menu <<<"$body"; then
    echo "    app bundle: attach menu OK (${app_js})"
    return 0
  fi
  echo "    app bundle: старый JS (${app_js}) — нет composer-attach-dropdown"
  return 1
}

_check_frontend_bundle() {
  if _check_frontend_bundle_in_container; then
    local js_path
    js_path=$($COMPOSE exec -T frontend sh -c 'ls /usr/share/nginx/html/assets/index-*.js 2>/dev/null | head -1' | tr -d '\r')
    echo "    app bundle: attach menu OK (container ${js_path:-/assets/index-*.js})"
    if ! _check_frontend_bundle_via_proxy; then
      echo "    WARN: через nginx устаревший JS — пересоздаём nginx"
      $COMPOSE up -d --force-recreate nginx
      sleep 2
      _check_frontend_bundle_via_proxy
    fi
    return 0
  fi
  _check_frontend_bundle_via_proxy
}

if [ ! -f frontend/src/components/ComposerAttachMenu.tsx ]; then
  echo "ERROR: в репозитории нет ComposerAttachMenu — сначала git pull origin main"
  exit 1
fi

if ! _check_frontend_bundle; then
  echo "==> Пересборка frontend --no-cache (устаревший образ или кэш Docker)"
  $COMPOSE build --no-cache frontend
  $COMPOSE up -d --force-recreate frontend nginx
  sleep 3
  if ! _check_frontend_bundle; then
    echo "ERROR: frontend без меню вложений после --no-cache."
    echo "       Текущий коммит: $(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
    echo "       Ожидаемый origin/main: $(git rev-parse --short origin/main 2>/dev/null || echo unknown)"
    echo "       1) git fetch origin && git reset --hard origin/main"
    echo "       2) $COMPOSE build --no-cache frontend"
    echo "       3) $COMPOSE up -d --force-recreate frontend nginx"
    echo "       4) bash scripts/verify-prod-frontend.sh"
    exit 1
  fi
fi

echo "    app (${APP_HOST_CHECK}): HTTP ${APP_CODE}"
echo "    admin (${ADMIN_HOST_CHECK}): HTTP ${ADMIN_CODE} ${ADMIN_TITLE}"

if [ "${ADMIN_CODE}" != "200" ]; then
  echo "ERROR: admin недоступен (HTTP ${ADMIN_CODE}) — часто 502 после обновления без пересоздания admin/nginx"
  echo "       $COMPOSE ps admin nginx"
  echo "       $COMPOSE logs admin --tail 30"
  echo "       bash scripts/fix-docker-admin-502.sh"
  exit 1
fi

if echo "${ADMIN_TITLE:-}" | grep -qi 'Glosix Admin'; then
  echo "    admin: OK (Glosix Admin)"
elif echo "${ADMIN_TITLE:-}" | grep -qi Glosix; then
  echo "ERROR: admin отдаёт frontend (Glosix) — проверьте server_name admin в nginx.prod.conf"
  exit 1
else
  echo "ERROR: admin не отдаёт Glosix Admin — проверьте контейнер admin и nginx.prod.conf (resolver 127.0.0.11)"
  exit 1
fi

$COMPOSE ps
echo "==> Update complete"
