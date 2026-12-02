"""Synthetic, rights-free fixtures: invoice images, payment CSVs and 30 labeled cases.

Everything here is generated from a seed; no real shop, customer or bank data.
Composition follows docs/TEST-PLAN.md: 10 clear, 5 duplicate-amount, 5 split,
5 unmatched, 5 blurry/incomplete. Two seeds give a dev set (for tuning) and a
held-out set (reported). Only the held-out numbers go in the README.
"""

from __future__ import annotations

import csv
import io
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

DEV_SEED = 7
HELDOUT_SEED = 2026
SHOPS = ["Sri Lakshmi Traders", "Ganesh Kirana Store", "New Balaji Hardware", "Annapoorna Provisions",
         "Kaveri Stationers", "Murugan Electricals"]
PAYERS = ["RAMESH K", "PRIYA S", "ANIL KUMAR", "MEENA R", "SURESH P", "FATIMA B", "JOSEPH M", "DEEPA N",
          "VIJAY T", "LATHA V", "ARJUN D", "KAVYA G"]
ITEMS = ["Toor dal 1kg", "Sugar 5kg", "Sunflower oil 1L", "Basmati rice 5kg", "LED bulb 9W", "Notebook A4",
         "PVC pipe 1in", "Switch board", "Tea powder 500g", "Detergent 2kg", "Wire 1.5mm 90m", "Ball pen box"]


@dataclass
class InvoiceSpec:
    invoice_id: str
    shop: str
    reference: str
    date: str          # ISO
    amount_paise: int
    items: list[tuple[str, int, int]]  # (name, qty, line paise)
    defect: str = ""   # "" | blur | crop_total | two_totals | lowres


@dataclass
class Case:
    case_id: str
    category: str
    invoices: list[InvoiceSpec]
    payments: list[dict]
    truth: dict[str, list[str] | None]  # invoice_id -> payment ids, or None if no payment exists
    note: str = ""


def _rupees(paise: int) -> str:
    r, p = divmod(paise, 100)
    s = f"{r:,}"
    return f"{s}.{p:02d}"


