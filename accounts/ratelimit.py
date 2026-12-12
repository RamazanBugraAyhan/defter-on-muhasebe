"""Kaba kuvvet koruması: kullanıcı adı + IP başına hatalı giriş sayacı.

Sayaç önbellekte tutulur; LOGIN_MAX_ATTEMPTS (5) hatada LOGIN_LOCKOUT_SECONDS (15 dk) kilit.
"""
from django.conf import settings
from django.core.cache import cache


def _key(username, ip):
    return f"login-fail:{(username or '').lower()}:{ip}"


def is_locked(username, ip):
    return cache.get(_key(username, ip), 0) >= settings.LOGIN_MAX_ATTEMPTS


def register_failure(username, ip):
    key = _key(username, ip)
    try:
        attempts = cache.incr(key)
    except ValueError:
        cache.set(key, 1, settings.LOGIN_LOCKOUT_SECONDS)
        attempts = 1
    else:
        cache.touch(key, settings.LOGIN_LOCKOUT_SECONDS)
    return attempts


def reset(username, ip):
    cache.delete(_key(username, ip))
