import base64
import os
import re
import secrets
import sqlite3
from functools import wraps
from flask import (
    Flask, render_template, request, jsonify, g, session,
    redirect, url_for, abort, send_from_directory,
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
DB_PATH = os.path.join(app.root_path, "myspace.db")
UPLOAD_DIR = os.path.join(app.root_path, "uploads")
ALLOWED_TYPES = {"note", "link", "spotify", "project"}  # photos are created only by /api/photos
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,20}$")
AVATAR_PREFIX = "data:image/jpeg;base64,"
MAX_AVATAR_BYTES = 150_000
MAX_PHOTO_BYTES = 3_000_000
MAX_PHOTOS_PER_USER = 200
MAX_PINNED_PHOTOS = 6
MAX_GUESTBOOK_LEN = 300
GUESTBOOK_PER_HOUR = 5
MAX_PROJECT_DESC = 400
MAX_PROJECT_TAGS = 6
MAX_MESSAGE_LEN = 1000
MESSAGES_PER_HOUR = 5
MAX_INBOX = 500
LOGIN_MAX_FAILURES = 8
LOGIN_WINDOW_MINUTES = 15

# Set MYSPACE_ENV=production on the real server (not on your laptop)
IS_PRODUCTION = os.environ.get("MYSPACE_ENV") == "production"

# Tells the browser where the page may load things from
CSP = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "frame-src https://open.spotify.com; "
    "script-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


# ---------- Secret key (signs the login cookie) ----------
def load_secret_key():
    """Use the SECRET_KEY environment variable if set, otherwise make
    a random key once and keep it in secret_key.txt (ignored by git)."""
    from_env = os.environ.get("SECRET_KEY")
    if from_env:
        return from_env
    path = os.path.join(app.root_path, "secret_key.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,  # only sent over HTTPS on the real site
    MAX_CONTENT_LENGTH=4_000_000,  # refuse requests bigger than 4 MB
)


@app.after_request
def add_security_headers(response):
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.errorhandler(413)
def too_large(error):
    return jsonify(error="That upload is too big"), 413


