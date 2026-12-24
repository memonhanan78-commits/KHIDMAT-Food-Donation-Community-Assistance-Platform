"""KHIDMAT - Food Donation & Community Assistance Platform (Flask + SQLite)."""
import os, secrets, sqlite3
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    DATABASE=os.path.join(os.path.dirname(os.path.abspath(__file__)), "khidmat.db"),
)
ROLES = ("donor", "volunteer", "family")
CATEGORIES = ("Cooked meal", "Bakery", "Fruit & vegetables", "Dry ration", "Packaged food")
FMT = "%Y-%m-%dT%H:%M"  # same format as <input type="datetime-local">

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('donor','volunteer','family')));
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY, family_id INTEGER NOT NULL REFERENCES users(id),
  details TEXT NOT NULL, household INTEGER NOT NULL CHECK(household > 0),
  area TEXT NOT NULL, address TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Pending'
    CHECK(status IN ('Pending','Matched','Delivered','Received')));
CREATE TABLE IF NOT EXISTS donations(
  id INTEGER PRIMARY KEY, donor_id INTEGER NOT NULL REFERENCES users(id),
  food TEXT NOT NULL, quantity TEXT NOT NULL, category TEXT NOT NULL,
  pickup TEXT NOT NULL, available_until TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Available'
    CHECK(status IN ('Available','Assigned','Collected','Delivered','Confirmed','Rejected')),
  inspection TEXT NOT NULL DEFAULT 'Pending'
    CHECK(inspection IN ('Pending','Passed','Failed')),
  volunteer_id INTEGER REFERENCES users(id),
  request_id INTEGER REFERENCES requests(id));
"""

def db():
    """One database connection per web request."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_error):
    if "db" in g:
        g.pop("db").close()

def add_user(name, email, password, role):
    return db().execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                        (name, email, generate_password_hash(password), role)).lastrowid

def init_db():
    """Create tables, and add demo data only when the database is empty."""
    db().executescript(SCHEMA)
    if db().execute("SELECT 1 FROM users").fetchone():
        return
    donor = add_user("Ayesha's Kitchen (demo)", "donor@demo.com", "demo1234", "donor")
    add_user("Bilal Ahmed", "volunteer@demo.com", "demo1234", "volunteer")
    family = add_user("Khan Family", "family@demo.com", "demo1234", "family")
    later = (datetime.now() + timedelta(days=2)).strftime(FMT)
    for row in (("Chicken biryani", "25 portions", "Cooked meal", "12 Garden Road, back gate"),
                ("Fresh naan", "40 pieces", "Bakery", "Shop 4, Main Market")):
        db().execute("INSERT INTO donations(donor_id,food,quantity,category,pickup,available_until)"
                     " VALUES(?,?,?,?,?,?)", (donor, *row, later))
    db().execute("INSERT INTO requests(family_id,details,household,area,address) VALUES(?,?,?,?,?)",
                 (family, "Dinner for two adults and three children", 5, "Block 5",
                  "House 18, Street 3, Block 5"))
    db().commit()

