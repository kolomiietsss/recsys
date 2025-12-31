import os
from pathlib import Path
from fastapi import FastAPI, Request, Depends, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import Optional, List

from .database import Base, engine, get_db
from . import models
from .repositories import users as users_repo, courses as courses_repo, interact as inter_repo
from .services import recommendation_service as reco_service
from .services import evaluation as eval_service
from .utils_security import set_session, clear_session, get_user_email

app = FastAPI(title="RecoLearn")
BASE_DIR = Path(__file__).resolve().parent

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

static_dir = BASE_DIR / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

Base.metadata.create_all(bind=engine)

def seed(db: Session):
    if db.query(models.Course).count() > 0:
        return
    c_prog = models.Category(name="Програмування")
    c_ai = models.Category(name="Штучний інтелект")
    c_web = models.Category(name="Веб-розробка")
    db.add_all([c_prog, c_ai, c_web])
    db.flush()
    courses = [
        models.Course(title="Python для початківців", description="Практичний вступ до Python: синтаксис, типи, структури даних, модулі, файли.", category_id=c_prog.id),
        models.Course(title="Алгоритми та структури даних на Python", description="Списки, множини, словники, стеки, черги, дерева, графи.", category_id=c_prog.id),
        models.Course(title="Machine Learning базовий курс", description="Регресія, класифікація, валідація, гіперпараметри, пайплайни.", category_id=c_ai.id),
        models.Course(title="Data Science з нуля", description="Pandas, візуалізація, статистика, перший ML-проєкт.", category_id=c_ai.id),
        models.Course(title="Рекомендаційні системи на практиці", description="TF-IDF, колаборативна фільтрація, гібриди, Precision@k, NDCG.", category_id=c_ai.id),
        models.Course(title="SQL для аналітики", description="Агрегації, джоіни, підзапити, оптимізація, віконні функції.", category_id=c_ai.id),
        models.Course(title="Веб-розробка: HTML/CSS/JS", description="HTML5, CSS, адаптивність, основи JavaScript.", category_id=c_web.id),
        models.Course(title="React з нуля", description="Компоненти, стан, хуки, маршрутизація, оптимізація.", category_id=c_web.id),
        models.Course(title="Django для бекенду", description="Моделі, ORM, шаблони, API, деплой, практики.", category_id=c_web.id),
        models.Course(title="Бізнес-аналітика", description="Бізнес-моделі, KPI, воронки, експерименти, рішення.", category_id=c_prog.id),
        models.Course(title="Статистика для ML", description="Гіпотези, довірчі інтервали, критерії, A/B-тестування.", category_id=c_ai.id),
        models.Course(title="NLP на практиці", description="TF-IDF, word2vec, трансформери, класифікація текстів.", category_id=c_ai.id),
    ]
    db.add_all(courses)
    if not users_repo.get_by_email(db, "demo1@example.com"):
        users_repo.create(db, "demo1@example.com", "12345", age=22, gender="f")
    if not users_repo.get_by_email(db, "demo2@example.com"):
        users_repo.create(db, "demo2@example.com", "12345", age=27, gender="m")
    admin_user = users_repo.get_by_email(db, "admin@example.com")
    if not admin_user:
        users_repo.create(db, "admin@example.com", "admin123", age=30, gender="m", role="admin")
    db.commit()

@app.on_event("startup")
def on_startup():
    with next(get_db()) as db:
        seed(db)

def current_user(request: Request, db: Session):
    email = get_user_email(request)
    if not email:
        return None
    return users_repo.get_by_email(db, email)

def require_admin(user):
    """Перевіряє, чи користувач є адміністратором"""
    if not user:
        raise HTTPException(401, "Потрібна авторизація")
    user_role = (user.role or "").strip().lower() if user.role else ""
    if user_role != "admin":
        role_info = f"'{user.role}'" if user.role else "None"
        raise HTTPException(403, f"Доступ заборонено. Потрібні права адміністратора. Ваша роль: {role_info}, Email: {user.email}")
    return user