# ---------- Database helpers ----------
def get_db():
    """Open a database connection for this request (and reuse it)."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row  # lets us read rows like dictionaries
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the tables the first time the app runs."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS blocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER,
            tags TEXT NOT NULL DEFAULT '',
            pinned INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            display_name TEXT NOT NULL DEFAULT '',
            tagline TEXT NOT NULL DEFAULT '',
            bio TEXT NOT NULL DEFAULT '',
            avatar TEXT NOT NULL DEFAULT '',
            is_public INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS guestbook (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            space_id INTEGER NOT NULL,
            author_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            body TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS login_failures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Older databases are missing some columns, so add them
    block_cols = [row[1] for row in conn.execute("PRAGMA table_info(blocks)")]
    if "user_id" not in block_cols:
        conn.execute("ALTER TABLE blocks ADD COLUMN user_id INTEGER")
    if "tags" not in block_cols:
        conn.execute("ALTER TABLE blocks ADD COLUMN tags TEXT NOT NULL DEFAULT ''")
    if "pinned" not in block_cols:
        conn.execute("ALTER TABLE blocks ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")

    profile_cols = [row[1] for row in conn.execute("PRAGMA table_info(profiles)")]
    if "is_public" not in profile_cols:
        conn.execute("ALTER TABLE profiles ADD COLUMN is_public INTEGER NOT NULL DEFAULT 0")

    # Blocks made before accounts existed go to the first account
    conn.execute(
        "UPDATE blocks SET user_id = (SELECT MIN(id) FROM users) WHERE user_id IS NULL"
    )

    conn.commit()
    conn.close()
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def current_user():
    """Return the logged-in user, or None."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return get_db().execute(
        "SELECT id, username FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def login_required(view):
    """Block an API route unless someone is logged in."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify(error="Please log in"), 401
        g.user = user
        return view(*args, **kwargs)
    return wrapped


# ---------- Pages ----------
@app.route("/")
def home():
    if current_user() is None:
        return redirect(url_for("login_page"))
    return render_template("index.html")


@app.route("/login")
def login_page():
    return render_template("login.html")


# ---------- Accounts API ----------
@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", ""))

    if not USERNAME_RE.match(username):
        return jsonify(error="Username must be 3 to 20 characters: letters, numbers or underscores"), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters"), 400
    if len(password) > 128:
        return jsonify(error="Password is too long"), 400

    db = get_db()
    try:
        cursor = db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify(error="That username is taken"), 409

    session.clear()
    session["user_id"] = cursor.lastrowid
    return jsonify(username=username), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()[:40]
    password = str(data.get("password", ""))

    db = get_db()

    # Too many wrong passwords for this username recently? Refuse before checking anything.
    failures = db.execute(
        "SELECT COUNT(*) FROM login_failures WHERE username = ? AND created_at > datetime('now', ?)",
        (username, f"-{LOGIN_WINDOW_MINUTES} minutes"),
    ).fetchone()[0]
    if failures >= LOGIN_MAX_FAILURES:
        return jsonify(error="Too many attempts. Please wait a few minutes and try again."), 429

    row = db.execute(
        "SELECT id, password_hash FROM users WHERE username = ?", (username,)
    ).fetchone()

    # Same message for "no such user" and "wrong password" on purpose
    if len(password) > 128 or row is None or not check_password_hash(row["password_hash"], password):
        db.execute("INSERT INTO login_failures (username) VALUES (?)", (username,))
        db.execute("DELETE FROM login_failures WHERE created_at < datetime('now', '-1 day')")
        db.commit()
        return jsonify(error="Wrong username or password"), 401

    db.execute("DELETE FROM login_failures WHERE username = ?", (username,))
    db.commit()

    session.clear()
    session["user_id"] = row["id"]
    return jsonify(username=username)


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify(ok=True)


@app.route("/api/me")
def me():
    user = current_user()
    if user is None:
        return jsonify(user=None)
    return jsonify(user={"username": user["username"]})


# ---------- Profile API (About me, and the public/private switch) ----------
def valid_avatar(value):
    """Accept only a small JPEG sent as a data URL."""
    if not value.startswith(AVATAR_PREFIX):
        return False
    try:
        raw = base64.b64decode(value[len(AVATAR_PREFIX):], validate=True)
    except ValueError:
        return False
    return len(raw) <= MAX_AVATAR_BYTES and raw[:3] == b"\xff\xd8\xff"


def profile_for(user):
    row = get_db().execute(
        "SELECT display_name, tagline, bio, avatar, is_public FROM profiles WHERE user_id = ?",
        (user["id"],),
    ).fetchone()
    # Pages are public unless the owner switches them to private
    data = {"display_name": "", "tagline": "", "bio": "", "avatar": "", "is_public": 1}
    if row:
        data.update(dict(row))
    data["is_public"] = bool(data["is_public"])
    data["username"] = user["username"]
    return data


@app.route("/api/profile", methods=["GET"])
@login_required
def get_profile():
    return jsonify(profile_for(g.user))


@app.route("/api/profile", methods=["PUT"])
@login_required
def save_profile():
    data = request.get_json(silent=True) or {}
    current = profile_for(g.user)

    display_name = str(data.get("display_name", current["display_name"])).strip()[:60]
    tagline = str(data.get("tagline", current["tagline"])).strip()[:100]
    bio = str(data.get("bio", current["bio"])).strip()[:1000]

    avatar = current["avatar"]
    if "avatar" in data:  # missing = keep the old photo, "" = remove it
        avatar = str(data["avatar"])
        if avatar and not valid_avatar(avatar):
            return jsonify(error="That photo couldn't be used. Try a different image."), 400

    is_public = current["is_public"]
    if "is_public" in data:  # missing = keep the current setting
        if not isinstance(data["is_public"], bool):
            return jsonify(error="Invalid setting"), 400
        is_public = data["is_public"]

    db = get_db()
    db.execute(
        """
        INSERT INTO profiles (user_id, display_name, tagline, bio, avatar, is_public)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            display_name = excluded.display_name,
            tagline = excluded.tagline,
            bio = excluded.bio,
            avatar = excluded.avatar,
            is_public = excluded.is_public
        """,
        (g.user["id"], display_name, tagline, bio, avatar, int(is_public)),
    )
    db.commit()
    return jsonify(profile_for(g.user))


# ---------- Blocks API (only for logged-in users, and only their own) ----------
def clean_tags(raw):
    """Turn 'Python, Flask, SQLite' into a short, tidy list of tags."""
    seen = set()
    tags = []
    for part in str(raw).split(","):
        tag = part.strip()[:24]
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            tags.append(tag)
    return tags[:MAX_PROJECT_TAGS]


@app.route("/api/blocks", methods=["GET"])
@login_required
def list_blocks():
    rows = get_db().execute(
        "SELECT * FROM blocks WHERE user_id = ? ORDER BY id DESC", (g.user["id"],)
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/blocks", methods=["POST"])
@login_required
def add_block():
    data = request.get_json(silent=True) or {}

    block_type = data.get("type")
    if block_type not in ALLOWED_TYPES:
        return jsonify(error="Unknown block type"), 400

    title = str(data.get("title", "")).strip()[:100]
    content = str(data.get("content", "")).strip()[:5000]
    url = str(data.get("url", "")).strip()[:500]
    tags = ""

    # Always check on the server too. Never trust the browser.
    if block_type == "note" and not content:
        return jsonify(error="A note needs some text"), 400
    if block_type == "link" and not url.startswith(("http://", "https://")):
        return jsonify(error="A link must start with http:// or https://"), 400
    if block_type == "spotify" and not url.startswith("https://open.spotify.com/"):
        return jsonify(error="That doesn't look like a Spotify link"), 400
    if block_type == "project":
        if not title:
            return jsonify(error="Give your project a title"), 400
        if url and not url.startswith(("http://", "https://")):
            return jsonify(error="The link must start with http:// or https://"), 400
        content = content[:MAX_PROJECT_DESC]
        tags = ",".join(clean_tags(data.get("tags", "")))

    db = get_db()
    cursor = db.execute(
        "INSERT INTO blocks (type, title, content, url, tags, user_id) VALUES (?, ?, ?, ?, ?, ?)",
        (block_type, title, content, url, tags, g.user["id"]),
    )
    db.commit()

    row = db.execute("SELECT * FROM blocks WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/blocks/<int:block_id>", methods=["DELETE"])
@login_required
def delete_block(block_id):
    db = get_db()
    # The user_id check means you can only delete your own blocks
    row = db.execute(
        "SELECT type, content FROM blocks WHERE id = ? AND user_id = ?",
        (block_id, g.user["id"]),
    ).fetchone()
    if row is None:
        return jsonify(error="Not found"), 404

    db.execute("DELETE FROM blocks WHERE id = ?", (block_id,))
    db.commit()

    # For photos, also remove the file from the uploads folder
    if row["type"] == "photo":
        try:
            os.remove(os.path.join(UPLOAD_DIR, os.path.basename(row["content"])))
        except OSError:
            pass
    return jsonify(ok=True)


@app.route("/api/blocks/<int:block_id>", methods=["PUT"])
@login_required
def update_note(block_id):
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()[:100]
    content = str(data.get("content", "")).strip()[:5000]
    if not content:
        return jsonify(error="A note needs some text"), 400

    db = get_db()
    # Only your own notes can be edited
    cursor = db.execute(
        "UPDATE blocks SET title = ?, content = ? WHERE id = ? AND user_id = ? AND type = 'note'",
        (title, content, block_id, g.user["id"]),
    )
    db.commit()
    if cursor.rowcount == 0:
        return jsonify(error="Not found"), 404

    row = db.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    return jsonify(dict(row))


@app.route("/api/blocks/<int:block_id>/pin", methods=["PUT"])
@login_required
def pin_block(block_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data.get("pinned"), bool):
        return jsonify(error="Invalid setting"), 400

    db = get_db()
    if data["pinned"]:
        pinned_count = db.execute(
            "SELECT COUNT(*) FROM blocks "
            "WHERE user_id = ? AND type = 'photo' AND pinned = 1 AND id != ?",
            (g.user["id"], block_id),
        ).fetchone()[0]
        if pinned_count >= MAX_PINNED_PHOTOS:
            return jsonify(error=f"You can pin up to {MAX_PINNED_PHOTOS} photos"), 400

    # Only your own photos can be pinned
    cursor = db.execute(
        "UPDATE blocks SET pinned = ? WHERE id = ? AND user_id = ? AND type = 'photo'",
        (int(data["pinned"]), block_id, g.user["id"]),
    )
    db.commit()
    if cursor.rowcount == 0:
        return jsonify(error="Not found"), 404
    return jsonify(ok=True, pinned=data["pinned"])


# ---------- Photos ----------
def serve_photo(filename):
    response = send_from_directory(
        UPLOAD_DIR, os.path.basename(filename), mimetype="image/jpeg"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@app.route("/api/photos", methods=["POST"])
@login_required
def upload_photo():
    file = request.files.get("photo")
    if file is None:
        return jsonify(error="No photo was sent"), 400

    raw = file.read(MAX_PHOTO_BYTES + 1)
    if len(raw) > MAX_PHOTO_BYTES:
        return jsonify(error="That photo is too big"), 413
    if raw[:3] != b"\xff\xd8\xff":  # every JPEG file starts with these bytes
        return jsonify(error="Only JPEG photos are accepted"), 400

    db = get_db()
    count = db.execute(
        "SELECT COUNT(*) FROM blocks WHERE user_id = ? AND type = 'photo'",
        (g.user["id"],),
    ).fetchone()[0]
    if count >= MAX_PHOTOS_PER_USER:
        return jsonify(error="You've reached the photo limit"), 400

    # The file name is random and made by the server, never taken from the upload
    filename = secrets.token_hex(16) + ".jpg"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
        f.write(raw)

    cursor = db.execute(
        "INSERT INTO blocks (type, content, user_id) VALUES ('photo', ?, ?)",
        (filename, g.user["id"]),
    )
    db.commit()
    row = db.execute("SELECT * FROM blocks WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/photos/<int:block_id>")
@login_required
def photo_file(block_id):
    row = get_db().execute(
        "SELECT content FROM blocks WHERE id = ? AND type = 'photo' AND user_id = ?",
        (block_id, g.user["id"]),
    ).fetchone()
    if row is None:
        abort(404)
    return serve_photo(row["content"])


# ---------- Public pages ----------
def public_space(username):
    """Return (user, profile) if this space may be viewed, otherwise None.
    A space can be viewed if it's public, or if its owner is the one looking."""
    user = get_db().execute(
        "SELECT id, username FROM users WHERE username = ?", (username.lower(),)
    ).fetchone()
    if user is None:
        return None

    profile = profile_for(user)
    viewer = current_user()
    is_owner = viewer is not None and viewer["id"] == user["id"]
    if not (profile["is_public"] or is_owner):
        return None  # same answer for "private" and "doesn't exist"
    return user, profile


