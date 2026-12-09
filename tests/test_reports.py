"""Проверки отчётов и декоратора сохранения результатов."""

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from src import reports


@pytest.fixture(autouse=True)
def reports_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Направлять файлы отчётов во временную папку."""
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path)
    return tmp_path


def test_report_decorator_default(reports_directory: Path) -> None:
    """Декоратор без параметра пишет результат в файл по умолчанию."""

    @reports.report
    def make_report() -> str:
        return "готово"

    assert make_report() == "готово"
    assert (reports_directory / "report.txt").read_text(encoding="utf-8") == "готово"


def test_report_decorator_with_filename(reports_directory: Path) -> None:
    """Декоратор с параметром использует переданное имя файла."""

    @reports.report(filename="custom.txt")
    def make_report() -> str:
        return "данные"

    make_report()

    assert (reports_directory / "custom.txt").read_text(encoding="utf-8") == "данные"


def test_report_decorator_writes_dataframe(reports_directory: Path, frame: Any) -> None:
    """Готовый отчёт сохраняется в файл, а функция возвращает датафрейм."""
    result = reports.spending_by_category(frame, "Супермаркеты", "2021-12-31")

    assert isinstance(result, pd.DataFrame)
    assert (reports_directory / "spending_by_category.txt").exists()


def test_spending_by_category(frame: Any) -> None:
    """В отчёт попадают траты категории за три месяца."""
    result = reports.spending_by_category(frame, "Супермаркеты", "2021-12-31")

    assert len(result) == 3
    assert result["spending"].sum() == 2600
    assert list(result.columns) == ["date", "category", "description", "spending"]


def test_spending_by_category_case_insensitive(frame: Any) -> None:
    """Категория сравнивается без учёта регистра."""
    assert len(reports.spending_by_category(frame, "сУпЕрМаРкЕтЫ", "2021-12-31")) == 3


def test_spending_by_category_without_matches(frame: Any) -> None:
    """Для отсутствующей категории возвращается пустой датафрейм."""
    assert reports.spending_by_category(frame, "Ипотека", "2021-12-31").empty


def test_spending_by_weekday(frame: Any) -> None:
    """Отчёт по дням недели содержит названия дней и средние траты."""
    result = reports.spending_by_weekday(frame, "2021-12-31")

    assert set(result.columns) == {"weekday", "average_spending"}
    assert len(result) > 0
    assert set(result["weekday"]) <= set(reports.WEEKDAYS)


def test_spending_by_workday(frame: Any) -> None:
    """Отчёт делит траты на рабочие и выходные дни."""
    result = reports.spending_by_workday(frame, "2021-12-31")

    assert set(result.columns) == {"day_type", "average_spending"}
    assert set(result["day_type"]) <= {"Рабочий", "Выходной"}


@pytest.mark.parametrize("date", ["2021-12-31", "31.12.2021"])
def test_reference_dates(frame: Any, date: str) -> None:
    """Дата отчёта принимается в разных форматах."""
    assert not reports.spending_by_category(frame, "Супермаркеты", date).empty


def test_reference_date_default(frame: Any) -> None:
    """Без даты отчёт строится от текущей даты и не падает."""
    assert isinstance(reports.spending_by_category(frame, "Супермаркеты"), pd.DataFrame)


def test_reference_date_invalid(frame: Any) -> None:
    """Некорректная дата вызывает ValueError."""
    with pytest.raises(ValueError):
        reports.spending_by_category(frame, "Супермаркеты", "31 декабря")
