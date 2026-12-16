import hashlib, secrets, os
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from ..models.db import Session, User, Preference, Genre, now
from ..schemas.inputs import Login, Register, Profile
from ..services.catalog import records

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher()


def database():
    with Session() as db:
        yield db


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(request: Request, db=Depends(database)):
    user = db.scalar(
        select(User).where(
            User.token_hash == digest(request.cookies.get("rw", "")),
            User.expires > now(),
        )
    )
    if not user:
        raise HTTPException(401, "Sign in to continue")
    return user


def info(user, db):
    return dict(
        id=user.id,
        name=user.name,
        email=user.email,
        genres=[p.genre_name for p in records(db, Preference, user.id)],
    )


def issue(user, response, db):
    token = secrets.token_urlsafe(32)
    user.token_hash = digest(token)
    user.expires = now() + timedelta(days=7)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    response.set_cookie(
        "rw",
        token,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        samesite="strict",
        max_age=604800,
    )
    return info(user, db)


@router.post("/register", status_code=201)
def register(body: Register, response: Response, db=Depends(database)):
    user = User(
        email=body.email.lower(),
        name=body.name.strip(),
        password_hash=hasher.hash(body.password),
    )
    db.add(user)
    return issue(user, response, db)


@router.post("/login")
def login(body: Login, response: Response, db=Depends(database)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    try:
        if user and hasher.verify(user.password_hash, body.password):
            return issue(user, response, db)
    except VerifyMismatchError:
        pass
    raise HTTPException(401, "Incorrect email or password")


@router.post("/logout")
def logout(response: Response, user=Depends(current), db=Depends(database)):
    user.token_hash = None
    db.commit()
    response.delete_cookie("rw")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current), db=Depends(database)):
    return info(user, db)


@router.put("/me")
def update(body: Profile, user=Depends(current), db=Depends(database)):
    if set(body.genres) - set(db.scalars(select(Genre.name))):
        raise HTTPException(422, "Unknown genre")
    db.execute(delete(Preference).where(Preference.user_id == user.id))
    user.name = body.name.strip()
    db.add_all([Preference(user_id=user.id, genre_name=g) for g in set(body.genres)])
    db.commit()
    return info(user, db)
