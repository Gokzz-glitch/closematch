"""SQLite persistence with an append-only decision log.

Invariants enforced by the database, not just the UI:
  - allocations.payment_id is a PRIMARY KEY: a payment can be confirmed only once;
  - confirmation re-checks that parts sum to the verified invoice amount exactly.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, timezone
from pathlib import Path

from .matcher import InvoiceInput, normalize_ref
from .models import FieldReading, Payment

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS invoices (
  invoice_id   TEXT PRIMARY KEY,
  label        TEXT NOT NULL,
  image_path   TEXT,
  ocr_text     TEXT NOT NULL DEFAULT '',
  readings     TEXT NOT NULL DEFAULT '{}',
  amount_paise INTEGER CHECK (amount_paise IS NULL OR amount_paise > 0),
  inv_date     TEXT,
  reference    TEXT,
  verified     INTEGER NOT NULL DEFAULT 0,
  status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','confirmed','unmatched')),
  created_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
  payment_id   TEXT PRIMARY KEY,
  pay_date     TEXT NOT NULL,
  amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
  reference    TEXT NOT NULL,
  payer        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS allocations (
  payment_id   TEXT PRIMARY KEY REFERENCES payments(payment_id),
  invoice_id   TEXT NOT NULL REFERENCES invoices(invoice_id)
);
CREATE TABLE IF NOT EXISTS rejections (
  invoice_id   TEXT NOT NULL REFERENCES invoices(invoice_id),
  payment_ids  TEXT NOT NULL,
  PRIMARY KEY (invoice_id, payment_ids)
);
CREATE TABLE IF NOT EXISTS events (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  ts           TEXT NOT NULL,
  invoice_id   TEXT,
  action       TEXT NOT NULL,
  payment_ids  TEXT NOT NULL DEFAULT '',
  detail       TEXT NOT NULL DEFAULT '{}'
);
"""


