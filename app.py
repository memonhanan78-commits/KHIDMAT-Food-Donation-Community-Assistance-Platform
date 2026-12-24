import hmac
import os
import re
import secrets
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import or_

from models import ActivityLog, Donation, FoodRequest, User, db, utcnow
from seed import seed_database

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "KHIDMAT_SECRET_KEY", "khidmat-hackathon-secure-session-key-2026"
)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "khidmat.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

VALID_ROLES = {"donor", "volunteer", "beneficiary"}
FOOD_CATEGORIES = [
    "Cooked Meals",
    "Dry Rations",
    "Bakery",
    "Fruits & Vegetables",
    "Dairy & Beverages",
    "Packaged Food",
]
DONATION_STATUSES = ["Available", "Accepted", "Picked Up", "Delivered", "Completed"]
REQUEST_STATUSES = ["Pending", "Matched", "In Transit", "Delivered", "Completed"]
URGENCY_LEVELS = ["Normal", "High", "Critical"]
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------------
# Security Helpers: CSRF & Role-Based Session Authentication
# ---------------------------------------------------------------------------

def generate_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


@app.before_request
def csrf_protect():
    if request.method == "POST":
        session_token = session.get("csrf_token")
        form_token = request.form.get("csrf_token")
        if (
            not session_token
            or not form_token
            or not hmac.compare_digest(session_token, form_token)
        ):
            abort(403, description="Invalid or missing CSRF security token.")


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


@app.context_processor
def inject_template_globals():
    return {
        "csrf_token": generate_csrf_token,
        "current_user": get_current_user(),
        "food_categories": FOOD_CATEGORIES,
        "donation_statuses": DONATION_STATUSES,
        "request_statuses": REQUEST_STATUSES,
        "urgency_levels": URGENCY_LEVELS,
    }


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            session.clear()
            flash("Please log in to access your dashboard.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def role_required(required_role: str):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if user is None:
                session.clear()
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if user.role != required_role:
                flash("Access denied: you do not have permission for that section.", "danger")
                return redirect(url_for("dashboard_redirect"))
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def log_activity(user_id: int, action: str, details: str, donation_id=None, food_request_id=None):
    entry = ActivityLog(
        user_id=user_id,
        donation_id=donation_id,
        food_request_id=food_request_id,
        action=action,
        details=details[:255],
    )
    db.session.add(entry)


# ---------------------------------------------------------------------------
# Public & Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    stats = {
        "total_donations": Donation.query.count(),
        "completed_deliveries": Donation.query.filter_by(status="Completed").count(),
        "active_volunteers": User.query.filter_by(role="volunteer").count(),
        "families_supported": User.query.filter_by(role="beneficiary").count(),
    }
    recent_donations = (
        Donation.query.filter_by(status="Available")
        .order_by(Donation.created_at.desc())
        .limit(3)
        .all()
    )
    return render_template("index.html", stats=stats, recent_donations=recent_donations)


