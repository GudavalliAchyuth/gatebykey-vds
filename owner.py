"""Local owner consent for the Cloud Free simulator. No network service or model callbacks."""

import hashlib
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


def pairing(sdk, temporary, receipt, packet):
    from gate_connector.secure import open_credentials

    fields = dict(
        account=packet["data"]["account"],
        project=packet["data"]["project"],
        node=receipt["node"],
        request=sdk.digest(packet),
    )
    attested = sdk.verify(authority(), "gbk-cloud-authority-v1", receipt["attestation"])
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


def ask(action, cfg, secret=None, daily=None):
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

    label("GATEBYKEY   /   CLOUD FREE      ·      TEST", 10, "bold", "#825922")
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
            "rotate": msg("Rotate test credential", "Заменить тестовый ключ"),
        }[action],
        18,
        "bold",
    )
    label(
        msg("Project ", "Проект ") + cfg["project"][:12],
        10,
    )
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
        photo = image.zoom(4, 4)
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

    label(
        msg(
            "Simulator only. This device generates a disposable credential.",
            "Только имитатор. Тестовый ключ создаётся на этом устройстве.",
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
            value = "gbk-synthetic-" + secrets.token_urlsafe(32)
        otp.delete(0, "end")
        result.append((code, value, choice.get() if choice is not None else daily))
        root.destroy()

    tk.Button(
        frame,
        text=msg("Confirm", "Подтвердить"),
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
    root.bind("<Return>", accept)
    root.bind("<Escape>", lambda event: root.destroy())
    root.after(240000, root.destroy)
    root.after(150, otp.focus_force)
    root.mainloop()
    if not result:
        raise Review("owner_cancelled")
    return result[0]


def request(ctx, action, code, value, daily=None):
    sdk, (cfg, key, token, _) = ctx
    need(action in ACTIONS and re.fullmatch("[0-9]{6}", code), "owner_required")
    sealed = b""
    if action != "renew":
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
            credentials={"api_key": value},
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
    proof = sdk.seal(
        authority(), dict(**attrs, action=action, project=cfg["project"], code=code)
    ).hex()
    auth = sdk.sign(key, "gbk-cloud-" + action + "-v1", dict(**attrs, proof=proof))
    return dict(authorization=auth, sealed=sealed.hex())


def confirm(ctx, action, bridge, secret=None, *, daily=None):
    sdk, (cfg, key, token, _) = ctx
    try:
        code, value, chosen = ask(action, cfg, secret, daily)
        packet = request(ctx, action, code, value, chosen)
        signed = bridge.cloud_call(sdk, action, packet, token)
        receipt = sdk.verify(cfg["node"], "gbk-cloud-" + action + "-receipt-v1", signed)
        approval = sdk.verify(authority(), "gbk-cloud-owner-v1", receipt["approval"])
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
