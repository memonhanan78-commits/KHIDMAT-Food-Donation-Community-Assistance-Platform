# KHIDMAT: Food Donation & Community Assistance Platform

A student demo. It has no official partnership with any NGO.

## Install and run (Python 3.9+)
    python -m venv venv
    venv\Scripts\activate          # Windows
    source venv/bin/activate       # macOS / Linux
    pip install -r requirements.txt
    python app.py                  # open http://127.0.0.1:5000

Internet access is needed for Bootstrap (loaded from a CDN).

## Demo accounts (password: demo1234)
donor@demo.com, volunteer@demo.com, family@demo.com

## Try the workflow
1. Donor: list food.
2. Family: submit a request.
3. Volunteer: choose that request, accept, pass inspection, mark delivered.
4. Family: confirm food received.

Use separate private windows or browsers to stay logged in as several roles.

## Test
    python -m unittest -v

## Database (khidmat.db, created on first run; delete it to reset)
- users: id, name, email, password_hash, role
- requests: family_id, details, household, area, address, status
- donations: donor_id, food, quantity, category, pickup, available_until,
  status, inspection, volunteer_id, request_id

Donation: Available > Assigned > Collected > Delivered > Confirmed (or Rejected)
Request:  Pending > Matched > Delivered > Received

## Before real-world use
Run on a production server with HTTPS and a fixed SECRET_KEY environment variable,
and add volunteer/family verification, login rate limits and proper food safety rules.
