#!/usr/bin/env bash
# Rodada com pausa e sem login: 1.000 -> 5.000 -> 10.000 VUs, reset e pausa antes de cada cenário.
#
# Uso:
#   export APP_HOST=... DB_HOST=... PGPASSWORD=... JMETER=...
#   ./run-pausa.sh azure 1
#
# Opcionais: DB_USER (postgres), DB_NAME (postgres), APP_PORT (8080), SCENARIOS ("1000 5000 10000"),
#   CYCLES (3), RAMPUP (60), COOLDOWN (60), PAUSE_MS (20000), PAUSE_RANGE_MS (20000), JM_HEAP (12g), CSV (tokens.csv),
#   CONNECT_TIMEOUT (10000), RESPONSE_TIMEOUT (60000)
set -euo pipefail

PROVIDER=${1:?provedor}
ROUND=${2:?rodada}
: "${APP_HOST:?defina APP_HOST}" "${DB_HOST:?defina DB_HOST}" "${PGPASSWORD:?defina PGPASSWORD}"
export PGPASSWORD
APP_PORT=${APP_PORT:-8080}; DB_USER=${DB_USER:-postgres}; DB_NAME=${DB_NAME:-postgres}
JMETER=${JMETER:-jmeter}; SCENARIOS=${SCENARIOS:-1000 5000 10000}; CYCLES=${CYCLES:-3}
RAMPUP=${RAMPUP:-60}; COOLDOWN=${COOLDOWN:-60}; PAUSE_MS=${PAUSE_MS:-20000}; PAUSE_RANGE_MS=${PAUSE_RANGE_MS:-20000}
JM_HEAP=${JM_HEAP:-12g}; CSV=${CSV:-tokens.csv}
CONNECT_TIMEOUT=${CONNECT_TIMEOUT:-10000}; RESPONSE_TIMEOUT=${RESPONSE_TIMEOUT:-60000}

DIR="$(cd "$(dirname "$0")" && pwd)"
OUT="$DIR/results/$PROVIDER"
mkdir -p "$OUT"
LOG="$OUT/execucoes.csv"
[ -f "$LOG" ] || echo "provedor,rodada,usuarios,ciclos,requisicoes_jtl,erros,inicio,fim,duracao_s" > "$LOG"
ulimit -n 200000 2>/dev/null || ulimit -n "$(ulimit -Hn)"

for USERS in $SCENARIOS; do
  NAME="r${ROUND}_${USERS}u"
  echo "=== $PROVIDER rodada $ROUND: $USERS usuários × $CYCLES ciclos"
  rm -rf "$OUT/$NAME.jtl" "$OUT/${NAME}_html"
  RUN_CSV="$DIR/tokens-$USERS.csv"
  awk -v n="$USERS" 'NR==1 {print; next} {a[++m]=$0} END {for (i=0; i<n; i++) print a[i%m+1]}' "$DIR/$CSV" > "$RUN_CSV"
  psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -q -v ON_ERROR_STOP=1 -f "$DIR/reset.sql" > "$OUT/${NAME}_reset.log"
  echo "reset ok; aguardando ${COOLDOWN}s"
  sleep "$COOLDOWN"

  HEAP="-Xms$JM_HEAP -Xmx$JM_HEAP" JVM_ARGS="-Xss256k" "$JMETER" -n -t "$DIR/aprovase-pausa.jmx" \
    -Jhost="$APP_HOST" -Jport="$APP_PORT" -Jusers="$USERS" -Jcycles="$CYCLES" -Jrampup="$RAMPUP" \
    -Jcsv="$RUN_CSV" -Jpause_ms="$PAUSE_MS" -Jpause_range_ms="$PAUSE_RANGE_MS" \
    -Jconnect_timeout="$CONNECT_TIMEOUT" -Jresponse_timeout="$RESPONSE_TIMEOUT" \
    -Jjmeter.save.saveservice.output_format=csv \
    -l "$OUT/$NAME.jtl" -j "$OUT/$NAME.log" -e -o "$OUT/${NAME}_html" > /dev/null

  read -r COUNT ERRORS START END DUR < <(python3 - "$OUT/$NAME.jtl" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], newline="")))
start = min(int(r["timeStamp"]) for r in rows)
end = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rows)
errors = sum(r["success"] != "true" for r in rows)
print(len(rows), errors, start, end, f"{(end - start) / 1000:.3f}")
PY
)
  echo "$PROVIDER,$ROUND,$USERS,$CYCLES,$COUNT,$ERRORS,$START,$END,$DUR" >> "$LOG"
  echo "requisições: $COUNT (esperado $(( USERS * CYCLES * 5 ))), erros: $ERRORS, duração: ${DUR}s"
done
echo "Rodada $ROUND concluída. Resultados em $OUT"
