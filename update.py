"""Скачивает открытые данные каталога БАЛЛУМ и обновляет файлы репозитория.

Запуск: python update.py
Нужен только Python 3.9+, без сторонних библиотек.
"""
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://ballumonline.ru/ege/kursy/data"
ROOT = Path(__file__).resolve().parent
FIELDS = ["subject", "school", "tariff", "price", "price_unit", "total", "duration",
          "format", "source_url", "price_status", "automatic_check_at"]
START, END = "<!-- summary:start -->", "<!-- summary:end -->"


def load():
    request = urllib.request.Request(URL, headers={"User-Agent": "ege-course-prices-update"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def check(data, old):
    """Неполный ответ не должен стереть хорошие данные."""
    offers = data.get("offers") or []
    if len(offers) != data.get("offers_count") or len(offers) < 20:
        sys.exit(f"Ответ неполный: {len(offers)} строк")
    for offer in offers:
        missing = [f for f in ("subject", "school", "tariff", "price", "source_url", "price_status")
                   if not offer.get(f)]
        if missing:
            sys.exit(f"Пустые поля {missing} у {offer.get('school')}")
    if old and len(offers) < len(old["offers"]) * 0.7:
        sys.exit(f"Строк стало намного меньше: {len(old['offers'])} -> {len(offers)}")
    return offers


def full_price(offer):
    text = re.sub(r"[\u00a0\u202f]", " ", offer.get("total") or "")
    match = re.match(r"(\d[\d ]*) ₽", text)
    return int(match.group(1).replace(" ", "")) if match else None


def check_date(offers, pick):
    """pick=max: самая свежая проверка, pick=min: самая старая."""
    dates = [d for o in offers for d in re.findall(r"\d{2}\.\d{2}\.\d{4}", o["price_status"])]
    return pick(dates, key=lambda d: d.split(".")[::-1]) if dates else "нет даты"


def money(value):
    return f"{value:,}".replace(",", " ") + " ₽"


def summary(offers):
    schools = {}
    for offer in offers:
        schools.setdefault(offer["school"], []).append(offer)
    rows = []
    for name, items in schools.items():
        prices = [p for p in map(full_price, items) if p]
        rows.append((min(prices) if prices else float("inf"), name, items, prices))
    rows.sort(key=lambda r: (r[0], r[1]))
    lines = [f"Сейчас в таблице {len(offers)} тарифов, {len(schools)} школ, "
             f"{len({o['subject'] for o in offers})} предметов. "
             f"Последняя проверка цен: {check_date(offers, max)}.", "",
             "| Школа | Предметов | Весь курс по одному предмету | Все цены проверены не раньше |",
             "|---|---|---|---|"]
    for _, name, items, prices in rows:
        if not prices:
            cost = "не нашли на сайте"
        elif min(prices) == max(prices):
            cost = money(prices[0])
        else:
            cost = f"{money(min(prices))} – {money(max(prices))}"
        lines.append(f"| {name} | {len({o['subject'] for o in items})} | {cost} | {check_date(items, min)} |")
    return "\n".join(lines)


def main():
    target = ROOT / "course_prices.json"
    old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
    data = load()
    offers = check(data, old)
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        sys.exit("В README.md нет меток сводки")

    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    with (ROOT / "course_prices.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(offers)
    head, rest = text.split(START)
    tail = rest.split(END)[1]
    readme.write_text(f"{head}{START}\n{summary(offers)}\n{END}{tail}", encoding="utf-8", newline="\n")
    print(f"Готово: {len(offers)} строк")


if __name__ == "__main__":
    main()