# ---------- security ----------
@app.before_request
def check_csrf():
    """Every POST must carry the secret token stored in the user's session."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400, "Your form expired. Go back, refresh and try again.")

def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

def form_values(*names):
    """Return trimmed form fields, rejecting blank or very long ones."""
    values = [request.form.get(n, "").strip() for n in names]
    if not all(values) or any(len(v) > 200 for v in values):
        abort(400, "Please fill in every field (maximum 200 characters each).")
    return values

# ---------- accounts ----------
@app.route("/")
def home():
    return redirect(url_for(session["role"] if "user_id" in session else "login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email, password = form_values("email", "password")
        user = db().execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("home"))
        flash("Email or password is incorrect.", "danger")
    return render_template("auth.html", mode="login")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name, email, password, role = form_values("name", "email", "password", "role")
        if role not in ROLES or len(password) < 8 or "@" not in email:
            flash("Use a valid email, a role, and a password of 8+ characters.", "danger")
        else:
            try:
                add_user(name, email.lower(), password, role)
                db().commit()
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.", "danger")
    return render_template("auth.html", mode="register")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------- donor ----------
@app.route("/donor", methods=["GET", "POST"])
@role_required("donor")
def donor():
    if request.method == "POST":
        food, quantity, category, pickup, until = form_values(
            "food", "quantity", "category", "pickup", "available_until")
        try:
            valid_time = datetime.strptime(until, FMT) > datetime.now()
        except ValueError:
            valid_time = False
        if category not in CATEGORIES or not valid_time:
            flash("Choose a category and a pickup deadline in the future.", "danger")
        else:
            db().execute("INSERT INTO donations(donor_id,food,quantity,category,pickup,available_until)"
                         " VALUES(?,?,?,?,?,?)",
                         (session["user_id"], food, quantity, category, pickup, until))
            db().commit()
            flash("Donation listed.", "success")
        return redirect(url_for("donor"))
    rows = db().execute("SELECT * FROM donations WHERE donor_id=? ORDER BY id DESC",
                        (session["user_id"],)).fetchall()
    return render_template("donor.html", donations=rows, categories=CATEGORIES,
                           now=datetime.now().strftime(FMT))

# ---------- volunteer ----------
@app.route("/volunteer")
@role_required("volunteer")
def volunteer():
    now = datetime.now().strftime(FMT)
    available = db().execute("SELECT * FROM donations WHERE status='Available' AND available_until>?"
                             " ORDER BY available_until", (now,)).fetchall()
    waiting = db().execute("SELECT id,area,household,details FROM requests WHERE status='Pending'").fetchall()
    tasks = db().execute(
        "SELECT d.*, r.address, r.details, u.name AS family FROM donations d"
        " JOIN requests r ON r.id=d.request_id JOIN users u ON u.id=r.family_id"
        " WHERE d.volunteer_id=? ORDER BY d.id DESC", (session["user_id"],)).fetchall()
    return render_template("volunteer.html", available=available, waiting=waiting, tasks=tasks)

@app.post("/accept/<int:donation_id>")
@role_required("volunteer")
def accept(donation_id):
    request_id = request.form.get("request_id", type=int)
    # Each UPDATE only succeeds if the row is still free, so two volunteers can never both win.
    d = db().execute("UPDATE donations SET status='Assigned', volunteer_id=?, request_id=?"
                     " WHERE id=? AND status='Available' AND available_until>?",
                     (session["user_id"], request_id, donation_id,
                      datetime.now().strftime(FMT))) if request_id and db().execute(
                     "SELECT 1 FROM requests WHERE id=?", (request_id,)).fetchone() else None
    r = db().execute("UPDATE requests SET status='Matched' WHERE id=? AND status='Pending'",
                     (request_id,))
    if d and d.rowcount == 1 and r.rowcount == 1:
        db().commit()
        flash("Pickup accepted. It is now in your tasks.", "success")
    else:
        db().rollback()  # undo both changes
        flash("That donation or request is no longer available.", "danger")
    return redirect(url_for("volunteer"))

@app.post("/task/<int:donation_id>/<action>")
@role_required("volunteer")
def task(donation_id, action):
    # action: (required current status, new status, inspection result, new request status)
    steps = {"collect": ("Assigned", "Collected", "Passed", "Matched"),
             "reject": ("Assigned", "Rejected", "Failed", "Pending"),
             "deliver": ("Collected", "Delivered", "Passed", "Delivered")}
    if action not in steps:
        abort(404)
    old, new, inspection, request_status = steps[action]
    if action == "collect" and not request.form.get("checked"):
        flash("Tick the food safety check before collecting.", "danger")
        return redirect(url_for("volunteer"))
    changed = db().execute("UPDATE donations SET status=?, inspection=?"
                           " WHERE id=? AND volunteer_id=? AND status=?",
                           (new, inspection, donation_id, session["user_id"], old))
    if changed.rowcount:
        db().execute("UPDATE requests SET status=? WHERE id="
                     "(SELECT request_id FROM donations WHERE id=?)", (request_status, donation_id))
        db().commit()
        flash(f"Status updated: {new}.", "success")
    else:
        flash("That step is not allowed for this task.", "danger")
    return redirect(url_for("volunteer"))

# ---------- family ----------
@app.route("/family", methods=["GET", "POST"])
@role_required("family")
def family():
    if request.method == "POST":
        details, household, area, address = form_values("details", "household", "area", "address")
        if not household.isdecimal() or not 1 <= int(household) <= 50:
            abort(400, "Household size must be from 1 to 50.")
        db().execute("INSERT INTO requests(family_id,details,household,area,address) VALUES(?,?,?,?,?)",
                     (session["user_id"], details, int(household), area, address))
        db().commit()
        flash("Request submitted.", "success")
        return redirect(url_for("family"))
    rows = db().execute(
        "SELECT r.*, d.id AS donation_id, d.food, d.quantity, d.status AS donation_status, d.inspection"
        " FROM requests r LEFT JOIN donations d ON d.request_id=r.id AND d.status!='Rejected'"
        " WHERE r.family_id=? ORDER BY r.id DESC", (session["user_id"],)).fetchall()
    return render_template("family.html", requests=rows)

@app.post("/confirm/<int:request_id>")
@role_required("family")
def confirm(request_id):
    changed = db().execute("UPDATE requests SET status='Received'"
                           " WHERE id=? AND family_id=? AND status='Delivered'",
                           (request_id, session["user_id"]))
    if changed.rowcount:
        db().execute("UPDATE donations SET status='Confirmed' WHERE request_id=? AND status='Delivered'",
                     (request_id,))
        db().commit()
        flash("Thank you. Receipt confirmed.", "success")
    else:
        flash("This request cannot be confirmed.", "danger")
    return redirect(url_for("family"))

if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=False)