@app.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("dashboard_redirect"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        errors = []
        if len(full_name) < 2 or len(full_name) > 120:
            errors.append("Full name must be between 2 and 120 characters.")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if role not in VALID_ROLES:
            errors.append("Please select a valid role.")
        if len(phone) < 7 or len(phone) > 30:
            errors.append("Please provide a valid contact phone number.")
        if len(address) < 4 or len(address) > 200:
            errors.append("Please provide a valid address or locality.")

        if User.query.filter_by(email=email).first():
            errors.append("An account with this email already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", form_data=request.form)

        new_user = User(
            full_name=full_name,
            email=email,
            role=role,
            phone=phone,
            address=address,
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.flush()

        log_activity(
            new_user.id,
            "Account Registered",
            f"{new_user.full_name} joined KHIDMAT as {new_user.role_label}.",
        )
        db.session.commit()

        session["user_id"] = new_user.id
        session["user_role"] = new_user.role
        flash(f"Welcome to KHIDMAT, {new_user.full_name}! Your account is ready.", "success")
        return redirect(url_for("dashboard_redirect"))

    return render_template("register.html", form_data={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(url_for("dashboard_redirect"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template("login.html", email=email)

        user = User.query.filter_by(email=email).first()
        if user is None or not user.check_password(password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html", email=email)

        session["user_id"] = user.id
        session["user_role"] = user.role
        flash(f"Welcome back, {user.full_name}!", "success")
        return redirect(url_for("dashboard_redirect"))

    return render_template("login.html", email="")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard_redirect():
    user = get_current_user()
    if user.role == "donor":
        return redirect(url_for("donor_dashboard"))
    if user.role == "volunteer":
        return redirect(url_for("volunteer_dashboard"))
    return redirect(url_for("beneficiary_dashboard"))


# ---------------------------------------------------------------------------
# Donor Routes
# ---------------------------------------------------------------------------

@app.route("/donor/dashboard")
@login_required
@role_required("donor")
def donor_dashboard():
    user = get_current_user()
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    category_filter = request.args.get("category", "").strip()

    all_donor_donations = Donation.query.filter_by(donor_id=user.id).all()
    stats = {
        "total": len(all_donor_donations),
        "available": sum(1 for d in all_donor_donations if d.status == "Available"),
        "in_progress": sum(
            1 for d in all_donor_donations if d.status in {"Accepted", "Picked Up", "Delivered"}
        ),
        "completed": sum(1 for d in all_donor_donations if d.status == "Completed"),
    }

    query = Donation.query.filter_by(donor_id=user.id)
    if q:
        like_q = f"%{q}%"
        query = query.filter(
            or_(
                Donation.food_name.ilike(like_q),
                Donation.pickup_location.ilike(like_q),
                Donation.description.ilike(like_q),
            )
        )
    if status_filter in DONATION_STATUSES:
        query = query.filter_by(status=status_filter)
    if category_filter in FOOD_CATEGORIES:
        query = query.filter_by(category=category_filter)

    donations = query.order_by(Donation.created_at.desc()).all()

    donor_donation_ids = [d.id for d in all_donor_donations]
    if donor_donation_ids:
        activities = (
            ActivityLog.query.filter(
                or_(
                    ActivityLog.user_id == user.id,
                    ActivityLog.donation_id.in_(donor_donation_ids),
                )
            )
            .order_by(ActivityLog.created_at.desc())
            .limit(8)
            .all()
        )
    else:
        activities = (
            ActivityLog.query.filter_by(user_id=user.id)
            .order_by(ActivityLog.created_at.desc())
            .limit(8)
            .all()
        )

    return render_template(
        "donor_dashboard.html",
        stats=stats,
        donations=donations,
        activities=activities,
        q=q,
        status_filter=status_filter,
        category_filter=category_filter,
    )


@app.route("/donor/donations/create", methods=["POST"])
@login_required
@role_required("donor")
def create_donation():
    user = get_current_user()
    food_name = request.form.get("food_name", "").strip()
    category = request.form.get("category", "").strip()
    quantity = request.form.get("quantity", "").strip()
    description = request.form.get("description", "").strip()
    preparation_time = request.form.get("preparation_time", "").strip()
    pickup_location = request.form.get("pickup_location", "").strip()
    available_time = request.form.get("available_time", "").strip()

    errors = []
    if len(food_name) < 2 or len(food_name) > 120:
        errors.append("Food name must be between 2 and 120 characters.")
    if category not in FOOD_CATEGORIES:
        errors.append("Please choose a valid food category.")
    if not quantity or len(quantity) > 80:
        errors.append("Please specify the quantity (e.g., '20 Meal Boxes' or '10 kg').")
    if len(description) < 5:
        errors.append("Please provide a short description of the food item(s).")
    if not preparation_time or len(preparation_time) > 80:
        errors.append("Please provide the preparation time.")
    if len(pickup_location) < 4 or len(pickup_location) > 200:
        errors.append("Please enter a valid pickup location.")
    if not available_time or len(available_time) > 100:
        errors.append("Please specify when the food is available for pickup.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("donor_dashboard"))

    donation = Donation(
        donor_id=user.id,
        food_name=food_name,
        category=category,
        quantity=quantity,
        description=description,
        preparation_time=preparation_time,
        pickup_location=pickup_location,
        available_time=available_time,
        status="Available",
    )
    db.session.add(donation)
    db.session.flush()

    log_activity(
        user.id,
        "Donation Listed",
        f"Listed '{donation.food_name}' ({donation.quantity}) at {donation.pickup_location}.",
        donation_id=donation.id,
    )
    db.session.commit()

    flash("Food donation listing published! Volunteers can now accept it.", "success")
    return redirect(url_for("donor_dashboard"))


@app.route("/donor/donations/<int:donation_id>/cancel", methods=["POST"])
@login_required
@role_required("donor")
def cancel_donation(donation_id: int):
    user = get_current_user()
    donation = db.session.get(Donation, donation_id)
    if donation is None or donation.donor_id != user.id:
        flash("Donation not found or access denied.", "danger")
        return redirect(url_for("donor_dashboard"))

    if donation.status != "Available":
        flash("Only 'Available' donations not yet accepted can be removed.", "warning")
        return redirect(url_for("donor_dashboard"))

    food_title = donation.food_name
    ActivityLog.query.filter_by(donation_id=donation.id).delete()
    db.session.delete(donation)
    log_activity(user.id, "Donation Cancelled", f"Removed available listing '{food_title}'.")
    db.session.commit()

    flash(f"Donation '{food_title}' removed.", "info")
    return redirect(url_for("donor_dashboard"))


# ---------------------------------------------------------------------------
# Volunteer Routes
# ---------------------------------------------------------------------------

@app.route("/volunteer/dashboard")
@login_required
@role_required("volunteer")
def volunteer_dashboard():
    user = get_current_user()
    q = request.args.get("q", "").strip()
    category_filter = request.args.get("category", "").strip()
    task_status = request.args.get("task_status", "").strip()

    available_query = Donation.query.filter_by(status="Available")
    if q:
        like_q = f"%{q}%"
        available_query = available_query.filter(
            or_(
                Donation.food_name.ilike(like_q),
                Donation.pickup_location.ilike(like_q),
                Donation.description.ilike(like_q),
            )
        )
    if category_filter in FOOD_CATEGORIES:
        available_query = available_query.filter_by(category=category_filter)

    available_donations = available_query.order_by(Donation.created_at.desc()).all()

    all_my_tasks = Donation.query.filter_by(volunteer_id=user.id).all()
    stats = {
        "available_count": Donation.query.filter_by(status="Available").count(),
        "active_tasks": sum(1 for t in all_my_tasks if t.status in {"Accepted", "Picked Up"}),
        "delivered_awaiting": sum(1 for t in all_my_tasks if t.status == "Delivered"),
        "completed_tasks": sum(1 for t in all_my_tasks if t.status == "Completed"),
    }

    tasks_query = Donation.query.filter_by(volunteer_id=user.id)
    if task_status in {"Accepted", "Picked Up", "Delivered", "Completed"}:
        tasks_query = tasks_query.filter_by(status=task_status)
    my_tasks = tasks_query.order_by(Donation.accepted_at.desc(), Donation.created_at.desc()).all()

    pending_requests = (
        FoodRequest.query.filter_by(status="Pending")
        .order_by(FoodRequest.created_at.asc())
        .all()
    )
    beneficiaries = User.query.filter_by(role="beneficiary").order_by(User.full_name.asc()).all()

    my_task_ids = [t.id for t in all_my_tasks]
    if my_task_ids:
        activities = (
            ActivityLog.query.filter(
                or_(
                    ActivityLog.user_id == user.id,
                    ActivityLog.donation_id.in_(my_task_ids),
                )
            )
            .order_by(ActivityLog.created_at.desc())
            .limit(8)
            .all()
        )
    else:
        activities = (
            ActivityLog.query.filter_by(user_id=user.id)
            .order_by(ActivityLog.created_at.desc())
            .limit(8)
            .all()
        )

    return render_template(
        "volunteer_dashboard.html",
        stats=stats,
        available_donations=available_donations,
        my_tasks=my_tasks,
        pending_requests=pending_requests,
        beneficiaries=beneficiaries,
        activities=activities,
        q=q,
        category_filter=category_filter,
        task_status=task_status,
    )


@app.route("/volunteer/donations/<int:donation_id>/accept", methods=["POST"])
@login_required
@role_required("volunteer")
def accept_donation(donation_id: int):
    user = get_current_user()
    raw_req_id = request.form.get("food_request_id", "").strip()
    now = utcnow()

    update_values = {
        "status": "Accepted",
        "volunteer_id": user.id,
        "accepted_at": now,
    }

    linked_request = None
    if raw_req_id:
        try:
            req_id = int(raw_req_id)
        except ValueError:
            flash("Invalid food request selection.", "danger")
            return redirect(url_for("volunteer_dashboard"))

        req_updated = (
            db.session.query(FoodRequest)
            .filter(FoodRequest.id == req_id, FoodRequest.status == "Pending")
            .update({"status": "Matched", "updated_at": now}, synchronize_session=False)
        )
        if req_updated == 0:
            db.session.rollback()
            flash("The selected family request has already been matched.", "warning")
            return redirect(url_for("volunteer_dashboard"))

        linked_request = db.session.get(FoodRequest, req_id)
        update_values["food_request_id"] = linked_request.id
        update_values["beneficiary_id"] = linked_request.beneficiary_id

    # Atomic check prevents duplicate acceptance by concurrent volunteers
    updated_rows = (
        db.session.query(Donation)
        .filter(
            Donation.id == donation_id,
            Donation.status == "Available",
            Donation.volunteer_id.is_(None),
        )
        .update(update_values, synchronize_session=False)
    )

    if updated_rows == 0:
        db.session.rollback()
        flash(
            "This donation has already been accepted by another volunteer or is no longer available.",
            "warning",
        )
        return redirect(url_for("volunteer_dashboard"))

    donation = db.session.get(Donation, donation_id)
    detail_msg = f"{user.full_name} accepted pickup for '{donation.food_name}'."
    if linked_request:
        detail_msg += f" Matched with {linked_request.beneficiary.full_name}."

    log_activity(
        user.id,
        "Pickup Accepted",
        detail_msg,
        donation_id=donation.id,
        food_request_id=linked_request.id if linked_request else None,
    )
    db.session.commit()

    flash(f"Pickup task accepted for '{donation.food_name}'!", "success")
    return redirect(url_for("volunteer_dashboard"))


@app.route("/volunteer/donations/<int:donation_id>/pickup", methods=["POST"])
@login_required
@role_required("volunteer")
def pickup_donation(donation_id: int):
    user = get_current_user()
    donation = db.session.get(Donation, donation_id)

    if donation is None or donation.volunteer_id != user.id:
        flash("Task not found or not assigned to you.", "danger")
        return redirect(url_for("volunteer_dashboard"))

    if donation.status != "Accepted":
        flash("Only 'Accepted' donations can be marked as Picked Up.", "warning")
        return redirect(url_for("volunteer_dashboard"))

    now = utcnow()
    donation.status = "Picked Up"
    donation.picked_up_at = now
    if donation.food_request and donation.food_request.status in {"Pending", "Matched"}:
        donation.food_request.status = "In Transit"
        donation.food_request.updated_at = now

    log_activity(
        user.id,
        "Food Picked Up",
        f"{user.full_name} collected '{donation.food_name}' from {donation.donor.full_name}.",
        donation_id=donation.id,
        food_request_id=donation.food_request_id,
    )
    db.session.commit()

    flash(f"Marked '{donation.food_name}' as Picked Up.", "success")
    return redirect(url_for("volunteer_dashboard"))


@app.route("/volunteer/donations/<int:donation_id>/deliver", methods=["POST"])
@login_required
@role_required("volunteer")
def deliver_donation(donation_id: int):
    user = get_current_user()
    donation = db.session.get(Donation, donation_id)

    if donation is None or donation.volunteer_id != user.id:
        flash("Task not found or not assigned to you.", "danger")
        return redirect(url_for("volunteer_dashboard"))

    if donation.status != "Picked Up":
        flash("Food must be Picked Up before marking as Delivered.", "warning")
        return redirect(url_for("volunteer_dashboard"))

    now = utcnow()
    target_choice = request.form.get("recipient_choice", "").strip()

    # Link a family/request if not already matched at acceptance time
    if donation.beneficiary_id is None:
        if target_choice.startswith("req:"):
            try:
                req_id = int(target_choice.split(":", 1)[1])
            except ValueError:
                flash("Invalid request selection.", "danger")
                return redirect(url_for("volunteer_dashboard"))

            req_updated = (
                db.session.query(FoodRequest)
                .filter(FoodRequest.id == req_id, FoodRequest.status == "Pending")
                .update({"status": "Delivered", "updated_at": now}, synchronize_session=False)
            )
            if req_updated == 0:
                db.session.rollback()
                flash("Selected family request is no longer pending.", "warning")
                return redirect(url_for("volunteer_dashboard"))

            req = db.session.get(FoodRequest, req_id)
            donation.food_request_id = req.id
            donation.beneficiary_id = req.beneficiary_id

        elif target_choice.startswith("ben:"):
            try:
                ben_id = int(target_choice.split(":", 1)[1])
            except ValueError:
                flash("Invalid family selection.", "danger")
                return redirect(url_for("volunteer_dashboard"))

            beneficiary = User.query.filter_by(id=ben_id, role="beneficiary").first()
            if beneficiary is None:
                flash("Selected family account not found.", "danger")
                return redirect(url_for("volunteer_dashboard"))
            donation.beneficiary_id = beneficiary.id
        else:
            flash(
                "Please select the recipient Family or Food Request before marking Delivered.",
                "warning",
            )
            return redirect(url_for("volunteer_dashboard"))

    donation.status = "Delivered"
    donation.delivered_at = now
    if donation.food_request:
        donation.food_request.status = "Delivered"
        donation.food_request.updated_at = now

    recipient_name = donation.beneficiary.full_name if donation.beneficiary else "Beneficiary"
    log_activity(
        user.id,
        "Food Delivered",
        f"{user.full_name} delivered '{donation.food_name}' to {recipient_name}.",
        donation_id=donation.id,
        food_request_id=donation.food_request_id,
    )
    db.session.commit()

    flash(
        f"Marked '{donation.food_name}' as Delivered! Awaiting family confirmation.",
        "success",
    )
    return redirect(url_for("volunteer_dashboard"))


# ---------------------------------------------------------------------------
# Family / Beneficiary Routes
# ---------------------------------------------------------------------------

@app.route("/beneficiary/dashboard")
@login_required
@role_required("beneficiary")
def beneficiary_dashboard():
    user = get_current_user()
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    all_requests = FoodRequest.query.filter_by(beneficiary_id=user.id).all()
    all_deliveries = (
        Donation.query.filter_by(beneficiary_id=user.id)
        .order_by(Donation.created_at.desc())
        .all()
    )

    stats = {
        "total_requests": len(all_requests),
        "pending_requests": sum(1 for r in all_requests if r.status == "Pending"),
        "awaiting_confirmation": sum(1 for d in all_deliveries if d.status == "Delivered"),
        "completed_count": sum(1 for d in all_deliveries if d.status == "Completed"),
    }

    req_query = FoodRequest.query.filter_by(beneficiary_id=user.id)
    if q:
        like_q = f"%{q}%"
        req_query = req_query.filter(
            or_(
                FoodRequest.location.ilike(like_q),
                FoodRequest.notes.ilike(like_q),
                FoodRequest.urgency.ilike(like_q),
            )
        )
    if status_filter in REQUEST_STATUSES:
        req_query = req_query.filter_by(status=status_filter)

    my_requests = req_query.order_by(FoodRequest.created_at.desc()).all()

    req_ids = [r.id for r in all_requests]
    delivery_ids = [d.id for d in all_deliveries]
    filters = [ActivityLog.user_id == user.id]
    if req_ids:
        filters.append(ActivityLog.food_request_id.in_(req_ids))
    if delivery_ids:
        filters.append(ActivityLog.donation_id.in_(delivery_ids))

    activities = (
        ActivityLog.query.filter(or_(*filters))
        .order_by(ActivityLog.created_at.desc())
        .limit(8)
        .all()
    )

    return render_template(
        "beneficiary_dashboard.html",
        stats=stats,
        my_requests=my_requests,
        incoming_deliveries=all_deliveries,
        activities=activities,
        q=q,
        status_filter=status_filter,
    )


@app.route("/beneficiary/requests/create", methods=["POST"])
@login_required
@role_required("beneficiary")
def create_request():
    user = get_current_user()
    raw_qty = request.form.get("required_quantity", "").strip()
    location = request.form.get("location", "").strip()
    urgency = request.form.get("urgency", "Normal").strip()
    notes = request.form.get("notes", "").strip()

    errors = []
    try:
        required_quantity = int(raw_qty)
        if required_quantity < 1 or required_quantity > 500:
            errors.append("Required meals/servings must be between 1 and 500.")
    except ValueError:
        required_quantity = 0
        errors.append("Please enter a valid number for required food quantity.")

    if len(location) < 4 or len(location) > 200:
        errors.append("Please enter a valid delivery location.")
    if urgency not in URGENCY_LEVELS:
        errors.append("Please choose a valid urgency level.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("beneficiary_dashboard"))

    food_req = FoodRequest(
        beneficiary_id=user.id,
        required_quantity=required_quantity,
        location=location,
        urgency=urgency,
        notes=notes,
        status="Pending",
    )
    db.session.add(food_req)
    db.session.flush()

    log_activity(
        user.id,
        "Assistance Requested",
        f"{user.full_name} requested {required_quantity} meals at {location} ({urgency}).",
        food_request_id=food_req.id,
    )
    db.session.commit()

    flash("Food assistance request submitted! Volunteers can now view and fulfill it.", "success")
    return redirect(url_for("beneficiary_dashboard"))


@app.route("/beneficiary/donations/<int:donation_id>/confirm", methods=["POST"])
@login_required
@role_required("beneficiary")
def confirm_receipt(donation_id: int):
    user = get_current_user()
    donation = db.session.get(Donation, donation_id)

    if donation is None or donation.beneficiary_id != user.id:
        flash("Delivery record not found or access denied.", "danger")
        return redirect(url_for("beneficiary_dashboard"))

    if donation.status != "Delivered":
        flash("This donation is not awaiting confirmation.", "warning")
        return redirect(url_for("beneficiary_dashboard"))

    now = utcnow()
    donation.status = "Completed"
    donation.completed_at = now

    if donation.food_request:
        donation.food_request.status = "Completed"
        donation.food_request.updated_at = now

    log_activity(
        user.id,
        "Receipt Confirmed",
        f"{user.full_name} confirmed receipt of '{donation.food_name}'. Donation Completed!",
        donation_id=donation.id,
        food_request_id=donation.food_request_id,
    )
    db.session.commit()

    flash("Thank you! Receipt confirmed and donation marked Completed.", "success")
    return redirect(url_for("beneficiary_dashboard"))


# ---------------------------------------------------------------------------
# App Initialization
# ---------------------------------------------------------------------------

with app.app_context():
    db.create_all()
    seed_database()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
