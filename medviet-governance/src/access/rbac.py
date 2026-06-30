# src/access/rbac.py
import os
import casbin
from functools import wraps
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional

# Mock users (production uses JWT + DB)
MOCK_USERS = {
    "token-alice": {"username": "alice", "role": "admin"},
    "token-bob":   {"username": "bob",   "role": "ml_engineer"},
    "token-carol": {"username": "carol", "role": "data_analyst"},
    "token-dave":  {"username": "dave",  "role": "intern"},
}

_model_path = os.path.join(os.path.dirname(__file__), "model.conf")
_policy_path = os.path.join(os.path.dirname(__file__), "policy.csv")

enforcer = casbin.Enforcer(_model_path, _policy_path)

security = HTTPBearer()


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    """
    Parse Bearer token and return user info.
    Raise HTTPException 401 if token is invalid.
    """
    if not credentials:
        raise HTTPException(status_code=401, detail="Missing token")

    token = credentials.credentials
    user = MOCK_USERS.get(token)

    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    return user


def require_permission(resource: str, action: str):
    """
    Decorator to check RBAC permission.
    Uses casbin enforcer to check (role, resource, action).
    Raise HTTPException 403 if permission denied.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get current_user from kwargs (FastAPI injects via Depends)
            current_user = kwargs.get("current_user")
            role = current_user["role"]

            allowed = enforcer.enforce(role, resource, action)

            if not allowed:
                raise HTTPException(
                    status_code=403,
                    detail=f"Role '{role}' cannot '{action}' on '{resource}'"
                )
            return await func(*args, **kwargs)
        return wrapper
    return decorator
