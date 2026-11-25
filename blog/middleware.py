
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone


try:
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    HAS_SIMPLEJWT = True
except ImportError:
    HAS_SIMPLEJWT = False


IDLE_TIMEOUT_SECONDS = 60 * 60 * 2  # 2 hours


def revoke_user_tokens(user):
    if not HAS_SIMPLEJWT:
        return
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class IdleTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            if getattr(user, "is_blocked", False):
                logout(request)
                if request.path.startswith("/api/"):
                    return JsonResponse(
                        {"detail": "Your account has been blocked by an administrator."},
                        status=403,
                    )
                return redirect("login_view")

            cache_key = f"user_last_active:{user.pk}"
            now_ts = timezone.now().timestamp()
            last_ts = cache.get(cache_key)

            if last_ts is not None and (now_ts - last_ts) > IDLE_TIMEOUT_SECONDS:
                cache.delete(cache_key)
                logout(request)
                if request.path.startswith("/api/"):
                    return JsonResponse(
                        {"detail": "Session expired due to 2 hours of inactivity."},
                        status=401,
                    )
                return redirect("login_view")

            cache.set(cache_key, now_ts, timeout=IDLE_TIMEOUT_SECONDS)

        return self.get_response(request)