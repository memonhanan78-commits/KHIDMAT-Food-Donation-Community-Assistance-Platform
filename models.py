from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def utcnow():
    """Return timezone-naive UTC datetime for clean SQLite compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # donor | volunteer | beneficiary
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    donated_items = db.relationship(
        "Donation",
        foreign_keys="Donation.donor_id",
        back_populates="donor",
        lazy=True,
    )
    volunteer_tasks = db.relationship(
        "Donation",
        foreign_keys="Donation.volunteer_id",
        back_populates="volunteer",
        lazy=True,
    )
    received_donations = db.relationship(
        "Donation",
        foreign_keys="Donation.beneficiary_id",
        back_populates="beneficiary",
        lazy=True,
    )
    food_requests = db.relationship(
        "FoodRequest",
        back_populates="beneficiary",
        lazy=True,
    )
    activities = db.relationship(
        "ActivityLog",
        back_populates="user",
        lazy=True,
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def role_label(self) -> str:
        labels = {
            "donor": "Food Donor",
            "volunteer": "Volunteer",
            "beneficiary": "Family / Beneficiary",
        }
        return labels.get(self.role, self.role.title())


class FoodRequest(db.Model):
    __tablename__ = "food_requests"

    id = db.Column(db.Integer, primary_key=True)
    beneficiary_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    required_quantity = db.Column(db.Integer, nullable=False)  # Number of meals/servings
    location = db.Column(db.String(200), nullable=False)
    urgency = db.Column(db.String(20), nullable=False, default="Normal")  # Normal | High | Critical
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(
        db.String(30), nullable=False, default="Pending"
    )  # Pending | Matched | In Transit | Delivered | Completed
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    beneficiary = db.relationship("User", back_populates="food_requests")
    linked_donation = db.relationship(
        "Donation",
        back_populates="food_request",
        uselist=False,
    )


class Donation(db.Model):
    __tablename__ = "donations"

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    beneficiary_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    food_request_id = db.Column(db.Integer, db.ForeignKey("food_requests.id"), nullable=True)

    food_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    quantity = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text, nullable=False)
    preparation_time = db.Column(db.String(80), nullable=False)
    pickup_location = db.Column(db.String(200), nullable=False)
    available_time = db.Column(db.String(100), nullable=False)

    status = db.Column(
        db.String(30), nullable=False, default="Available"
    )  # Available | Accepted | Picked Up | Delivered | Completed

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    accepted_at = db.Column(db.DateTime, nullable=True)
    picked_up_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    donor = db.relationship(
        "User", foreign_keys=[donor_id], back_populates="donated_items"
    )
    volunteer = db.relationship(
        "User", foreign_keys=[volunteer_id], back_populates="volunteer_tasks"
    )
    beneficiary = db.relationship(
        "User", foreign_keys=[beneficiary_id], back_populates="received_donations"
    )
    food_request = db.relationship("FoodRequest", back_populates="linked_donation")


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    donation_id = db.Column(db.Integer, db.ForeignKey("donations.id"), nullable=True)
    food_request_id = db.Column(db.Integer, db.ForeignKey("food_requests.id"), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="activities")
