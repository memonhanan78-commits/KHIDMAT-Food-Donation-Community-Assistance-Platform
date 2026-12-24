"""End-to-end test: python -m unittest -v"""
import os, tempfile, unittest
from datetime import datetime, timedelta
from app import app, db, init_db, add_user, FMT

class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        app.config.update(TESTING=True, DATABASE=os.path.join(self.folder.name, "test.db"))
        with app.app_context():
            init_db()

    def tearDown(self):
        self.folder.cleanup()

    def post(self, client, url, **data):
        client.get("/login")  # makes sure a CSRF token exists
        with client.session_transaction() as s:
            data["csrf"] = s["csrf"]
        return client.post(url, data=data, follow_redirects=True)

    def user(self, role):
        """Register through the real form, then log in."""
        client, email = app.test_client(), f"new-{role}@test.com"
        self.post(client, "/register", name=role, email=email, password="password123", role=role)
        page = self.post(client, "/login", email=email, password="password123")
        self.assertIn(f"{role.title() if role != 'donor' else 'Donor'} dashboard".encode(), page.data)
        return client

    def one(self, sql):
        with app.app_context():
            return db().execute(sql).fetchone()[0]

    def test_donor_to_family(self):
        donor, vol, family = map(self.user, ("donor", "volunteer", "family"))
        until = (datetime.now() + timedelta(hours=5)).strftime(FMT)
        self.post(donor, "/donor", food="Daal", quantity="10", category="Cooked meal",
                  pickup="Test Road", available_until=until)
        self.post(family, "/family", details="Lunch", household="4", area="A", address="Secret 1")
        d, r = self.one("SELECT max(id) FROM donations"), self.one("SELECT max(id) FROM requests")
        self.post(vol, f"/accept/{d}", request_id=r)

        # A second volunteer cannot take the same donation
        other = app.test_client()
        self.post(other, "/login", email="volunteer@demo.com", password="demo1234")
        page = self.post(other, f"/accept/{d}", request_id=1)
        self.assertIn(b"no longer available", page.data)
        self.assertEqual(self.one("SELECT status FROM requests WHERE id=1"), "Pending")
        self.post(other, f"/task/{d}/collect", checked="on")  # not their task
        self.assertEqual(self.one(f"SELECT status FROM donations WHERE id={d}"), "Assigned")

        self.post(vol, f"/task/{d}/deliver")  # cannot skip collection
        self.post(vol, f"/task/{d}/collect", checked="on")
        self.post(vol, f"/task/{d}/deliver")
        self.post(family, f"/confirm/{r}")
        self.assertEqual(self.one(f"SELECT status FROM donations WHERE id={d}"), "Confirmed")
        self.assertEqual(self.one(f"SELECT status FROM requests WHERE id={r}"), "Received")
        self.assertIn(b"Confirmed", donor.get("/donor").data)

        self.assertEqual(donor.get("/volunteer").status_code, 403)
        self.assertNotIn("password123", self.one("SELECT password_hash FROM users ORDER BY id DESC"))

    def test_failed_inspection_releases_request(self):
        vol = self.user("volunteer")
        self.post(vol, "/accept/1", request_id=1)
        self.post(vol, "/task/1/reject")
        self.assertEqual(self.one("SELECT status FROM donations WHERE id=1"), "Rejected")
        self.assertEqual(self.one("SELECT status FROM requests WHERE id=1"), "Pending")

if __name__ == "__main__":
    unittest.main()
