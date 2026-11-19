#!/usr/bin/env python3
"""Massa de dados para os testes de carga do Aprova-se (TCC).

Cria N usuários via API, cada um com S disciplinas e K sessões de estudo,
e gera o users.csv lido pelo plano do JMeter (email,password,subject_id).

Só usa a biblioteca padrão, para rodar direto na VM do JMeter.
Os dados são determinísticos (random com semente por usuário) para que a
massa seja a mesma nas três nuvens. As datas são relativas ao dia da execução.

Idempotente: se o usuário já existe, faz login e só cria o que estiver faltando.
Antes de rodar de novo depois de um teste, aplique o reset.sql.

Uso:
    python3 seed.py --base-url http://10.0.0.5:8080
"""
import argparse
import csv
import json
import random
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

SUBJECT_NAMES = [
    "Língua Portuguesa", "Raciocínio Lógico", "Direito Constitucional",
    "Direito Administrativo", "Informática", "Legislação Específica",
    "Contabilidade", "Atualidades",
]
COLORS = ["#3b82f6", "#ef4444", "#22c55e", "#f59e0b", "#8b5cf6", "#ec4899", "#14b8a6", "#64748b"]
SEED_CONTENT = "seed"


class ApiError(Exception):
    pass


def request(base_url, method, path, body=None, token=None, retries=3):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(retries):
        req = urllib.request.Request(base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            if e.code < 500:
                try:
                    return e.code, json.loads(raw) if raw else None
                except ValueError:
                    return e.code, raw.decode(errors="replace")
            err = f"HTTP {e.code} em {method} {path}: {raw[:200]!r}"
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = f"{type(e).__name__} em {method} {path}: {e}"
        time.sleep(1 + attempt * 2)
    raise ApiError(err)


def expect(status, body, method, path):
    if status != 200:
        raise ApiError(f"HTTP {status} em {method} {path}: {body}")
    return body


def authenticate(args, email, name):
    status, body = request(args.base_url, "POST", "/api/auth/register", {
        "name": name, "email": email, "password": args.password, "termsAccepted": True,
    })
    if status == 200:
        return body["token"], True
    status, body = request(args.base_url, "POST", "/api/auth/login",
                           {"email": email, "password": args.password})
    return expect(status, body, "POST", "/api/auth/login")["token"], False


def seed_user(args, i):
    rng = random.Random(1000 + i)
    email = f"loadtest{i:03d}@aprova.se"
    token, created = authenticate(args, email, f"Load Test {i:03d}")
    base = args.base_url

    subjects = expect(*request(base, "GET", "/api/subjects", token=token), "GET", "/api/subjects")
    for s in range(len(subjects), args.subjects):
        body = {
            "name": SUBJECT_NAMES[s % len(SUBJECT_NAMES)],
            "color": COLORS[s % len(COLORS)],
            "priority": args.subjects - s,
            "weeklyHours": float(rng.choice([2, 3, 4, 5, 6])),
        }
        subjects.append(expect(*request(base, "POST", "/api/subjects", body, token), "POST", "/api/subjects"))
    subject_ids = sorted(s["id"] for s in subjects)[:args.subjects]

    page = expect(*request(base, "GET", "/api/sessions?size=1", token=token), "GET", "/api/sessions")
    existing = page.get("totalElements", 0)
    now = datetime.now().replace(second=0, microsecond=0)
    for k in range(args.sessions):
        # consome o rng sempre, para que a massa não dependa do que já existe
        started = now - timedelta(days=rng.randint(0, args.days - 1),
                                  hours=rng.randint(0, 12), minutes=rng.randint(0, 59))
        duration = rng.randint(20, 120)
        correct, wrong = rng.randint(0, 30), rng.randint(0, 15)
        if k < existing:
            continue
        body = {
            "subject": {"id": subject_ids[k % len(subject_ids)]},
            "startedAt": started.isoformat(),
            "duration": duration,
            "content": SEED_CONTENT,
            "correctAnswers": correct,
            "wrongAnswers": wrong,
        }
        expect(*request(base, "POST", "/api/sessions", body, token), "POST", "/api/sessions")

    return {"email": email, "subject_id": subject_ids[0], "created": created,
            "new_sessions": max(0, args.sessions - existing)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", required=True, help="ex.: http://10.0.0.5:8080 (sem barra no final)")
    p.add_argument("--users", type=int, default=250)
    p.add_argument("--subjects", type=int, default=5)
    p.add_argument("--sessions", type=int, default=50)
    p.add_argument("--days", type=int, default=60, help="janela de datas das sessões (dias para trás)")
    p.add_argument("--password", required=True, help="senha das contas de teste")
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--out", default="users.csv")
    args = p.parse_args()
    args.base_url = args.base_url.rstrip("/")
    if args.subjects > len(SUBJECT_NAMES):
        p.error(f"--subjects no máximo {len(SUBJECT_NAMES)}")

    t0 = time.time()
    results, errors = {}, []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(seed_user, args, i): i for i in range(1, args.users + 1)}
        for n, fut in enumerate(as_completed(futures), 1):
            i = futures[fut]
            try:
                results[i] = fut.result()
            except Exception as e:
                errors.append((i, e))
                print(f"[erro] usuário {i}: {e}", file=sys.stderr)
            if n % 25 == 0 or n == args.users:
                print(f"{n}/{args.users} usuários ({time.time() - t0:.0f}s)")

    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["email", "password", "subject_id"])
        for i in sorted(results):
            w.writerow([results[i]["email"], args.password, results[i]["subject_id"]])

    created = sum(r["created"] for r in results.values())
    sessions = sum(r["new_sessions"] for r in results.values())
    print(f"\nOK: {len(results)} usuários ({created} novos), {sessions} sessões criadas, "
          f"{len(errors)} erros, {time.time() - t0:.0f}s. CSV: {args.out}")
    print(f"Esperado no banco: {args.users * args.sessions} sessões 'seed' "
          f"e {args.users * args.sessions * 5} revisões.")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
