from typing import List
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session, selectinload
from app import models


def get_user_recommendations(db: Session, user_id: int, limit: int = 8, custom_positive_ids: List[int] = None):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        return [], "Користувача не знайдено."

    courses = db.query(models.Course).options(selectinload(models.Course.category)).all()
    if not courses:
        return [], "Курси відсутні в базі даних."

    from sqlalchemy import select
    all_rated_ids = []
    
    if custom_positive_ids is not None:
        positive_ids = custom_positive_ids
    else:
        liked_ids = list(db.execute(select(models.Like.course_id).where(models.Like.user_id == user_id)).scalars().all())
        ratings = db.query(models.Rating).filter(models.Rating.user_id == user_id).all()
        rated_high = [r.course_id for r in ratings if r.rating >= 4]
        positive_ids = list(set(liked_ids + rated_high))
        all_rated_ids = [r.course_id for r in ratings]

    if not positive_ids:
        return get_top_popular_courses(db, limit), None

    def normalize_text(text):
        if not text:
            return ""
        text = text.replace('-', ' ').replace('_', ' ')
        text = ' '.join(text.split())
        return text
    
    texts = [
        f"{normalize_text(c.title)} {normalize_text(c.title)} {normalize_text(c.category.name if c.category else '')} {normalize_text(c.description)}" 
        for c in courses
    ]
    ukrainian_stop_words = ['та', 'і', 'в', 'на', 'з', 'для', 'що', 'як', 'або', 'але', 'про', 'від', 'до', 'по', 'у', 'за', 'над', 'під', 'при', 'без', 'між', 'серед', 'через', 'проти', 'біля', 'більше', 'менше', 'це', 'той', 'така', 'таке', 'ті', 'який', 'яка', 'яке', 'які', 'він', 'вона', 'воно', 'вони', 'ми', 'ви', 'я', 'ти']
    tfidf = TfidfVectorizer(stop_words=ukrainian_stop_words, max_features=2000, min_df=1)
    matrix = tfidf.fit_transform(texts)

    liked_indices = [i for i, c in enumerate(courses) if c.id in positive_ids]
    if not liked_indices:
        return [], "Не знайдено вподобаних курсів для розрахунку."

    user_profile = np.mean(matrix[liked_indices].toarray(), axis=0).reshape(1, -1)
    similarities = cosine_similarity(user_profile, matrix).flatten()

    from sqlalchemy import select, func
    from app.repositories import courses as courses_repo
    rating_stats = courses_repo.get_courses_rating_stats(db, [c.id for c in courses])
    popularity = np.array([rating_stats.get(c.id, (0, 0))[0] for c in courses])
    pop_min, pop_max = np.min(popularity), np.max(popularity)
    if pop_max > pop_min:
        popularity = (popularity - pop_min) / (pop_max - pop_min)
    else:
        popularity = np.ones_like(popularity) * 0.5

    hybrid_score = 0.7 * similarities + 0.3 * popularity
    sorted_idx = np.argsort(hybrid_score)[::-1]

    if custom_positive_ids is not None:
        excluded_ids = set(custom_positive_ids)
    else:
        excluded_ids = set(liked_ids + all_rated_ids)
    
    recommended = [
        courses[i] for i in sorted_idx
        if courses[i].id not in excluded_ids
    ][:limit]

    if not recommended:
        return [], "Немає нових рекомендацій – ви вже вподобали всі курси."

    return recommended, None


def get_top_popular_courses(db: Session, limit: int = 8):
    """Повертає найпопулярніші курси за середнім рейтингом"""
    from sqlalchemy import select, func
    
    stmt = select(
        models.Course,
        func.avg(models.Rating.rating).label('avg_rating')
    ).join(
        models.Rating, models.Course.id == models.Rating.course_id, isouter=True
    ).group_by(models.Course.id)
    
    results = db.execute(stmt).all()
    sorted_results = sorted(
        results,
        key=lambda x: (x.avg_rating is not None, x.avg_rating or 0),
        reverse=True
    )
    
    return [r[0] for r in sorted_results[:limit]]
