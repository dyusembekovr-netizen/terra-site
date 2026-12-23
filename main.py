import os
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from database import Database
from models import ProfileUpdateModel, RegisterModel

BASE_DIR = Path(__file__).resolve().parent
AVATAR_DIR = BASE_DIR / "static" / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_AVATAR_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB

app = FastAPI(title="TERRA — Көкшетау")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

db = Database(str(BASE_DIR / "terra.db"))

# Хранилище активных сессий в памяти: {session_id: user_id} (Лаб 11-12)
sessions: dict[str, int] = {}


def format_price(value: int) -> str:
    return f"{int(value):,}".replace(",", " ") + " ₸"


templates.env.filters["price"] = format_price


def get_current_user(request: Request):
    session_id = request.cookies.get("session_id")
    if not session_id or session_id not in sessions:
        return None
    user_id = sessions[session_id]
    return db.get_user_by_id(user_id)


def base_context(request: Request, page: str, **extra):
    user = get_current_user(request)
    cart_count = db.get_cart_count(user["id"]) if user else 0
    fav_ids = db.get_favorite_ids(user["id"]) if user else set()
    ctx = {
        "request": request,
        "page": page,
        "user": user,
        "cart_count": cart_count,
        "fav_ids": fav_ids,
    }
    ctx.update(extra)
    return ctx


def parse_validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for err in exc.errors():
        field = str(err["loc"][0]) if err.get("loc") else "general"
        msg = err.get("msg", "Қате деректер")
        if msg.startswith("Value error, "):
            msg = msg.replace("Value error, ", "", 1)
        elif "valid email" in msg.lower():
            msg = "Дұрыс электрондық пошта енгізіңіз"
        errors[field] = msg
    return errors


# ---------- Основные страницы (Лаб 8–9) ----------
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    featured = db.get_featured_dishes()
    return templates.TemplateResponse(request=request, name="index.html", context=base_context(request, "home", featured=featured))


@app.get("/about", response_class=HTMLResponse)
def about(request: Request):
    return templates.TemplateResponse(request=request, name="about.html", context=base_context(request, "about"))


@app.get("/menu", response_class=HTMLResponse)
def menu(request: Request):
    dishes = db.get_all_dishes()
    categories = [
        {"id": 1, "num": "01", "name": "Тіскебасарлар", "dishes": [d for d in dishes if d["category_id"] == 1]},
        {"id": 2, "num": "02", "name": "Негізгі тағамдар", "dishes": [d for d in dishes if d["category_id"] == 2]},
        {"id": 3, "num": "03", "name": "Десерттер", "dishes": [d for d in dishes if d["category_id"] == 3]},
    ]
    return templates.TemplateResponse(request=request, name="menu.html", context=base_context(request, "menu", categories=categories))


@app.get("/dish/{dish_id}", response_class=HTMLResponse)
def dish_detail(request: Request, dish_id: int):
    dish = db.get_dish_by_id(dish_id)
    if not dish:
        return RedirectResponse("/menu", status_code=303)
    return templates.TemplateResponse(request=request, name="dish.html", context=base_context(request, "menu", dish=dish))


# ---------- Поиск и фильтрация (Требование 9 — 10 баллов) ----------
@app.get("/search", response_class=HTMLResponse)
def search_page(request: Request, q: str = "", category: str = "", max_price: str = ""):
    cat_int = int(category) if category.isdigit() else None
    price_int = int(max_price) if max_price.isdigit() else None
    results = db.search_dishes(query=q, category_id=cat_int, max_price=price_int)
    return templates.TemplateResponse(request=request, name="search.html", context=base_context(request,
            "search",
            q=q,
            category=category,
            max_price=max_price,
            results=results,
        ),
    )


# ---------- Контакты и бронирование ----------
@app.get("/contact", response_class=HTMLResponse)
def contact(request: Request, booked: str = ""):
    return templates.TemplateResponse(request=request, name="contact.html", context=base_context(request, "contact", booked=booked))


@app.post("/book")
def create_booking(
    request: Request,
    guest_name: str = Form(...),
    phone: str = Form(...),
    booking_date: str = Form(...),
    booking_time: str = Form(...),
    guests: int = Form(...),
):
    user = get_current_user(request)
    user_id = user["id"] if user else None
    db.add_booking(user_id, guest_name, phone, booking_date, booking_time, guests)
    return RedirectResponse("/contact?booked=1#form", status_code=303)


