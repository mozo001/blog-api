# blog/otp_utils.py
import hashlib
import random
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail


def _pending_key(email: str) -> str:
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    return f"pending_reg:{digest}"


def send_registration_otp(username: str, email: str, raw_password: str, role: str = "author") -> str:
    otp = f"{random.randint(100000, 999999)}"
    payload = {
        "username": username.strip(),
        "email": email.strip().lower(),
        "raw_password": raw_password,
        "role": role,
        "otp": otp,
    }
    cache.set(_pending_key(email), payload, timeout=300)  # 5 minutes
    send_mail(
        subject="Your Registration OTP",
        message=f"Your 6-digit OTP code is {otp}. It expires in 5 minutes.",
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@example.com"),
        recipient_list=[email],
        fail_silently=False,
    )
    return otp


def verify_and_consume_otp(email: str, code: str) -> dict | None:
    key = _pending_key(email)
    payload = cache.get(key)
    if not payload or payload.get("otp") != code.strip():
        return None
    cache.delete(key)
    return payload