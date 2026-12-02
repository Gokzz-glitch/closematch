"""Export reviewed rows only (confirmed or explicitly left unmatched).

Every text cell is neutralised against spreadsheet formula injection (CWE-1236):
cells starting with = + - @ TAB or CR get a leading apostrophe.
"""

from __future__ import annotations

import csv
import io

from .store import Store

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")
COLUMNS = ["invoice_id", "invoice_label", "invoice_date", "invoice_reference", "invoice_amount",
           "status", "payment_ids", "payment_dates", "payment_references", "payers", "fields_verified"]


def safe_cell(value) -> str:
    s = "" if value is None else str(value)
    s = s.replace("\r", " ").replace("\n", " ")
    if s.startswith(_DANGEROUS):
        return "'" + s
    return s


def export_reviewed(store: Store) -> str:
    pays = {p.payment_id: p for p in store.payments()}
    alloc = store.allocations()
    by_invoice: dict[str, list[str]] = {}
    for pid, inv in alloc.items():
        by_invoice.setdefault(inv, []).append(pid)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in store.invoices():
        if r["status"] not in ("confirmed", "unmatched"):
            continue  # open / unreviewed rows never leave the app
        pids = sorted(by_invoice.get(r["invoice_id"], []))
        ps = [pays[p] for p in pids if p in pays]
        w.writerow([safe_cell(v) for v in [
            r["invoice_id"], r["label"], r["inv_date"], r["reference"],
            f"{r['amount_paise'] // 100}.{r['amount_paise'] % 100:02d}" if r["amount_paise"] else "",
            r["status"], " + ".join(pids), " + ".join(p.date.isoformat() for p in ps),
            " | ".join(p.reference for p in ps), " | ".join(p.payer for p in ps),
            "yes" if r["verified"] else "no",
        ]])
    return buf.getvalue()
