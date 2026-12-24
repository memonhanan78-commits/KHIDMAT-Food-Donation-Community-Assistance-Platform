# KHIDMAT – Food Donation & Community Assistance Platform

KHIDMAT is a Python Flask and SQLite humanitarian web application that connects **Food Donors**, **Volunteers**, and **Families / Beneficiaries** to coordinate surplus food donations, pickups, and verified deliveries.

## Tech Stack
- **Backend:** Python 3, Flask, Flask-SQLAlchemy, Flask Sessions, Werkzeug Security
- **Database:** SQLite (`khidmat.db`)
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons

## Key Features
- **Role-Based Dashboards:** Dedicated portals for Donors, Volunteers, and Families/Beneficiaries with statistics cards, navigation sidebar, search/filters, recent activity timelines, and action controls.
- **Exclusive Pickup Locking:** Atomic SQLAlchemy update prevents multiple volunteers from accepting the same donation simultaneously.
- **End-to-End Lifecycle:** `Available` → `Accepted` → `Picked Up` → `Delivered` → `Completed` (confirmed by the recipient family).
- **Security:** Salted password hashing (`werkzeug.security`), CSRF token validation on all POST forms, strict input validation, and role-protected routes.

## Setup & How to Run

1. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the Flask application:**
   ```bash
   python app.py
   ```

4. **Open in your browser:**
   Visit `http://127.0.0.1:5000`

The SQLite database (`khidmat.db`) is created and seeded automatically on first launch.

## Demo Accounts (Password: `password123`)
- **Food Donor:** `donor@khidmat.org`
- **Volunteer:** `volunteer@khidmat.org`
- **Family / Beneficiary:** `family@khidmat.org`
