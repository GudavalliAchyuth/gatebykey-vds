"""BetaTransfer order signing required by the provider."""
import hashlib
from typing import Any


def betatransfer_sign(data: dict[str, Any], fields: list[str], secret: str) -> str:
    values = [str(data.get(field) or "") for field in fields]
    return hashlib.md5(("".join(values) + secret).encode("utf-8")).hexdigest()
