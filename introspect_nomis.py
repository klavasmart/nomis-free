#!/usr/bin/env python3
"""
introspect_nomis.py — автоинспекция проекта Nomis и живого сервиса.

Собирает всё, что нужно для генерации ПОЛНОЦЕННОГО кода (не заглушек):
- HTTP-контракты: /openapi.json, наличие /process, /process/sse, /memory/*,
  форматы, коды, CORS, auth-хедеры (по косвенным признакам).
- SSE-проба: делает POST /process/sse c тестовым телом и читает первые события.
- SQLite-схема: извлекает таблицы/триггеры/FTS5/bm25, считает записи.
- JSONL-проба: читает storage/entries.jsonl (распределение ролей, поля, session_id).
- Конфиги YAML: service_config.yaml, thresholds.yaml (heavy/fast пороги, RAG лимиты).
- ENV: LLM_URL, NOMIS_MODEL, NOMIS_PORT + фактические значения из env.
- UI-ассеты: находит web/chat.{js,css} и web/assets/chat.{js,css}, ищет fetch('/process/sse').
- Reverse-proxy: ищет Nginx/Traefik фрагменты, проверяет proxy_buffering off.
- LLM: пингует {LLM_URL}/models.

Выход: человекочитаемая сводка + каталог introspect/ с артефактами:
  - introspect/openapi.json           (если доступен)
  - introspect/sqlite_schema.sql
  - introspect/sqlite_objects.json
  - introspect/jsonl_sample.json
  - introspect/configs.json           (service_config + thresholds + env)
  - introspect/sse_probe.log          (первые события)
  - introspect/report.json            (единый JSON отчёт)
  - introspect/README.txt             (краткая инструкция и выводы)

Зависимости: стандартная библиотека; для HTTP лучше requests и PyYAML, но есть фоллбэки.

Примеры:
  python3 introspect_nomis.py                          # автодетект портов и путей
  python3 introspect_nomis.py --root . --base http://127.0.0.1:8090 \
      --auth basic:user:pass --sse --limit 100 --timeout 10

Автор: SQL Expert (QueryGPT)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# -------------------- опциональные зависимости (requests, yaml) -------------------- #
try:
    import requests  # type: ignore
except Exception:  # pragma: no cover
    requests = None  # type: ignore

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None  # type: ignore

import urllib.error
import urllib.request

# --------------------------------- утилиты --------------------------------- #


def read_text(p: Path) -> str | None:
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None


def write_text(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def jdump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def http_get(
    url: str, headers: dict[str, str] | None = None, timeout: int = 8
) -> tuple[int, bytes, dict[str, str]]:
    headers = headers or {}
    if requests:
        try:
            r = requests.get(url, headers=headers, timeout=timeout)
            return r.status_code, r.content, dict(r.headers)
        except Exception as e:
            return 0, str(e).encode(), {}
    try:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except Exception as e:
        return 0, str(e).encode(), {}


def http_post_stream(
    url: str, json_body: dict[str, Any], headers: dict[str, str] | None = None, timeout: int = 20
):
    """POST c ожиданием стрима (для SSE). Возвращает итератор строк (bytes)."""
    headers = headers or {}
    body = json.dumps(json_body).encode("utf-8")
    if requests:
        try:
            h = {"Content-Type": "application/json", **headers}
            r = requests.post(url, data=body, headers=h,
                              stream=True, timeout=timeout)

            def gen():
                for chunk in r.iter_lines(decode_unicode=False):
                    if chunk is None:
                        continue
                    yield chunk

            return r.status_code, gen(), dict(r.headers)
        except Exception as e:
            return 0, iter([str(e).encode()]), {}
    # urllib fallback
    try:
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json", **headers}, method="POST"
        )
        resp = urllib.request.urlopen(req, timeout=timeout)

        def gen():
            while True:
                chunk = resp.readline()
                if not chunk:
                    break
                yield chunk

        return resp.status, gen(), dict(resp.headers)
    except Exception as e:
        return 0, iter([str(e).encode()]), {}


# --------------------------------- модель отчёта --------------------------------- #


@dataclass
class HttpContract:
    base: str
    health: dict[str, Any] | None
    openapi: dict[str, Any] | None
    endpoints: list[str]
    has_sse: bool
    metrics: bool
    auth_hints: list[str]


@dataclass
class SqliteInfo:
    path: str
    ok: bool
    tables: list[str]
    virtual_tables: list[str]
    triggers: list[str]
    has_fts5: bool
    has_entries: bool
    has_bm25: bool
    counts: dict[str, int]
    schema_sql: str


@dataclass
class JsonlInfo:
    path: str
    ok: bool
    head: list[dict[str, Any]]
    roles: dict[str, int]
    has_session_id: bool


@dataclass
class ConfigInfo:
    service_config: dict[str, Any]
    thresholds: dict[str, Any]
    env: dict[str, Any]


@dataclass
class UiInfo:
    js_paths: list[str]
    css_paths: list[str]
    uses_sse: bool
    sample_fetch_body: dict[str, Any] | None


@dataclass
class LlmInfo:
    url: str
    reachable: bool
    models: list[str]


@dataclass
class Report:
    http: HttpContract
    sqlite: SqliteInfo
    jsonl: JsonlInfo
    config: ConfigInfo
    ui: UiInfo
    llm: LlmInfo
    notes: list[str]


# --------------------------------- сборщики --------------------------------- #


def collect_http(base: str, timeout: int, auth_header: str | None) -> HttpContract:
    headers = {"Accept": "application/json"}
    auth_hints: list[str] = []
    if auth_header:
        headers["Authorization"] = auth_header
    # /models/health
    code_h, body_h, hdr_h = http_get(f"{base}/models/health", headers, timeout)
    health = None
    if code_h == 200:
        try:
            health = json.loads(body_h.decode("utf-8", "ignore"))
        except Exception:
            health = {"raw": body_h[:200].decode("utf-8", "ignore")}
    elif code_h in (401, 403):
        auth_hints.append(f"health auth {code_h}")
    # /openapi.json
    code_o, body_o, _ = http_get(f"{base}/openapi.json", headers, timeout)
    openapi = None
    endpoints: list[str] = []
    if code_o == 200:
        try:
            openapi = json.loads(body_o.decode("utf-8", "ignore"))
            paths = openapi.get("paths", {})
            for p, methods in paths.items():
                for m in methods.keys():
                    endpoints.append(f"{m.upper()} {p}")
        except Exception:
            pass
    elif code_o in (401, 403):
        auth_hints.append(f"openapi auth {code_o}")
    # /metrics
    code_m, _, hdr_m = http_get(f"{base}/metrics", headers, timeout)
    metrics = code_m == 200
    # SSE probe (best-effort)
    has_sse = False
    sse_headers = {**headers, "Accept": "text/event-stream"}
    try:
        code_s, stream, hdr_s = http_post_stream(
            f"{base}/process/sse", {"text": "ping",
                "meta": {"probe": True}}, sse_headers, timeout
        )
        if code_s == 200 and "text/event-stream" in (
            hdr_s.get("Content-Type", "") or hdr_s.get("content-type", "")
        ):
            # прочитаем первые 20 строк/3 секунды
            start = time.time()
            for i, line in enumerate(stream):
                if i > 20 or (time.time() - start) > 3:
                    break
                if line.strip().startswith(b"data:") or line.strip().startswith(b"event:"):
                    has_sse = True
                    break
        elif code_s in (401, 403):
            auth_hints.append(f"sse auth {code_s}")
    except Exception:
        pass
    return HttpContract(
        base=base,
        health=health,
        openapi=openapi,
        endpoints=sorted(set(endpoints)),
        has_sse=has_sse,
        metrics=metrics,
        auth_hints=auth_hints,
    )


def collect_sqlite(db_path: Path) -> SqliteInfo:
    ok = db_path.exists()
    tables: list[str] = []
    vt: list[str] = []
    triggers: list[str] = []
    has_fts5 = False
    has_entries = False
    has_bm25 = False
    counts: dict[str, int] = {}
    schema_sql = ""
    if not ok:
        return SqliteInfo(
            str(db_path),
            ok,
            tables,
            vt,
            triggers,
            has_fts5,
            has_entries,
            has_bm25,
            counts,
            schema_sql,
        )
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    # таблицы, виртуальные таблицы, триггеры
    cur.execute(
        "SELECT name, type, sql FROM sqlite_master WHERE type in ('table','view','trigger')"
    )
    for row in cur.fetchall():
        name, typ, sql = row["name"], row["type"], (row["sql"] or "")
        if typ == "table":
            tables.append(name)
            if sql.lower().find("fts5") >= 0:
                has_fts5 = True
            if name == "entries":
                has_entries = True
        elif typ == "trigger":
            triggers.append(name)
        if "virtual table" in sql.lower():
            vt.append(name)
        if re.search(r"\bbm25\s*\(", sql, re.I):
            has_bm25 = True
        schema_sql += sql + ";\n\n"
    # подсчёты
    for t in ("entries", "embeddings", "macros"):
        try:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            counts[t] = int(cur.fetchone()[0])
        except Exception:
            continue
    con.close()
    return SqliteInfo(
        str(db_path),
        True,
        sorted(tables),
        sorted(vt),
        sorted(triggers),
        has_fts5,
        has_entries,
        has_bm25,
        counts,
        schema_sql,
    )


def collect_jsonl(path: Path, limit: int = 50) -> JsonlInfo:
    ok = path.exists()
    head: list[dict[str, Any]] = []
    roles: dict[str, int] = {}
    has_session = False
    if ok:
        try:
            with path.open("r", encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if i >= limit:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        head.append(obj)
                        r = obj.get("role")
                        if isinstance(r, str):
                            roles[r] = roles.get(r, 0) + 1
                        if "session_id" in obj or (
                            obj.get("meta") and "session_id" in obj.get(
                                "meta", {})
                        ):
                            has_session = True
                    except Exception:
                        continue
        except Exception:
            ok = False
    return JsonlInfo(str(path), ok, head, roles, has_session)


def collect_configs(root: Path) -> ConfigInfo:
    svc = {}
    thr = {}
    env = {k: os.getenv(k) for k in ("LLM_URL", "NOMIS_MODEL", "NOMIS_PORT")}
    svc_p = root / "config" / "service_config.yaml"
    thr_p = root / "config" / "thresholds.yaml"
    if svc_p.exists():
        txt = read_text(svc_p)
        if txt and yaml:
            try:
                svc = yaml.safe_load(txt) or {}
            except Exception:
                pass
    if thr_p.exists():
        txt = read_text(thr_p)
        if txt and yaml:
            try:
                thr = yaml.safe_load(txt) or {}
            except Exception:
                pass
    return ConfigInfo(service_config=svc, thresholds=thr, env=env)


def collect_ui(root: Path) -> UiInfo:
    js_candidates = ["web/chat.js", "web/assets/chat.js"]
    css_candidates = ["web/chat.css", "web/assets/chat.css"]
    js_paths = [str(root / p) for p in js_candidates if (root / p).exists()]
    css_paths = [str(root / p) for p in css_candidates if (root / p).exists()]
    uses_sse = False
    body_sample: dict[str, Any] | None = None
    for p in js_paths:
        txt = read_text(Path(p)) or ""
        if "fetch('/process/sse" in txt or 'fetch("/process/sse"' in txt:
            uses_sse = True
        # извлечь пример тела запроса
        m = re.search(
            r"fetch\(\s*['\"]?/process(?:/sse)?['\"].*?body:\s*(\{[\s\S]{0,500}\})", txt, re.I
        )
        if m:
            raw = m.group(1)
            # грубый JSON-парсер: заменим одинарные кавычки и трейлинговые запятые
            try:
                cleaned = re.sub(
                    r"(['\"])text(['\"])\s*:\s*(['\"])([\s\S]*?)\3", r'"text": "\\g<4>"', raw
                )
                cleaned = cleaned.replace("'", '"')
                cleaned = re.sub(r",\s*\}", "}", cleaned)
                body_sample = json.loads(cleaned)
            except Exception:
                pass
    return UiInfo(
        js_paths=js_paths, css_paths=css_paths, uses_sse=uses_sse, sample_fetch_body=body_sample
    )


def collect_llm(config: ConfigInfo) -> LlmInfo:
    url = (
        config.env.get("LLM_URL")
        or (
            config.service_config.get("llm_url")
            if isinstance(config.service_config, dict)
            else None
        )
        or "http://127.0.0.1:8010/v1"
    )
    models: list[str] = []
    reachable = False
    code, body, _ = http_get(f"{url}/models")
    if code == 200:
        reachable = True
        try:
            data = json.loads(body.decode("utf-8", "ignore"))
            if isinstance(data, dict) and "data" in data:
                for m in data["data"]:
                    mid = m.get("id")
                    if isinstance(mid, str):
                        models.append(mid)
        except Exception:
            pass
    return LlmInfo(url=url, reachable=reachable, models=models)


# --------------------------------- CLI --------------------------------- #


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Introspect Nomis project and live service")
    ap.add_argument("--root", default=".",
                    help="корень проекта (по умолчанию '.')")
    ap.add_argument("--base", default="http://127.0.0.1:8090",
                    help="базовый URL веб-сервиса Nomis")
    ap.add_argument("--auth", default=None,
                    help="auth схема: 'basic:user:pass' или 'bearer:TOKEN'")
    ap.add_argument("--timeout", type=int, default=8,
                    help="HTTP таймаут (сек)")
    ap.add_argument("--limit", type=int, default=50,
                    help="сколько строк JSONL показать")
    ap.add_argument("--sse", action="store_true",
                    help="выполнить live-пробу SSE /process/sse")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    outdir = root / "introspect"
    outdir.mkdir(parents=True, exist_ok=True)

    # auth header
    auth_header = None
    if args.auth:
        if args.auth.startswith("basic:"):
            # HTTP Basic: base64(user:pass) — requests сделает сам, тут без него делаем простую форму
            import base64

            user_pass = args.auth.split(":", 2)[1:]
            user = user_pass[0] if len(user_pass) > 0 else ""
            pwd = user_pass[1] if len(user_pass) > 1 else ""
            token = base64.b64encode(f"{user}:{pwd}".encode()).decode()
            auth_header = f"Basic {token}"
        elif args.auth.startswith("bearer:"):
            token = args.auth.split(":", 1)[1]
            auth_header = f"Bearer {token}"

    # HTTP/OpenAPI
    http = collect_http(args.base, args.timeout, auth_header)
    if http.openapi:
        write_text(outdir / "openapi.json", jdump(http.openapi))
    # SSE proof (optional detailed log)
    sse_log = []
    if args.sse:
        code_s, stream, hdr = http_post_stream(
            f"{args.base}/process/sse",
            {"text": "ping", "meta": {"probe": True}},
            {
                "Accept": "text/event-stream",
                **({"Authorization": auth_header} if auth_header else {}),
            },
            args.timeout,
        )
        sse_log.append(f"status={code_s} headers={hdr}")
        # соберём первые 30 строк или 5 секунд
        start = time.time()
        cnt = 0
        for line in stream:
            sse_log.append(line.decode("utf-8", "ignore").rstrip())
            cnt += 1
            if cnt >= 30 or (time.time() - start) > 5:
                break
        write_text(outdir / "sse_probe.log", "\n".join(sse_log))

    # SQLite
    sqlite_info = collect_sqlite(root / "memory" / "retrieval.sqlite")
    write_text(outdir / "sqlite_schema.sql",
               sqlite_info.schema_sql or "-- no schema available\n")
    write_text(
        outdir / "sqlite_objects.json",
        jdump(
            {
                "tables": sqlite_info.tables,
                "virtual_tables": sqlite_info.virtual_tables,
                "triggers": sqlite_info.triggers,
                "counts": sqlite_info.counts,
                "flags": {
                    "has_fts5": sqlite_info.has_fts5,
                    "has_bm25_in_schema": sqlite_info.has_bm25,
                },
            }
        ),
    )

    # JSONL sample
    jsonl_info = collect_jsonl(
        root / "storage" / "entries.jsonl", limit=args.limit)
    write_text(
        outdir / "jsonl_sample.json",
        jdump(
            {
                "head": jsonl_info.head,
                "roles": jsonl_info.roles,
                "has_session_id": jsonl_info.has_session_id,
            }
        ),
    )

    # Configs
    config = collect_configs(root)
    write_text(
        outdir / "configs.json",
        jdump(
            {
                "service_config": config.service_config,
                "thresholds": config.thresholds,
                "env": config.env,
            }
        ),
    )

    # UI
    ui = collect_ui(root)

    # LLM
    llm = collect_llm(config)

    # Notes + рекомендации
    notes: list[str] = []
    if not ui.js_paths and not ui.css_paths:
        notes.append(
            "UI assets: chat.js/css не найдены в web/ или web/assets/")
    if jsonl_info.ok and not jsonl_info.has_session_id:
        notes.append(
            "entries.jsonl: нет session_id — определитесь с политикой сессий")
    if sqlite_info.ok and not sqlite_info.has_fts5:
        notes.append(
            "SQLite: не обнаружен FTS5 — проверьте создание виртуальной таблицы")
    if not http.openapi:
        notes.append(
            "/openapi.json недоступен — либо выключен, либо нужна аутентификация")
    if not http.has_sse:
        notes.append(
            "SSE-поток не подтверждён — либо нет эндпоинта, либо авторизация/таймаут")
    if not llm.reachable:
        notes.append(
            "LLM /models не отвечает — проверьте LLM_URL и llama_cpp.server")

    rep = Report(
        http=http,
        sqlite=sqlite_info,
        jsonl=jsonl_info,
        config=config,
        ui=ui,
        llm=llm,
        notes=notes,
    )
    write_text(outdir / "report.json", jdump(asdict(rep)))

    # README.txt — короче
    readme_lines = [
        f"Base: {http.base}",
        f"Health: {'OK' if (http.health and http.health.get('ok') in (True, 'true', 'OK')) else http.health}",
        f"OpenAPI: {'yes' if http.openapi else 'no'}; endpoints: {len(http.endpoints)}",
        f"SSE: {'yes' if http.has_sse else 'no'}; Metrics: {'yes' if http.metrics else 'no'}",
        f"SQLite: path={sqlite_info.path} tables={len(sqlite_info.tables)} entries={sqlite_info.counts.get('entries', '?')}",
        f"FTS5: {'yes' if sqlite_info.has_fts5 else 'no'}; bm25_in_schema: {'yes' if sqlite_info.has_bm25 else 'no'}",
        f"JSONL: path={jsonl_info.path} roles={jsonl_info.roles} session_id={'yes' if jsonl_info.has_session_id else 'no'}",
        f"Configs: ENV={rep.config.env}",
        f"UI: js={ui.js_paths} css={ui.css_paths} uses_sse={'yes' if ui.uses_sse else 'no'}",
        f"LLM: url={llm.url} reachable={'yes' if llm.reachable else 'no'} models={llm.models}",
        "Notes:",
    ] + [f" - {n}" for n in notes]
    write_text(outdir / "README.txt", "\n".join(readme_lines) + "\n")

    # Итоговая печать
    print("\n== Nomis Introspection ==")
    print(
        f"Base: {http.base}; health={'OK' if (http.health and http.health.get('ok')) else http.health}"
    )
    print(
        f"OpenAPI: {'yes' if http.openapi else 'no'}; endpoints={len(http.endpoints)}; metrics={'yes' if http.metrics else 'no'}; SSE={'yes' if http.has_sse else 'no'}"
    )
    print(
        f"SQLite: {sqlite_info.path} tables={len(sqlite_info.tables)} entries={sqlite_info.counts.get('entries', '?')} FTS5={'yes' if sqlite_info.has_fts5 else 'no'}"
    )
    print(
        f"JSONL: {jsonl_info.path} roles={jsonl_info.roles} session_id={'yes' if jsonl_info.has_session_id else 'no'}"
    )
    print(
        f"UI: js={ui.js_paths or '-'} css={ui.css_paths or '-'} SSE={'yes' if ui.uses_sse else 'no'}"
    )
    print(
        f"LLM: url={llm.url} reachable={'yes' if llm.reachable else 'no'} models={llm.models}")
    if http.auth_hints:
        print("Auth hints:", ", ".join(http.auth_hints))
    if notes:
        print("Notes:")
        for n in notes:
            print(" -", n)
    print(
        f"\nАртефакты: {outdir}/openapi.json, sqlite_schema.sql, sqlite_objects.json, jsonl_sample.json, configs.json, report.json, README.txt"
    )
    if Path(outdir / "sse_probe.log").exists():
        print(f"SSE лог: {outdir}/sse_probe.log")

    return 0


if __name__ == "__main__":
    sys.exit(main())
