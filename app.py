"""
app.py — Crimson Mart Flask application (CS50 style).

Routes talk to mart.db through helpers.db.execute(...).
"""

import os

from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from helpers import (
    add_catalogue_item,
    add_to_cart,
    allowed_file,
    cart_count,
    cart_subtotal,
    get_cart,
    get_catalogue,
    get_catalogue_image,
    get_orders,
    init_db,
    login_required,
    place_order,
    register_user,
    remove_from_cart,
    usd,
    verify_user,
)

# ---------- App setup ----------
app = Flask(__name__)
# Secret key signs the session cookie (change in real production)
app.secret_key = "crimson-mart-dev-key"
# Cap upload size at 8 MB
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
# Make {{ value|usd }} available in every Jinja template
app.jinja_env.filters["usd"] = usd

# Create tables + seed images/ products (qty 5) on startup
init_db()


# ---------- Inject cart badge into every template ----------
@app.context_processor
def inject_cart_count():
    """
    Runs before every render_template.
    Templates can use {{ cart_count }} without each route passing it.
    """
    user_id = session.get("user_id")
    return {"cart_count": cart_count(user_id)}


# ============================================================
# Images
# ============================================================
@app.route("/images/<path:filename>")
def serve_image(filename):
    """Serve decorative files still kept on disk under /images."""
    return send_from_directory(os.path.join(app.root_path, "images"), filename)


@app.route("/catalogue/image/<int:item_id>")
def catalogue_image(item_id):
    """Serve a product photo stored as a BLOB in the catalogue table."""
    blob, mime = get_catalogue_image(item_id)
    if blob is None:
        return ("Not found", 404)
    return Response(blob, mimetype=mime)


# ============================================================
# Home + Catalogue
# ============================================================
@app.route("/")
def homepage():
    """Landing page with a short featured slice of the catalogue."""
    # First 4 in-stock items for the home grid
    products = get_catalogue(in_stock_only=True)[:4]
    return render_template("homepage.html", products=products)


@app.route("/catalogue")
@login_required
def catalogue():
    """Full catalogue grid from the database."""
    products = get_catalogue(in_stock_only=True)
    return render_template("catalogue.html", products=products)


# ============================================================
# Cart
# ============================================================
@app.route("/cart/add/<int:item_id>", methods=["POST"])
@login_required
def cart_add(item_id):
    """Add one unit of an item to the logged-in user's cart."""
    ok, message = add_to_cart(session["user_id"], item_id)
    flash(message, "success" if ok else "danger")
    # Prefer sending the shopper back where they came from
    return redirect(request.referrer or url_for("catalogue"))


@app.route("/cart/remove/<int:cart_id>", methods=["POST"])
@login_required
def cart_remove(cart_id):
    """Remove one cart line, then return to checkout."""
    remove_from_cart(session["user_id"], cart_id)
    flash("Item removed from cart.", "info")
    return redirect(url_for("checkout"))


# ============================================================
# Checkout (cart + payment)
# ============================================================
@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    """
    GET  — show cart + payment form
    POST — process payment, create an order, clear cart
    """
    user_id = session["user_id"]
    items = get_cart(user_id)
    shipping = 5.99
    subtotal = cart_subtotal(user_id)
    total = subtotal + shipping if items else 0

    # User submitted the payment form
    if request.method == "POST":
        if not items:
            flash("Your cart is empty.", "warning")
            return redirect(url_for("catalogue"))

        # Basic presence check (demo — not real card validation)
        card_name = (request.form.get("card_name") or "").strip()
        card_number = (request.form.get("card_number") or "").strip()
        if not card_name or not card_number:
            flash("Please enter your card details.", "danger")
            return redirect(url_for("checkout"))

        ok, result = place_order(user_id)
        if not ok:
            flash(result, "danger")
            return redirect(url_for("checkout"))

        flash(f"Payment successful! Order #{result} is being processed.", "success")
        return redirect(url_for("orders"))

    return render_template(
        "checkout.html",
        items=items,
        shipping=shipping,
        subtotal=subtotal,
        total=total,
    )


