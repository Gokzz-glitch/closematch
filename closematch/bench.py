"""Measure what matters on the target machine: OCR seconds/invoice, matching ms/day, peak RSS."""

from __future__ import annotations

import os
import platform
import random
import resource
import statistics
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from .fixtures import HELDOUT_SEED, build_cases, render_invoice
from .matcher import InvoiceInput, match_invoices
from .models import Payment
from .ocr import extract_fields, ocr_image, tesseract_available


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def run_bench() -> dict:
    out: dict = {"machine": {"cpu": _cpu_model(), "cpus": os.cpu_count(), "platform": platform.platform(),
                             "python": platform.python_version(),
                             "wsl": "microsoft" in platform.release().lower()}}
    # OCR: render 10 clean invoices from the held-out generator.
    if tesseract_available():
        specs = [inv for c in build_cases(HELDOUT_SEED) if c.category == "clear" for inv in c.invoices][:10]
        times, ok = [], 0
        with tempfile.TemporaryDirectory() as td:
            for s in specs:
                p = Path(td) / f"{s.invoice_id}.png"
                render_invoice(s, p)
                t0 = time.perf_counter()
                f = extract_fields(ocr_image(str(p)))
                times.append(time.perf_counter() - t0)
                ok += int(f.amount_paise == s.amount_paise)
        out["ocr"] = {"invoices": len(times), "amount_read_exactly": ok,
                      "median_s": round(statistics.median(times), 3), "max_s": round(max(times), 3)}
    else:
        out["ocr"] = "skipped: tesseract not installed"

    # Matching: a busy day = 60 invoices x 400 payments, worst case with split search enabled.
    rng = random.Random(1)
    d0 = date(2026, 11, 1)
    pays = [Payment(f"P{i}", d0 + timedelta(days=rng.randint(0, 6)), rng.randint(50, 50000) * 100,
                    f"UPI/CR/{rng.randint(10**11, 10**12)}/X/INV-{rng.randint(1000, 1999)}", "X") for i in range(400)]
    invs = [InvoiceInput(f"I{i}", rng.choice(pays).amount_paise if i % 2 else rng.randint(50, 50000) * 100,
                         d0 + timedelta(days=rng.randint(0, 6)), f"INV-{1000 + i}") for i in range(60)]
    runs = []
    for _ in range(3):
        t0 = time.perf_counter()
        match_invoices(invs, pays)
        runs.append(time.perf_counter() - t0)
    out["matching"] = {"invoices": 60, "payments": 400, "median_ms": round(1000 * statistics.median(runs), 1)}
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return out
