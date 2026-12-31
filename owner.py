"""Native owner confirmation for Cloud credentials, simulator and OpenAI WIF. No model callbacks."""

import hashlib
import json
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode, quote

from integrate import need, Review

ACTIONS = ("activate", "rotate", "renew")
PIN = Path(__file__).with_name("authority.pub")


def authority():
    pin = PIN.read_text().strip()
    need(re.fullmatch("[0-9a-f]{64}", pin), "missing_authority_pin")
    return pin


def pairing(sdk, temporary, receipt, packet, *, pin=None):
    from gate_connector.secure import open_credentials

    fields = dict(
        account=packet["data"]["account"],
        project=packet["data"]["project"],
        node=receipt["node"],
        request=sdk.digest(packet),
    )
    attested = sdk.verify(
        pin or authority(), "gbk-cloud-authority-v1", receipt["attestation"]
    )
    if packet["data"]["provider"] == "openai-wif":
        need(pin is not None, "missing_federation_pin")
        attested = dict(attested)
        info = attested.pop("federation")
        account, project = fields["account"], fields["project"]
        need(
            set(info) == {"iss", "aud", "sub", "jwks"}
            and set(info["jwks"]) == {"keys"}
            and info["iss"] == "https://gatebykey.com/identity/" + account
            and info["aud"] == "https://auth.openai.com"
            and info["sub"] == "gbk:" + project + ":" + account,
            "wrong_federation",
        )
        (public,) = info["jwks"]["keys"]
        need(
            public["alg"] == "RS256"
            and public["kty"] == "RSA"
            and public["use"] == "sig"
            and public["e"] == "AQAB"
            and re.fullmatch(r"[a-zA-Z0-9_-]{342}", public["n"])
            and public.get("key_ops", ["verify"]) == ["verify"]
            and set(public) <= {"kty", "n", "e", "alg", "use", "kid", "key_ops"}
            and public["kid"]
            == hashlib.sha256(public["n"].encode("ascii")).hexdigest(),
            "invalid_public_key",
        )
    ciphertext = attested["pairing"]
    need(attested == dict(**fields, pairing=ciphertext), "wrong_authority")
    data = open_credentials(temporary, bytes.fromhex(ciphertext))
    secret = data.pop("secret")
    need(data == fields and re.fullmatch("[A-Z2-7]{32}", secret), "invalid_pairing")
    return secret


def uri(secret, project):
    issuer = "GateByKey"
    return (
        "otpauth://totp/"
        + issuer
        + ":"
        + quote("Cloud-" + project[:12], safe="")
        + "?"
        + urlencode(
            dict(secret=secret, issuer=issuer, algorithm="SHA1", digits=6, period=30)
        )
    )


