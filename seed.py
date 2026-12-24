from datetime import timedelta
from models import db, User, Donation, FoodRequest, ActivityLog, utcnow


def seed_database():
    """Populate initial demo accounts and realistic workflow data if DB is empty."""
    if User.query.first() is not None:
        return

    now = utcnow()

    # Demo Users
    donor1 = User(
        full_name="Al-Noor Community Kitchen",
        email="donor@khidmat.org",
        role="donor",
        phone="+92 300 4123456",
        address="Main Boulevard, Gulberg III, Lahore",
    )
    donor1.set_password("password123")

    donor2 = User(
        full_name="Crescent Fresh Bakery",
        email="bakery@khidmat.org",
        role="donor",
        phone="+92 321 5550198",
        address="Commercial Area, DHA Phase 5, Lahore",
    )
    donor2.set_password("password123")

    vol1 = User(
        full_name="Hamza Tariq",
        email="volunteer@khidmat.org",
        role="volunteer",
        phone="+92 333 9876543",
        address="Block K, Model Town, Lahore",
    )
    vol1.set_password("password123")

    vol2 = User(
        full_name="Ayesha Khan",
        email="ayesha@khidmat.org",
        role="volunteer",
        phone="+92 345 7711223",
        address="Block G1, Johar Town, Lahore",
    )
    vol2.set_password("password123")

    fam1 = User(
        full_name="Bilal Ahmed Family",
        email="family@khidmat.org",
        role="beneficiary",
        phone="+92 312 6644332",
        address="Sector B-II, Township, Lahore",
    )
    fam1.set_password("password123")

    fam2 = User(
        full_name="Fatima Bibi Household",
        email="fatima@khidmat.org",
        role="beneficiary",
        phone="+92 301 8899001",
        address="Street 4, Ichhra, Lahore",
    )
    fam2.set_password("password123")

    db.session.add_all([donor1, donor2, vol1, vol2, fam1, fam2])
    db.session.flush()

    # Demo Food Requests
    req_pending_1 = FoodRequest(
        beneficiary_id=fam1.id,
        required_quantity=6,
        location="Sector B-II, Township, Lahore",
        urgency="High",
        notes="Family of 6 including 2 elderly parents. Hot cooked meals preferred.",
        status="Pending",
        created_at=now - timedelta(hours=3),
    )
    req_pending_2 = FoodRequest(
        beneficiary_id=fam2.id,
        required_quantity=4,
        location="Street 4, Ichhra, Lahore",
        urgency="Critical",
        notes="Need dinner packs or dry rations for 4 children.",
        status="Pending",
        created_at=now - timedelta(hours=2),
    )
    req_delivered = FoodRequest(
        beneficiary_id=fam1.id,
        required_quantity=5,
        location="Sector B-II, Township, Lahore",
        urgency="Normal",
        notes="Lunch meal boxes requested for today.",
        status="Delivered",
        created_at=now - timedelta(hours=8),
    )
    req_completed = FoodRequest(
        beneficiary_id=fam2.id,
        required_quantity=8,
        location="Street 4, Ichhra, Lahore",
        urgency="Normal",
        notes="Weekly dry grocery staples and bread.",
        status="Completed",
        created_at=now - timedelta(days=1, hours=4),
    )

    db.session.add_all([req_pending_1, req_pending_2, req_delivered, req_completed])
    db.session.flush()

    # Demo Donations across full lifecycle
    d_available_1 = Donation(
        donor_id=donor1.id,
        food_name="Chicken Biryani Meal Boxes",
        category="Cooked Meals",
        quantity="25 Meal Boxes",
        description="Freshly cooked hygienic chicken biryani packed in sealed containers with raita.",
        preparation_time="Today, 12:30 PM",
        pickup_location="Main Boulevard, Gulberg III, Lahore",
        available_time="Until 8:00 PM Today",
        status="Available",
        created_at=now - timedelta(hours=1),
    )
    d_available_2 = Donation(
        donor_id=donor2.id,
        food_name="Whole Wheat Bread & Buns",
        category="Bakery",
        quantity="40 Packs",
        description="Surplus fresh bakery loaves, naan packs, and plain buns from morning batch.",
        preparation_time="Today, 9:00 AM",
        pickup_location="Commercial Area, DHA Phase 5, Lahore",
        available_time="1:00 PM - 9:00 PM",
        status="Available",
        created_at=now - timedelta(minutes=40),
    )
    d_accepted = Donation(
        donor_id=donor1.id,
        food_name="Daal Chawal & Salad Packs",
        category="Cooked Meals",
        quantity="15 Servings",
        description="Nutritious lentil and steamed rice bowls ready for volunteer pickup.",
        preparation_time="Today, 1:00 PM",
        pickup_location="Main Boulevard, Gulberg III, Lahore",
        available_time="Until 7:00 PM Today",
        status="Accepted",
        volunteer_id=vol1.id,
        accepted_at=now - timedelta(minutes=25),
        created_at=now - timedelta(hours=2),
    )
    d_delivered = Donation(
        donor_id=donor1.id,
        food_name="Vegetable Pulao Family Pack",
        category="Cooked Meals",
        quantity="10 Servings",
        description="Warm vegetable pulao packed neatly for family distribution.",
        preparation_time="Today, 10:30 AM",
        pickup_location="Main Boulevard, Gulberg III, Lahore",
        available_time="Until 4:00 PM Today",
        status="Delivered",
        volunteer_id=vol1.id,
        beneficiary_id=fam1.id,
        food_request_id=req_delivered.id,
        created_at=now - timedelta(hours=6),
        accepted_at=now - timedelta(hours=5),
        picked_up_at=now - timedelta(hours=4),
        delivered_at=now - timedelta(hours=2),
    )
    d_completed = Donation(
        donor_id=donor2.id,
        food_name="Dry Ration & Flour Bundle",
        category="Dry Rations",
        quantity="20 kg Assorted",
        description="10 kg wheat flour, 5 kg rice, lentils, and cooking oil pouches.",
        preparation_time="Yesterday, 11:00 AM",
        pickup_location="Commercial Area, DHA Phase 5, Lahore",
        available_time="10:00 AM - 6:00 PM",
        status="Completed",
        volunteer_id=vol2.id,
        beneficiary_id=fam2.id,
        food_request_id=req_completed.id,
        created_at=now - timedelta(days=1, hours=3),
        accepted_at=now - timedelta(days=1, hours=2),
        picked_up_at=now - timedelta(days=1, hours=1),
        delivered_at=now - timedelta(hours=23),
        completed_at=now - timedelta(hours=22),
    )

    db.session.add_all([d_available_1, d_available_2, d_accepted, d_delivered, d_completed])
    db.session.flush()

    # Activity Logs
    logs = [
        ActivityLog(
            user_id=donor1.id,
            donation_id=d_available_1.id,
            action="Donation Listed",
            details="Listed 'Chicken Biryani Meal Boxes' (25 Meal Boxes) for pickup.",
            created_at=now - timedelta(hours=1),
        ),
        ActivityLog(
            user_id=donor2.id,
            donation_id=d_available_2.id,
            action="Donation Listed",
            details="Listed 'Whole Wheat Bread & Buns' (40 Packs) for pickup.",
            created_at=now - timedelta(minutes=40),
        ),
        ActivityLog(
            user_id=vol1.id,
            donation_id=d_accepted.id,
            action="Pickup Accepted",
            details="Hamza Tariq accepted pickup for 'Daal Chawal & Salad Packs'.",
            created_at=now - timedelta(minutes=25),
        ),
        ActivityLog(
            user_id=vol1.id,
            donation_id=d_delivered.id,
            food_request_id=req_delivered.id,
            action="Food Delivered",
            details="Delivered 'Vegetable Pulao Family Pack' to Bilal Ahmed Family.",
            created_at=now - timedelta(hours=2),
        ),
        ActivityLog(
            user_id=fam1.id,
            food_request_id=req_pending_1.id,
            action="Assistance Requested",
            details="Bilal Ahmed Family requested 6 meals (High urgency).",
            created_at=now - timedelta(hours=3),
        ),
        ActivityLog(
            user_id=fam2.id,
            donation_id=d_completed.id,
            food_request_id=req_completed.id,
            action="Receipt Confirmed",
            details="Fatima Bibi Household confirmed receipt of 'Dry Ration & Flour Bundle'.",
            created_at=now - timedelta(hours=22),
        ),
    ]
    db.session.add_all(logs)
    db.session.commit()