@app.post("/booking/delete/{booking_id}")
def delete_booking(request: Request, booking_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.delete_booking(user["id"], booking_id)
    return RedirectResponse("/profile", status_code=303)


# ---------- Регистрация с Pydantic (Лаб 10 и Лаб 13) ----------
@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/profile", status_code=303)
    return templates.TemplateResponse(request=request, name="register.html", context=base_context(request, "register", errors={}, form_data={}),
    )


@app.post("/register", response_class=HTMLResponse)
def register_submit(
    request: Request,
    username: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
):
    form_data = {"username": username, "email": email}
    try:
        validated = RegisterModel(username=username, email=email, password=password)
    except ValidationError as exc:
        errors = parse_validation_errors(exc)
        return templates.TemplateResponse(request=request, name="register.html", context=base_context(request, "register", errors=errors, form_data=form_data),
            status_code=400,
        )

    created = db.insert_user(validated.username, str(validated.email), validated.password)
    if not created:
        return templates.TemplateResponse(request=request, name="register.html", context=base_context(request,
                "register",
                errors={"email": "Бұл поштамен аккаунт бұрыннан бар"},
                form_data=form_data,
            ),
            status_code=400,
        )

    user = db.get_user_by_email(str(validated.email))
    session_id = str(uuid.uuid4())
    sessions[session_id] = user["id"]
    response = RedirectResponse("/profile", status_code=303)
    response.set_cookie("session_id", session_id, httponly=True, samesite="lax")
    return response


# ---------- Авторизация и выход (Лаб 11–12) ----------
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/profile", status_code=303)
    return templates.TemplateResponse(request=request, name="login.html", context=base_context(request, "login", error="", email=""),
    )


@app.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
):
    if not email.strip() or not password:
        return templates.TemplateResponse(request=request, name="login.html", context=base_context(request, "login", error="Пошта мен құпиясөзді толтырыңыз", email=email),
            status_code=400,
        )

    user = db.authenticate_user(email, password)
    if not user:
        return templates.TemplateResponse(request=request, name="login.html", context=base_context(request, "login", error="Қате пошта немесе құпиясөз", email=email),
            status_code=400,
        )

    session_id = str(uuid.uuid4())
    sessions[session_id] = user["id"]
    response = RedirectResponse("/profile", status_code=303)
    response.set_cookie("session_id", session_id, httponly=True, samesite="lax")
    return response


@app.get("/logout")
def logout(request: Request):
    session_id = request.cookies.get("session_id")
    if session_id and session_id in sessions:
        del sessions[session_id]
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("session_id")
    return response


# ---------- Личный кабинет, редактирование профиля и аватар ----------
@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, saved: str = "", error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    favorites = db.get_favorite_dishes(user["id"])
    bookings = db.get_user_bookings(user["id"])
    return templates.TemplateResponse(request=request, name="profile.html", context=base_context(request,
            "profile",
            favorites=favorites,
            bookings=bookings,
            saved=saved,
            error=error,
        ),
    )


@app.post("/profile/update", response_class=HTMLResponse)
def profile_update(
    request: Request,
    username: str = Form(""),
    email: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        validated = ProfileUpdateModel(username=username, email=email)
    except ValidationError as exc:
        errs = parse_validation_errors(exc)
        msg = next(iter(errs.values()))
        return RedirectResponse(f"/profile?error={quote(msg)}", status_code=303)

    ok = db.update_user_profile(user["id"], validated.username, str(validated.email))
    if not ok:
        return RedirectResponse(f"/profile?error={quote('Бұл пошта бос емес')}", status_code=303)
    return RedirectResponse("/profile?saved=1", status_code=303)


@app.post("/profile/avatar")
async def upload_avatar(request: Request, avatar: UploadFile = File(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    ext = Path(avatar.filename or "").suffix.lower()
    if ext not in ALLOWED_AVATAR_EXTS:
        return RedirectResponse(f"/profile?error={quote('Тек JPG, PNG немесе WEBP форматы рұқсат етіледі')}", status_code=303)

    content = await avatar.read()
    if len(content) == 0 or len(content) > MAX_AVATAR_BYTES:
        return RedirectResponse(f"/profile?error={quote('Файл өлшемі 2 МБ-тан аспауы керек')}", status_code=303)

    filename = f"user_{user['id']}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = AVATAR_DIR / filename
    filepath.write_bytes(content)

    # Удаляем старый аватар, если был
    old_avatar = user.get("avatar") or ""
    if old_avatar.startswith("/static/avatars/"):
        old_file = BASE_DIR / old_avatar.lstrip("/")
        if old_file.exists():
            try:
                old_file.unlink()
            except OSError:
                pass

    db.update_user_avatar(user["id"], f"/static/avatars/{filename}")
    return RedirectResponse("/profile?saved=avatar", status_code=303)


# ---------- Избранное ----------
@app.post("/favorites/toggle/{dish_id}")
def toggle_favorite(request: Request, dish_id: int, next_url: str = Form("/menu")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.toggle_favorite(user["id"], dish_id)
    if not next_url.startswith("/"):
        next_url = "/menu"
    return RedirectResponse(next_url, status_code=303)


# ---------- Корзина (Лаб 14–15) ----------
@app.get("/cart", response_class=HTMLResponse)
def cart_page(request: Request, ordered: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    items = db.get_cart_items(user["id"])
    total = sum(item["subtotal"] for item in items)
    return templates.TemplateResponse(request=request, name="cart.html", context=base_context(request, "cart", items=items, total=total, ordered=ordered),
    )


@app.post("/cart/add/{dish_id}")
def cart_add(request: Request, dish_id: int, next_url: str = Form("/menu")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.add_to_cart(user["id"], dish_id)
    if not next_url.startswith("/"):
        next_url = "/menu"
    return RedirectResponse(next_url, status_code=303)


@app.post("/cart/decrease/{dish_id}")
def cart_decrease(request: Request, dish_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.decrease_cart_item(user["id"], dish_id)
    return RedirectResponse("/cart", status_code=303)


@app.post("/cart/remove/{dish_id}")
def cart_remove(request: Request, dish_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.remove_from_cart(user["id"], dish_id)
    return RedirectResponse("/cart", status_code=303)


@app.post("/cart/checkout")
def cart_checkout(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    db.clear_cart(user["id"])
    return RedirectResponse("/cart?ordered=1", status_code=303)
