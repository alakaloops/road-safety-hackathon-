"""Request signing and input validation (ASVS)."""
import hashlib
import hmac


def body_hash(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def sign(secret: str, method: str, path: str, ts: str, nonce: str, body: bytes) -> str:
    msg = "\n".join([method.upper(), path, str(ts), nonce, body_hash(body)]).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def verify(secret, method, path, ts, nonce, body, signature) -> bool:
    return hmac.compare_digest(sign(secret, method, path, ts, nonce, body), signature or "")


def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class ValidationError(ValueError):
    pass


def num(d, key, lo, hi):
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi) or v != v:
        raise ValidationError(f"{key}: number in [{lo},{hi}] required")
    return float(v)


def boolean(d, key):
    if not isinstance(d.get(key), bool):
        raise ValidationError(f"{key}: boolean required")
    return d[key]


def choice(d, key, options):
    if d.get(key) not in options:
        raise ValidationError(f"{key}: one of {sorted(options)} required")
    return d[key]


def ident(d, key):
    v = d.get(key)
    if not isinstance(v, str) or not (1 <= len(v) <= 64) or not all(c.isalnum() or c in "-_" for c in v):
        raise ValidationError(f"{key}: 1-64 chars [A-Za-z0-9_-] required")
    return v