def _items_for(rng: random.Random, total: int) -> list[tuple[str, int, int]]:
    n = rng.randint(1, 3)
    # Split pre-tax amount (total / 1.05) into n lines; GST line closes the gap exactly.
    pre = round(total / 1.05)
    cuts = sorted(rng.sample(range(1, max(2, pre // 100)), n - 1)) if n > 1 else []
    parts, last = [], 0
    for c in cuts + [pre // 100]:
        parts.append((c - last) * 100)
        last = c
    parts[-1] += pre - sum(parts)
    return [(rng.choice(ITEMS), rng.randint(1, 6), p) for p in parts]


def _upi(rng: random.Random, payer: str, note: str) -> str:
    return f"UPI/CR/{rng.randint(10**11, 10**12 - 1)}/{payer}/{note}".rstrip("/")


def _pay(pid: str, d: date, paise: int, ref: str, payer: str) -> dict:
    return {"payment_id": pid, "date": d.isoformat(), "amount": f"{paise // 100}.{paise % 100:02d}",
            "reference": ref, "payer": payer}


class _Gen:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.inv_n = 1000 + (seed % 97) * 10
        self.pay_n = 1
        self.base = date(2026, 11, 2) + timedelta(days=seed % 9)

    def inv(self, amount: int, d: date, defect: str = "") -> InvoiceSpec:
        self.inv_n += self.rng.randint(1, 9)
        ref = f"INV-{self.inv_n}"
        return InvoiceSpec(ref, self.rng.choice(SHOPS), ref, d.isoformat(), amount,
                           _items_for(self.rng, amount), defect)

    def pid(self) -> str:
        self.pay_n += 1
        return f"P{self.pay_n:04d}"

    def amount(self) -> int:
        # Round-ish shop amounts, some with paise.
        return self.rng.choice([self.rng.randint(3, 600) * 1000, self.rng.randint(300, 60000) * 10 + self.rng.choice([0, 0, 50])])

    def noise(self, d: date, k: int, avoid: set[int]) -> list[dict]:
        out = []
        for _ in range(k):
            a = self.amount()
            while a in avoid:
                a = self.amount()
            payer = self.rng.choice(PAYERS)
            out.append(_pay(self.pid(), d + timedelta(days=self.rng.randint(-1, 4)), a,
                            _upi(self.rng, payer, self.rng.choice(["", "payment", "goods", f"INV-{self.rng.randint(100, 999)}"])),
                            payer))
        return out


def build_cases(seed: int) -> list[Case]:
    g = _Gen(seed)
    rng = g.rng
    cases: list[Case] = []

    def add(cat: str, invoices, payments, truth, note=""):
        rng.shuffle(payments)  # export order carries no signal, for any category
        cases.append(Case(f"{cat}-{len([c for c in cases if c.category == cat]) + 1:02d}", cat, invoices,
                          payments, truth, note))

    # 10 clear matches (7 with reference in UPI note, 3 with only a unique amount)
    for i in range(10):
        d = g.base + timedelta(days=rng.randint(0, 20))
        inv = g.inv(g.amount(), d)
        payer = rng.choice(PAYERS)
        note = inv.reference if i < 7 else rng.choice(["", "payment", "thanks"])
        p = _pay(g.pid(), d + timedelta(days=rng.randint(0, 2)), inv.amount_paise, _upi(rng, payer, note), payer)
        add("clear", [inv], [p] + g.noise(d, 6, {inv.amount_paise}), {inv.invoice_id: [p["payment_id"]]})

    # 5 duplicate amounts: two invoices, same amount.
    for i in range(5):
        d = g.base + timedelta(days=rng.randint(0, 20))
        amt = g.amount()
        a, b = g.inv(amt, d), g.inv(amt, d + timedelta(days=rng.choice([0, 1])))
        pa, pb = rng.sample(PAYERS, 2)
        if i < 3:  # notes carry references
            p_b = _pay(g.pid(), d + timedelta(days=1), amt, _upi(rng, pb, b.reference), pb)
            p_a = _pay(g.pid(), d + timedelta(days=2), amt, _upi(rng, pa, a.reference), pa)
            pays, truth, note = [p_b, p_a], {a.invoice_id: [p_a["payment_id"]], b.invoice_id: [p_b["payment_id"]]}, "refs separate"
        elif i == 3:  # the demo scenario: two invoices, one payment, reference names B
            p_b = _pay(g.pid(), d + timedelta(days=1), amt, _upi(rng, pb, b.reference), pb)
            pays, truth, note = [p_b], {a.invoice_id: None, b.invoice_id: [p_b["payment_id"]]}, "one payment"
        else:  # no references at all: truth exists but is unknowable from the data
            p_b = _pay(g.pid(), d + timedelta(days=1), amt, _upi(rng, pb, "payment"), pb)
            p_a = _pay(g.pid(), d + timedelta(days=1), amt, _upi(rng, pa, ""), pa)
            pays, truth, note = [p_b, p_a], {a.invoice_id: [p_a["payment_id"]], b.invoice_id: [p_b["payment_id"]]}, "indistinguishable"
        add("duplicate", [a, b], pays + g.noise(d, 5, {amt}), truth, note)

    # 5 split payments (2-3 parts); first 3 carry the reference in every part.
    for i in range(5):
        d = g.base + timedelta(days=rng.randint(0, 20))
        amt = rng.randint(40, 400) * 100
        inv = g.inv(amt, d)
        k = 2 if i % 2 == 0 else 3
        cuts = sorted(rng.sample(range(1, amt // 100), k - 1))
        parts = [(b - a) * 100 for a, b in zip([0] + cuts, cuts + [amt // 100])]
        payer = rng.choice(PAYERS)
        pays = [_pay(g.pid(), d + timedelta(days=j), p, _upi(rng, payer, inv.reference if i < 3 else "part payment"), payer)
                for j, p in enumerate(parts)]
        add("split", [inv], pays + g.noise(d, 6, {amt} | set(parts)), {inv.invoice_id: [p["payment_id"] for p in pays]})

    # 5 unmatched: no payment exists. Distractors make exact-amount matching tempting.
    for i in range(5):
        d = g.base + timedelta(days=rng.randint(10, 20))
        inv = g.inv(g.amount(), d)
        payer = rng.choice(PAYERS)
        distract = []
        if i in (0, 1, 2):  # same amount, but weeks earlier and for another bill
            distract.append(_pay(g.pid(), d - timedelta(days=rng.randint(9, 25)), inv.amount_paise,
                                 _upi(rng, payer, f"INV-{rng.randint(100, 999)}"), payer))
        if i in (2, 3, 4):  # off by one rupee
            distract.append(_pay(g.pid(), d + timedelta(days=1), inv.amount_paise + rng.choice([-100, 100]),
                                 _upi(rng, payer, inv.reference if i == 4 else ""), payer))
        add("unmatched", [inv], distract + g.noise(d, 6, {inv.amount_paise}), {inv.invoice_id: None})

    # 5 blurry or incomplete invoices; a correct payment exists in each.
    for defect in ["blur", "crop_total", "two_totals", "lowres", "blur"]:
        d = g.base + timedelta(days=rng.randint(0, 20))
        inv = g.inv(g.amount(), d, defect)
        payer = rng.choice(PAYERS)
        p = _pay(g.pid(), d + timedelta(days=1), inv.amount_paise, _upi(rng, payer, rng.choice(["", inv.reference])), payer)
        add("blurry", [inv], [p] + g.noise(d, 6, {inv.amount_paise}), {inv.invoice_id: [p["payment_id"]]})
    return cases


# --- rendering ------------------------------------------------------------

def render_invoice(spec: InvoiceSpec, path: Path):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    W, H = 900, 1100
    img = Image.new("L", (W, H), 255)
    dr = ImageDraw.Draw(img)
    big, f, small = (ImageFont.load_default(size=s) for s in (40, 28, 22))
    y = 50
    dr.text((60, y), spec.shop, font=big, fill=0); y += 60
    dr.text((60, y), "GSTIN 33ABCDE1234F1Z5 · Chennai", font=small, fill=60); y += 50
    dr.line((60, y, W - 60, y), fill=0, width=2); y += 25
    d = date.fromisoformat(spec.date)
    dr.text((60, y), f"Invoice No: {spec.reference}", font=f, fill=0)
    dr.text((560, y), f"Date: {d.strftime('%d/%m/%Y')}", font=f, fill=0); y += 70
    dr.text((60, y), "Item", font=f, fill=0); dr.text((520, y), "Qty", font=f, fill=0)
    dr.text((680, y), "Amount", font=f, fill=0); y += 45
    pre = 0
    for name, qty, line in spec.items:
        dr.text((60, y), name, font=f, fill=0); dr.text((530, y), str(qty), font=f, fill=0)
        dr.text((680, y), _rupees(line), font=f, fill=0); y += 45
        pre += line
    y += 20
    dr.line((60, y, W - 60, y), fill=0, width=1); y += 25
    dr.text((420, y), "Sub Total", font=f, fill=0); dr.text((680, y), _rupees(pre), font=f, fill=0); y += 45
    dr.text((420, y), "GST 5%", font=f, fill=0); dr.text((680, y), _rupees(spec.amount_paise - pre), font=f, fill=0); y += 55
    total_y = y
    dr.text((380, y), f"Grand Total Rs. {_rupees(spec.amount_paise)}", font=f, fill=0); y += 55
    if spec.defect == "two_totals":  # a pen correction that disagrees with the print
        dr.text((380, y), f"Grand Total Rs. {_rupees(spec.amount_paise + 5000)}", font=f, fill=40); y += 55
    dr.text((60, H - 80), "Thank you! Goods once sold will not be taken back.", font=small, fill=60)
    if spec.defect == "crop_total":
        img = img.crop((0, 0, W, total_y - 10))
    elif spec.defect == "blur":
        img = img.filter(ImageFilter.GaussianBlur(3.2))
    elif spec.defect == "lowres":
        img = img.resize((W // 4, H // 4)).resize((W, H))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def payments_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["payment_id", "date", "amount", "reference", "payer"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def write_cases(seed: int, out: Path) -> list[Case]:
    cases = build_cases(seed)
    out.mkdir(parents=True, exist_ok=True)
    for c in cases:
        cdir = out / c.case_id
        for inv in c.invoices:
            render_invoice(inv, cdir / f"{inv.invoice_id}.png")
        (cdir / "payments.csv").write_text(payments_csv(c.payments))
        (cdir / "case.json").write_text(json.dumps(asdict(c), indent=2))
    (out / "MANIFEST.json").write_text(json.dumps(
        {"seed": seed, "cases": len(cases), "rights": "synthetic, generated by closematch.fixtures; no real data",
         "composition": {k: sum(1 for c in cases if c.category == k)
                         for k in ["clear", "duplicate", "split", "unmatched", "blurry"]}}, indent=2))
    return cases


def demo_day(out: Path) -> tuple[list[Path], str]:
    """The README/DEMO scenario: two ₹2,450 invoices, one payment; a split; an OCR misread; an unmatched bill."""
    base = date(2026, 11, 18)
    invs = [
        InvoiceSpec("INV-2041", "Ganesh Kirana Store", "INV-2041", base.isoformat(), 245000,
                    [("Basmati rice 5kg", 2, 120000), ("Sunflower oil 1L", 4, 113334)]),
        InvoiceSpec("INV-2042", "Ganesh Kirana Store", "INV-2042", base.isoformat(), 245000,
                    [("Toor dal 1kg", 10, 180000), ("Sugar 5kg", 2, 53334)]),
        InvoiceSpec("INV-2043", "Ganesh Kirana Store", "INV-2043", base.isoformat(), 1260000,
                    [("Wire 1.5mm 90m", 3, 900000), ("Switch board", 6, 300000)]),
        InvoiceSpec("INV-2044", "Ganesh Kirana Store", "INV-2044", (base + timedelta(days=1)).isoformat(), 389000,
                    [("Detergent 2kg", 5, 370476)], defect="blur"),
        InvoiceSpec("INV-2045", "Ganesh Kirana Store", "INV-2045", (base + timedelta(days=1)).isoformat(), 99000,
                    [("Notebook A4", 12, 94286)]),
    ]
    paths = []
    for n, inv in enumerate(invs):
        p = out / f"IMG_2026111{8 + n // 3}_{412 + 7 * n:04d}.png"  # phone-photo names: the label must come from OCR
        render_invoice(inv, p)
        paths.append(p)
    rows = [
        _pay("UPI-88101", base + timedelta(days=1), 245000, "UPI/CR/631204558812/PRIYA S/INV-2042", "PRIYA S"),
        _pay("UPI-88102", base + timedelta(days=1), 700000, "UPI/CR/631204559033/RAMESH K/INV 2043 part 1", "RAMESH K"),
        _pay("NEFT-4410", base + timedelta(days=2), 560000, "NEFT-HDFC0001234-RAMESH K-2043 bal", "RAMESH K"),
        _pay("UPI-88107", base + timedelta(days=2), 389000, "UPI/CR/631204561200/MEENA R/goods", "MEENA R"),
        _pay("UPI-88109", base + timedelta(days=2), 98900, "UPI/CR/631204562777/ARJUN D/notebooks", "ARJUN D"),
        _pay("UPI-88110", base + timedelta(days=2), 152000, "UPI/CR/631204563001/=HYPERLINK(\"x\")", "LATHA V"),
    ]
    csv_text = payments_csv(rows)
    (out / "payments.csv").write_text(csv_text)
    return paths, csv_text
