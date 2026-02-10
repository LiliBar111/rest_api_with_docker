from fastapi import FastAPI, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import timedelta
from . import crud, models, schemas, auth, dependencies
from .database import engine, get_db

# Создаем таблицы
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Advertisement Service API",
    description="Сервис для купли/продажи объявлений с аутентификацией",
    version="2.0.0"
)


# Аутентификация
@app.post("/login", response_model=schemas.Token)
def login_for_access_token(
        form_data: schemas.UserLogin,
        db: Session = Depends(get_db)
):
    """Получение токена доступа"""
    user = crud.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = auth.create_access_token(
        data={"sub": user.username, "user_id": user.id, "role": user.role.value}
    )
    return {"access_token": access_token, "token_type": "bearer"}


# Пользователи
@app.post("/user", response_model=schemas.User, status_code=201)
def create_user(
        user: schemas.UserCreate,
        db: Session = Depends(get_db)
):
    """Создание нового пользователя (доступно всем)"""
    return crud.create_user(db=db, user=user)


@app.get("/user/{user_id}", response_model=schemas.User)
def read_user(
        user_id: int,
        db: Session = Depends(get_db)
):
    """Получение пользователя по ID (доступно всем)"""
    db_user = crud.get_user(db, user_id=user_id)
    if db_user is None or not db_user.is_active:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@app.patch("/user/{user_id}", response_model=schemas.User)
def update_user(
        user_id: int,
        user_update: schemas.UserUpdate,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.get_current_active_user)
):
    """Обновление пользователя (только себя или админ)"""
    return crud.update_user(
        db=db,
        user_id=user_id,
        user_update=user_update,
        current_user_id=current_user.id
    )


@app.delete("/user/{user_id}")
def delete_user(
        user_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.get_current_active_user)
):
    """Удаление пользователя (только себя или админ)"""
    success = crud.delete_user(db, user_id=user_id, current_user_id=current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}


# Объявления
@app.post("/advertisement", response_model=schemas.Advertisement, status_code=201)
def create_advertisement(
        advertisement: schemas.AdvertisementCreate,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.get_current_active_user)
):
    """Создание нового объявления (только авторизованные)"""
    if current_user.role.value != "admin" and current_user.role.value != "user":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions"
        )
    return crud.create_advertisement(db=db, advertisement=advertisement, owner_id=current_user.id)


@app.get("/advertisement/{advertisement_id}", response_model=schemas.Advertisement)
def read_advertisement(
        advertisement_id: int,
        db: Session = Depends(get_db)
):
    """Получение объявления по ID (доступно всем)"""
    db_advertisement = crud.get_advertisement(db, advertisement_id=advertisement_id)
    if db_advertisement is None:
        raise HTTPException(status_code=404, detail="Advertisement not found")
    return db_advertisement


@app.patch("/advertisement/{advertisement_id}", response_model=schemas.Advertisement)
def update_advertisement(
        advertisement_id: int,
        advertisement_update: schemas.AdvertisementUpdate,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.get_current_active_user)
):
    """Обновление объявления (только свое или админ)"""
    return crud.update_advertisement(
        db=db,
        advertisement_id=advertisement_id,
        advertisement_update=advertisement_update,
        current_user_id=current_user.id
    )


@app.delete("/advertisement/{advertisement_id}")
def delete_advertisement(
        advertisement_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.get_current_active_user)
):
    """Удаление объявления (только свое или админ)"""
    success = crud.delete_advertisement(
        db=db,
        advertisement_id=advertisement_id,
        current_user_id=current_user.id
    )
    if not success:
        raise HTTPException(status_code=404, detail="Advertisement not found")
    return {"message": "Advertisement deleted successfully"}


@app.get("/advertisement", response_model=List[schemas.Advertisement])
def search_advertisements(
        title: Optional[str] = Query(None, description="Поиск по заголовку"),
        description: Optional[str] = Query(None, description="Поиск по описанию"),
        author_username: Optional[str] = Query(None, description="Поиск по имени автора"),
        min_price: Optional[float] = Query(None, description="Минимальная цена", ge=0),
        max_price: Optional[float] = Query(None, description="Максимальная цена", ge=0),
        db: Session = Depends(get_db)
):
    """Поиск объявлений по различным параметрам (доступно всем)"""
    return crud.search_advertisements(
        db=db,
        title=title,
        description=description,
        author_username=author_username,
        min_price=min_price,
        max_price=max_price
    )


# Административные эндпоинты
@app.get("/admin/users", response_model=List[schemas.User])
def get_all_users(
        skip: int = 0,
        limit: int = 100,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.require_admin_role)
):
    """Получение всех пользователей (только админ)"""
    users = db.query(models.User).offset(skip).limit(limit).all()
    return users


@app.get("/admin/advertisements", response_model=List[schemas.Advertisement])
def get_all_advertisements(
        skip: int = 0,
        limit: int = 100,
        db: Session = Depends(get_db),
        current_user=Depends(dependencies.require_admin_role)
):
    """Получение всех объявлений (только админ)"""
    advertisements = db.query(models.Advertisement).offset(skip).limit(limit).all()
    return advertisements


@app.get("/")
def read_root():
    return {
        "message": "Advertisement Service API v2.0",
        "endpoints": {
            "auth": "POST /login",
            "users": {
                "create": "POST /user",
                "read": "GET /user/{id}",
                "update": "PATCH /user/{id} (auth required)",
                "delete": "DELETE /user/{id} (auth required)"
            },
            "advertisements": {
                "create": "POST /advertisement (auth required)",
                "read": "GET /advertisement/{id}",
                "update": "PATCH /advertisement/{id} (auth required)",
                "delete": "DELETE /advertisement/{id} (auth required)",
                "search": "GET /advertisement?query_params"
            },
            "admin": {
                "all_users": "GET /admin/users (admin only)",
                "all_ads": "GET /admin/advertisements (admin only)"
            }
        }
    }