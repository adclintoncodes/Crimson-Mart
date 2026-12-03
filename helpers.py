"""
helpers.py — CS50-style helpers for Crimson Mart.

Uses cs50.SQL so we can call db.execute(...) the same way as in Finance.
"""

import os
from functools import wraps

from cs50 import SQL
from flask import redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

# ---------- Database (CS50) ----------
# One global connection object for the whole app
db = SQL("sqlite:///mart.db")

# Allowed image extensions for Sell uploads
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp", "avif"}

# Folder that holds the original product photos
IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")

# Product files to load into catalogue (skip UI screenshots / skyline / bag)
SEED_ITEMS = [
    {"file": "Crimson Harvard Collegiate Hoodie.png", "name": "Harvard Hoodie", "price": 59.99, "rating": 5},
    {"file": "kettle.avif", "name": "Electric Kettle", "price": 34.99, "rating": 4},
    {"file": "iron.jpg", "name": "Steam Iron", "price": 39.99, "rating": 4},
    {"file": "pillow.webp", "name": "Throw Pillow", "price": 19.99, "rating": 5},
    {"file": "lampstand.jpg", "name": "Lamp Stand", "price": 44.99, "rating": 4},
    {"file": "football.jpg", "name": "Football", "price": 24.99, "rating": 5},
    {"file": "shoe_rack.avif", "name": "Shoe Rack", "price": 49.99, "rating": 4},
    {"file": "image.png", "name": "Campus Pick", "price": 29.99, "rating": 4},
]


# ============================================================
# Login decorator
# ============================================================
def login_required(f):
    """
    Decorate routes to require login.
    https://flask.palletsprojects.com/en/latest/patterns/viewdecorators/
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # If nobody is logged in, send them to Sign In
        if session.get("user_id") is None:
            return redirect(url_for("signin"))
        return f(*args, **kwargs)
    return decorated_function


def usd(value):
    """Format a number as USD currency (e.g. 12.5 → $12.50)."""
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "$0.00"


# ============================================================
# Schema + seed
# ============================================================
def init_db():
    """Create all tables if they do not exist yet."""

    # Catalogue of products for sale
    db.execute("""
        CREATE TABLE IF NOT EXISTS catalogue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            image BLOB NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            price REAL NOT NULL
        )
    """)

    # User favourites (heart icon)
    db.execute("""
        CREATE TABLE IF NOT EXISTS favourites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            FOREIGN KEY (item_id) REFERENCES catalogue(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Registered shoppers
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            hashed_password TEXT NOT NULL
        )
    """)

    # Shopping cart (one row per user + item)
    db.execute("""
        CREATE TABLE IF NOT EXISTS cart (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (item_id) REFERENCES catalogue(id)
        )
    """)

    # Paid orders (header)
    db.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Processing',
            total REAL NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Line items inside each paid order
    db.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            item_id INTEGER,
            item_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    """)

    # Load the original images/ products once (qty 5 each)
    seed_catalogue()


def seed_catalogue():
    """
    Insert every SEED_ITEMS photo into catalogue with quantity 5.
    Skips if catalogue already has rows (so we do not duplicate).
    """
    existing = db.execute("SELECT COUNT(*) AS n FROM catalogue")
    if existing[0]["n"] > 0:
        return

    for item in SEED_ITEMS:
        path = os.path.join(IMAGES_DIR, item["file"])
        # Skip quietly if a file is missing on disk
        if not os.path.isfile(path):
            continue
        # Read the image as binary (BLOB)
        with open(path, "rb") as f:
            blob = f.read()
        db.execute(
            """INSERT INTO catalogue (name, image, quantity, rating, price)
               VALUES (?, ?, ?, ?, ?)""",
            item["name"], blob, 5, item["rating"], item["price"],
        )


# ============================================================
# Small utilities
# ============================================================
def allowed_file(filename):
    """Return True if filename has an allowed image extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def mime_from_blob(blob):
    """Guess HTTP Content-Type from the first bytes of an image BLOB."""
    if not blob:
        return "application/octet-stream"
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if blob[:2] == b"\xff\xd8":
        return "image/jpeg"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "image/webp"
    if blob[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "application/octet-stream"


# ============================================================
# Catalogue
# ============================================================
def get_catalogue(in_stock_only=True):
    """Return catalogue rows as a list of dicts."""
    if in_stock_only:
        return db.execute(
            "SELECT id, name, quantity, rating, price FROM catalogue WHERE quantity > 0 ORDER BY id"
        )
    return db.execute(
        "SELECT id, name, quantity, rating, price FROM catalogue ORDER BY id DESC"
    )


def get_catalogue_image(item_id):
    """Return (blob, mime) for one catalogue item, or (None, None)."""
    rows = db.execute("SELECT image FROM catalogue WHERE id = ?", item_id)
    if not rows:
        return None, None
    blob = rows[0]["image"]
    return blob, mime_from_blob(blob)


def add_catalogue_item(name, image_blob, quantity, rating, price):
    """INSERT a new sell listing; return the new row id."""
    return db.execute(
        """INSERT INTO catalogue (name, image, quantity, rating, price)
           VALUES (?, ?, ?, ?, ?)""",
        name, image_blob, int(quantity), int(rating), float(price),
    )


def get_item(item_id):
    """Return one catalogue row (no image BLOB) or None."""
    rows = db.execute(
        "SELECT id, name, quantity, rating, price FROM catalogue WHERE id = ?",
        item_id,
    )
    return rows[0] if rows else None


# ============================================================
# Users / auth helpers
# ============================================================
def register_user(name, email, password):
    """
    Create a new user with a hashed password.
    Returns new user id, or None if email already exists.
    """
    # Fail if email is already taken
    taken = db.execute("SELECT id FROM users WHERE email = ?", email)
    if taken:
        return None
    # Hash the password (never store plaintext)
    hashed = generate_password_hash(password)
    return db.execute(
        "INSERT INTO users (name, email, hashed_password) VALUES (?, ?, ?)",
        name, email, hashed,
    )


def verify_user(email, password):
    """
    Check email + password.
    Returns the user dict on success, or None on failure.
    """
    rows = db.execute("SELECT * FROM users WHERE email = ?", email)
    if not rows:
        return None
    user = rows[0]
    if not check_password_hash(user["hashed_password"], password):
        return None
    return user


# ============================================================
# Cart
# ============================================================
def cart_count(user_id):
    """Total number of units in this user's cart (for the badge)."""
    if not user_id:
        return 0
    rows = db.execute(
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM cart WHERE user_id = ?",
        user_id,
    )
    return int(rows[0]["n"])


