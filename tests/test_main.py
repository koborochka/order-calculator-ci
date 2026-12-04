"""Тесты «Калькулятор заказа со скидками».

Запуск из папки p1: python -m unittest discover -s tests -v
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from main import (  # noqa: E402
    MAX_ITEMS,
    SALE20_MIN_SUBTOTAL,
    InputError,
    calculate,
    format_receipt,
    load_order,
    money,
    parse_money,
    run,
)

README_INPUT = """{
  "items": [
    {"name": "Кофе", "quantity": 2, "price": "199.90"},
    {"name": "Кружка", "quantity": 1, "price": "450.00"}
  ],
  "promo": "SALE10",
  "delivery": "300.00"
}"""

README_OUTPUT = """Кофе x2: 399.80
Кружка x1: 450.00
Подытог: 849.80
Скидка SALE10 (10%): 84.98
Доставка: 300.00
Итого: 1064.82"""


def order(items, promo=None, delivery=None):
    data = {"items": items}
    if promo is not None:
        data["promo"] = promo
    if delivery is not None:
        data["delivery"] = delivery
    return data


def item(name="Кофе", quantity=1, price="100.00"):
    return {"name": name, "quantity": quantity, "price": price}


def calculate_json(data):
    return calculate(load_order(json.dumps(data, ensure_ascii=False)))


class MoneyTest(unittest.TestCase):
    def test_kopecks(self):
        cases = {"199.90": 19990, "199,9": 19990, "0": 0, "000100.05": 10005, 450: 45000}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_money(value, "price"), expected)

    def test_max_amount(self):
        self.assertEqual(parse_money("999999999.99", "price"), 99999999999)

    def test_bad_amounts(self):
        for value in [1.5, True, "-1", "1.999", "abc", "", None, "1000000000", 1000000000]:
            with self.subTest(value=value):
                with self.assertRaises(InputError):
                    parse_money(value, "price")

    def test_money_format(self):
        self.assertEqual(money(106482), "1064.82")
        self.assertEqual(money(5), "0.05")
        self.assertEqual(money(0), "0.00")


class OrderTest(unittest.TestCase):
    def test_readme_example(self):
        self.assertEqual(run(README_INPUT), (0, README_OUTPUT))

    def test_deterministic(self):
        self.assertEqual(run(README_INPUT), run(README_INPUT))

    def test_invariant_subtotal_minus_discount_plus_delivery(self):
        receipt = calculate_json(order([item(price="1999.99", quantity=2)], promo="SALE10"))
        self.assertEqual(receipt.subtotal - receipt.discount + receipt.delivery, receipt.total)

    def test_no_promo(self):
        receipt = calculate_json(order([item(price="100.00")], delivery="0"))
        self.assertEqual(
            (receipt.subtotal, receipt.discount, receipt.delivery, receipt.total),
            (10000, 0, 0, 10000),
        )
        self.assertIn("Скидка: 0.00", format_receipt(receipt))

    def test_promo_is_case_insensitive(self):
        receipt = calculate_json(order([item(price="1000.00")], promo="sale10"))
        self.assertEqual((receipt.promo, receipt.discount), ("SALE10", 10000))

    def test_sale20_requires_threshold(self):
        code, text = run(json.dumps(order([item(price="1999.99")], promo="SALE20")))
        self.assertEqual(code, 1)
        self.assertIn(f"SALE20 действует от {money(SALE20_MIN_SUBTOTAL)}", text)

    def test_sale20_at_threshold(self):
        receipt = calculate_json(order([item(price="1000.00", quantity=2)], promo="SALE20"))
        self.assertEqual(
            (receipt.subtotal, receipt.discount, receipt.total), (200000, 40000, 190000)
        )

    def test_discount_rounds_down(self):
        receipt = calculate_json(order([item(price="199.99")], promo="SALE10"))
        self.assertEqual((receipt.subtotal, receipt.discount), (19999, 1999))

    def test_free_delivery_from_threshold(self):
        receipt = calculate_json(order([item(price="3000.00")]))
        self.assertEqual((receipt.delivery, receipt.total), (0, 300000))

    def test_free_delivery_after_discount(self):
        receipt = calculate_json(order([item(price="3333.34")], promo="SALE10"))
        self.assertEqual(receipt.subtotal - receipt.discount, 300001)
        self.assertEqual(receipt.delivery, 0)

    def test_delivery_below_threshold(self):
        receipt = calculate_json(order([item(price="2999.99")]))
        self.assertEqual((receipt.delivery, receipt.total), (30000, 329999))

    def test_freeship(self):
        receipt = calculate_json(order([item(price="100.00")], promo="FREESHIP"))
        self.assertEqual((receipt.discount, receipt.delivery, receipt.total), (0, 0, 10000))

    def test_delivery_override(self):
        receipt = calculate_json(order([item()], delivery="500.00"))
        self.assertEqual((receipt.delivery, receipt.total), (50000, 60000))

    def test_negative_total_is_impossible(self):
        receipt = calculate_json(order([item(price="0.01", quantity=1)], promo="SALE10"))
        self.assertGreaterEqual(receipt.total, 0)


class BadInputTest(unittest.TestCase):
    CASES = [
        ([], "заказ пуст"),
        ([item(quantity=0)], "quantity"),
        ([item(quantity=100)], "quantity"),
        ([item(quantity=1.5)], "quantity"),
        ([item(quantity="2")], "quantity"),
        ([item(quantity=True)], "quantity"),
        ([item(name="")], "название"),
        ([item(name="   ")], "название"),
        ([item(name=5)], "name"),
        ([item(name="x" * 101)], "длиннее"),
        ([item(price=199.9)], "строкой"),
        ([item(price=-1)], "отрицательной"),
        ([item(name="Кофе"), item(name="кофе")], "уже есть"),
    ]

    def test_bad_item(self):
        for items, expected in self.CASES:
            with self.subTest(items=items):
                code, text = run(json.dumps(order(items)))
                self.assertEqual(code, 1, text)
                self.assertIn(expected, text)

    def test_unknown_promo(self):
        code, text = run(json.dumps(order([item()], promo="SALE50")))
        self.assertEqual(code, 1)
        self.assertIn("неизвестный промокод", text)

    def test_unknown_top_level_key(self):
        code, text = run(json.dumps({"items": [item()], "tax": "10"}))
        self.assertEqual(code, 1)
        self.assertIn("неизвестное поле «tax»", text)

    def test_unknown_item_key(self):
        bad = item()
        bad["sku"] = "A-1"
        code, text = run(json.dumps({"items": [bad]}))
        self.assertEqual(code, 1)
        self.assertIn("неизвестное поле «sku»", text)

    def test_missing_fields(self):
        for key in ("name", "quantity", "price"):
            with self.subTest(key=key):
                bad = item()
                del bad[key]
                code, text = run(json.dumps({"items": [bad]}))
                self.assertEqual(code, 1)
                self.assertIn(f"нет поля {key}", text)

    def test_missing_items(self):
        code, text = run(json.dumps({"promo": "SALE10"}))
        self.assertEqual(code, 1)
        self.assertIn("нет обязательного поля items", text)

    def test_root_is_not_object(self):
        code, text = run("[]")
        self.assertEqual(code, 1)
        self.assertIn("корень JSON", text)

    def test_bad_json(self):
        code, text = run("{")
        self.assertEqual(code, 1)
        self.assertIn("некорректный JSON", text)

    def test_too_many_items(self):
        items = [item(name=f"Товар {index}") for index in range(MAX_ITEMS + 1)]
        code, text = run(json.dumps({"items": items}))
        self.assertEqual(code, 1)
        self.assertIn("максимум 100", text)

    def test_bad_delivery(self):
        code, text = run(json.dumps(order([item()], delivery="-1")))
        self.assertEqual(code, 1)
        self.assertIn("delivery", text)


class CliTest(unittest.TestCase):
    def cli(self, *arguments, input_text=None):
        return subprocess.run(
            [sys.executable, str(SRC / "main.py"), *arguments],
            capture_output=True,
            encoding="utf-8",
            input=input_text,
        )

    def test_valid_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "order.json"
            path.write_text(README_INPUT, encoding="utf-8")
            result = self.cli(str(path))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout.strip(), README_OUTPUT)

    def test_stdin(self):
        result = self.cli("-", input_text=README_INPUT)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), README_OUTPUT)

    def test_error_goes_to_stderr(self):
        result = self.cli("-", input_text=json.dumps(order([item(quantity=0)])))
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("Ошибка:", result.stderr)

    def test_missing_file(self):
        result = self.cli("no-such-order.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("не удалось прочитать файл", result.stderr)

    def test_bad_json_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "order.json"
            path.write_text("{", encoding="utf-8")
            result = self.cli(str(path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("некорректный JSON", result.stderr)

    def test_non_utf8_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "order.json"
            path.write_bytes(b"\xff\xfe")
            result = self.cli(str(path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("UTF-8", result.stderr)

    def test_too_many_arguments(self):
        result = self.cli("one.json", "two.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("один аргумент", result.stderr)


if __name__ == "__main__":
    unittest.main()
