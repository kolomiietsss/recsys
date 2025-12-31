from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, func
from datetime import datetime, timedelta
from ..models import Event, Like, Rating, Course, Popularity

def add_view(db: Session, user_id: int | None, course_id: int):
    db.add(Event(user_id=user_id, course_id=course_id, event_type="view"))
    db.flush()
    
    now = datetime.utcnow()
    seven_days_ago = now - timedelta(days=7)
    thirty_days_ago = now - timedelta(days=30)
    
    views_7d = db.execute(
        select(func.count(Event.id)).where(
            Event.course_id == course_id,
            Event.event_type == "view",
            Event.ts >= seven_days_ago
        )
    ).scalar() or 0
    
    views_30d = db.execute(
        select(func.count(Event.id)).where(
            Event.course_id == course_id,
            Event.event_type == "view",
            Event.ts >= thirty_days_ago
        )
    ).scalar() or 0
    
    popularity = db.get(Popularity, course_id)
    if popularity:
        popularity.views_7d = views_7d
        popularity.views_30d = views_30d
        popularity.updated_at = now
    else:
        db.add(Popularity(course_id=course_id, views_7d=views_7d, views_30d=views_30d))
    
    db.commit()

def toggle_like(db: Session, user_id: int, course_id: int):
    """Додає або видаляє лайк (toggle)"""
    like = db.execute(select(Like).where(Like.user_id == user_id, Like.course_id == course_id)).scalar_one_or_none()
    if like:
        db.delete(like)
        db.commit()
        return False
    else:
        db.add(Like(user_id=user_id, course_id=course_id))
        db.commit()
        return True

def is_liked(db: Session, user_id: int | None, course_id: int) -> bool:
    """Перевіряє чи користувач вподобав курс"""
    if not user_id:
        return False
    like = db.execute(select(Like).where(Like.user_id == user_id, Like.course_id == course_id)).scalar_one_or_none()
    return like is not None

def get_user_liked_course_ids(db: Session, user_id: int | None) -> set[int]:
    """Отримує множину ID курсів, які вподобав користувач"""
    if not user_id:
        return set()
    liked_ids = db.execute(select(Like.course_id).where(Like.user_id == user_id)).scalars().all()
    return set(liked_ids)

def add_rating(db: Session, user_id: int, course_id: int, rating: int):
    r = db.execute(select(Rating).where(Rating.user_id == user_id, Rating.course_id == course_id)).scalar_one_or_none()
    if r:
        r.rating = rating
    else:
        db.add(Rating(user_id=user_id, course_id=course_id, rating=rating))
    db.commit()

def get_user_rating(db: Session, user_id: int | None, course_id: int) -> int | None:
    """Отримує останню оцінку користувача для курсу"""
    if not user_id:
        return None
    rating = db.execute(select(Rating).where(Rating.user_id == user_id, Rating.course_id == course_id)).scalar_one_or_none()
    return rating.rating if rating else None

def get_liked_courses(db: Session, user_id: int):
    """Отримує всі вподобані курси користувача (лайки + високі оцінки >= 4)"""
    liked_stmt = select(Course).options(selectinload(Course.category)).join(Like).where(Like.user_id == user_id)
    liked_courses = db.execute(liked_stmt).scalars().all()
    liked_ids = {c.id for c in liked_courses}
    
    from sqlalchemy import and_
    high_rated_stmt = select(Course).options(selectinload(Course.category)).join(Rating).where(
        and_(Rating.user_id == user_id, Rating.rating >= 4)
    )
    high_rated_courses = db.execute(high_rated_stmt).scalars().all()
    
    all_courses = {c.id: c for c in liked_courses}
    for c in high_rated_courses:
        if c.id not in all_courses:
            all_courses[c.id] = c
    
    return list(all_courses.values())

def get_user_vectors(db: Session, user_id: int):
    liked = db.execute(select(Like.course_id).where(Like.user_id == user_id)).scalars().all()
    ratings = dict(db.execute(select(Rating.course_id, Rating.rating).where(Rating.user_id == user_id)).all())
    return liked, ratings
