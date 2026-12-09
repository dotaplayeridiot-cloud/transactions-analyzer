"""Демонстрация работы приложения анализа транзакций."""

import json
from typing import Any, cast

from src import reports, services, utils, views


def main() -> None:
    """Показать ответы страниц, сервисов и отчётов на реальных данных."""
    frame = utils.read_transactions()
    last_date = frame["date"].max().strftime("%Y-%m-%d %H:%M:%S")
    records = cast(list[dict[str, Any]], frame.to_dict("records"))

    print("=== Главная страница ===")
    print(json.dumps(views.main_page(last_date, frame=frame), ensure_ascii=False, indent=2))

    print("\n=== События за месяц ===")
    print(json.dumps(views.events_page(last_date, "M", frame=frame), ensure_ascii=False, indent=2))

    print("\n=== Кешбэк по категориям за декабрь 2021 ===")
    print(json.dumps(services.cashback_categories(frame, 2021, 12), ensure_ascii=False, indent=2))

    print("\n=== Простой поиск: «лента» ===")
    print(services.simple_search(records, "лента")[:300])

    print("\n=== Поиск по телефонам ===")
    print(services.phone_search(records)[:300])

    print("\n=== Поиск переводов физлицам ===")
    print(services.transfers_search(records)[:300])

    print("\n=== Траты по категории «Супермаркеты» ===")
    print(reports.spending_by_category(frame, "Супермаркеты", "2021-12-31").to_string(index=False))

    print("\n=== Траты по дням недели ===")
    print(reports.spending_by_weekday(frame, "2021-12-31").to_string(index=False))

    print("\n=== Траты в рабочий и выходной день ===")
    print(reports.spending_by_workday(frame, "2021-12-31").to_string(index=False))


if __name__ == "__main__":
    main()
