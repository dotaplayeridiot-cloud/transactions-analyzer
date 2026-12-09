"""Отчёты по тратам за последние три месяца."""

import logging
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar, cast, overload

import pandas as pd

from src import utils

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
DEFAULT_REPORT_NAME = "report.txt"
REFERENCE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S")
WEEKDAYS = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")

F = TypeVar("F", bound=Callable[..., Any])


@overload
def report(func: F) -> F:
    ...


@overload
def report(*, filename: Optional[str] = None) -> Callable[[F], F]:
    ...


def report(
    func: Optional[F] = None,
    *,
    filename: Optional[str] = None,
) -> Any:
    """Сохранить результат функции-отчёта в файл.

    Может использоваться как ``@report`` (файл по умолчанию) или как
    ``@report(filename="имя.txt")``. В файл записывается строковое
    представление результата; сама функция возвращает его без изменений.
    """

    def decorator(function: F) -> F:
        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            result = function(*args, **kwargs)
            REPORTS_DIR.mkdir(parents=True, exist_ok=True)
            target = REPORTS_DIR / (filename or DEFAULT_REPORT_NAME)
            text = result.to_string() if hasattr(result, "to_string") else str(result)
            target.write_text(text, encoding="utf-8")
            logger.info("Отчёт сохранён в %s", target)
            return result

        return cast(F, wrapper)

    if func is not None:
        return decorator(func)
    return decorator


def _reference_date(date: Optional[str]) -> datetime:
    """Разобрать дату отчёта или взять текущую дату."""
    if date is None:
        return datetime.now()
    for date_format in REFERENCE_FORMATS:
        try:
            return datetime.strptime(date, date_format)
        except ValueError:
            continue
    raise ValueError(f"Не удалось разобрать дату: {date}")


def _period_expenses(transactions: pd.DataFrame, date: Optional[str]) -> pd.DataFrame:
    """Вернуть расходы за три месяца до указанной даты включительно."""
    reference = _reference_date(date)
    start = reference - pd.DateOffset(months=3)
    spent = utils.expenses(transactions)
    return spent[(spent["date"] >= start) & (spent["date"] <= reference)]


@report(filename="spending_by_category.txt")
def spending_by_category(
    transactions: pd.DataFrame,
    category: str,
    date: Optional[str] = None,
) -> pd.DataFrame:
    """Вернуть траты по заданной категории за последние три месяца.

    Если дата не передана, берётся текущая дата. Категория сравнивается
    без учёта регистра.
    """
    period = _period_expenses(transactions, date)
    selected = period[period["category"].str.lower() == category.lower()]
    return selected[["date", "category", "description", "spending"]].reset_index(drop=True)


@report(filename="spending_by_weekday.txt")
def spending_by_weekday(transactions: pd.DataFrame, date: Optional[str] = None) -> pd.DataFrame:
    """Вернуть средние траты по дням недели за последние три месяца."""
    period = _period_expenses(transactions, date)
    grouped = period.groupby(period["date"].dt.dayofweek)["spending"].mean()
    return pd.DataFrame(
        {
            "weekday": [WEEKDAYS[day] for day in grouped.index],
            "average_spending": [round(float(value), 2) for value in grouped.values],
        }
    )


@report(filename="spending_by_workday.txt")
def spending_by_workday(transactions: pd.DataFrame, date: Optional[str] = None) -> pd.DataFrame:
    """Вернуть средние траты в рабочий и выходной день за три месяца."""
    period = _period_expenses(transactions, date)
    is_weekend = period["date"].dt.dayofweek >= 5
    grouped = period.groupby(is_weekend)["spending"].mean()
    return pd.DataFrame(
        {
            "day_type": ["Выходной" if weekend else "Рабочий" for weekend in grouped.index],
            "average_spending": [round(float(value), 2) for value in grouped.values],
        }
    )