@app.route("/u/<username>")
def public_page(username):
    space = public_space(username)
    if space is None:
        abort(404)
    return render_template("public.html", username=space[0]["username"])


@app.route("/api/public/<username>")
def public_data(username):
    space = public_space(username)
    if space is None:
        return jsonify(error="Not found"), 404
    user, profile = space

    # Pinned photos come first, then newest first
    rows = get_db().execute(
        "SELECT id, type, title, content, url, tags, created_at FROM blocks "
        "WHERE user_id = ? ORDER BY pinned DESC, id DESC",
        (user["id"],),
    ).fetchall()

    blocks = []
    for row in rows:
        item = dict(row)
        if item["type"] == "photo":
            item["content"] = ""  # never reveal the stored file name
        blocks.append(item)

    return jsonify(profile=profile, blocks=blocks)


@app.route("/u/<username>/photo/<int:block_id>")
def public_photo(username, block_id):
    space = public_space(username)
    if space is None:
        abort(404)
    row = get_db().execute(
        "SELECT content FROM blocks WHERE id = ? AND type = 'photo' AND user_id = ?",
        (block_id, space[0]["id"]),
    ).fetchone()
    if row is None:
        abort(404)
    return serve_photo(row["content"])


# ---------- Guestbook ----------
@app.route("/api/guestbook/<username>", methods=["GET"])
def guestbook_list(username):
    space = public_space(username)
    if space is None:
        return jsonify(error="Not found"), 404
    owner = space[0]

    viewer = current_user()
    viewer_id = viewer["id"] if viewer else None

    rows = get_db().execute(
        """
        SELECT gb.id, gb.message, gb.created_at, gb.author_id,
               COALESCE(NULLIF(p.display_name, ''), u.username) AS author
        FROM guestbook gb
        JOIN users u ON u.id = gb.author_id
        LEFT JOIN profiles p ON p.user_id = gb.author_id
        WHERE gb.space_id = ?
        ORDER BY gb.id DESC
        LIMIT 200
        """,
        (owner["id"],),
    ).fetchall()

    entries = [
        {
            "id": row["id"],
            "author": row["author"],
            "message": row["message"],
            "created_at": row["created_at"],
            # the author and the page owner may remove a message
            "can_delete": viewer_id is not None and viewer_id in (row["author_id"], owner["id"]),
        }
        for row in rows
    ]
    return jsonify(entries=entries, viewer=viewer["username"] if viewer else None)