@app.get("/", response_class=HTMLResponse)
def home(request: Request, q: Optional[str] = None, page: int = 1, category: Optional[List[int]] = Query(None), db: Session = Depends(get_db)):
    user = current_user(request, db)
    # Налаштування пагінації
    per_page = 9
    page = max(1, page)  # Мінімум сторінка 1
    offset = (page - 1) * per_page
    
    # Обробка категорій
    category_ids = [int(c) for c in category] if category else None
    
    # Отримуємо всі категорії для фільтра
    all_categories = courses_repo.get_all_categories(db)
    
    # Отримуємо курси з пагінацією та фільтрацією
    items = courses_repo.list_courses(db, q=q, category_ids=category_ids, limit=per_page, offset=offset)
    # Підраховуємо загальну кількість курсів
    total_courses = courses_repo.count_courses(db, q=q, category_ids=category_ids)
    total_pages = (total_courses + per_page - 1) // per_page  # Округлення вгору
    
    # Генеруємо список сторінок для пагінації
    start_page = max(1, page - 2)
    end_page = min(total_pages, page + 2)
    page_numbers = list(range(start_page, end_page + 1)) if total_pages > 0 else []
    
    # Обчислюємо рейтинги для всіх курсів на поточній сторінці
    rating_stats = courses_repo.get_courses_rating_stats(db, [item.id for item in items])
    # Отримуємо список вподобаних курсів користувача
    liked_course_ids = inter_repo.get_user_liked_course_ids(db, user.id if user else None)
    
    # Визначаємо обрані категорії
    selected_categories = set(category_ids) if category_ids else set()
    
    return templates.TemplateResponse("home.html", {
        "request": request, 
        "items": items, 
        "user": user,
        "rating_stats": rating_stats,
        "liked_course_ids": liked_course_ids,
        "current_page": page,
        "total_pages": total_pages,
        "per_page": per_page,
        "total_courses": total_courses,
        "query": q,
        "page_numbers": page_numbers,
        "start_page": start_page,
        "end_page": end_page,
        "all_categories": all_categories,
        "selected_categories": selected_categories
    })

@app.get("/course/{course_id}", response_class=HTMLResponse)
def course_page(request: Request, course_id: int, db: Session = Depends(get_db)):
    user = current_user(request, db)
    course = courses_repo.get_course(db, course_id)
    if not course:
        raise HTTPException(404, "Курс не знайдено")
    uid = user.id if user else None
    inter_repo.add_view(db, uid, course_id)
    
    if uid:
        recommended, msg = reco_service.get_user_recommendations(db, user_id=uid, limit=6)
    else:
        recommended = reco_service.get_top_popular_courses(db, limit=6)
        msg = None
    
    rating_avg, rating_cnt = courses_repo.get_course_rating_stats(db, course_id)
    rec_rating_stats = courses_repo.get_courses_rating_stats(db, [r.id for r in recommended]) if recommended else {}
    is_course_liked = inter_repo.is_liked(db, uid, course_id)
    user_rating = inter_repo.get_user_rating(db, uid, course_id)
    rec_liked_ids = inter_repo.get_user_liked_course_ids(db, uid) if recommended else set()
    return templates.TemplateResponse("course.html", {
        "request": request, 
        "item": course, 
        "user": user, 
        "recommended": recommended, 
        "msg": msg,
        "rating_avg": rating_avg,
        "rating_cnt": rating_cnt,
        "rec_rating_stats": rec_rating_stats,
        "is_course_liked": is_course_liked,
        "rec_liked_ids": rec_liked_ids,
        "user_rating": user_rating
    })

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("auth.html", {"request": request, "title": "Вхід", "action": "/login", "register": False})

@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = users_repo.get_by_email(db, email)
    if not user or not users_repo.verify_password(user, password):
        raise HTTPException(400, "Невірні дані")
    resp = RedirectResponse("/", status_code=302)
    set_session(resp, email)
    return resp

@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse("auth.html", {"request": request, "title": "Реєстрація", "action": "/register", "register": True})

@app.post("/register")
def register(request: Request, email: str = Form(...), password: str = Form(...), age: Optional[int] = Form(None), gender: Optional[str] = Form(None), db: Session = Depends(get_db)):
    if users_repo.get_by_email(db, email):
        raise HTTPException(400, "Користувач вже існує")
    users_repo.create(db, email, password, age=age, gender=gender)
    resp = RedirectResponse("/", status_code=302)
    set_session(resp, email)
    return resp

@app.get("/logout")
def logout():
    resp = RedirectResponse("/", status_code=302)
    clear_session(resp)
    return resp

