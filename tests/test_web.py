import csv
import io

import pytest
from fastapi.testclient import TestClient

from closematch.ocr import tesseract_available
from closematch.web import create_app

pytestmark = pytest.mark.skipif(not tesseract_available(), reason="needs tesseract")


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "t.db"), data_dir=str(tmp_path))
    c = TestClient(app)
    assert c.post("/demo", follow_redirects=False).status_code == 303
    return c, app.state.store


def _id_for(store, label):
    return next(r["invoice_id"] for r in store.invoices() if r["label"] == label)


def test_demo_day_end_to_end(client):
    c, store = client
    page = c.get("/").text
    assert "INV-2042" in page and "INV-2043" in page
    i42 = _id_for(store, "INV-2042")
    assert "Proposed: amount + reference" in c.get(f"/invoice/{i42}").text
    # Confirm is refused until fields are verified
    r = c.post(f"/invoice/{i42}/confirm", data={"payment_ids": "UPI-88101"})
    assert "verify" in r.text.lower()
    c.post(f"/invoice/{i42}/fields", data={"amount": "2450.00", "inv_date": "2026-11-18", "reference": "INV-2042"})
    c.post(f"/invoice/{i42}/confirm", data={"payment_ids": "UPI-88101"})
    assert store.invoice(i42)["status"] == "confirmed"
    # The twin ₹2,450 invoice must now have no candidate at all
    i41 = _id_for(store, "INV-2041")
    assert "No match found" in c.get(f"/invoice/{i41}").text
    # Split payment
    i43 = _id_for(store, "INV-2043")
    c.post(f"/invoice/{i43}/fields", data={"amount": "12600", "inv_date": "2026-11-18", "reference": "INV-2043"})
    c.post(f"/invoice/{i43}/confirm", data={"payment_ids": "UPI-88102,NEFT-4410"})
    assert store.invoice(i43)["status"] == "confirmed"
    c.post(f"/invoice/{i41}/unmatched")
    rows = list(csv.reader(io.StringIO(c.get("/export.csv").text)))
    assert {r[1] for r in rows[1:]} == {"INV-2042", "INV-2043", "INV-2041"}


def test_blurry_invoice_needs_correction(client):
    c, store = client
    blurry = next(r for r in store.invoices() if r["amount_paise"] is None)
    assert blurry["label"].startswith("IMG_")  # OCR could not read the invoice number either
    page = c.get(f"/invoice/{blurry['invoice_id']}").text
    assert "Fix invoice fields first" in page or "No candidate" in page
    c.post(f"/invoice/{blurry['invoice_id']}/fields", data={"amount": "3890", "inv_date": "2026-11-19", "reference": "INV-2044"})
    assert "UPI-88107" in c.get(f"/invoice/{blurry['invoice_id']}").text


def test_bad_uploads_fail_cleanly(client):
    c, _ = client
    r = c.post("/payments", files={"file": ("p.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert r.status_code == 200 and "missing required column" in r.text
    r = c.post("/invoices", files=[("files", ("x.png", b"not an image", "image/png"))])
    assert "not a readable PNG or JPEG" in r.text
    r = c.post("/invoice/I-0001/fields", data={"amount": "-5"})
    assert "Amount" in r.text
    assert c.get("/invoice/NOPE").status_code == 404


def test_payments_cannot_be_replaced_mid_close(client):
    c, store = client
    i42 = _id_for(store, "INV-2042")
    c.post(f"/invoice/{i42}/fields", data={"amount": "2450", "inv_date": "2026-11-18", "reference": "INV-2042"})
    c.post(f"/invoice/{i42}/confirm", data={"payment_ids": "UPI-88101"})
    r = c.post("/payments", files={"file": ("p.csv", b"payment_id,date,amount,reference,payer\nX,2026-11-18,1,r,p\n", "text/csv")})
    assert "already have confirmed matches" in r.text


def test_security_headers_and_escaping(client):
    c, store = client
    r = c.get("/")
    assert r.headers["x-frame-options"] == "DENY"
    assert "=HYPERLINK" in r.text and "<script" not in r.text.lower()