@app.route("/api/guestbook/<username>", methods=["POST"])
@login_required
def guestbook_add(username):
    space = public_space(username)
    if space is None:
        return jsonify(error="Not found"), 404
    owner = space[0]

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify(error="Write a message first"), 400
    if len(message) > MAX_GUESTBOOK_LEN:
        return jsonify(error=f"Keep it under {MAX_GUESTBOOK_LEN} characters"), 400

    db = get_db()
    recent = db.execute(
        "SELECT COUNT(*) FROM guestbook "
        "WHERE author_id = ? AND space_id = ? AND created_at > datetime('now', '-1 hour')",
        (g.user["id"], owner["id"]),
    ).fetchone()[0]
    if recent >= GUESTBOOK_PER_HOUR:
        return jsonify(error="That's a lot of messages. Try again a bit later."), 429

    db.execute(
        "INSERT INTO guestbook (space_id, author_id, message) VALUES (?, ?, ?)",
        (owner["id"], g.user["id"], message),
    )
    db.commit()
    return jsonify(ok=True), 201


@app.route("/api/guestbook/entry/<int:entry_id>", methods=["DELETE"])
@login_required
def guestbook_delete(entry_id):
    db = get_db()
    row = db.execute(
        "SELECT author_id, space_id FROM guestbook WHERE id = ?", (entry_id,)
    ).fetchone()
    # Only the author or the page owner may delete; everyone else gets "not found"
    if row is None or g.user["id"] not in (row["author_id"], row["space_id"]):
        return jsonify(error="Not found"), 404

    db.execute("DELETE FROM guestbook WHERE id = ?", (entry_id,))
    db.commit()
    return jsonify(ok=True)


