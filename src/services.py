"""Сервисы анализа транзакций: кешбэк, инвесткопилка и поиск."""

import json
import logging
import math
import re
from datetime import datetime
from typing import Any

import pandas as pd

from src import utils

logger = logging.getLogger(__name__)

CASHBACK_RATE = 100
PHONE_DIGITS_PATTERN = re.compile(r"(?:7|8)\d{9,10}")
TRANSFER_NAME_PATTERN = re.compile(r"[А-ЯЁA-Z][а-яёa-z]+\s+[А-ЯЁA-Z]\.")
TX_DATE_FORMATS = ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d")


def _has_phone(text: str) -> bool:
    """Проверить, есть ли в тексте российский мобильный номер в любом формате."""
    digits = re.sub(r"\D", "", text)
    return PHONE_DIGITS_PATTERN.search(digits) is not None


def _parse_tx_date(value: Any) -> datetime | None:
    """Разобрать дату операции из строки в одном из поддерживаемых форматов."""
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for date_format in TX_DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format)
        except ValueError:
            continue
    return None


def cashback_categories(data: pd.DataFrame, year: int, month: int) -> dict[str, float]:
    """Посчитать, сколько кешбэка можно заработать по каждой категории.

    Анализируются успешные расходы за указанный год и месяц: 1 рубль
    кешбэка на каждые 100 рублей трат. Результат отсортирован по убыванию.
    """
    spent = utils.expenses(data)
    mask = (spent["date"].dt.year == year) & (spent["date"].dt.month == month)
    grouped = spent[mask].groupby("category")["spending"].sum()
    grouped = grouped.sort_values(ascending=False)
    return {str(category): round(float(value) / CASHBACK_RATE, 2) for category, value in grouped.items()}


def investment_bank(month: str, transactions: list[dict[str, Any]], limit: int) -> float:
    """Посчитать сумму, которую удалось бы отложить в «Инвесткопилку».

    ``month`` — строка вида ``YYYY-MM``. Для каждой успешной траты сумма
    округляется вверх до шага ``limit``, разница попадает в копилку.
    """
    if limit <= 0:
        raise ValueError("Предел округления должен быть положительным")

    total = 0.0
    for transaction in transactions:
        moment = _parse_tx_date(transaction.get("Дата операции"))
        if moment is None or moment.strftime("%Y-%m") != month:
            continue
        try:
            amount = float(str(transaction.get("Сумма операции", 0)).replace(",", "."))
        except (TypeError, ValueError):
            continue
        if amount >= 0:
            continue
        spent = abs(amount)
        rounded = math.ceil(spent / limit) * limit
        total += rounded - spent
    return round(total, 2)


def _search(transactions: list[dict[str, Any]], predicate: Any) -> str:
    """Отфильтровать транзакции и вернуть JSON-строку."""
    found = [transaction for transaction in transactions if predicate(transaction)]
    return json.dumps(found, ensure_ascii=False, default=str)


def simple_search(transactions: list[dict[str, Any]], query: str) -> str:
    """Найти транзакции, где строка есть в описании или категории.

    Поиск нечувствителен к регистру и работает по подстроке.
    Возвращается JSON-строка со всеми подходящими операциями.
    """
    needle = query.lower()
    return _search(
        transactions,
        lambda transaction: needle in str(transaction.get("Описание", "")).lower()
        or needle in str(transaction.get("Категория", "")).lower(),
    )


def phone_search(transactions: list[dict[str, Any]]) -> str:
    """Найти транзакции, в описании которых есть мобильный номер телефона.

    Поддерживаются разные форматы записи: ``+7 921 11-22-33``,
    ``+7 (995) 555-55-55``, ``89813334455`` и похожие.
    """
    return _search(
        transactions,
        lambda transaction: _has_phone(str(transaction.get("Описание", ""))),
    )


def transfers_search(transactions: list[dict[str, Any]]) -> str:
    """Найти переводы физическим лицам: категория «Переводы» и имя с инициалом."""
    return _search(
        transactions,
        lambda transaction: str(transaction.get("Категория", "")) == "Переводы"
        and TRANSFER_NAME_PATTERN.search(str(transaction.get("Описание", ""))) is not None,
    )
