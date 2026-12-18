from functools import wraps
from flask import abort, session

ALLOWED_ROLES = {"super_admin", "ketua", "sekre"}


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            abort(401)
        return fn(*args, **kwargs)

    return wrapper


def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                abort(401)
            role = (session.get("role") or "").lower()
            if role not in ALLOWED_ROLES or role not in roles:
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator