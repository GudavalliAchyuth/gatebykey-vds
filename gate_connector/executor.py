"""Outbound HTTPS execution. No arbitrary URL, headers, redirects, proxy or retries."""

import hashlib
import http.client
import ipaddress
import json
import os
import socket
import sqlite3
import ssl
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import quote_plus, unquote

from . import ledger
from .diagnostics import event
from .provider_catalog import resolve
from .policy import ID, decode, origin, project_response, require, validate
from .signing import betatransfer_sign


def _approved_connect(address, timeout, source_address):
    """Use the firewall's answer for this exact host, keeping TLS and Host unchanged."""
    host, port = address
    require(port == 443)
    routes = json.loads(Path("/run/gatebykey-routes.json").read_bytes())
    if host not in routes:
        # Manual pins are still enforced by nftables.
        return socket.create_connection(address, timeout, source_address)
    values = routes[host]
    require(type(values) is list and 1 <= len(values) <= 128)
    for value in values:
        require(type(value) is str and "%" not in value)
        addr = ipaddress.ip_address(value)
        require(addr.is_global and not addr.is_multicast and not addr.is_reserved
                and not getattr(addr, "ipv4_mapped", None))
    deadline = time.monotonic() + timeout
    for value in values:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            return socket.create_connection((value, port), remaining, source_address)
        except OSError:
            # Only TCP setup can fail over. No TLS handshake or HTTP request yet.
            continue
    raise OSError("No reachable approved address")


def https_connection(*args, **kwargs):
    conn = http.client.HTTPSConnection(*args, **kwargs)
    if os.environ.get("GATEBYKEY_NETWORK_PLAN") == "1":
        conn._create_connection = _approved_connect
    return conn


def initialize(path):
    # Explicit initialization keeps a lost state volume from silently resetting quotas.
    path = Path(path)
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE attempts (
            id TEXT PRIMARY KEY, digest TEXT NOT NULL, account TEXT NOT NULL, status TEXT NOT NULL
        )""")


def _reserve(db, job, limit, order, budgets=None):
    # Independent VDS delivery journal. Gate's application-level idempotency is upstream.
    stable = {k: v for k, v in job.items() if k != "expires_at"}
    digest = hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT digest, status FROM attempts WHERE id=?", (job["id"],)).fetchone()
        if row:
            return "conflict" if row[0] != digest else "duplicate_" + row[1]
        used = db.execute("SELECT COUNT(*) FROM attempts WHERE account=?", (job["account"],)).fetchone()[0]
        if used >= limit:
            return "quota_exhausted"
        if budgets is not None:
            ledger.tables(db)
            rows = db.execute("""SELECT o.amount_minor, o.currency FROM attempts a
                               LEFT JOIN operations o ON a.id=o.id WHERE a.account=?""", (job["account"],))
            reserved = 0
            for amount, currency in rows:
                if amount is None or currency is None:
                    event("budget_missing_history")
                    return "quota_exhausted"
                if currency == order["currency"]:
                    reserved += amount
            if reserved + order["amount_minor"] > budgets[order["currency"]]:
                event("budget_exhausted")
                return "quota_exhausted"
        # Remains uncertain if we crash at any point before recording the outcome.
        db.execute("INSERT INTO attempts VALUES (?, ?, ?, 'unknown')", (job["id"], digest, job["account"]))
        ledger.record(db, job, order)
    return None


def _send(job, profile, fields, credentials, ca_file):
    target = origin(profile["origin"])
    context = ssl.create_default_context(cafile=ca_file)
    key = credentials["api_key"]
    require(type(key) is str and key.isascii() and len(key) >= 12 and key.isprintable())
    require(not key.lower().startswith(("sk-keyguard-", "sk-gatebykey-")))
    forbidden = [key]
    path, body = resolve(profile)["path"], job["body"].encode("utf-8")
    headers = {"Content-Type": job["content_type"], "Accept": "application/json"}
    if job["operation"] == "betatransfer.checkout":
        secret = credentials["api_secret"]
        require(type(secret) is str and len(secret) >= 12)
        sign = betatransfer_sign(fields, list(fields), secret)
        path += "?token=" + quote_plus(key)
        body += b"&sign=" + sign.encode("ascii")
        forbidden.extend([secret, sign, quote_plus(key)])
    else:
        headers["Authorization"] = "Bearer " + key
        if job["operation"] == "stripe.checkout":
            # Keep the validated card-only form independent of account default API changes.
            headers["Stripe-Version"] = "2025-03-31.basil"
            headers["Idempotency-Key"] = job["id"]

    with closing(https_connection(target.hostname, target.port, context=context, timeout=10)) as conn:
        conn.connect()
        # Check the actual TLS peer, not a second DNS lookup. No HTTP data sent yet.
        peer = ipaddress.ip_address(conn.sock.getpeername()[0])
        require(peer.is_global and not peer.is_multicast and not peer.is_reserved
                and not getattr(peer, "ipv4_mapped", None))
        require(time.time() < job["expires_at"])
        conn.request("POST", path, body, headers)
        with conn.getresponse() as response:
            if not 200 <= response.status < 300:
                event("provider_http_error", status=response.status)
                raise ValueError("Provider HTTP error")
            raw = response.read(262_145)
            require(len(raw) <= 262_144)
    result = project_response(job["operation"], decode(raw.decode("utf-8")), profile)
    output = json.dumps(result, ensure_ascii=False)
    outputs = (output, unquote(output)) if job["operation"] != "chat" else (output,)
    if any(json.dumps(value, ensure_ascii=False)[1:-1] in text for text in outputs for value in forbidden):
        event("provider_response_filtered")
        raise ValueError("Unsafe provider response")
    return result


def execute(raw, config, state_path, *, credential_reader, defer_completion=False):
    """Return only protocol status and allowlisted results. Never serialize an exception."""
    reply = {"status": "denied"}
    try:
        job = decode(raw)
        if isinstance(job.get("id"), str) and ID.fullmatch(job["id"]):
            reply["id"] = job["id"]
        profile, fields = validate(job, config)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return reply
    reason = "credential_unavailable"
    try:
        reply["status"] = "unavailable"
        credentials = credential_reader(job["account"])
        reason = "journal_unavailable"
        with closing(sqlite3.connect(Path(state_path).resolve().as_uri() + "?mode=rw", uri=True)) as db:
            status = _reserve(db, job, profile["max_calls"], config.get("orders", {}).get(job["id"], {}),
                              profile.get("max_total_minor"))
            if status:
                return {**reply, "status": status}
            reply["status"] = "unknown"
            reason = "provider_result_unknown"
            result = _send(job, profile, fields, credentials, config.get("provider_ca"))
            reason = "journal_commit_unknown"
            if not defer_completion:
                with db:
                    db.execute("UPDATE attempts SET status='completed' WHERE id=?", (job["id"],))
            return {**reply, "status": "completed", "result": result}
    except Exception:
        event(reason)
        # Even transport errors can include the full BetaTransfer URL with its token.
        return reply
