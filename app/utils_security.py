from itsdangerous import URLSafeSerializer
from fastapi import Request
from .config import SECRET_KEY

serializer = URLSafeSerializer(SECRET_KEY, salt="session")

def set_session(response, email: str):
    token = serializer.dumps({"email": email})
    response.set_cookie("session", token, httponly=True, samesite="lax")

def clear_session(response):
    response.delete_cookie("session")

def get_user_email(request: Request):
    token = request.cookies.get("session")
    if not token:
        return None
    try:
        data = serializer.loads(token)
        return data.get("email")
    except Exception:
        return None
