#!/usr/bin/env bash
# Amostra o PostgreSQL a cada 15 s pela VM do JMeter (uma consulta leve).
# Uso: DB_HOST=... DB_USER=... PGPASSWORD=... ./coleta-db.sh <pasta de saída>
OUT=${1:?pasta}; mkdir -p "$OUT"
DB_USER=${DB_USER:-postgres}
Q="select now() at time zone 'utc', (select count(*) from pg_stat_activity where state='active'), (select count(*) from pg_stat_activity where state='idle'), (select count(*) from pg_stat_activity where wait_event_type='Lock'), xact_commit, xact_rollback, blks_read, blks_hit, tup_returned, tup_fetched, tup_inserted, tup_deleted, deadlocks, temp_bytes, pg_database_size('postgres') from pg_stat_database where datname='postgres'"
echo "ts,ativas,ociosas,esperando_lock,xact_commit,xact_rollback,blks_read,blks_hit,tup_returned,tup_fetched,tup_inserted,tup_deleted,deadlocks,temp_bytes,tamanho_bytes" > "$OUT/pg_stats.csv"
while true; do
  psql -h "$DB_HOST" -U "$DB_USER" -d postgres -AtF, -c "$Q" >> "$OUT/pg_stats.csv" 2>> "$OUT/pg_stats.err"
  sleep 15
done