class DecisionError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # --- helpers ---------------------------------------------------------
    def _log(self, action: str, invoice_id: str | None = None, payment_ids: tuple[str, ...] = (), **detail):
        self.db.execute(
            "INSERT INTO events (ts, invoice_id, action, payment_ids, detail) VALUES (?,?,?,?,?)",
            (_now(), invoice_id, action, ",".join(payment_ids), json.dumps(detail, default=str)),
        )

    def reset(self):
        with self._lock:
            self.db.executescript(
                "DELETE FROM allocations; DELETE FROM rejections; DELETE FROM events;"
                "DELETE FROM invoices; DELETE FROM payments;")

    # --- payments --------------------------------------------------------
    def replace_payments(self, payments: list[Payment]):
        with self._lock:
            if self.db.execute("SELECT COUNT(*) FROM allocations").fetchone()[0]:
                raise DecisionError("payments already have confirmed matches; export and start a new day first")
            self.db.execute("BEGIN")
            try:
                self.db.execute("DELETE FROM rejections")
                self.db.execute("DELETE FROM payments")
                self.db.executemany(
                    "INSERT INTO payments VALUES (?,?,?,?,?)",
                    [(p.payment_id, p.date.isoformat(), p.amount_paise, p.reference, p.payer) for p in payments],
                )
                self._log("import_payments", count=len(payments))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def payments(self) -> list[Payment]:
        rows = self.db.execute("SELECT * FROM payments ORDER BY rowid").fetchall()
        return [Payment(r["payment_id"], date.fromisoformat(r["pay_date"]), r["amount_paise"], r["reference"], r["payer"])
                for r in rows]

    def allocations(self) -> dict[str, str]:
        return {r["payment_id"]: r["invoice_id"] for r in self.db.execute("SELECT * FROM allocations")}

    # --- invoices --------------------------------------------------------
    def add_invoice(self, invoice_id: str, label: str, image_path: str | None, ocr_text: str,
                    readings: dict[str, FieldReading], amount_paise: int | None, inv_date: date | None,
                    reference: str | None):
        with self._lock:
            self.db.execute(
                "INSERT INTO invoices (invoice_id, label, image_path, ocr_text, readings, amount_paise, inv_date,"
                " reference, verified, status, created_at) VALUES (?,?,?,?,?,?,?,?,0,'open',?)",
                (invoice_id, label, image_path, ocr_text,
                 json.dumps({k: vars(v) for k, v in readings.items()}),
                 amount_paise, inv_date.isoformat() if inv_date else None, reference, _now()),
            )
            self._log("add_invoice", invoice_id, ocr=json.dumps({k: vars(v) for k, v in readings.items()}))

    def invoice(self, invoice_id: str) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
        if row is None:
            raise KeyError(invoice_id)
        return row

    def invoices(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM invoices ORDER BY created_at, invoice_id").fetchall()

    def update_fields(self, invoice_id: str, amount_paise: int, inv_date: date | None, reference: str | None):
        with self._lock:
            row = self.invoice(invoice_id)
            if row["status"] == "confirmed":
                raise DecisionError("undo the confirmation before changing fields")
            before = {"amount_paise": row["amount_paise"], "date": row["inv_date"], "reference": row["reference"]}
            after = {"amount_paise": amount_paise, "date": inv_date.isoformat() if inv_date else None,
                     "reference": reference or None}
            self.db.execute(
                "UPDATE invoices SET amount_paise=?, inv_date=?, reference=?, verified=1 WHERE invoice_id=?",
                (amount_paise, after["date"], after["reference"], invoice_id))
            changed = {k: [before[k], after[k]] for k in before if before[k] != after[k]}
            self._log("verify_fields", invoice_id, changed=changed)

    def invoice_inputs(self, only_open: bool = True) -> list[InvoiceInput]:
        out = []
        for r in self.invoices():
            if only_open and r["status"] != "open":
                continue
            readings = json.loads(r["readings"])
            amount_ok = bool(r["verified"]) or readings.get("amount", {}).get("status") == "found"
            out.append(InvoiceInput(r["invoice_id"], r["amount_paise"],
                                    date.fromisoformat(r["inv_date"]) if r["inv_date"] else None,
                                    r["reference"], amount_ok))
        return out

    def rejected(self, invoice_id: str) -> set[tuple[str, ...]]:
        return {tuple(r["payment_ids"].split(",")) for r in
                self.db.execute("SELECT payment_ids FROM rejections WHERE invoice_id=?", (invoice_id,))}

    # --- decisions -------------------------------------------------------
    def confirm(self, invoice_id: str, payment_ids: tuple[str, ...], evidence: list[str]):
        with self._lock:
            row = self.invoice(invoice_id)
            if row["status"] != "open":
                raise DecisionError(f"invoice is already {row['status']}")
            if not row["verified"]:
                raise DecisionError("verify the invoice fields against the paper invoice before confirming")
            if not payment_ids or len(payment_ids) != len(set(payment_ids)):
                raise DecisionError("choose one or more distinct payments")
            pays = {p.payment_id: p for p in self.payments()}
            missing = [pid for pid in payment_ids if pid not in pays]
            if missing:
                raise DecisionError(f"unknown payment(s): {', '.join(missing)}")
            total = sum(pays[pid].amount_paise for pid in payment_ids)
            if total != row["amount_paise"]:
                raise DecisionError("selected payments do not sum to the invoice amount exactly")
            self.db.execute("BEGIN IMMEDIATE")
            try:
                for pid in payment_ids:
                    self.db.execute("INSERT INTO allocations VALUES (?,?)", (pid, invoice_id))
                self.db.execute("UPDATE invoices SET status='confirmed' WHERE invoice_id=?", (invoice_id,))
                self._log("confirm", invoice_id, payment_ids, evidence=evidence)
                self.db.execute("COMMIT")
            except sqlite3.IntegrityError:
                self.db.execute("ROLLBACK")
                raise DecisionError("a selected payment is already confirmed for another invoice") from None
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def reject(self, invoice_id: str, payment_ids: tuple[str, ...]):
        with self._lock:
            if self.invoice(invoice_id)["status"] != "open":
                raise DecisionError("only open invoices can reject a candidate")
            self.db.execute("INSERT OR IGNORE INTO rejections VALUES (?,?)", (invoice_id, ",".join(payment_ids)))
            self._log("reject", invoice_id, payment_ids)

    def leave_unmatched(self, invoice_id: str, note: str = ""):
        with self._lock:
            if self.invoice(invoice_id)["status"] != "open":
                raise DecisionError("only open invoices can be left unmatched")
            self.db.execute("UPDATE invoices SET status='unmatched' WHERE invoice_id=?", (invoice_id,))
            self._log("leave_unmatched", invoice_id, note=note)

    def reopen(self, invoice_id: str):
        with self._lock:
            row = self.invoice(invoice_id)
            if row["status"] == "open":
                return
            self.db.execute("BEGIN")
            freed = [r["payment_id"] for r in
                     self.db.execute("SELECT payment_id FROM allocations WHERE invoice_id=?", (invoice_id,))]
            self.db.execute("DELETE FROM allocations WHERE invoice_id=?", (invoice_id,))
            self.db.execute("UPDATE invoices SET status='open' WHERE invoice_id=?", (invoice_id,))
            self._log("reopen", invoice_id, tuple(freed), previous=row["status"])
            self.db.execute("COMMIT")

    def events(self, invoice_id: str | None = None) -> list[sqlite3.Row]:
        if invoice_id:
            return self.db.execute("SELECT * FROM events WHERE invoice_id=? ORDER BY id", (invoice_id,)).fetchall()
        return self.db.execute("SELECT * FROM events ORDER BY id").fetchall()

    def counters(self) -> dict[str, int]:
        c = {"total": 0, "open": 0, "confirmed": 0, "unmatched": 0, "unverified": 0}
        for r in self.invoices():
            c["total"] += 1
            c[r["status"]] += 1
            if r["status"] == "open" and not r["verified"]:
                c["unverified"] += 1
        c["reviewed"] = c["confirmed"] + c["unmatched"]
        c["rejections"] = self.db.execute("SELECT COUNT(*) FROM rejections").fetchone()[0]
        c["reopened"] = self.db.execute("SELECT COUNT(*) FROM events WHERE action='reopen'").fetchone()[0]
        return c


def ref_key(s: str | None) -> str:
    return normalize_ref(s)