# ============================================================
# Orders (paid + current cart preview)
# ============================================================
@app.route("/orders")
@login_required
def orders():
    """
    Show:
      1) items currently in the cart (awaiting checkout)
      2) paid orders awaiting delivery
    """
    user_id = session["user_id"]
    cart_items = get_cart(user_id)
    paid_orders = get_orders(user_id)
    return render_template(
        "orders.html",
        cart_items=cart_items,
        orders=paid_orders,
    )


# ============================================================
# Sell
# ============================================================
@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Upload a photo and INSERT it into the catalogue table as a BLOB."""
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        price = request.form.get("price")
        quantity = request.form.get("quantity")
        rating = request.form.get("rating", "5")
        photo = request.files.get("photo")

        # Validate required fields
        if not name or not price or not quantity or not photo or not photo.filename:
            flash("Please fill in all fields and choose a photo.", "danger")
            return redirect(url_for("sell"))

        if not allowed_file(photo.filename):
            flash("Invalid image type. Use PNG, JPG, WEBP, GIF, or AVIF.", "danger")
            return redirect(url_for("sell"))

        try:
            add_catalogue_item(
                name=name,
                image_blob=photo.read(),
                quantity=quantity,
                rating=rating,
                price=price,
            )
        except (TypeError, ValueError):
            flash("Price, quantity, and rating must be valid numbers.", "danger")
            return redirect(url_for("sell"))

        flash(f'“{name}” is now listed in the catalogue!', "success")
        return redirect(url_for("catalogue"))

    # Seller panel: every listing (including qty 0)
    return render_template("sell.html", listings=get_catalogue(in_stock_only=False))


# ============================================================
# Auth
# ============================================================
@app.route("/signin", methods=["GET", "POST"])
def signin():
    """Log an existing user in."""
    # Already logged in → home
    if session.get("user_id"):
        return redirect(url_for("homepage"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not email or not password:
            flash("Email and password are required.", "danger")
            return render_template("signin.html")

        user = verify_user(email, password)
        if user is None:
            flash("Invalid email or password.", "danger")
            return render_template("signin.html")

        # Remember who is logged in
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        flash("Welcome back!", "success")
        return redirect(url_for("homepage"))

    return render_template("signin.html")


@app.route("/create_account", methods=["GET", "POST"])
def create_account():
    """Register a new shopper in the users table."""
    if session.get("user_id"):
        return redirect(url_for("homepage"))

    if request.method == "POST":
        name = (request.form.get("fullname") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirmation = request.form.get("confirmation") or ""

        # CS50-style validation
        if not name or not email or not password:
            flash("Please fill in all fields.", "danger")
            return render_template("create_account.html")
        if password != confirmation:
            flash("Passwords do not match.", "danger")
            return render_template("create_account.html")

        user_id = register_user(name, email, password)
        if user_id is None:
            flash("That email is already registered.", "danger")
            return render_template("create_account.html")

        # Auto-login after sign-up
        session["user_id"] = user_id
        session["user_name"] = name
        flash("Account created — welcome to Crimson Mart!", "success")
        return redirect(url_for("homepage"))

    return render_template("create_account.html")


@app.route("/changepassword", methods=["GET", "POST"])
@login_required
def changepassword():
    """Update the logged-in user's password hash."""
    if request.method == "POST":
        from helpers import db
        from werkzeug.security import check_password_hash, generate_password_hash

        current = request.form.get("current") or ""
        new_password = request.form.get("new_password") or ""
        confirmation = request.form.get("confirmation") or ""

        rows = db.execute("SELECT * FROM users WHERE id = ?", session["user_id"])
        user = rows[0]

        if not check_password_hash(user["hashed_password"], current):
            flash("Current password is incorrect.", "danger")
            return render_template("changepassword.html")
        if not new_password or new_password != confirmation:
            flash("New passwords must match and not be empty.", "danger")
            return render_template("changepassword.html")

        db.execute(
            "UPDATE users SET hashed_password = ? WHERE id = ?",
            generate_password_hash(new_password),
            session["user_id"],
        )
        flash("Password updated successfully.", "success")
        return redirect(url_for("homepage"))

    return render_template("changepassword.html")


@app.route("/logout")
def logout():
    """Clear the session and return home."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("homepage"))


# ---------- Run locally ----------
if __name__ == "__main__":
    app.run(debug=True)
