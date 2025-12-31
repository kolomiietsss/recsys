"""
Модуль для оцінювання рекомендаційної системи
Обчислює метрики Precision@k, Recall@k, F1@k
"""
from typing import Dict, List
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app import models
from app.services import recommendation_service


def calculate_precision_at_k(recommended: List[int], relevant: List[int], k: int = 5) -> float:
    """Обчислює Precision@k"""
    if not recommended or k == 0:
        return 0.0
    recommended_k = recommended[:k]
    intersection = set(recommended_k) & set(relevant)
    return len(intersection) / len(recommended_k)


def calculate_recall_at_k(recommended: List[int], relevant: List[int], k: int = 5) -> float:
    """Обчислює Recall@k"""
    if not relevant or k == 0:
        return 0.0
    recommended_k = recommended[:k]
    intersection = set(recommended_k) & set(relevant)
    return len(intersection) / len(relevant)


def calculate_f1_at_k(precision: float, recall: float) -> float:
    """Обчислює F1@k"""
    if precision + recall == 0:
        return 0.0
    return 2 * (precision * recall) / (precision + recall)


def get_relevant_courses_for_user(db: Session, user_id: int) -> List[int]:
    """Визначає релевантні курси для користувача (лайки + високі оцінки)"""
    liked_ids = list(db.execute(select(models.Like.course_id).where(models.Like.user_id == user_id)).scalars().all())
    ratings = db.execute(select(models.Rating.course_id).where(
        models.Rating.user_id == user_id,
        models.Rating.rating >= 4
    )).scalars().all()
    rated_ids = list(ratings)
    return list(set(liked_ids + rated_ids))


def evaluate_user_recommendations(db: Session, user_id: int, k: int = 5) -> Dict[str, float]:
    """
    Обчислює метрики для конкретного користувача використовуючи hold-out метод.
    
    Метод: розділяємо позитивні курси (лайки + оцінки >= 4) на тренувальні (80%) та тестові (20%).
    Генеруємо рекомендації на основі тренувальних, оцінюємо на тестових.
    """
    import random
    
    # Отримуємо всі позитивні курси (лайки + оцінки >= 4)
    all_relevant_ids = get_relevant_courses_for_user(db, user_id)
    
    if not all_relevant_ids:
        # Якщо немає позитивних курсів, не можемо оцінити
        return {
            'precision': 0.0,
            'recall': 0.0,
            'f1': 0.0
        }
    
    # Розділяємо на тренувальні (80%) та тестові (20%)
    # Використовуємо фіксований seed для відтворюваності
    random.seed(user_id)
    shuffled = all_relevant_ids.copy()
    random.shuffle(shuffled)
    
    split_point = max(1, int(len(shuffled) * 0.8))
    train_ids = shuffled[:split_point]
    test_ids = shuffled[split_point:]
    
    # Якщо тестовий набір порожній (мало позитивних курсів), використовуємо всі як тестові
    if not test_ids:
        test_ids = all_relevant_ids
        train_ids = []
    
    # Генеруємо рекомендації на основі тільки тренувальних курсів
    # (система не буде знати про тестові курси)
    recommended, msg = recommendation_service.get_user_recommendations(
        db, user_id, limit=k, custom_positive_ids=train_ids
    )
    recommended_ids = [course.id for course in recommended] if recommended else []
    
    # Релевантні курси для метрик - це тестові курси
    relevant_ids = test_ids
    
    if not recommended_ids or not relevant_ids:
        return {
            'precision': 0.0,
            'recall': 0.0,
            'f1': 0.0
        }
    
    # Обчислюємо метрики
    precision = calculate_precision_at_k(recommended_ids, relevant_ids, k)
    recall = calculate_recall_at_k(recommended_ids, relevant_ids, k)
    f1 = calculate_f1_at_k(precision, recall)
    
    return {
        'precision': round(precision, 2),
        'recall': round(recall, 2),
        'f1': round(f1, 2)
    }


def evaluate_all_users(db: Session, user_ids: List[int] = None, k: int = 5) -> List[Dict]:
    """Обчислює метрики для всіх користувачів"""
    import logging
    logger = logging.getLogger(__name__)
    
    if user_ids is None:
        all_users = db.query(models.User).all()
        user_ids = [u.id for u in all_users]
    
    if not user_ids:
        logger.warning("No users found for evaluation")
        return []
    
    logger.info(f"Evaluating metrics for {len(user_ids)} users")
    
    results = []
    for user_id in user_ids:
        try:
            logger.info(f"Processing user {user_id}...")
            metrics = evaluate_user_recommendations(db, user_id, k)
            # Завжди додаємо user_id, навіть якщо метрики 0.0
            metrics['user_id'] = user_id
            results.append(metrics)
            logger.info(f"User {user_id} completed: {metrics}")
        except Exception as e:
            # У разі помилки все одно додаємо запис з 0.0
            import traceback
            error_msg = str(e)
            logger.error(f"Error evaluating user {user_id}: {error_msg}")
            logger.error(traceback.format_exc())
            results.append({
                'user_id': user_id,
                'precision': 0.0,
                'recall': 0.0,
                'f1': 0.0,
                'error': error_msg
            })
    
    logger.info(f"Evaluation completed. Results for {len(results)} users")
    return results


def get_evaluation_summary(results: List[Dict]) -> Dict[str, float]:
    """Обчислює середні значення метрик"""
    if not results:
        return {'precision': 0.0, 'recall': 0.0, 'f1': 0.0}
    
    valid_results = [r for r in results if 'error' not in r]
    if not valid_results:
        return {'precision': 0.0, 'recall': 0.0, 'f1': 0.0}
    
    avg_precision = np.mean([r['precision'] for r in valid_results])
    avg_recall = np.mean([r['recall'] for r in valid_results])
    avg_f1 = np.mean([r['f1'] for r in valid_results])
    
    return {
        'precision': round(avg_precision, 2),
        'recall': round(avg_recall, 2),
        'f1': round(avg_f1, 2)
    }