def ask(action, cfg, secret=None, daily=None, *, federation=None, catalog=None):
    """Use a native private window. Never fall back to stdout, argv, stdin or a remote QR service."""
    import os
    import tkinter as tk
    import qrcode

    def msg(en, ru):
        locale = next(
            (
                os.environ[k]
                for k in ("LC_ALL", "LC_MESSAGES", "LANG")
                if os.environ.get(k)
            ),
            "",
        )
        return ru if locale.lower().startswith("ru") else en

    class Dialog(tk.Tk):
        def readprofile(self, *args):
            pass

        def report_callback_exception(self, *args):
            self.destroy()

    need(action in ACTIONS and (action == "activate") == bool(secret), "invalid_action")
    need(daily is None or (type(daily) is bool and action == "renew"), "invalid_policy")
    result = []
    root = Dialog()
    root.title("GateByKey Cloud · " + action)
    root.resizable(False, False)
    root.configure(background="#faf7f2")
    frame = tk.Frame(root, bg="#faf7f2", padx=28, pady=18)
    frame.pack()

    def label(text, size=11, weight="normal", color="#42243a"):
        tk.Label(
            frame,
            text=text,
            fg=color,
            bg="#faf7f2",
            font=("DejaVu Sans", size, weight),
            wraplength=438,
            justify="left",
        ).pack(anchor="w", pady=3)

    need(not (federation and catalog), "conflicting_modes")
    wif = federation is not None
    label(
        "GATEBYKEY CLOUD  /  " + cfg["provider"].upper() + "  ·  LIVE"
        if catalog
        else "GATEBYKEY   /   OPENAI   ·   WIF"
        if wif
        else "GATEBYKEY   /   CLOUD FREE      ·      TEST",
        10,
        "bold",
        "#825922",
    )
    label(
        {
            "activate": msg("Connect a project", "Подключить проект"),
            "renew": msg("Renew access", "Продлить доступ")
            if daily is None
            else (
                msg("Enable daily approval", "Включить подтверждение раз в сутки")
                if daily
                else msg(
                    "Disable daily approval", "Отключить подтверждение раз в сутки"
                )
            ),
            "rotate": msg("Replace WIF mapping", "Сменить привязку WIF")
            if wif
            else msg("Replace provider key", "Заменить ключ провайдера")
            if catalog
            else msg("Rotate test credential", "Заменить тестовый ключ"),
        }[action],
        18,
        "bold",
    )
    label(
        msg("Project ", "Проект ") + cfg["project"][:12],
        10,
    )
    credential = None
    if catalog:
        label(catalog["summary"], 10)
    if federation:
        label(
            "api.openai.com  ·  gpt-6-luna",
            10,
        )
        if federation["budget"] is not None:
            b = federation["budget"]
            label(
                msg("USD per call / 24 h / 30 days", "USD за запрос / 24 ч / 30 дней")
                + f"   {b['request_micros'] / 1e6:.6f} / {b['day_cents'] / 100:.2f} / {b['month_cents'] / 100:.2f}",
                10,
            )
        if wif and action != "renew":
            if action == "activate":
                label(
                    msg(
                        "Register this public profile in OpenAI. Use the exact subject.",
                        "Добавьте этот публичный профиль в OpenAI. Укажите точный sub.",
                    ),
                    10,
                )
                info = federation["profile"]
                public = tk.Text(
                    frame,
                    height=4,
                    width=60,
                    wrap="char",
                    takefocus=False,
                    font=("DejaVu Sans Mono", 9),
                )
                public.insert(
                    "1.0",
                    "\n".join(k + " = " + info[k] for k in ("iss", "aud", "sub"))
                    + "\nJWKS = "
                    + json.dumps(info["jwks"], separators=(",", ":")),
                )
                public.configure(state="disabled")
                public.pack(fill="x")
            label("Identity Provider ID", 10)
            credential = tk.Entry(frame, exportselection=False, width=42)
            credential.pack(fill="x")
            label("Service Account ID", 10)
            principal = tk.Entry(frame, exportselection=False, width=42)
            principal.pack(fill="x")
    choice = None
    if action == "activate":
        choice = tk.BooleanVar(master=root, value=False)
        tk.Checkbutton(
            frame,
            variable=choice,
            onvalue=True,
            offvalue=False,
            anchor="w",
            bg="#faf7f2",
            fg="#42243a",
            font=("DejaVu Sans", 10),
            text=msg(
                "Require a fresh code every 24 hours",
                "Запрашивать новый код каждые 24 часа",
            ),
        ).pack(fill="x")
    if daily is False:
        label(
            msg(
                "Calls will continue without a daily code. Quotas still apply.",
                "Приложение сможет работать без ежедневного кода. Лимиты сохранятся.",
            ),
            10,
        )
    if secret:
        label(
            msg(
                "In Google Authenticator, tap + and scan this private QR code.",
                "В Google Authenticator нажмите «+» и отсканируйте QR-код. Храните его в секрете.",
            )
        )
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
        qr.add_data(uri(secret, cfg["project"]))
        matrix = qr.get_matrix()
        n = len(matrix)
        image = tk.PhotoImage(width=n, height=n, master=root)
        image.put(
            " ".join(
                "{" + " ".join("#000000" if bit else "#ffffff" for bit in row) + "}"
                for row in matrix
            )
        )
        scale = 3 if (wif or catalog) else 4
        photo = image.zoom(scale, scale)
        tk.Label(frame, image=photo, bd=0).pack(pady=5)
    else:
        label(
            msg(
                "Enter a fresh code for this project from Google Authenticator.",
                "Используйте код для этого проекта из Google Authenticator. Каждый код принимается один раз.",
            )
        )

    def entry(size):
        field = tk.Entry(
            frame,
            show="*",
            font=("DejaVu Sans", size),
            width=30,
            relief="solid",
            bd=1,
            exportselection=False,
        )
        field.pack(fill="x", ipady=5, pady=4)
        return field

    if catalog:
        label(
            msg(
                "Your provider bills you. Cloud decrypts your key to send requests.",
                "Расходы у провайдера оплачиваете вы. Cloud расшифровывает ключ для запросов.",
            ),
            10,
        )
        if action != "renew":
            label("API key", 10)
            credential = entry(11)
            if cfg["provider"] == "betatransfer":
                label("API secret", 10)
                second = entry(11)
    else:
        label(
            msg(
                "Simulator only. This device generates a disposable credential.",
                "Только имитатор. Тестовый ключ создаётся на этом устройстве.",
            )
            if not federation
            else msg(
                "Only public IDs. Do not enter keys.",
                "Только публичные идентификаторы. Не вводите ключи.",
            ),
            10,
        )
    label(msg("Google Authenticator code", "Код из Google Authenticator"), 11, "bold")
    otp = entry(14)
    notice = tk.Label(
        frame,
        text=msg(
            "Keep the code and credentials out of chat.",
            "Не отправляйте код или ключ в чат.",
        ),
        bg="#faf7f2",
        fg="#822143",
        font=("DejaVu Sans", 10),
    )
    notice.pack(anchor="w", pady=4)

    def accept(*args):
        code = otp.get()
        if not re.fullmatch("[0-9]{6}", code):
            notice.configure(text=msg("Enter six digits.", "Введите шесть цифр."))
            return
        value = None
        if action != "renew":
            if wif:
                value = dict(
                    identity_provider_id=credential.get().strip(),
                    service_account_id=principal.get().strip(),
                )
                if not valid_mapping(value):
                    notice.configure(
                        text=msg(
                            "Only OpenAI IDs. Never paste a secret.",
                            "Только идентификаторы OpenAI. Не вставляйте ключи.",
                        )
                    )
                    return
            elif catalog:
                value = dict(api_key=credential.get())
                if cfg["provider"] == "betatransfer":
                    value["api_secret"] = second.get()
                if not valid_keys(cfg, value):
                    notice.configure(
                        text=msg(
                            "Check the credential format.", "Проверьте формат ключа."
                        )
                    )
                    return
            else:
                value = "gbk-synthetic-" + secrets.token_urlsafe(32)
        otp.delete(0, "end")
        result.append((code, value, choice.get() if choice is not None else daily))
        root.destroy()

    tk.Button(
        frame,
        text=msg(
            "Confirm and send one paid test",
            "Подтвердить и выполнить один платный тест",
        )
        if wif and action == "activate"
        else msg("Confirm", "Подтвердить"),
        command=accept,
        bg="#50243e",
        fg="white",
        font=("DejaVu Sans", 12, "bold"),
        relief="flat",
        pady=9,
    ).pack(fill="x", pady=5)
    tk.Button(
        frame,
        text=msg("Cancel", "Отмена"),
        command=root.destroy,
        relief="flat",
        bg="#faf7f2",
        fg="#50243e",
    ).pack()
    # Keep the pairing code, policy and the confirmation controls reachable on laptops.
    root.update_idletasks()
    height = frame.winfo_reqheight()
    available = max(240, root.winfo_screenheight() - 110)
    if height > available:
        width = frame.winfo_reqwidth()
        frame.pack_forget()
        view = tk.Canvas(
            root, width=width, height=available, bg="#faf7f2", highlightthickness=0
        )
        bar = tk.Scrollbar(root, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=bar.set, scrollregion=(0, 0, width, height))
        bar.pack(side="right", fill="y")
        view.pack(side="left")
        view.create_window(0, 0, anchor="nw", window=frame)
        root.bind("<Button-4>", lambda e: view.yview_scroll(-1, "units"))
        root.bind("<Button-5>", lambda e: view.yview_scroll(1, "units"))
        root.bind("<Next>", lambda e: view.yview_scroll(1, "pages"))
        root.bind("<Prior>", lambda e: view.yview_scroll(-1, "pages"))

        def visible(event):
            y = event.widget.winfo_y()
            if y < view.canvasy(0) or y + event.widget.winfo_height() > view.canvasy(
                available
            ):
                view.yview_moveto(max(0, y - available // 2) / height)

        for child in frame.winfo_children():
            child.bind("<FocusIn>", visible)
    root.bind("<Return>", accept)
    root.bind("<Escape>", lambda event: root.destroy())
    root.after(540000 if wif else 240000, root.destroy)
    root.after(150, (credential if credential is not None else otp).focus_force)
    root.mainloop()
    if not result:
        raise Review("owner_cancelled")
    return result[0]


def valid_keys(cfg, value):
    expected = (
        {"api_key", "api_secret"} if cfg["provider"] == "betatransfer" else {"api_key"}
    )
    return (
        type(value) is dict
        and set(value) == expected
        and all(
            type(v) is str
            and re.fullmatch(r"[\x21-\x7e]{12,768}", v)
            and not v.startswith(("gbk-synthetic-", "sk-keyguard-"))
            for v in value.values()
        )
    )


def valid_mapping(value):
    return (
        type(value) is dict
        and set(value) == {"identity_provider_id", "service_account_id"}
        and all(
            type(x) is str
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{5,127}", x)
            and not x.lower().startswith(("sk-", "sk_", "gbk-synthetic", "bearer"))
            for x in value.values()
        )
        and len(set(value.values())) == 2
    )


def request(ctx, action, code, value, daily=None, *, federation=None, catalog=None):
    sdk, (cfg, key, token, _) = ctx
    need(action in ACTIONS and re.fullmatch("[0-9]{6}", code), "owner_required")
    sealed = b""
    need(not (federation and catalog), "conflicting_modes")
    wif = federation is not None
    if action != "renew":
        if wif:
            need(valid_mapping(value), "mapping_only")
        elif catalog:
            need(valid_keys(cfg, value), "credential_format")
            value = dict(
                model=cfg["model"],
                max_tokens=cfg["max_tokens"],
                keys=value,
                policy=cfg["policy"],
            )
        else:
            need(
                isinstance(value, str)
                and re.fullmatch("gbk-synthetic-[A-Za-z0-9_-]{43}", value),
                "synthetic_only",
            )
        bundle = dict(
            project=cfg["project"],
            account=cfg["account"],
            signer=key.verify_key.encode().hex(),
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            credentials=value
            if catalog
            else {"wif": value}
            if wif
            else {"api_key": value},
        )
        sealed = sdk.seal(cfg["node"], bundle)
    else:
        need(value is None, "unexpected_key")
    attrs = dict(
        account=cfg["account"],
        node=cfg["node"],
        expires=int(time.time()) + 75,
        digest=hashlib.sha256(sealed).hexdigest(),
    )
    if daily is not None:
        need(type(daily) is bool and action in ("renew", "activate"), "invalid_policy")
        attrs["daily"] = daily
    if wif and action != "renew":
        attrs["mapping"] = value
    if federation and federation["budget"] is not None:
        attrs["budget"] = federation["budget"]
    proof = sdk.seal(
        catalog["pin"] if catalog else federation["pin"] if federation else authority(),
        dict(**attrs, action=action, project=cfg["project"], code=code),
    ).hex()
    auth = sdk.sign(key, "gbk-cloud-" + action + "-v1", dict(**attrs, proof=proof))
    return dict(authorization=auth, sealed=sealed.hex())


def confirm(
    ctx, action, bridge, secret=None, *, daily=None, federation=None, catalog=None
):
    sdk, (cfg, key, token, _) = ctx
    try:
        extra = (
            {"catalog": catalog}
            if catalog
            else {"federation": federation}
            if federation
            else {}
        )
        code, value, chosen = ask(action, cfg, secret, daily, **extra)
        packet = request(ctx, action, code, value, chosen, **extra)
        del code, value
        signed = bridge.cloud_call(sdk, action, packet, token)
        receipt = sdk.verify(cfg["node"], "gbk-cloud-" + action + "-receipt-v1", signed)
        approval = sdk.verify(
            catalog["pin"]
            if catalog
            else federation["pin"]
            if federation
            else authority(),
            "gbk-cloud-owner-v1",
            receipt["approval"],
        )
        until = approval["valid_until"]
        need(
            (
                until is None
                or (
                    type(until) is int
                    and int(time.time()) < until <= int(time.time()) + 86520
                )
            )
            and (chosen is None or chosen == (until is not None)),
            "expired_approval",
        )
        need(
            approval
            == dict(
                node=cfg["node"],
                request=sdk.digest(packet["authorization"]),
                status="approved",
                valid_until=until,
            )
            and receipt == dict(**approval, approval=receipt["approval"]),
            "wrong_approval",
        )
        return until
    except Exception:
        raise Review("owner_confirmation_failed") from None
