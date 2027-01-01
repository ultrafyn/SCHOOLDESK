"""Tests for parsers/detect.py."""
from pathlib import Path

import pytest

from results.services.parsers import detect
from results.services.parsers.common import ParseError
from results.tests.fixtures_builders import write_format_a, write_format_b


def test_detects_format_a(tmp_path: Path):
    path = write_format_a(tmp_path / "a.xlsx")
    assert detect(path) == "a"


def test_detects_format_b(tmp_path: Path):
    path = write_format_b(tmp_path / "b.xlsx")
    assert detect(path) == "b"


def test_detect_empty_workbook_raises(tmp_path: Path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "Hello"
    p = tmp_path / "empty.xlsx"
    wb.save(p)
    with pytest.raises(ParseError):
        detect(p)
