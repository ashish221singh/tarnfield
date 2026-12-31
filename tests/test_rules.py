from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from unittest import TestCase

from openpyxl import Workbook

from src.evidence import index, table
from src.rules import (
    claim_check,
    loss_history,
    money,
    property_check,
    reconcile,
)


class Checks(TestCase):
    def test_inclusive_and_uncertain(self):
        for role, limit in [("underwriter", 10_000_000), ("senior", 50_000_000)]:
            for delta, complete, answer in [
                (0, True, "within_amount"),
                (1, True, "exceeds"),
                (-1, False, "unresolved"),
                (0, False, "unresolved"),
                (1, False, "exceeds"),
            ]:
                self.assertEqual(
                    property_check(
                        role, limit + delta, complete=complete, verified=True
                    ),
                    answer,
                )
            self.assertEqual(
                property_check(role, limit + 1, complete=False, verified=False),
                "unresolved",
            )
        self.assertEqual(
            property_check("assistant", 1, complete=True, verified=True), "no_grant"
        )

    def test_precision(self):
        for invalid in [-1, 1.001, True, None, float("inf"), float("nan"), "=A1"]:
            with self.assertRaises((TypeError, ValueError)):
                money(invalid)
        self.assertEqual(money(0.1) + money(0.2), Decimal("0.30"))

    def test_address_keys(self):
        row = {
            "site": "001",
            "address": "D",
            "building": "A",
            "building_usd": 100,
            "contents_usd": 0,
            "source": "s",
        }
        other = dict(row, building="B", contents_usd=None)
        findings = reconcile([row, other], ["D", "L"])
        self.assertEqual(findings["missing_sites"], ["L"])
        self.assertEqual(findings["known_usd"], 200)
        self.assertFalse(findings["complete"])
        self.assertEqual(findings["missing_values"], ["s contents_usd"])
        for broken in [
            row,
            dict(row, site="002"),
            dict(other, address="X"),
            dict(other, address="L"),
        ]:
            with self.assertRaises(ValueError):
                reconcile([row, broken], ["D", "L"])

    def test_sheet_formula(self):
        book = Workbook()
        book.active["A1"] = "=1+1"
        buf = BytesIO()
        book.save(buf)
        with self.assertRaises(ValueError):
            index("new.xlsx", buf.getvalue())
        with self.assertRaises(ValueError):
            table({"cells": {"A1": "USD", "A2": "Unexpected"}})

    def test_losses(self):
        day = date(2026, 12, 14)
        end = day - timedelta(days=90)
        start = end.replace(year=2021)
        for age, status in [
            (-1, "invalid_dates"),
            (0, "period_covered"),
            (90, "period_covered"),
            (91, "stale_issue"),
        ]:
            issue = day - timedelta(days=age)
            through = min(end, issue)
            self.assertEqual(
                loss_history(day, issue, through, [(start, through)]), status
            )
        self.assertEqual(loss_history(day, None, end, [(start, end)]), "unknown")
        self.assertEqual(
            loss_history(day, day, end, [(start + timedelta(days=2), end)]),
            "incomplete",
        )
        self.assertEqual(claim_check(8000, 32000, 40000), "reconciled")
        self.assertEqual(claim_check(8000, None, 40000), "unknown")
        self.assertEqual(claim_check(8000, 32000, 80000), "check_basis")


class ExhibitShapes(TestCase):
    def test_reordered_columns(self):
        from src.rules import ROOT

        for filename in (ROOT / "samples-v4").glob("*/values.xlsx"):
            sheet = index(filename.name, filename.read_bytes())
            first = table(sheet)[0]
            col = "F" if sheet["cells"]["F2"] == "Building USD" else "D"
            self.assertEqual(first["building_usd"], sheet["cells"][col + "3"])
            self.assertEqual(first["contents_usd"], sheet["cells"]["E3"])

    def test_excel_replacement_and_missing_site(self):
        from src.evidence import read_mail
        from src.rules import ROOT

        folder = ROOT / "samples-v4" / "RWB-841"

        def schedule(name):
            mail = read_mail((folder / name).read_bytes())
            return dict(mail["attachments"])["values.xlsx"]

        old = schedule("broker.eml")
        new = schedule("replies/01.eml")
        self.assertEqual(new, schedule("replies/alternative.eml"))
        # Use the final broker inventory only as a fixture check in this test.
        rows = table(index("sheet.xlsx", new))
        verified = list(dict.fromkeys(b["address"] for b in rows))
        earlier = reconcile(table(index("sheet.xlsx", old)), verified)
        self.assertEqual(len(earlier["missing_sites"]), 1)
        self.assertFalse(earlier["complete"])
        self.assertTrue(reconcile(rows, verified)["complete"])


class ScheduleIntegrity(TestCase):
    def test_currency_and_spillover(self):
        from src.rules import ROOT

        base = index(
            "values.xlsx", (ROOT / "samples-v4/RWB-841/values.xlsx").read_bytes()
        )
        for change in [
            {"A1": "USD thousands"},
            {"A1": "CAD / USD equivalent"},
            {"H3": 99},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                table({**base, "cells": base["cells"] | change})

    def test_ambiguous_replacement_has_identical_bytes(self):
        from src.evidence import read_mail
        from src.rules import ROOT

        def reply(name):
            return read_mail(
                (ROOT / f"samples-v4/RWB-841/replies/{name}.eml").read_bytes()
            )

        unclear = reply("unclear")
        self.assertEqual(unclear["attachments"], reply("alternative")["attachments"])
        self.assertIn("which list is final", unclear["body"])
        self.assertNotEqual(unclear["body"], reply("alternative")["body"])
