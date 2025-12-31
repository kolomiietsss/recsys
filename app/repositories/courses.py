from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, func
from ..models import Course, Rating, Category

def list_courses(db: Session, q: str | None = None, category_id: int | None = None, category_ids: list[int] | None = None, limit: int = 50, offset: int = 0):
    stmt = select(Course).options(selectinload(Course.category))
    if q:
        q_like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Course.title).like(q_like) | func.lower(Course.description).like(q_like))
    if category_ids and len(category_ids) > 0:
        stmt = stmt.where(Course.category_id.in_(category_ids))
    elif category_id:
        stmt = stmt.where(Course.category_id == category_id)
    stmt = stmt.limit(limit).offset(offset)
    return db.execute(stmt).scalars().all()

def count_courses(db: Session, q: str | None = None, category_id: int | None = None, category_ids: list[int] | None = None):
    """Підраховує загальну кількість курсів з урахуванням фільтрів"""
    stmt = select(func.count(Course.id))
    if q:
        q_like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Course.title).like(q_like) | func.lower(Course.description).like(q_like))
    if category_ids and len(category_ids) > 0:
        stmt = stmt.where(Course.category_id.in_(category_ids))
    elif category_id:
        stmt = stmt.where(Course.category_id == category_id)
    return db.execute(stmt).scalar() or 0

def get_all_categories(db: Session):
    """Отримує всі категорії з підрахунком курсів"""
    categories = db.execute(select(Category).order_by(Category.name)).scalars().all()
    # Підраховуємо кількість курсів для кожної категорії
    for cat in categories:
        count = db.execute(select(func.count(Course.id)).where(Course.category_id == cat.id)).scalar() or 0
        cat.course_count = count
    return categories

def get_course(db: Session, course_id: int):
    stmt = select(Course).options(selectinload(Course.category)).where(Course.id == course_id)
    return db.execute(stmt).scalar_one_or_none()

def get_course_rating_stats(db: Session, course_id: int):
    """Обчислює середній рейтинг та кількість оцінок для курсу з таблиці ratings"""
    result = db.execute(
        select(
            func.avg(Rating.rating).label('avg_rating'),
            func.count(Rating.rating).label('count_rating')
        ).where(Rating.course_id == course_id)
    ).first()
    
    if result and result.avg_rating is not None:
        return float(result.avg_rating), result.count_rating or 0
    return 0.0, 0

def get_courses_rating_stats(db: Session, course_ids: list[int] | None = None):
    """Обчислює рейтинги для списку курсів або всіх курсів"""
    stmt = select(
        Rating.course_id,
        func.avg(Rating.rating).label('avg_rating'),
        func.count(Rating.rating).label('count_rating')
    ).group_by(Rating.course_id)
    
    if course_ids:
        stmt = stmt.where(Rating.course_id.in_(course_ids))
    
    results = db.execute(stmt).all()
    return {r.course_id: (float(r.avg_rating), r.count_rating) for r in results}

def create_course(db: Session, title: str, description: str, category_id: int | None = None, 
                  lang: str = "uk", price: float = 0.0, image_url: str | None = None):
    """Створює новий курс"""
    course = Course(
        title=title,
        description=description,
        category_id=category_id,
        lang=lang,
        price=price,
        image_url=image_url
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return course

def delete_course(db: Session, course_id: int):
    """Видаляє курс за ID"""
    course = get_course(db, course_id)
    if course:
        db.delete(course)
        db.commit()
        return True
    return False
