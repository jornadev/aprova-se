#!/usr/bin/env python3
"""Gera tokens.csv (token,subject_id) para os testes com pausa, sem login durante a carga.

Faz login uma vez em cada conta do users.csv criado pelo seed.py. Com mais VUs que contas,
o run-pausa.sh repete as linhas. O token JWT vale 30 dias.

Uso: python3 tokens.py --base-url http://10.0.0.5:8080
"""
import argparse
import csv
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def login(base_url, row):
    body = json.dumps({"email": row["email"], "password": row["password"]}).encode()
    req = urllib.request.Request(base_url + "/api/auth/login", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["token"], row["subject_id"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", required=True)
    p.add_argument("--users", default="users.csv")
    p.add_argument("--out", default="tokens.csv")
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()

    rows = list(csv.DictReader(open(args.users, newline="")))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tokens = list(pool.map(lambda r: login(args.base_url.rstrip("/"), r), rows))
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["token", "subject_id"])
        w.writerows(tokens)
    print(f"OK: {len(tokens)} tokens em {args.out}")


if __name__ == "__main__":
    main()
