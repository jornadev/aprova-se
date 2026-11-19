#!/usr/bin/env bash
# Coleta contínua de métricas numa VM (roda em segundo plano durante os testes).
# Uso: ./coleta-vm.sh <papel: app|jmeter> <pasta de saída> [intervalo em s, padrão 5]
# Saídas: sar.bin (CPU, memória, disco, rede, sockets), sockets.csv, jvm.csv (só com processo Java)
ROLE=${1:?papel}; OUT=${2:?pasta}; INT=${3:-5}
mkdir -p "$OUT"
lscpu > "$OUT/lscpu.txt"; free -m > "$OUT/free-inicio.txt"; uname -a > "$OUT/uname.txt"
sar -A -o "$OUT/sar.bin" "$INT" > /dev/null 2>&1 &
echo $! > "$OUT/sar.pid"
echo "ts,estab_total,estab_8080,estab_5432,time_wait,java_threads,java_rss_kb" > "$OUT/sockets.csv"
echo "ts,S0U,S1U,EU,OU,MU,YGC,YGCT,FGC,FGCT,GCT" > "$OUT/jvm.csv"
while true; do
  TS=$(date -u +%FT%TZ)
  EST=$(ss -Htn state established | wc -l)
  E80=$(ss -Htn state established '( sport = :8080 or dport = :8080 )' | wc -l)
  E54=$(ss -Htn state established '( dport = :5432 )' | wc -l)
  TW=$(ss -Htn state time-wait | wc -l)
  PID=$(pgrep -x java | head -1)
  if [ -n "$PID" ]; then
    TH=$(ls /proc/"$PID"/task 2>/dev/null | wc -l)
    RSS=$(awk '/VmRSS/ {print $2}' /proc/"$PID"/status 2>/dev/null)
    if command -v jstat >/dev/null; then
      jstat -gc "$PID" 2>/dev/null | awk -v t="$TS" 'NR==2 {print t","$3","$4","$6","$8","$10","$13","$14","$15","$16","$NF}' >> "$OUT/jvm.csv"
    fi
  else TH=0; RSS=0; fi
  echo "$TS,$EST,$E80,$E54,$TW,$TH,$RSS" >> "$OUT/sockets.csv"
  sleep "$INT"
done
