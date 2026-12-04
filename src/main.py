"""Калькулятор заказа со скидками.

Запуск: python src/main.py order.json
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

PROMOS = {"SALE10": 10, "SALE20": 20, "FREESHIP": None}
DEFAULT_DELIVERY = 30000
FREE_DELIVERY_FROM = 300000
SALE20_MIN_SUBTOTAL = 200000
MAX_ITEMS = 100
MAX_QUANTITY = 99
MAX_RUBLES = 999_999_999

MONEY = re.compile(r"([0-9]+)(?:[.,]([0-9]{1,2}))?")
TOP_KEYS = {"items", "promo", "delivery"}
ITEM_KEYS = {"name", "quantity", "price"}


class InputError(ValueError):
    """Ошибка во входных данных: пользователь видит сообщение, а не стек."""


@dataclass(frozen=True)
class Item:
    name: str
    quantity: int
    price: int
    total: int


@dataclass(frozen=True)
class Order:
    items: Tuple[Item, ...]
    promo: Optional[str]
    delivery: int


@dataclass(frozen=True)
class Receipt:
    items: Tuple[Item, ...]
    subtotal: int
    promo: Optional[str]
    discount: int
    delivery: int
    total: int


def money(kopecks: int) -> str:
    """Копейки -> строка с двумя знаками: 106482 -> '1064.82'."""
    return f"{kopecks // 100}.{kopecks % 100:02d}"


def parse_money(value: Any, where: str) -> int:
    """Цена или доставка -> целые копейки. Float не принимаем: он теряет копейки."""
    if isinstance(value, bool) or isinstance(value, float):
        raise InputError(f'{where}: цену указывайте строкой, например "199.90"')
    if isinstance(value, int):
        if value < 0:
            raise InputError(f"{where}: сумма не может быть отрицательной")
        if value > MAX_RUBLES:
            raise InputError(f"{where}: слишком большая сумма")
        return value * 100
    if not isinstance(value, str):
        raise InputError(f'{where}: ожидается строка с суммой, например "199.90"')
    text = value.strip()
    match = MONEY.fullmatch(text)
    if not match:
        raise InputError(f"{where}: «{value}» — не сумма (пример: 199.90 или 199,90)")
    rubles, kopecks = match.groups(default="")
    if len(rubles.lstrip("0")) > 9 or int(rubles) > MAX_RUBLES:
        raise InputError(f"{where}: слишком большая сумма")
    return int(rubles) * 100 + int(kopecks.ljust(2, "0"))


def parse_order(data: Any) -> Order:
    """Разобранный JSON -> Order. Все проверки входа собраны здесь."""
    if not isinstance(data, dict):
        raise InputError("корень JSON должен быть объектом {...}")
    unknown = sorted(set(data) - TOP_KEYS)
    if unknown:
        raise InputError(f"неизвестное поле «{unknown[0]}»; допустимы: items, promo, delivery")
    if "items" not in data:
        raise InputError("нет обязательного поля items")
    raw_items = data["items"]
    if not isinstance(raw_items, list):
        raise InputError("items: ожидается массив позиций")
    if not raw_items:
        raise InputError("заказ пуст: добавьте хотя бы одну позицию")
    if len(raw_items) > MAX_ITEMS:
        raise InputError(f"items: слишком много позиций, максимум {MAX_ITEMS}")

    items: List[Item] = []
    seen = set()
    for index, raw in enumerate(raw_items):
        where = f"items[{index}]"
        if not isinstance(raw, dict):
            raise InputError(f"{where}: позиция должна быть объектом")
        unknown = sorted(set(raw) - ITEM_KEYS)
        if unknown:
            raise InputError(
                f"{where}: неизвестное поле «{unknown[0]}»; допустимы: name, quantity, price"
            )
        for key in ("name", "quantity", "price"):
            if key not in raw:
                raise InputError(f"{where}: нет поля {key}")

        name = raw["name"]
        if not isinstance(name, str):
            raise InputError(f"{where}.name: ожидается строка")
        name = name.strip()
        if not name:
            raise InputError(f"{where}.name: название не может быть пустым")
        if len(name) > 100:
            raise InputError(f"{where}.name: название длиннее 100 символов")
        key = name.casefold()
        if key in seen:
            raise InputError(f"{where}.name: позиция «{name}» уже есть — объедините количество")
        seen.add(key)

        quantity = raw["quantity"]
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise InputError(f"{where}.quantity: ожидается целое число от 1 до {MAX_QUANTITY}")
        if not 1 <= quantity <= MAX_QUANTITY:
            raise InputError(f"{where}.quantity: должно быть от 1 до {MAX_QUANTITY}")

        price = parse_money(raw["price"], f"{where}.price")
        items.append(Item(name, quantity, price, quantity * price))

    promo = data.get("promo")
    if promo is not None:
        if not isinstance(promo, str):
            raise InputError("promo: ожидается строка или null")
        promo = promo.strip().upper()
        if not promo:
            promo = None
        elif promo not in PROMOS:
            raise InputError(
                f"promo: неизвестный промокод «{promo}»; доступны: {', '.join(sorted(PROMOS))}"
            )

    delivery = parse_money(data["delivery"], "delivery") if "delivery" in data else DEFAULT_DELIVERY
    return Order(tuple(items), promo, delivery)


def calculate(order: Order) -> Receipt:
    """Order -> Receipt. Скидка округляется вниз до копейки, чтобы не давать лишнего."""
    subtotal = sum(item.total for item in order.items)
    if order.promo == "SALE20" and subtotal < SALE20_MIN_SUBTOTAL:
        raise InputError(
            f"промокод SALE20 действует от {money(SALE20_MIN_SUBTOTAL)}; подытог {money(subtotal)}"
        )
    discount = 0
    if order.promo in ("SALE10", "SALE20"):
        discount = subtotal * PROMOS[order.promo] // 100
    after_discount = subtotal - discount
    delivery = order.delivery
    if order.promo == "FREESHIP" or after_discount >= FREE_DELIVERY_FROM:
        delivery = 0
    return Receipt(
        order.items, subtotal, order.promo, discount, delivery, after_discount + delivery
    )


def format_receipt(receipt: Receipt) -> str:
    lines = [f"{item.name} x{item.quantity}: {money(item.total)}" for item in receipt.items]
    lines.append(f"Подытог: {money(receipt.subtotal)}")
    if receipt.promo in ("SALE10", "SALE20"):
        percent = PROMOS[receipt.promo]
        lines.append(f"Скидка {receipt.promo} ({percent}%): {money(receipt.discount)}")
    elif receipt.promo == "FREESHIP":
        lines.append("Скидка FREESHIP: доставка бесплатно")
    else:
        lines.append("Скидка: 0.00")
    lines.append(f"Доставка: {money(receipt.delivery)}")
    lines.append(f"Итого: {money(receipt.total)}")
    return "\n".join(lines)


def load_order(text: str) -> Order:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise InputError(
            f"некорректный JSON: строка {error.lineno}, колонка {error.colno}: {error.msg}"
        ) from None
    return parse_order(data)


def run(text: str) -> Tuple[int, str]:
    """(код выхода, текст) без print и exit: одно ядро для CLI и тестов."""
    try:
        return 0, format_receipt(calculate(load_order(text)))
    except InputError as error:
        return 1, f"Ошибка: {error}"


def read_input(arguments: List[str]) -> str:
    if len(arguments) > 1:
        raise InputError("нужен один аргумент — путь к JSON-файлу (или - для stdin)")
    if not arguments or arguments[0] == "-":
        return sys.stdin.read()
    try:
        with open(arguments[0], "r", encoding="utf-8") as source:
            return source.read()
    except UnicodeDecodeError:
        raise InputError(f"файл «{arguments[0]}» должен быть в UTF-8") from None
    except OSError as error:
        raise InputError(f"не удалось прочитать файл «{arguments[0]}»: {error.strerror}") from None


def use_utf8_output() -> None:
    """Windows при выводе в файл берёт cp1251, поэтому stdout и stderr всегда UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")


def main() -> int:
    use_utf8_output()
    try:
        code, text = run(read_input(sys.argv[1:]))
    except InputError as error:
        code, text = 1, f"Ошибка: {error}"
    print(text, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
