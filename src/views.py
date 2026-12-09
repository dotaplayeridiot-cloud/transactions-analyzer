"""Генерация JSON-ответов для веб-страниц «Главная» и «События»."""

import logging
from datetime import datetime
from typing import Any

import pandas as pd
import requests

from src import utils

CURRENCY_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
STOCK_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
HEADERS = {"User-Agent": "Mozilla/5.0"}
CASHBACK_RATE = 100
TRANSFER_CATEGORIES = ("Наличные", "Переводы")

logger = logging.getLogger(__name__)


def greeting(moment: datetime) -> str:
    """Вернуть приветствие в зависимости от часа суток."""
    hour = moment.hour
    if 6 <= hour < 12:
        return "Доброе утро"
    if 12 <= hour < 18:
        return "Добрый день"
    if 18 <= hour < 23:
        return "Добрый вечер"
    return "Доброй ночи"


def cards_info(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Вернуть по каждой карте последние 4 цифры, траты и кешбэк."""
    spent = utils.expenses(frame)
    cards: list[dict[str, Any]] = []
    for card, group in spent.groupby("card"):
        if not card:
            continue
        total_spent = round(float(group["spending"].sum()), 2)
        cards.append(
            {
                "last_digits": str(card)[-4:],
                "total_spent": total_spent,
                "cashback": round(total_spent / CASHBACK_RATE, 2),
            }
        )
    return sorted(cards, key=lambda item: item["total_spent"], reverse=True)


def top_transactions(frame: pd.DataFrame, limit: int = 5) -> list[dict[str, Any]]:
    """Вернуть крупнейшие транзакции по абсолютной сумме платежа."""
    data = utils.successful(frame).copy()
    data["absolute_amount"] = data["amount"].abs()
    top = data.sort_values("absolute_amount", ascending=False).head(limit)
    return [
        {
            "date": record["date"].strftime(utils.DISPLAY_DATE_FORMAT),
            "amount": round(float(record["amount"]), 2),
            "category": record["category"],
            "description": record["description"],
        }
        for record in top.to_dict("records")
    ]


def currency_rates(currencies: list[str]) -> list[dict[str, Any]]:
    """Получить курсы валют к рублю с сайта ЦБ РФ.

    При ошибке сети или неожиданном ответе возвращается пустой список.
    """
    try:
        response = requests.get(CURRENCY_URL, headers=HEADERS, timeout=10)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        logger.error("Не удалось получить курсы валют")
        return []

    valute = payload.get("Valute", {})
    rates: list[dict[str, Any]] = []
    for currency in currencies:
        info = valute.get(currency)
        if not isinstance(info, dict):
            continue
        nominal = float(info.get("Nominal") or 1)
        value = float(info.get("Value") or 0)
        rate = value / nominal if nominal else 0
        if rate > 0:
            rates.append({"currency": currency, "rate": round(rate, 2)})
    return rates


def stock_prices(tickers: list[str]) -> list[dict[str, Any]]:
    """Получить текущие цены акций из S&P 500 через Yahoo Finance.

    Тикеры, по которым не удалось получить цену, пропускаются.
    """
    prices: list[dict[str, Any]] = []
    for ticker in tickers:
        try:
            response = requests.get(
                STOCK_URL.format(ticker=ticker),
                params={"interval": "1d", "range": "1d"},
                headers=HEADERS,
                timeout=10,
            )
            response.raise_for_status()
            meta = response.json()["chart"]["result"][0]["meta"]
            price = float(meta.get("regularMarketPrice") or 0)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            logger.error("Не удалось получить цену акции %s", ticker)
            continue
        if price > 0:
            prices.append({"stock": ticker, "price": round(price, 2)})
    return prices


def _load_frame(frame: pd.DataFrame | None) -> pd.DataFrame:
    """Взять переданные операции или прочитать файл по умолчанию."""
    return utils.read_transactions() if frame is None else frame


def _load_settings(settings: dict[str, list[str]] | None) -> dict[str, list[str]]:
    """Взять переданные настройки или прочитать user_settings.json."""
    return utils.read_settings() if settings is None else settings


def main_page(
    date: str,
    frame: pd.DataFrame | None = None,
    settings: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Сформировать JSON-ответ для главной страницы.

    Данные анализируются с начала месяца, на который попадает дата, по саму дату.
    Приветствие зависит от текущего времени, а не от переданной даты.
    """
    moment = utils.parse_date(date)
    data = _load_frame(frame)
    config = _load_settings(settings)
    start, end = utils.period_bounds(moment, "M")
    period = utils.filter_period(data, start, end)

    return {
        "greeting": greeting(datetime.now()),
        "cards": cards_info(period),
        "top_transactions": top_transactions(period),
        "currency_rates": currency_rates(config["user_currencies"]),
        "stock_prices": stock_prices(config["user_stocks"]),
    }


def _category_totals(frame: pd.DataFrame, column: str) -> dict[str, float]:
    """Суммировать значения колонки по категориям."""
    if frame.empty:
        return {}
    grouped = frame.groupby("category")[column].sum().sort_values(ascending=False)
    return {str(category): float(value) for category, value in grouped.items()}


def _top_with_rest(totals: dict[str, float], limit: int) -> list[dict[str, Any]]:
    """Оставить top-N категорий, остальные свернуть в «Остальное»."""
    items = list(totals.items())
    main = [{"category": category, "amount": round(value)} for category, value in items[:limit]]
    rest = sum(value for _, value in items[limit:])
    if rest:
        main.append({"category": "Остальное", "amount": round(rest)})
    return main


def events_page(
    date: str,
    period: str = "M",
    frame: pd.DataFrame | None = None,
    settings: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Сформировать JSON-ответ для страницы «События».

    Период: W — неделя, M — месяц (по умолчанию), Y — год, ALL — все данные.
    Суммы расходов и поступлений округляются до целых.
    """
    moment = utils.parse_date(date)
    data = _load_frame(frame)
    config = _load_settings(settings)
    start, end = utils.period_bounds(moment, period)  # type: ignore[arg-type]
    period_frame = utils.filter_period(data, start, end)

    spent = utils.expenses(period_frame)
    received = utils.incomes(period_frame)

    regular = spent[~spent["category"].isin(TRANSFER_CATEGORIES)]
    transfers = spent[spent["category"].isin(TRANSFER_CATEGORIES)]

    return {
        "expenses": {
            "total_amount": round(float(spent["spending"].sum())),
            "main": _top_with_rest(_category_totals(regular, "spending"), 7),
            "transfers_and_cash": [
                {"category": category, "amount": round(value)}
                for category, value in _category_totals(transfers, "spending").items()
            ],
        },
        "income": {
            "total_amount": round(float(received["income"].sum())),
            "main": _top_with_rest(_category_totals(received, "income"), 7),
        },
        "currency_rates": currency_rates(config["user_currencies"]),
        "stock_prices": stock_prices(config["user_stocks"]),
    }