def get_cart(user_id):
    """
    Return cart lines joined with catalogue info
    (name, price, qty, line total). Image served via /catalogue/image/<id>.
    """
    return db.execute(
        """
        SELECT cart.id AS cart_id,
               cart.item_id,
               cart.quantity AS qty,
               catalogue.name,
               catalogue.price,
               (cart.quantity * catalogue.price) AS line_total
        FROM cart
        JOIN catalogue ON catalogue.id = cart.item_id
        WHERE cart.user_id = ?
        ORDER BY cart.id
        """,
        user_id,
    )


def add_to_cart(user_id, item_id):
    """
    Add 1 unit of item_id to the user's cart.
    If already in cart, bump quantity by 1 (capped by stock).
    Returns (ok: bool, message: str).
    """
    item = get_item(item_id)
    if item is None:
        return False, "Item not found."
    if item["quantity"] < 1:
        return False, "Sorry, that item is out of stock."

    # Is this item already in the cart?
    existing = db.execute(
        "SELECT id, quantity FROM cart WHERE user_id = ? AND item_id = ?",
        user_id, item_id,
    )
    if existing:
        new_qty = existing[0]["quantity"] + 1
        # Do not allow more in cart than we have in stock
        if new_qty > item["quantity"]:
            return False, "No more stock available for this item."
        db.execute(
            "UPDATE cart SET quantity = ? WHERE id = ?",
            new_qty, existing[0]["id"],
        )
    else:
        db.execute(
            "INSERT INTO cart (user_id, item_id, quantity) VALUES (?, ?, 1)",
            user_id, item_id,
        )
    return True, f'Added “{item["name"]}” to your cart.'


def remove_from_cart(user_id, cart_id):
    """Delete one cart row belonging to this user."""
    db.execute(
        "DELETE FROM cart WHERE id = ? AND user_id = ?",
        cart_id, user_id,
    )


def cart_subtotal(user_id):
    """Sum of (qty * price) for everything in the cart."""
    rows = db.execute(
        """
        SELECT COALESCE(SUM(cart.quantity * catalogue.price), 0) AS subtotal
        FROM cart
        JOIN catalogue ON catalogue.id = cart.item_id
        WHERE cart.user_id = ?
        """,
        user_id,
    )
    return float(rows[0]["subtotal"])


# ============================================================
# Checkout → Orders
# ============================================================
def place_order(user_id):
    """
    Move everything in the cart into a paid order:
      1) create orders row
      2) copy each cart line into order_items
      3) reduce catalogue stock
      4) clear the cart
    Returns (ok, message_or_order_id).
    """
    from datetime import datetime

    items = get_cart(user_id)
    if not items:
        return False, "Your cart is empty."

    # Re-check stock before charging
    for line in items:
        stock = get_item(line["item_id"])
        if stock is None or stock["quantity"] < line["qty"]:
            return False, f'Not enough stock for “{line["name"]}”.'

    shipping = 5.99
    total = cart_subtotal(user_id) + shipping
    created = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Header row
    order_id = db.execute(
        """INSERT INTO orders (user_id, status, total, created_at)
           VALUES (?, ?, ?, ?)""",
        user_id, "Processing", total, created,
    )

    # Line items + decrement stock
    for line in items:
        db.execute(
            """INSERT INTO order_items (order_id, item_id, item_name, price, quantity)
               VALUES (?, ?, ?, ?, ?)""",
            order_id, line["item_id"], line["name"], line["price"], line["qty"],
        )
        db.execute(
            "UPDATE catalogue SET quantity = quantity - ? WHERE id = ?",
            line["qty"], line["item_id"],
        )

    # Empty the cart
    db.execute("DELETE FROM cart WHERE user_id = ?", user_id)
    return True, order_id


def get_orders(user_id):
    """
    Return this user's paid orders, each with an embedded 'products' list
    for the Orders page template.
    """
    headers = db.execute(
        """SELECT id, status, total, created_at
           FROM orders WHERE user_id = ? ORDER BY id DESC""",
        user_id,
    )
    result = []
    for order in headers:
        products = db.execute(
            """SELECT item_id, item_name AS name, price, quantity AS qty
               FROM order_items WHERE order_id = ?""",
            order["id"],
        )
        result.append({
            "id": order["id"],
            "status": order["status"],
            "total": order["total"],
            "date": order["created_at"],
            "products": products,
        })
    return result
