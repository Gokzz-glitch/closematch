"""Single-screen daily close: upload, verify OCR fields, review evidence, decide, export."""

from __future__ import annotations

import json
import os
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from . import __version__
from .export import export_reviewed
from .fixtures import demo_day
from .matcher import match_invoices
from .money import MoneyError, format_inr, parse_paise
from .ocr import OCRUnavailable, extract_fields, lines_from_text, ocr_image, tesseract_available, validate_image
from .payments_csv import PaymentCSVError, parse_payments
from .store import DecisionError, Store

LABELS = {
    "strong": ("Proposed: amount + reference", "ok"),
    "weak": ("Proposed: amount only, check", "warn"),
    "ambiguous": ("Needs your choice", "warn"),
    "none": ("No match found", "muted"),
    "blocked": ("Fix invoice fields first", "bad"),
}
MAX_INVOICES_PER_UPLOAD = 50


def create_app(db_path: str | None = None, data_dir: str | None = None) -> FastAPI:
    data = Path(data_dir or os.environ.get("CLOSEMATCH_DATA", "data"))
    uploads = data / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    store = Store(db_path or os.environ.get("CLOSEMATCH_DB", str(data / "closematch.db")))
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
    templates.env.filters["inr"] = lambda p: format_inr(p) if p else "—"
    app = FastAPI(title="CloseMatch", version=__version__, docs_url=None, redoc_url=None)
    app.state.store = store

    def back(url: str, msg: str = "", err: bool = False) -> RedirectResponse:
        q = urlencode({"msg": msg, **({"err": "1"} if err else {})}) if msg else ""
        return RedirectResponse(url + (f"?{q}" if q else ""), status_code=303)

    def results():
        alloc = store.allocations()
        excluded = {r["invoice_id"]: store.rejected(r["invoice_id"]) for r in store.invoices()}
        res = match_invoices(store.invoice_inputs(), store.payments(), set(alloc), excluded)
        labels = {r["invoice_id"]: r["label"] for r in store.invoices()}
        for mr in res.values():  # show invoice labels the operator recognises, not internal ids
            for c in mr.candidates:
                c.warnings = [w if not w.startswith("payment also fits invoice(s) ") else
                              "payment also fits " + ", ".join(labels.get(i, i) for i in w.split(") ", 1)[1].split(", "))
                              for w in c.warnings]
        return res

    def next_id() -> str:
        n = len(store.invoices()) + 1
        while True:
            iid = f"I-{n:04d}"
            try:
                store.invoice(iid)
                n += 1
            except KeyError:
                return iid

    def ingest_invoice(raw: bytes, filename: str, text: str | None = None):
        if text is not None:
            lines, img_path = lines_from_text(text), None
        else:
            fmt = validate_image(raw)
            img_path = uploads / f"{uuid.uuid4().hex}.{'png' if fmt == 'PNG' else 'jpg'}"
            img_path.write_bytes(raw)
            try:
                lines = ocr_image(str(img_path))
            except OCRUnavailable:
                lines = []
        fields = extract_fields(lines)
        label = fields.reference or Path(filename or "invoice").stem[:40]
        store.add_invoice(next_id(), label, str(img_path) if img_path else None,
                          "\n".join(l.text for l in lines), fields.readings, fields.amount_paise, fields.date,
                          fields.reference)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp: Response = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'"
        return resp

    @app.get("/health", response_class=PlainTextResponse)
    def health():
        return "ok"

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, msg: str = "", err: str = ""):
        res = results()
        alloc = store.allocations()
        pays = store.payments()
        rows = []
        for r in store.invoices():
            mr = res.get(r["invoice_id"])
            rows.append({"r": r, "mr": mr, "label": LABELS.get(mr.label) if mr else None})
        unallocated = [p for p in pays if p.payment_id not in alloc]
        return templates.TemplateResponse(request, "index.html", {
            "rows": rows, "counters": store.counters(), "payments": pays, "unallocated": unallocated,
            "msg": msg, "err": err, "ocr_ok": tesseract_available(), "version": __version__})

    @app.post("/demo")
    def load_demo():
        store.reset()
        for f in uploads.glob("*"):
            f.unlink()
        demo_dir = data / "demo"
        paths, csv_text = demo_day(demo_dir)
        store.replace_payments(parse_payments(csv_text))
        for p in paths:
            ingest_invoice(p.read_bytes(), p.name)
        return back("/", "Demo day loaded: 5 synthetic invoices, 6 synthetic payments. DEMO DATA ONLY.")

    @app.post("/reset")
    def reset():
        store.reset()
        return back("/", "Day cleared.")

    @app.post("/payments")
    async def upload_payments(file: UploadFile = File(...)):
        raw = await file.read()
        try:
            pays = parse_payments(raw)
            store.replace_payments(pays)
        except PaymentCSVError as exc:
            return back("/", "Payments not imported: " + "; ".join(exc.errors[:3]), err=True)
        except DecisionError as exc:
            return back("/", str(exc), err=True)
        return back("/", f"Imported {len(pays)} payments.")

    @app.post("/invoices")
    async def upload_invoices(files: list[UploadFile] = File(...)):
        if len(files) > MAX_INVOICES_PER_UPLOAD:
            return back("/", f"Upload at most {MAX_INVOICES_PER_UPLOAD} invoices at a time.", err=True)
        ok, bad = 0, []
        for f in files:
            raw = await f.read()
            try:
                ingest_invoice(raw, f.filename or "invoice")
                ok += 1
            except ValueError as exc:
                bad.append(f"{(f.filename or 'file')[:40]}: {exc}")
        msg = f"Added {ok} invoice(s)." + (" Rejected: " + "; ".join(bad) if bad else "")
        return back("/", msg, err=bool(bad))

    @app.get("/invoice/{invoice_id}", response_class=HTMLResponse)
    def invoice_page(request: Request, invoice_id: str, msg: str = "", err: str = ""):
        try:
            r = store.invoice(invoice_id)
        except KeyError:
            return HTMLResponse("Invoice not found", status_code=404)
        mr = results().get(invoice_id)
        pays = {p.payment_id: p for p in store.payments()}
        alloc = store.allocations()
        confirmed = [pays[p] for p, i in alloc.items() if i == invoice_id and p in pays]
        return templates.TemplateResponse(request, "invoice.html", {
            "r": r, "readings": json.loads(r["readings"]), "mr": mr, "label": LABELS.get(mr.label) if mr else None,
            "pays": pays, "confirmed": confirmed, "events": store.events(invoice_id), "msg": msg, "err": err,
            "amount_rupees": f"{r['amount_paise'] // 100}.{r['amount_paise'] % 100:02d}" if r["amount_paise"] else ""})

    @app.get("/invoice/{invoice_id}/image")
    def invoice_image(invoice_id: str):
        try:
            r = store.invoice(invoice_id)
        except KeyError:
            return PlainTextResponse("not found", status_code=404)
        p = Path(r["image_path"] or "")
        if not r["image_path"] or not p.is_file() or uploads.resolve() not in p.resolve().parents:
            return PlainTextResponse("no image", status_code=404)
        return FileResponse(p)

    @app.post("/invoice/{invoice_id}/fields")
    def save_fields(invoice_id: str, amount: str = Form(""), inv_date: str = Form(""), reference: str = Form("")):
        url = f"/invoice/{invoice_id}"
        try:
            paise = parse_paise(amount)
            d = date.fromisoformat(inv_date) if inv_date.strip() else None
            store.update_fields(invoice_id, paise, d, reference.strip()[:64] or None)
        except MoneyError as exc:
            return back(url, f"Amount: {exc}", err=True)
        except ValueError:
            return back(url, "Date must be YYYY-MM-DD", err=True)
        except (DecisionError, KeyError) as exc:
            return back(url, str(exc), err=True)
        return back(url, "Fields verified. Matches recalculated.")

    @app.post("/invoice/{invoice_id}/confirm")
    def confirm(invoice_id: str, payment_ids: str = Form(...)):
        url = f"/invoice/{invoice_id}"
        ids = tuple(p for p in payment_ids.split(",") if p)
        mr = results().get(invoice_id)
        cand = next((c for c in (mr.candidates if mr else []) if sorted(c.payment_ids) == sorted(ids)), None)
        if cand is None:
            return back(url, "That combination is no longer a candidate; reload and choose again.", err=True)
        try:
            store.confirm(invoice_id, ids, cand.evidence + cand.warnings)
        except (DecisionError, KeyError) as exc:
            return back(url, str(exc), err=True)
        return back("/", f"Confirmed {invoice_id} ↔ {' + '.join(ids)}.")

    @app.post("/invoice/{invoice_id}/reject")
    def reject(invoice_id: str, payment_ids: str = Form(...)):
        try:
            store.reject(invoice_id, tuple(p for p in payment_ids.split(",") if p))
        except (DecisionError, KeyError) as exc:
            return back(f"/invoice/{invoice_id}", str(exc), err=True)
        return back(f"/invoice/{invoice_id}", "Candidate rejected; it will not be proposed again for this invoice.")

    @app.post("/invoice/{invoice_id}/unmatched")
    def unmatched(invoice_id: str, note: str = Form("")):
        try:
            store.leave_unmatched(invoice_id, note[:200])
        except (DecisionError, KeyError) as exc:
            return back(f"/invoice/{invoice_id}", str(exc), err=True)
        return back("/", f"{invoice_id} left unmatched (reviewed).")

    @app.post("/invoice/{invoice_id}/reopen")
    def reopen(invoice_id: str):
        try:
            store.reopen(invoice_id)
        except KeyError:
            return back("/", "Invoice not found", err=True)
        return back(f"/invoice/{invoice_id}", "Reopened; any confirmed payments are free again.")

    @app.get("/export.csv")
    def export():
        return Response(export_reviewed(store), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=closematch-reviewed.csv"})

    @app.get("/evidence", response_class=HTMLResponse)
    def evidence(request: Request):
        p = Path(__file__).resolve().parent.parent / "docs" / "EVIDENCE.md"
        text = p.read_text() if p.is_file() else "No evaluation receipt yet. Run: python -m closematch eval"
        return templates.TemplateResponse(request, "evidence.html", {"text": text})

    return app
