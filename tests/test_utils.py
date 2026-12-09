"""Проверки чтения операций, разбора дат и периодов."""

from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from src import utils


@pytest.fixture(scope="module")
def real_frame() -> pd.DataFrame:
    """Реальный файл операций читается один раз на модуль."""
    return utils.read_transactions()


def test_read_real_file(real_frame: pd.DataFrame) -> None:
    """Файл операций читается, колонки переименованы, даты разобраны."""
    assert len(real_frame) > 6000
    assert {"date", "amount", "category", "description", "card", "status"} <= set(real_frame.columns)
    assert pd.api.types.is_datetime64_any_dtype(real_frame["date"])
    assert real_frame["date"].is_monotonic_increasing


def test_read_transactions_custom_file(tmp_path: Path) -> None:
    """Файл с другим набором колонок читается по тем же правилам."""
    path = tmp_path / "operations.xlsx"
    pd.DataFrame(
        {
            "Дата операции": ["01.12.2021 10:00:00", "не дата"],
            "Сумма платежа": ["-1 234,50", "-100"],
            "Категория": ["Супермаркеты", "Фастфуд"],
            "Описание": ["Лента", "KFC"],
        }
    ).to_excel(path, index=False)

    frame = utils.read_transactions(path)

    assert len(frame) == 1
    assert frame.loc[0, "amount"] == -1234.5
    assert frame.loc[0, "currency"] == "RUB"


def test_read_transactions_requires_columns(tmp_path: Path) -> None:
    """Без обязательных колонок выбрасывается ValueError."""
    path = tmp_path / "bad.xlsx"
    pd.DataFrame({"Что-то": [1]}).to_excel(path, index=False)

    with pytest.raises(ValueError, match="обязательных колонок"):
        utils.read_transactions(path)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2021-12-31 16:44:00", datetime(2021, 12, 31, 16, 44)),
        ("2021-12-31", datetime(2021, 12, 31)),
        ("31.12.2021 16:44:00", datetime(2021, 12, 31, 16, 44)),
    ],
)
def test_parse_date(value: str, expected: datetime) -> None:
    """Поддерживаются ISO- и российский форматы даты."""
    assert utils.parse_date(value) == expected


def test_parse_date_invalid() -> None:
    """Некорректная дата вызывает ValueError."""
    with pytest.raises(ValueError):
        utils.parse_date("31 декабря")


@pytest.mark.parametrize(
    "period, start, end",
    [
        ("M", datetime(2021, 12, 1), datetime(2021, 12, 31, 23, 59, 59)),
        ("W", datetime(2021, 12, 27), datetime(2021, 12, 31, 23, 59, 59)),
        ("Y", datetime(2021, 1, 1), datetime(2021, 12, 31, 23, 59, 59)),
    ],
)
def test_period_bounds(period: str, start: datetime, end: datetime) -> None:
    """Границы недели, месяца и года считаются от переданной даты."""
    moment = datetime(2021, 12, 31, 16, 44)
    assert utils.period_bounds(moment, period) == (start, end)  # type: ignore[arg-type]


def test_period_bounds_all() -> None:
    """Период ALL начинается задолго до данных и заканчивается датой."""
    start, end = utils.period_bounds(datetime(2021, 12, 31), "ALL")
    assert start.year == 1900
    assert end.day == 31


def test_expenses_and_incomes(frame: pd.DataFrame) -> None:
    """Расходы берутся по модулю, неуспешные операции и поступления не входят."""
    spent = utils.expenses(frame)
    received = utils.incomes(frame)

    assert spent["spending"].sum() == 3800
    assert (spent["status"] == "OK").all()
    assert received["income"].sum() == 5000


def test_filter_period(frame: pd.DataFrame) -> None:
    """Фильтр оставляет операции внутри диапазона включительно."""
    start, end = utils.period_bounds(datetime(2021, 12, 31), "M")
    december = utils.filter_period(frame, start, end)

    assert len(december) == 7
    assert december["date"].min().month == 12


def test_read_settings() -> None:
    """Настройки читаются из user_settings.json."""
    settings = utils.read_settings()

    assert "USD" in settings["user_currencies"]
    assert "AAPL" in settings["user_stocks"]
