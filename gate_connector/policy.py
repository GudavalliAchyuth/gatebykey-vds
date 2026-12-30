"""Strict, locally controlled request and response profiles for the customer node."""

import json
import re
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

from .provider_catalog import profiles, resolve

JSON = "application/json"
FORM = "application/x-www-form-urlencoded"
PROFILES = profiles()
FIELDS = {"version", "tenant", "project", "account", "operation", "id",
          "expires_at", "method", "path", "content_type", "body"}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,39}")


def require(valid):
    if not valid:
        raise ValueError("Rejected by local policy")


def _unique(items):
    result = dict(items)
    require(len(items) == len(result))
    return result


def decode(raw):
    obj = json.loads(raw, object_pairs_hook=_unique)
    require(type(obj) is dict)
    return obj


def origin(value):
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", value))
    parsed = urlsplit(value)
    require(parsed.hostname and parsed.port != 0)
    return parsed


def _chat(body, profile):
    data = decode(body)
    require(set(data) == {"model", "messages", "max_tokens"})
    require(data["model"] in profile["models"])
    require(type(data["max_tokens"]) is int and 0 < data["max_tokens"] <= profile["max_tokens"])
    require(type(data["messages"]) is list and 0 < len(data["messages"]) <= 64)
    for msg in data["messages"]:
        require(type(msg) is dict and set(msg) == {"role", "content"})
        require(msg["role"] in ("system", "user", "assistant") and type(msg["content"]) is str)
    return data


def _payment(job, config, profile):
    # A local approval is for exactly one order on one account, in minor units.
    approved = config["orders"][job["id"]]
    require(approved["account"] == job["account"])
    amount, currency = approved["amount_minor"], approved["currency"]
    require(type(amount) is int and 0 < amount <= profile["max_amount_minor"])
    require(currency in profile["currencies"] and re.fullmatch("[A-Z]{3}", currency))
    pairs = parse_qsl(job["body"], keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=16)
    form = _unique(pairs)
    require(urlencode(form) == job["body"])
    success, cancel = config["success_url"], config["cancel_url"]
    if job["operation"] == "stripe.checkout":
        expected = {
            "mode": "payment", "success_url": success, "cancel_url": cancel,
            "payment_method_types[0]": "card", "metadata[order_id]": job["id"],
            "line_items[0][quantity]": "1", "line_items[0][price_data][currency]": currency.lower(),
            "line_items[0][price_data][unit_amount]": str(amount),
            "line_items[0][price_data][product_data][name]": "Payment",
        }
    else:
        expected = {
            "orderId": job["id"], "amount": f"{amount // 100}.{amount % 100:02d}", "currency": currency,
            "urlResult": config["callback_url"], "urlSuccess": success, "urlFail": cancel,
            "locale": "en", "fullCallback": "1", "user_comment": "Payment",
        }
        # The provider signs ordered form values. Never let the peer choose sign_fields.
        require(list(form) == list(expected))
    require(form == expected)
    return form


def validate(job, config):
    require(type(job) is dict)
    require(set(job) == FIELDS)
    require(type(job["version"]) is int and job["version"] == 1)
    require(job["tenant"] == config["tenant"] and job["project"] == config["project"])
    require(ID.fullmatch(job["id"]) and job["method"] == "POST")
    now = int(time.time())
    require(type(job["expires_at"]) is int and now < job["expires_at"] <= now + 120)
    profile = config["accounts"][job["account"]]
    operation = job["operation"]
    require(profile["operation"] == operation)
    require(PROFILES[operation] == (job["path"], job["content_type"]))
    require(len(job["body"].encode("utf-8")) <= 32_768)
    origin(profile["origin"])
    resolve(profile)
    fields = _chat(job["body"], profile) if operation == "chat" else _payment(job, config, profile)
    return profile, fields


def project_response(operation, payload, profile):
    if operation == "chat":
        message = payload["choices"][0]["message"]
        require(message["role"] == "assistant" and type(message["content"]) is str)
        usage = {k: payload["usage"][k] for k in ("prompt_tokens", "completion_tokens")}
        require(all(type(v) is int and 0 <= v < 10**9 for v in usage.values()))
        return {"text": message["content"], "usage": usage}
    # Only the approved hosted checkout URL leaves the node, never provider metadata.
    require(payload.get("status") in ("open", "success", "pending"))
    url = payload["url"]
    origin(profile["checkout_origin"])
    require(url.startswith(profile["checkout_origin"] + "/"))
    suffix=url[len(profile["checkout_origin"]):]
    require(len(suffix)<=8192 and not suffix.startswith("//"))
    if operation=="stripe.checkout" and "#" in suffix:
        match = re.fullmatch(r"/([cg])/pay/(cs_[a-zA-Z0-9_]+)#[a-zA-Z0-9%_+=.-]+", suffix)
        require(match is not None)
        if match[1] == "g" or "id" in payload:
            require(payload.get("id") == match[2])
    else:
        require(re.fullmatch(r"/[A-Za-z0-9_/-]+", suffix))
    return {"checkout_url": url}
