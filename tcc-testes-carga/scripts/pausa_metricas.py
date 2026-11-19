#!/usr/bin/env python3
"""Métricas das máquinas nos testes com pausa, por cenário (janelas de execucoes.csv).

CPU do app e do JMeter (sar, 5 s), CPU do banco (métrica nativa, 1 min), conexões e memória.
Grava results/pausa_metricas.csv. Uso: python3 pausa_metricas.py
"""
import csv
import datetime as dt
import glob
import gzip
import json
import os
import statistics as st

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
UTC = dt.timezone.utc
# provedor, usuários, pasta, sufixo das pastas de métricas
CENARIOS = [(p, u, f"{p}-pausa", "") for p in ("aws", "azure", "gcp") for u in (1000, 5000)]
CENARIOS += [("aws", 10000, "aws-pausa-tomcat", "2"), ("azure", 10000, "azure-pausa-tomcat", "2"),
             ("gcp", 10000, "gcp-pausa-timeout", "3")]


def iso(s):
    d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (d if d.tzinfo else d.replace(tzinfo=UTC)).timestamp()


def cpu_sar(path):
    pts = []
    for ln in gzip.open(path, "rt"):
        c = ln.rstrip("\n").split(";")
        if ln.startswith("#"):
            if pts:
                break
            continue
        if c[3] == "-1":
            t = dt.datetime.strptime(c[2], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC).timestamp()
            pts.append((t, 100 - float(c[-1])))
    return pts


def cpu_banco(prov, pasta):
    d = os.path.join(DIR, pasta, "nuvem")
    if prov == "aws":
        return [(iso(x["Timestamp"]), x["Average"]) for x in json.load(open(f"{d}/rds_CPUUtilization.json"))["Datapoints"]]
    if prov == "azure":
        return [(iso(x["timeStamp"]), x["average"]) for x in json.load(open(f"{d}/db_cpu_percent.json"))["value"][0]["timeseries"][0]["data"]
                if x.get("average") is not None]
    return [(iso(p["interval"]["endTime"]), p["value"]["doubleValue"] * 100) for s in json.load(open(f"{d}/database_cpu_utilization.json"))["timeSeries"] for p in s["points"]]


def dentro(pts, jan):
    return [v for t, v in pts if any(a <= t <= b for a, b in jan)]


def res(vals):
    return (round(st.mean(vals), 1), round(max(vals), 1)) if vals else (None, None)


saida = []
for prov, u, pasta, suf in CENARIOS:
    base = os.path.join(DIR, pasta)
    jan = [(int(r["inicio"]) / 1000, int(r["fim"]) / 1000) for r in csv.DictReader(open(f"{base}/execucoes.csv")) if int(r["usuarios"]) == u]
    maq = f"{base}/maquinas"
    app = res(dentro(cpu_sar(f"{maq}/metricas-app{suf}/sar.csv.gz"), jan))
    jm = res(dentro(cpu_sar(f"{maq}/metricas-jm{suf}/sar.csv.gz"), jan))
    db = res(dentro(cpu_banco(prov, pasta), jan))
    soc = [(iso(r["ts"]), r) for r in csv.DictReader(open(f"{maq}/metricas-app{suf}/sockets.csv"))]
    soc = [r for t, r in soc if any(a <= t <= b for a, b in jan)]
    sj = [(iso(r["ts"]), r) for r in csv.DictReader(open(f"{maq}/metricas-jm{suf}/sockets.csv"))]
    sj = [r for t, r in sj if any(a <= t <= b for a, b in jan)]
    pg = [(iso(r["ts"]), r) for r in csv.DictReader(open(f"{maq}/metricas-db{suf}/pg_stats.csv"))]
    pg = [r for t, r in pg if any(a <= t <= b for a, b in jan)]
    saida.append({
        "provedor": prov, "usuarios": u, "app_cpu_med": app[0], "app_cpu_max": app[1], "banco_cpu_med": db[0], "banco_cpu_max": db[1],
        "jmeter_cpu_med": jm[0], "jmeter_cpu_max": jm[1],
        "conexoes_8080_max": max(int(r["estab_8080"]) for r in soc), "app_threads_max": max(int(r["java_threads"]) for r in soc),
        "app_rss_mb_max": max(int(r["java_rss_kb"]) for r in soc) // 1024, "jmeter_rss_mb_max": max(int(r["java_rss_kb"] or 0) for r in sj) // 1024,
        "banco_ativas_max": max(int(r["ativas"]) for r in pg), "banco_lock_max": max(int(r["esperando_lock"]) for r in pg),
    })
with open(os.path.join(DIR, "pausa_metricas.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(saida[0]))
    w.writeheader()
    w.writerows(saida)
for s in saida:
    print(s)