@app.post("/like/{course_id}")
def like(course_id: int, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    inter_repo.toggle_like(db, user.id, course_id)
    referer = request.headers.get("referer", f"/course/{course_id}")
    return RedirectResponse(referer, status_code=302)

@app.post("/rate/{course_id}")
def rate(course_id: int, request: Request, rating: int = Form(...), db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    if rating < 1 or rating > 5:
        raise HTTPException(400, "Рейтинг 1..5")
    inter_repo.add_rating(db, user.id, course_id, rating)
    return RedirectResponse(f"/course/{course_id}", status_code=302)

@app.get("/recommendations", response_class=HTMLResponse)
def recommendations(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    recs, msg = reco_service.get_user_recommendations(db, user.id, limit=8)
    if recs:
        recs = recs[:6]
    liked_courses = inter_repo.get_liked_courses(db, user.id)
    rec_ids = [r.id for r in recs] if recs else []
    liked_ids = [c.id for c in liked_courses] if liked_courses else []
    all_ids = list(set(rec_ids + liked_ids))
    rating_stats = courses_repo.get_courses_rating_stats(db, all_ids) if all_ids else {}
    liked_course_ids = inter_repo.get_user_liked_course_ids(db, user.id)
    return templates.TemplateResponse("recommendations.html", {
        "request": request, 
        "recommended": recs, 
        "user": user, 
        "msg": msg,
        "liked_courses": liked_courses,
        "rating_stats": rating_stats,
        "liked_course_ids": liked_course_ids
    })


@app.get("/debug/metrics-check")
def debug_metrics_check(request: Request, db: Session = Depends(get_db)):
    """
    JSON endpoint для формування ground truth та обчислення метрик для останніх 6 користувачів.
    """
    user = current_user(request, db)
    if not user:
        return {"error": "Користувач не авторизований"}
    db.refresh(user)
    require_admin(user)
    
    from sqlalchemy import select
    
    all_users = db.query(models.User).order_by(models.User.id.desc()).limit(6).all()
    user_ids = [u.id for u in all_users]
    users_diagnostics = []
    
    for user_id in user_ids:
        try:
            liked_ids = list(db.execute(select(models.Like.course_id).where(models.Like.user_id == user_id)).scalars().all())
            rated_high_ids = list(db.execute(select(models.Rating.course_id).where(
                models.Rating.user_id == user_id,
                models.Rating.rating >= 4
            )).scalars().all())
            
            ground_truth = eval_service.get_relevant_courses_for_user(db, user_id)
            recommended, msg = reco_service.get_user_recommendations(db, user_id, limit=5)
            recommended_ids = [c.id for c in recommended] if recommended else []
            ground_truth_for_metrics = [rid for rid in rated_high_ids if rid not in liked_ids]
            
            intersection = set(recommended_ids) & set(ground_truth_for_metrics)
            
            precision = 0.0
            recall = 0.0
            f1 = 0.0
            
            if recommended_ids and ground_truth_for_metrics:
                precision = len(intersection) / len(recommended_ids[:5])
                recall = len(intersection) / len(ground_truth_for_metrics)
                if precision + recall > 0:
                    f1 = 2 * (precision * recall) / (precision + recall)
            user_obj = db.query(models.User).filter(models.User.id == user_id).first()
            user_email = user_obj.email if user_obj else f"user{user_id}@unknown.com"
            
            users_diagnostics.append({
                "user_id": user_id,
                "user_email": user_email,
                "liked_courses": liked_ids,
                "liked_count": len(liked_ids),
                "high_rated_courses": rated_high_ids,
                "high_rated_count": len(rated_high_ids),
                "ground_truth": ground_truth,
                "ground_truth_count": len(ground_truth),
                "ground_truth_for_metrics": ground_truth_for_metrics,
                "ground_truth_for_metrics_count": len(ground_truth_for_metrics),
                "recommended": recommended_ids,
                "recommended_count": len(recommended_ids),
                "intersection": list(intersection),
                "intersection_count": len(intersection),
                "metrics": {
                    "precision": round(precision, 2),
                    "recall": round(recall, 2),
                    "f1": round(f1, 2)
                },
                "recommendation_message": msg,
                "error": None
            })
        except Exception as e:
            import traceback
            error_msg = str(e)
            traceback_str = traceback.format_exc()
            
            user_obj = db.query(models.User).filter(models.User.id == user_id).first()
            user_email = user_obj.email if user_obj else f"user{user_id}@unknown.com"
            
            users_diagnostics.append({
                "user_id": user_id,
                "user_email": user_email,
                "liked_courses": [],
                "liked_count": 0,
                "high_rated_courses": [],
                "high_rated_count": 0,
                "ground_truth": [],
                "ground_truth_count": 0,
                "ground_truth_for_metrics": [],
                "ground_truth_for_metrics_count": 0,
                "recommended": [],
                "recommended_count": 0,
                "intersection": [],
                "intersection_count": 0,
                "metrics": {
                    "precision": 0.0,
                    "recall": 0.0,
                    "f1": 0.0
                },
                "recommendation_message": None,
                "error": error_msg,
                "traceback": traceback_str
            })
    
    # Обчислюємо середні значення метрик
    valid_results = [u for u in users_diagnostics if not u.get("error")]
    avg_precision = sum([u["metrics"]["precision"] for u in valid_results]) / max(1, len(valid_results))
    avg_recall = sum([u["metrics"]["recall"] for u in valid_results]) / max(1, len(valid_results))
    avg_f1 = sum([u["metrics"]["f1"] for u in valid_results]) / max(1, len(valid_results))
    
    return {
        "last_6_users": users_diagnostics,
        "summary": {
            "total_users": len(users_diagnostics),
            "with_errors": len([u for u in users_diagnostics if u.get("error")]),
            "avg_precision": round(avg_precision, 2),
            "avg_recall": round(avg_recall, 2),
            "avg_f1": round(avg_f1, 2)
        },
        "table_data": [
            {
                "user": f"User{u['user_id']}",
                "email": u["user_email"],
                "precision": u["metrics"]["precision"],
                "recall": u["metrics"]["recall"],
                "f1": u["metrics"]["f1"]
            }
            for u in users_diagnostics if not u.get("error")
        ],
        "table_for_diploma": {
            "header": ["Користувач", "Precision@5", "Recall@5", "F1@5"],
            "rows": [
                [
                    f"User{u['user_id']}",
                    f"{u['metrics']['precision']:.2f}".replace(".", ","),
                    f"{u['metrics']['recall']:.2f}".replace(".", ","),
                    f"{u['metrics']['f1']:.2f}".replace(".", ",")
                ]
                for u in users_diagnostics if not u.get("error")
            ],
            "summary": {
                "avg_precision": f"{avg_precision:.2f}".replace(".", ","),
                "avg_recall": f"{avg_recall:.2f}".replace(".", ","),
                "avg_f1": f"{avg_f1:.2f}".replace(".", ",")
            }
        }
    }


@app.get("/debug/user-info")
def debug_user_info(request: Request, db: Session = Depends(get_db)):
    """Діагностичний ендпоінт для перевірки ролі користувача"""
    user = current_user(request, db)
    if not user:
        return {"error": "Користувач не авторизований"}
    # Оновлюємо користувача з бази даних
    db.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "role_repr": repr(user.role),
        "role_type": type(user.role).__name__,
        "is_admin": (user.role or "").strip().lower() == "admin"
    }


@app.get("/debug/likes/{user_id}")
def debug_user_likes(user_id: int, request: Request, db: Session = Depends(get_db)):
    """Діагностичний ендпоінт для перевірки лайків користувача"""
    user = current_user(request, db)
    if not user:
        return {"error": "Користувач не авторизований"}
    db.refresh(user)
    require_admin(user)
    
    from sqlalchemy import select
    
    # Отримуємо лайки двома способами для порівняння
    likes_old_way = db.query(models.Like.course_id).filter(models.Like.user_id == user_id).all()
    likes_new_way = list(db.execute(select(models.Like.course_id).where(models.Like.user_id == user_id)).scalars().all())
    
    # Отримуємо рекомендації
    recommended, msg = reco_service.get_user_recommendations(db, user_id, limit=5)
    recommended_ids = [c.id for c in recommended] if recommended else []
    
    # Отримуємо лайки з датами для аналізу
    likes_with_dates = db.execute(
        select(models.Like.course_id, models.Like.ts)
        .where(models.Like.user_id == user_id)
        .order_by(models.Like.ts)
    ).all()
    
    return {
        "user_id": user_id,
        "likes_old_way": [l[0] for l in likes_old_way],
        "likes_new_way": likes_new_way,
        "recommended_courses": recommended_ids,
        "recommendation_message": msg,
        "total_likes_in_db": db.query(models.Like).filter(models.Like.user_id == user_id).count(),
        "likes_with_dates": [{"course_id": l[0], "ts": str(l[1])} for l in likes_with_dates]
    }


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, db: Session = Depends(get_db)):
    """Сторінка адміністратора для управління курсами"""
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    db.refresh(user)
    require_admin(user)
    all_courses = courses_repo.list_courses(db, limit=1000)
    all_categories = courses_repo.get_all_categories(db)
    
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "user": user,
        "courses": all_courses,
        "categories": all_categories
    })

@app.post("/admin/courses/add")
def add_course(request: Request, 
               title: str = Form(...),
               description: str = Form(...),
               category_id: Optional[int] = Form(None),
               lang: str = Form("uk"),
               price: float = Form(0.0),
               image_url: Optional[str] = Form(None),
               db: Session = Depends(get_db)):
    """Додає новий курс (тільки для адмінів)"""
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    db.refresh(user)
    require_admin(user)
    
    course = courses_repo.create_course(
        db, 
        title=title, 
        description=description, 
        category_id=category_id,
        lang=lang,
        price=price,
        image_url=image_url
    )
    return RedirectResponse("/admin", status_code=302)

@app.post("/admin/courses/{course_id}/delete")
def delete_course_endpoint(course_id: int, request: Request, db: Session = Depends(get_db)):
    """Видаляє курс (тільки для адмінів)"""
    user = current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=302)
    db.refresh(user)
    require_admin(user)
    
    if courses_repo.delete_course(db, course_id):
        return RedirectResponse("/admin", status_code=302)
    else:
        raise HTTPException(404, "Курс не знайдено")
