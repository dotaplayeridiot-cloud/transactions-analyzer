"""Проверки страниц «Главная» и «События»."""

from datetime import datetime
from typing import Any
from unittest.mock import Mock, patch

import pytest

from src import views
from tests.conftest import make_frame

SETTINGS = {"user_currencies": ["USD"], "user_stocks": ["AAPL"]}


@pytest.mark.parametrize(
    "hour, expected",
    [
        (6, "Доброе утро"),
        (11, "Доброе утро"),
        (12, "Добрый день"),
        (17, "Добрый день"),
        (18, "Добрый вечер"),
        (22, "Добрый вечер"),
        (23, "Доброй ночи"),
        (5, "Доброй ночи"),
    ],
)
def test_greeting(hour: int, expected: str) -> None:
    """Приветствие соответствует временному интервалу."""
    assert views.greeting(datetime(2021, 12, 31, hour, 0)) == expected


def test_cards_info(frame: Any) -> None:
    """По каждой карте считаются траты и кешбэк 1% от трат."""
    cards = {card["last_digits"]: card for card in views.cards_info(frame)}

    assert cards["1234"]["total_spent"] == 3300.0
    assert cards["1234"]["cashback"] == 33.0
    assert cards["5678"]["total_spent"] == 500.0
    assert cards["5678"]["cashback"] == 5.0


def test_cards_info_skips_rows_without_card() -> None:
    """Операции без номера карты не попадают в сводку по картам."""
    frame = make_frame([("2021-12-01 10:00:00", -100.0, "Супермаркеты", "Лента", "", "OK")])

    assert views.cards_info(frame) == []


def test_top_transactions(frame: Any) -> None:
    """Топ-5 отсортирован по убыванию суммы, дата в формате dd.mm.yyyy."""
    top = views.top_transactions(frame)

    assert len(top) == 5
    assert set(top[0]) == {"date", "amount", "category", "description"}
    assert len(top[0]["date"]) == 10 and top[0]["date"][2] == "."
    assert top[0]["amount"] == 5000.0


@patch("src.views.requests.get")
def test_currency_rates(mock_get: Mock) -> None:
    """Курсы валют берутся из ответа API и округляются."""
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "Valute": {"USD": {"Value": 73.21, "Nominal": 1}, "EUR": {"Value": 174.16, "Nominal": 2}}
    }
    mock_get.return_value = response

    rates = views.currency_rates(["USD", "EUR", "GBP"])

    assert rates == [{"currency": "USD", "rate": 73.21}, {"currency": "EUR", "rate": 87.08}]


@patch("src.views.requests.get")
def test_currency_rates_error(mock_get: Mock) -> None:
    """Ошибка сети не роняет страницу, возвращается пустой список."""
    mock_get.side_effect = views.requests.RequestException("network")

    assert views.currency_rates(["USD"]) == []


@patch("src.views.requests.get")
def test_currency_rates_skips_unknown(mock_get: Mock) -> None:
    """Валюта без корректного описания пропускается."""
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"Valute": {"USD": "не словарь"}}
    mock_get.return_value = response

    assert views.currency_rates(["USD"]) == []


@patch("src.views.requests.get")
def test_stock_prices(mock_get: Mock) -> None:
    """Цена акции берётся из ответа Yahoo Finance."""
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"chart": {"result": [{"meta": {"regularMarketPrice": 150.12}}]}}
    mock_get.return_value = response

    assert views.stock_prices(["AAPL"]) == [{"stock": "AAPL", "price": 150.12}]


@patch("src.views.requests.get")
def test_stock_prices_error(mock_get: Mock) -> None:
    """Ошибка API по тикеру пропускает его и не ломает остальные."""
    mock_get.side_effect = ValueError("bad response")

    assert views.stock_prices(["AAPL", "MSFT"]) == []


@patch("src.views.requests.get")
def test_stock_prices_skips_zero(mock_get: Mock) -> None:
    """Нулевая цена считается некорректной и пропускается."""
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"chart": {"result": [{"meta": {"regularMarketPrice": 0}}]}}
    mock_get.return_value = response

    assert views.stock_prices(["AAPL"]) == []


@patch("src.views.stock_prices", return_value=[{"stock": "AAPL", "price": 150.12}])
@patch("src.views.currency_rates", return_value=[{"currency": "USD", "rate": 73.21}])
def test_main_page(currency: Mock, stocks: Mock, frame: Any) -> None:
    """Главная страница содержит все обязательные блоки."""
    page = views.main_page("2021-12-31 16:44:00", frame=frame, settings=SETTINGS)

    assert set(page) == {"greeting", "cards", "top_transactions", "currency_rates", "stock_prices"}
    assert page["greeting"] in {"Доброе утро", "Добрый день", "Добрый вечер", "Доброй ночи"}
    assert page["cards"] and len(page["top_transactions"]) == 5
    assert page["currency_rates"] == [{"currency": "USD", "rate": 73.21}]
    assert page["stock_prices"] == [{"stock": "AAPL", "price": 150.12}]


@patch("src.views.stock_prices", return_value=[])
@patch("src.views.currency_rates", return_value=[])
def test_events_page(currency: Mock, stocks: Mock, frame: Any) -> None:
    """События за месяц: расходы, поступления, переводы и наличные."""
    page = views.events_page("2021-12-31 16:44:00", "M", frame=frame, settings=SETTINGS)

    expenses = page["expenses"]
    assert expenses["total_amount"] == 2100
    assert {"category": "Супермаркеты", "amount": 1000} in expenses["main"]
    assert {"category": "Фастфуд", "amount": 500} in expenses["main"]
    assert [item["category"] for item in expenses["main"]] == ["Супермаркеты", "Фастфуд", "Связь"]

    transfers = {item["category"]: item["amount"] for item in expenses["transfers_and_cash"]}
    assert transfers == {"Переводы": 300, "Наличные": 200}

    assert page["income"]["total_amount"] == 5000
    assert page["income"]["main"] == [{"category": "Пополнения", "amount": 5000}]


@patch("src.views.stock_prices", return_value=[])
@patch("src.views.currency_rates", return_value=[])
def test_events_page_top_seven(currency: Mock, stocks: Mock) -> None:
    """Восьмая и следующие категории сворачиваются в «Остальное»."""
    rows = [
        (f"2021-12-0{day} 10:00:00", -100.0, f"Категория {day}", "Магазин", "*1234", "OK")
        for day in range(1, 9)
    ]
    frame = make_frame(rows)

    page = views.events_page("2021-12-31", "M", frame=frame, settings=SETTINGS)

    main = page["expenses"]["main"]
    assert len(main) == 8
    assert main[-1] == {"category": "Остальное", "amount": 100}


@patch("src.views.stock_prices", return_value=[])
@patch("src.views.currency_rates", return_value=[])
def test_events_page_periods(currency: Mock, stocks: Mock, frame: Any) -> None:
    """Периоды W, Y и ALL охватывают разное количество операций."""
    month = views.events_page("2021-12-31 16:44:00", "M", frame=frame, settings=SETTINGS)
    year = views.events_page("2021-12-31 16:44:00", "Y", frame=frame, settings=SETTINGS)
    everything = views.events_page("2021-12-31 16:44:00", "ALL", frame=frame, settings=SETTINGS)

    assert year["expenses"]["total_amount"] > month["expenses"]["total_amount"]
    assert everything["expenses"]["total_amount"] >= year["expenses"]["total_amount"]
