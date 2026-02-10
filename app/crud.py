from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, select
from . import models, schemas, auth
from typing import Optional, List
from fastapi import HTTPException, status


# Пользователи
def create_user(db: Session, user: schemas.UserCreate):
    # Проверка уникальности username и email
    db_user_by_username = db.query(models.User).filter(
        models.User.username == user.username
    ).first()

    db_user_by_email = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if db_user_by_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )

    if db_user_by_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    hashed_password = auth.get_password_hash(user.password)
    db_user = models.User(
        username=user.username,
        email=user.email,
        hashed_password=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def get_user(db: Session, user_id: int):
    return db.query(models.User).filter(models.User.id == user_id).first()


def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()


def update_user(db: Session, user_id: int, user_update: schemas.UserUpdate, current_user_id: int):
    db_user = get_user(db, user_id)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # Проверяем, что пользователь обновляет только себя (если не админ)
    if db_user.id != current_user_id:
        current_user = get_user(db, current_user_id)
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot update other users"
            )

    update_data = user_update.model_dump(exclude_unset=True)

    # Если обновляется пароль
    if "password" in update_data:
        update_data["hashed_password"] = auth.get_password_hash(update_data.pop("password"))

    # Проверка уникальности username
    if "username" in update_data:
        existing_user = db.query(models.User).filter(
            models.User.username == update_data["username"],
            models.User.id != user_id
        ).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already taken"
            )

    # Проверка уникальности email
    if "email" in update_data:
        existing_user = db.query(models.User).filter(
            models.User.email == update_data["email"],
            models.User.id != user_id
        ).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )

    for field, value in update_data.items():
        setattr(db_user, field, value)

    db.commit()
    db.refresh(db_user)
    return db_user


def delete_user(db: Session, user_id: int, current_user_id: int):
    db_user = get_user(db, user_id)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # Проверяем, что пользователь удаляет только себя (если не админ)
    if db_user.id != current_user_id:
        current_user = get_user(db, current_user_id)
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot delete other users"
            )

    db.delete(db_user)
    db.commit()
    return True


def authenticate_user(db: Session, username: str, password: str):
    user = get_user_by_username(db, username)
    if not user:
        return False
    if not auth.verify_password(password, user.hashed_password):
        return False
    return user


# Объявления
def create_advertisement(db: Session, advertisement: schemas.AdvertisementCreate, owner_id: int):
    db_advertisement = models.Advertisement(**advertisement.model_dump(), owner_id=owner_id)
    db.add(db_advertisement)
    db.commit()
    db.refresh(db_advertisement)
    return db_advertisement


def get_advertisement(db: Session, advertisement_id: int):
    return db.query(models.Advertisement).join(models.User).filter(
        models.Advertisement.id == advertisement_id
    ).first()


def update_advertisement(db: Session, advertisement_id: int, advertisement_update: schemas.AdvertisementUpdate,
                         current_user_id: int):
    db_advertisement = get_advertisement(db, advertisement_id)
    if not db_advertisement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Advertisement not found"
        )

    # Проверяем, что пользователь обновляет только свое объявление (если не админ)
    if db_advertisement.owner_id != current_user_id:
        current_user = get_user(db, current_user_id)
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot update other users' advertisements"
            )

    update_data = advertisement_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_advertisement, field, value)

    db.commit()
    db.refresh(db_advertisement)
    return db_advertisement


def delete_advertisement(db: Session, advertisement_id: int, current_user_id: int):
    db_advertisement = get_advertisement(db, advertisement_id)
    if not db_advertisement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Advertisement not found"
        )

    # Проверяем, что пользователь удаляет только свое объявление (если не админ)
    if db_advertisement.owner_id != current_user_id:
        current_user = get_user(db, current_user_id)
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot delete other users' advertisements"
            )

    db.delete(db_advertisement)
    db.commit()
    return True


def search_advertisements(
        db: Session,
        title: Optional[str] = None,
        description: Optional[str] = None,
        author_username: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        owner_id: Optional[int] = None
):
    query = db.query(models.Advertisement).join(models.User)

    filters = []
    if title:
        filters.append(models.Advertisement.title.ilike(f"%{title}%"))
    if description:
        filters.append(models.Advertisement.description.ilike(f"%{description}%"))
    if author_username:
        filters.append(models.User.username.ilike(f"%{author_username}%"))
    if owner_id:
        filters.append(models.Advertisement.owner_id == owner_id)
    if min_price is not None:
        filters.append(models.Advertisement.price >= min_price)
    if max_price is not None:
        filters.append(models.Advertisement.price <= max_price)

    if filters:
        query = query.filter(and_(*filters))

    return query.order_by(models.Advertisement.created_at.desc()).all()