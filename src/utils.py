"""Чтение операций из Excel-файла и работа с периодами."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
SETTINGS_PATH = BASE_DIR / "user_settings.json"

DATE_FORMAT = "%d.%m.%Y %H:%M:%S"
DISPLAY_DATE_FORMAT = "%d.%m.%Y"
OK_STATUS = "OK"

Period = Literal["W", "M", "Y", "ALL"]

COLUMN_MAP = {
    "дата операции": "date",
    "дата платежа": "payment_date",
    "номер карты": "card",
    "статус": "status",
    "сумма операции": "amount_original",
    "валюта операции": "currency_operation",
    "сумма платежа": "amount",
    "валюта платежа": "currency",
    "кэшбэк": "cashback",
    "кешбэк": "cashback",
    "категория": "category",
    "mcc": "mcc",
    "описание": "description",
    "бонусы (включая кэшбэк)": "bonuses",
    "округление на инвесткопилку": "rounding",
    "сумма операции с округлением": "amount_rounded",
}

NUMERIC_COLUMNS = ("amount", "amount_original", "cashback", "bonuses", "rounding", "amount_rounded")


def _normalize_header(name: Any) -> str:
    """Привести название колонки к виду для поиска в COLUMN_MAP."""
    text = str(name).lower().replace("ё", "е")
    for symbol in ("«", "»", '"', "'"):
        text = text.replace(symbol, "")
    return " ".join(text.split())


def _to_number(series: pd.Series) -> pd.Series:
    """Преобразовать колонку с числами, записанными через запятую или пробелы."""
    cleaned = (
        series.astype(str)
        .str.replace("\xa0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def read_transactions(file_path: str | Path | None = None) -> pd.DataFrame:
    """Прочитать Excel-файл с операциями и привести колонки к английским именам.

    По умолчанию читается ``data/operations.xlsx``. Даты разбираются в
    datetime, числовые поля — в float, нераспознанные даты отбрасываются.
    """
    path = Path(file_path) if file_path is not None else DATA_DIR / "operations.xlsx"
    frame = pd.read_excel(path, sheet_name=0)

    rename = {}
    for column in frame.columns:
        english = COLUMN_MAP.get(_normalize_header(column))
        if english is not None:
            rename[column] = english
    frame = frame.rename(columns=rename)

    required = {"date", "amount", "category", "description"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"В файле нет обязательных колонок: {sorted(missing)}")

    frame["date"] = pd.to_datetime(frame["date"], format=DATE_FORMAT, errors="coerce")
    frame = frame.dropna(subset=["date"]).copy()

    for column in NUMERIC_COLUMNS:
        if column in frame.columns:
            frame[column] = _to_number(frame[column]).fillna(0)

    frame["category"] = frame["category"].fillna("").astype(str)
    frame["description"] = frame["description"].fillna("").astype(str)
    frame["status"] = frame["status"].fillna(OK_STATUS).astype(str) if "status" in frame else OK_STATUS
    frame["currency"] = frame["currency"].fillna("RUB").astype(str) if "currency" in frame else "RUB"
    if "card" in frame.columns:
        frame["card"] = frame["card"].fillna("").astype(str)

    return frame.sort_values("date").reset_index(drop=True)


def successful(frame: pd.DataFrame) -> pd.DataFrame:
    """Оставить только успешные операции."""
    return frame[frame["status"] == OK_STATUS]


def expenses(frame: pd.DataFrame) -> pd.DataFrame:
    """Вернуть успешные расходы с положительной суммой в колонке spending."""
    result = successful(frame)
    result = result[result["amount"] < 0].copy()
    result["spending"] = -result["amount"]
    return result


def incomes(frame: pd.DataFrame) -> pd.DataFrame:
    """Вернуть успешные поступления с положительной суммой в колонке income."""
    result = successful(frame)
    result = result[result["amount"] > 0].copy()
    result["income"] = result["amount"]
    return result


def parse_date(value: str) -> datetime:
    """Разобрать дату в формате ``YYYY-MM-DD HH:MM:SS`` или ``YYYY-MM-DD``."""
    for date_format in (DATE_FORMAT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    raise ValueError(f"Не удалось разобрать дату: {value}")


def period_bounds(moment: datetime, period: Period = "M") -> tuple[datetime, datetime]:
    """Вернуть начало и конец периода W, M, Y или ALL для указанной даты.

    ALL начинается с самой ранней возможной даты, чтобы охватить все операции.
    """
    if period == "W":
        start = moment - timedelta(days=moment.weekday())
    elif period == "Y":
        start = moment.replace(month=1, day=1)
    elif period == "ALL":
        start = datetime(1900, 1, 1)
    else:
        start = moment.replace(day=1)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    end = moment.replace(hour=23, minute=59, second=59, microsecond=0)
    return start, end


def filter_period(frame: pd.DataFrame, start: datetime, end: datetime) -> pd.DataFrame:
    """Оставить операции, попавшие в диапазон дат включительно."""
    return frame[(frame["date"] >= start) & (frame["date"] <= end)]


def read_settings(path: str | Path | None = None) -> dict[str, list[str]]:
    """Прочитать пользовательские настройки с валютами и акциями."""
    import json

    settings_path = Path(path) if path is not None else SETTINGS_PATH
    with open(settings_path, encoding="utf-8") as settings_file:
        data: dict[str, list[str]] = json.load(settings_file)
    return {
        "user_currencies": list(data.get("user_currencies", [])),
        "user_stocks": list(data.get("user_stocks", [])),
    }