# ---------- Private messages ----------
@app.route("/api/messages/<username>", methods=["POST"])
@login_required
def message_send(username):
    space = public_space(username)
    if space is None:
        return jsonify(error="Not found"), 404
    owner = space[0]

    if owner["id"] == g.user["id"]:
        return jsonify(error="You can't message yourself"), 400

    data = request.get_json(silent=True) or {}
    body = str(data.get("body", "")).strip()
    if not body:
        return jsonify(error="Write a message first"), 400
    if len(body) > MAX_MESSAGE_LEN:
        return jsonify(error=f"Keep it under {MAX_MESSAGE_LEN} characters"), 400

    db = get_db()
    inbox_size = db.execute(
        "SELECT COUNT(*) FROM messages WHERE recipient_id = ?", (owner["id"],)
    ).fetchone()[0]
    if inbox_size >= MAX_INBOX:
        return jsonify(error="This inbox is full right now"), 400

    recent = db.execute(
        "SELECT COUNT(*) FROM messages "
        "WHERE sender_id = ? AND recipient_id = ? AND created_at > datetime('now', '-1 hour')",
        (g.user["id"], owner["id"]),
    ).fetchone()[0]
    if recent >= MESSAGES_PER_HOUR:
        return jsonify(error="That's a lot of messages. Try again a bit later."), 429

    db.execute(
        "INSERT INTO messages (recipient_id, sender_id, body) VALUES (?, ?, ?)",
        (owner["id"], g.user["id"], body),
    )
    db.commit()
    return jsonify(ok=True), 201


@app.route("/api/inbox", methods=["GET"])
@login_required
def inbox_list():
    rows = get_db().execute(
        """
        SELECT m.id, m.body, m.created_at, m.is_read,
               u.username AS sender_username,
               COALESCE(NULLIF(p.display_name, ''), u.username) AS sender,
               COALESCE(p.is_public, 1) AS sender_public
        FROM messages m
        JOIN users u ON u.id = m.sender_id
        LEFT JOIN profiles p ON p.user_id = m.sender_id
        WHERE m.recipient_id = ?
        ORDER BY m.id DESC
        LIMIT 200
        """,
        (g.user["id"],),
    ).fetchall()

    return jsonify([
        {
            "id": row["id"],
            "body": row["body"],
            "created_at": row["created_at"],
            "is_read": bool(row["is_read"]),
            "sender": row["sender"],
            "sender_username": row["sender_username"],
            "sender_public": bool(row["sender_public"]),
        }
        for row in rows
    ])


@app.route("/api/inbox/read", methods=["PUT"])
@login_required
def inbox_mark_read():
    db = get_db()
    db.execute("UPDATE messages SET is_read = 1 WHERE recipient_id = ?", (g.user["id"],))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/inbox/<int:message_id>", methods=["DELETE"])
@login_required
def inbox_delete(message_id):
    db = get_db()
    # Only the person who received a message can delete it
    cursor = db.execute(
        "DELETE FROM messages WHERE id = ? AND recipient_id = ?",
        (message_id, g.user["id"]),
    )
    db.commit()
    if cursor.rowcount == 0:
        return jsonify(error="Not found"), 404
    return jsonify(ok=True)


init_db()

if __name__ == "__main__":
    app.run(debug=True)