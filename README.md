# Crimson Mart

A peer-to-peer campus marketplace for buying and selling goods — built with Flask, Jinja, Bootstrap, and SQLite (CS50 style).

## Features

- Catalogue with product photos stored in SQLite
- Sign up / sign in with hashed passwords
- Add to cart, floating checkout, and orders after payment
- Sell flow to list new items
- Shared layout with crimson-themed UI

## Stack

- Python / Flask
- Jinja templates + Bootstrap 5
- SQLite via `cs50.SQL`
- Werkzeug password hashing

## Setup

```bash
pip install -r requirements.txt
flask run
```

Open `http://127.0.0.1:5000`. Tables and seed catalogue items are created on first run.

## Author

Clinton Adorsoo · [github.com/adclintoncodes](https://github.com/adclintoncodes)
