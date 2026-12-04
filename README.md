# Калькулятор заказа со скидками

[![CI](https://github.com/koborochka/order-calculator-ci/actions/workflows/ci.yml/badge.svg)](https://github.com/koborochka/order-calculator-ci/actions/workflows/ci.yml)

## Назначение

Программа считает стоимость заказа по JSON-файлу: проверяет позиции, складывает подытог,
применяет промокод и доставку и выводит итог до копейки. Деньги считаются в целых копейках,
поэтому результат не зависит от ошибок округления чисел с плавающей точкой.

Правила:

- позиция — название, количество от 1 до 99 и цена; в заказе не больше 100 позиций;
- цена — строка с точкой или запятой (`"199.90"`, `"199,9"`) либо целое число рублей;
- промокоды: `SALE10` — скидка 10%, `SALE20` — скидка 20% при подытоге от 2000.00,
  `FREESHIP` — бесплатная доставка;
- доставка по умолчанию 300.00; она бесплатна при сумме после скидки от 3000.00;
- скидка округляется вниз до копейки, чтобы не давать лишнего.

## Как запустить

Нужен только Python 3.8 или новее: внешних зависимостей нет, устанавливать ничего не надо.
Все команды выполняются из папки `p1`, где лежит этот README.

Создайте файл `order.json`:

```json
{
  "items": [
    {"name": "Кофе", "quantity": 2, "price": "199.90"},
    {"name": "Кружка", "quantity": 1, "price": "450.00"}
  ],
  "promo": "SALE10",
  "delivery": "300.00"
}
```

Запустите программу:

```bash
python src/main.py order.json
```

На Windows команда может называться `py`, на macOS и Linux — `python3`.
Можно передать данные через stdin: `python src/main.py - < order.json`
(в PowerShell: `Get-Content order.json -Raw | python src/main.py -`).

## Пример ввода и вывода

```text
$ python src/main.py order.json
Кофе x2: 399.80
Кружка x1: 450.00
Подытог: 849.80
Скидка SALE10 (10%): 84.98
Доставка: 300.00
Итого: 1064.82
```

Если заменить в `order.json` промокод на `FREESHIP`, доставка обнулится:

```text
$ python src/main.py order.json
Кофе x2: 399.80
Кружка x1: 450.00
Подытог: 849.80
Скидка FREESHIP: доставка бесплатно
Доставка: 0.00
Итого: 849.80
```

Ошибочный ввод объясняется в stderr, код выхода — 1:

```text
$ python src/main.py order.json
Ошибка: items[0].quantity: должно быть от 1 до 99

$ python src/main.py order.json
Ошибка: promo: неизвестный промокод «SALE50»; доступны: FREESHIP, SALE10, SALE20

$ python src/main.py order.json
Ошибка: items[0].price: цену указывайте строкой, например "199.90"
```

## Как запустить тесты

```bash
python -m unittest discover -s tests -v
```

В конце должно быть `OK`. Сеть и дополнительные пакеты не нужны: тесты проверяют расчёт,
границы скидок и доставки, ошибочный ввод, команду из README и коды возврата CLI.

## CI

Пайплайн описан в [`.github/workflows/ci.yml`](.github/workflows/ci.yml) и запускается на
каждый push в `main` и на каждый pull request. Три независимые проверки:

- `secret scan (gitleaks)` — ищет ключи и токены в истории коммитов;
- `lint & format (ruff)` — стиль и форматирование;
- `tests` — 35 тестов на Python 3.10 и 3.13 (запускаются после линтера).

Линтер использует кэш pip, тестам зависимости не нужны. Подробности — в
[`docs/ci.md`](docs/ci.md).

| Сценарий | Запуск | Время |
|---|---|---|
| зелёный `main` | [run 47356098530](https://github.com/koborochka/order-calculator-ci/actions/runs/47356098530) | 22 с |
| красный: сломан тест | [run 47356129264](https://github.com/koborochka/order-calculator-ci/actions/runs/47356129264) | 22 с |
| зелёный после исправления | [run 47356304983](https://github.com/koborochka/order-calculator-ci/actions/runs/47356304983) | 30 с |
| красный: найден секрет | [run 47356661828](https://github.com/koborochka/order-calculator-ci/actions/runs/47356661828) | 24 с |
| зелёный после удаления секрета | [run 47356823487](https://github.com/koborochka/order-calculator-ci/actions/runs/47356823487) | 25 с |
| запуск на `pull_request` | [run 47357088576](https://github.com/koborochka/order-calculator-ci/actions/runs/47357088576) | 29 с |
