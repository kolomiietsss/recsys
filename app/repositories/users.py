from sqlalchemy.orm import Session
from sqlalchemy import select
from ..models import User
from werkzeug.security import generate_password_hash, check_password_hash

def get_by_email(db: Session, email: str):
    return db.execute(select(User).where(User.email == email)).scalar_one_or_none()

def create(db: Session, email: str, password: str, age=None, gender=None, role="user"):
    user = User(email=email, pass_hash=generate_password_hash(password), age=age, gender=gender, role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

def verify_password(user: User, password: str) -> bool:
    return check_password_hash(user.pass_hash, password)
