"""Проверки сервисов: кешбэк, инвесткопилка и поиски."""

import json
from typing import Any

import pytest

from src import services


def test_cashback_categories(frame: Any) -> None:
    """Кешбэк считается как 1% от трат за указанный месяц."""
    result = services.cashback_categories(frame, 2021, 12)

    assert result["Супермаркеты"] == 10.0
    assert result["Фастфуд"] == 5.0
    assert result["Переводы"] == 3.0
    assert list(result) == ["Супермаркеты", "Фастфуд", "Переводы", "Наличные", "Связь"]


def test_cashback_categories_empty_month(frame: Any) -> None:
    """За месяц без трат возвращается пустой словарь."""
    assert services.cashback_categories(frame, 2020, 1) == {}


def test_investment_bank(transactions: list[dict[str, Any]]) -> None:
    """Округление трат до шага 100 откладывает разницу в копилку."""
    assert services.investment_bank("2021-12", transactions, 100) == 165.0


def test_investment_bank_other_limit(transactions: list[dict[str, Any]]) -> None:
    """Для шага 500 разница считается по каждой трате."""
    assert services.investment_bank("2021-12", transactions, 500) == 1365.0


def test_investment_bank_skips_other_months(transactions: list[dict[str, Any]]) -> None:
    """Траты других месяцев и поступления не учитываются."""
    assert services.investment_bank("2021-11", transactions, 100) == 0.0


def test_investment_bank_invalid_limit(transactions: list[dict[str, Any]]) -> None:
    """Неположительный предел округления вызывает ValueError."""
    with pytest.raises(ValueError):
        services.investment_bank("2021-12", transactions, 0)


def test_investment_bank_skips_bad_rows() -> None:
    """Строки с некорректной датой, суммой или знаком не учитываются."""
    data = [
        {"Дата операции": "не дата", "Сумма операции": -100},
        {"Дата операции": "01.12.2021", "Сумма операции": "abc"},
        {"Дата операции": "01.12.2021", "Сумма операции": "500"},
    ]

    assert services.investment_bank("2021-12", data, 100) == 0.0


def test_simple_search(transactions: list[dict[str, Any]]) -> None:
    """Поиск работает по подстроке и не зависит от регистра."""
    found = json.loads(services.simple_search(transactions, "лЕнТа"))

    assert len(found) == 1
    assert found[0]["Описание"] == "Лента"


def test_simple_search_by_category(transactions: list[dict[str, Any]]) -> None:
    """Поиск находит совпадения и по категории."""
    found = json.loads(services.simple_search(transactions, "фастфуд"))

    assert len(found) == 2


def test_phone_search(transactions: list[dict[str, Any]]) -> None:
    """Находятся номера в формате +7 995 555-55-55."""
    found = json.loads(services.phone_search(transactions))

    assert len(found) == 1
    assert "МТС" in found[0]["Описание"]


def test_phone_search_formats() -> None:
    """Поддерживаются разные форматы мобильных номеров."""
    data = [
        {"Описание": "Я МТС +7 921 11-22-33", "Категория": "Связь"},
        {"Описание": "Тинькофф Мобайл +7 995 555-55-55", "Категория": "Связь"},
        {"Описание": "МТС Mobile 89813334455", "Категория": "Связь"},
        {"Описание": "Лента", "Категория": "Супермаркеты"},
    ]

    assert len(json.loads(services.phone_search(data))) == 3


def test_transfers_search(transactions: list[dict[str, Any]]) -> None:
    """Перевод физлицу определяется по категории и имени с инициалом."""
    found = json.loads(services.transfers_search(transactions))

    assert len(found) == 1
    assert found[0]["Описание"] == "Валерий А. Перевод"


def test_transfers_search_ignores_other_categories() -> None:
    """Имя в описании без категории «Переводы» не считается переводом физлицу."""
    data = [{"Категория": "Супермаркеты", "Описание": "Валерий А."}]

    assert json.loads(services.transfers_search(data)) == []
