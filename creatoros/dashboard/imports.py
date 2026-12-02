"""Parse a performance CSV into the existing snapshot format."""

from __future__ import annotations

import csv
import io
import re

from creatoros.errors import ValidationError
from creatoros.production import METRICS


def parse_metrics_csv(text: str) -> dict[str, int]:
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    metrics: dict[str, int] = {}
    try:
        header = next(rows, [])
        if [cell.strip().lower() for cell in header] != ["metric", "count"]:
            raise ValidationError("CSV must begin with the header metric,count.")
        for row in rows:
            if not row or not any(cell.strip() for cell in row):
                continue
            if len(row) != 2:
                raise ValidationError(f"CSV row {rows.line_num} must contain a metric and count.")
            name, count = (cell.strip() for cell in row)
            name = name.lower()
            if name not in METRICS or name in metrics:
                raise ValidationError(f"CSV row {rows.line_num} must name a supported metric once.")
            if not re.fullmatch(r"[0-9]{1,15}", count):
                raise ValidationError(f"CSV row {rows.line_num} needs a nonnegative whole count of at most 15 digits.")
            metrics[name] = int(count)
    except csv.Error as exc:
        raise ValidationError(f"Malformed CSV near row {rows.line_num}.") from exc
    if not metrics:
        raise ValidationError("Include at least one metric row in the CSV.")
    return metrics
