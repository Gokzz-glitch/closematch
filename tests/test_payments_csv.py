import pytest

from closematch.payments_csv import PaymentCSVError, parse_payments

HDR = "payment_id,date,amount,reference,payer\n"


def test_valid_any_column_order_and_bom():
    data = ("﻿payer,amount,date,reference,payment_id\nRAMESH,2450.00,2026-11-18,UPI/INV-1,P1\n").encode()
    [p] = parse_payments(data)
    assert (p.payment_id, p.amount_paise, p.date.isoformat()) == ("P1", 245000, "2026-11-18")


@pytest.mark.parametrize("body,needle", [
    ("P1,18/11/2026,10,r,x\n", "YYYY-MM-DD"),
    ("P1,2026-11-18,-10,r,x\n", "amount"),
    ("P1,2026-11-18,10.555,r,x\n", "amount"),
    ("P1,2026-11-18,10,r,x\nP1,2026-11-18,11,r,x\n", "duplicate"),
    (",2026-11-18,10,r,x\n", "payment_id"),
])
def test_bad_rows_reject_whole_file(body, needle):
    with pytest.raises(PaymentCSVError) as exc:
        parse_payments(HDR + body)
    assert needle in str(exc.value)


def test_missing_columns():
    with pytest.raises(PaymentCSVError, match="missing required column"):
        parse_payments("id,amount\n1,2\n")


def test_empty_and_binary():
    with pytest.raises(PaymentCSVError):
        parse_payments(b"")
    with pytest.raises(PaymentCSVError, match="UTF-8"):
        parse_payments(b"\xff\xfe\x00\x01garbage")
    with pytest.raises(PaymentCSVError, match="no payment rows"):
        parse_payments(HDR)
