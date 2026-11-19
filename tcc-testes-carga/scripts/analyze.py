#!/usr/bin/env python3
"""Resume os .jtl de um ou mais provedores (results/<provedor>/rN_XXu.jtl).

Para cada cenário e rodada: requisições, % de erros, P90/P95/P99, média, throughput e
custo por 1.000 requisições. Erros contam sobre tudo o que foi tentado (inclusive login
com falha); throughput e custo contam só as requisições bem-sucedidas. Depois agrega as 3 rodadas (média e CV).
Também detalha P95 por endpoint (média das rodadas).

Uso:
    python3 analyze.py aws                      # preço/h lido de PRICES
    python3 analyze.py aws gcp azure --csv resumo.csv
"""
import argparse
import csv
import glob
import gzip
import math
import os
import re
import statistics as st
from collections import defaultdict

# Preço/h da VM da aplicação + banco gerenciado (US$, sob demanda, região de São Paulo)
PRICES = {
    "aws": 0.15262 + 0.221,                    # m7i-flex.large + RDS db.m7g.large (Pricing API, 04/10/2026)
    "aws-piloto-t4g-micro": 0.15262 + 0.034,   # piloto: m7i-flex.large + RDS db.t4g.micro
    # e2-standard-2 (2 x 0,0346242 + 8 x 0,00464025) + Cloud SQL zonal 2 vCPU/8 GB (2 x 0,062 + 8 x 0,0105)
    # Cloud Billing Catalog API, 04/10/2026
    "gcp": 0.1063704 + 0.208,
    # Standard_D2s_v4 Linux + PostgreSQL Flexible GP Ddsv5 2 vCores (Azure Retail Prices API, 04/10/2026)
    "azure": 0.153 + 0.24,
}
# Testes complementares (18/10/2026): repetição e carga baixa usam o mesmo ambiente
for _p in ("aws", "gcp", "azure"):
    PRICES[f"{_p}-rep"] = PRICES[f"{_p}-baixa"] = PRICES[_p]
# Banco de 4 vCPU/16 GB: RDS db.m7g.xlarge US$ 0,442/h; Cloud SQL 4 x 0,062 + 16 x 0,0105; Azure D4ds_v5 4 x 0,12
PRICES["aws-db4"] = 0.15262 + 0.442
PRICES["gcp-db4"] = 0.1063704 + 0.416
PRICES["azure-db4"] = 0.153 + 0.48
# Testes com pausa (1.000/5.000/10.000 VUs): banco de 4 vCPU/16 GB, mesmo preço do db4
for _p in ("aws", "gcp", "azure"):
    PRICES[f"{_p}-pausa"] = PRICES[f"{_p}-pausa-tomcat"] = PRICES[f"{_p}-db4"]
PRICES["gcp-pausa-timeout"] = PRICES["gcp-db4"]

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")


def pct(sorted_vals, p):
    """Percentil pelo método nearest-rank."""
    k = max(0, math.ceil(p / 100 * len(sorted_vals)) - 1)
    return sorted_vals[k]


def summarize(path, price_h):
    rows = list(csv.DictReader((gzip.open if path.endswith(".gz") else open)(path, "rt", newline="")))
    el = sorted(int(r["elapsed"]) for r in rows)
    start = min(int(r["timeStamp"]) for r in rows)
    end = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rows)
    dur = (end - start) / 1000
    errors = sum(r["success"] != "true" for r in rows)
    ok = len(rows) - errors
    by_label = defaultdict(list)
    for r in rows:
        by_label[r["label"]].append(int(r["elapsed"]))
    return {
        "n": len(rows), "err_pct": 100 * errors / len(rows),
        "p90": pct(el, 90), "p95": pct(el, 95), "p99": pct(el, 99), "mean": st.mean(el),
        "tput": ok / dur, "dur_s": dur,
        "cost_1k": price_h * dur / 3600 / ok * 1000 if price_h else None,
        "label_p95": {k: pct(sorted(v), 95) for k, v in by_label.items()},
    }


def cv(vals):
    m = st.mean(vals)
    return 100 * st.pstdev(vals) / m if len(vals) > 1 and m else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("providers", nargs="+")
    ap.add_argument("--csv", help="grava o resumo por rodada neste arquivo")
    args = ap.parse_args()

    out_rows = []
    for prov in args.providers:
        price = PRICES.get(prov)
        runs = defaultdict(dict)
        for path in sorted(glob.glob(os.path.join(DIR, prov, "r*_*u.jtl*"))):
            m = re.search(r"r(\d+)_(\d+)u\.jtl(\.gz)?$", path)
            rnd, users = int(m.group(1)), int(m.group(2))
            runs[users][rnd] = s = summarize(path, price)
            out_rows.append({"provedor": prov, "rodada": rnd, "usuarios": users,
                             **{k: v for k, v in s.items() if k != "label_p95"}})

        print(f"\n=== {prov.upper()}  (preço/h app+banco: {price and f'US$ {price:.5f}'})")
        print(f"{'VUs':>4} {'rod':>3} {'req':>6} {'err%':>5} {'P90':>5} {'P95':>5} {'P99':>5} "
              f"{'média':>6} {'req/s':>7} {'dur(s)':>7} {'US$/1k req':>11}")
        for users in sorted(runs):
            for rnd in sorted(runs[users]):
                s = runs[users][rnd]
                c = f"{s['cost_1k']:.6f}" if s["cost_1k"] is not None else "-"
                print(f"{users:>4} {rnd:>3} {s['n']:>6} {s['err_pct']:>5.2f} {s['p90']:>5} {s['p95']:>5} "
                      f"{s['p99']:>5} {s['mean']:>6.1f} {s['tput']:>7.1f} {s['dur_s']:>7.1f} {c:>11}")
            rs = list(runs[users].values())
            mean = lambda k: st.mean(r[k] for r in rs)
            c = f"{mean('cost_1k'):.6f}" if price else "-"
            print(f"{users:>4} {'méd':>3} {sum(r['n'] for r in rs):>6} {mean('err_pct'):>5.2f} "
                  f"{mean('p90'):>5.0f} {mean('p95'):>5.0f} {mean('p99'):>5.0f} {mean('mean'):>6.1f} "
                  f"{mean('tput'):>7.1f} {mean('dur_s'):>7.1f} {c:>11}")
            print(f"{'':>4} {'CV%':>3} {'':>6} {'':>5} {cv([r['p90'] for r in rs]):>5.1f} "
                  f"{cv([r['p95'] for r in rs]):>5.1f} {cv([r['p99'] for r in rs]):>5.1f} "
                  f"{cv([r['mean'] for r in rs]):>6.1f} {cv([r['tput'] for r in rs]):>7.1f}")

        print("\nP95 por endpoint (ms, média das rodadas):")
        labels = sorted({l for u in runs for r in runs[u].values() for l in r["label_p95"] if "login" not in l})
        print(f"{'endpoint':<28}" + "".join(f"{str(u) + ' VUs':>10}" for u in sorted(runs)))
        for l in labels:
            print(f"{l:<28}" + "".join(
                f"{st.mean(r['label_p95'][l] for r in runs[u].values()):>10.0f}" for u in sorted(runs)))

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
            w.writeheader()
            w.writerows(out_rows)
        print(f"\nCSV: {args.csv}")


if __name__ == "__main__":
    main()
