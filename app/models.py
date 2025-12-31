from sqlalchemy import Column, Integer, String, Text, Float, ForeignKey, DateTime, func
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False)
    pass_hash = Column(String(255), nullable=False)
    age = Column(Integer)
    gender = Column(String(32))
    role = Column(String(32), default="user")  # "user" або "admin"
    created_at = Column(DateTime, server_default=func.now())
    likes = relationship("Like", back_populates="user")
    ratings = relationship("Rating", back_populates="user")
    events = relationship("Event", back_populates="user")

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    parent_id = Column(Integer, ForeignKey("categories.id"))
    courses = relationship("Course", back_populates="category")

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"))
    lang = Column(String(16), default="uk")
    price = Column(Float, default=0.0)
    rating_avg = Column(Float, default=0.0)
    rating_cnt = Column(Integer, default=0)
    image_url = Column(String(512))
    created_at = Column(DateTime, server_default=func.now())
    category = relationship("Category", back_populates="courses")

class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    course_id = Column(Integer, ForeignKey("courses.id"))
    event_type = Column(String(32))
    ts = Column(DateTime, server_default=func.now())
    user = relationship("User", back_populates="events")

class Like(Base):
    __tablename__ = "likes"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id"), primary_key=True)
    ts = Column(DateTime, server_default=func.now())
    user = relationship("User", back_populates="likes")

class Rating(Base):
    __tablename__ = "ratings"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id"), primary_key=True)
    rating = Column(Integer, nullable=False)
    ts = Column(DateTime, server_default=func.now())
    user = relationship("User", back_populates="ratings")

class Popularity(Base):
    __tablename__ = "popularity"
    course_id = Column(Integer, ForeignKey("courses.id"), primary_key=True)
    views_7d = Column(Integer, default=0)
    views_30d = Column(Integer, default=0)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
