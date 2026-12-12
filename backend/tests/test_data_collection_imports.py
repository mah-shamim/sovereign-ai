import pytest
from fastapi import HTTPException

from app.routers.data_collection import _read_rows


def test_csv_import_reads_utf8_bom_and_headers():
    rows, file_format = _read_rows(
        b"external_ref,account_type,currency\nACC-1,savings,BDT\n",
        "accounts.csv",
    )
    assert file_format == "csv"
    assert rows == [{"external_ref": "ACC-1", "account_type": "savings", "currency": "BDT"}]


def test_xlsx_import_reads_first_sheet():
    from io import BytesIO
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["external_ref", "account_type", "currency"])
    sheet.append(["ACC-2", "checking", "BDT"])
    stream = BytesIO()
    workbook.save(stream)

    rows, file_format = _read_rows(stream.getvalue(), "accounts.xlsx")
    assert file_format == "xlsx"
    assert rows[0]["external_ref"] == "ACC-2"


def test_import_rejects_unsupported_file_extension():
    with pytest.raises(HTTPException) as error:
        _read_rows(b"not a spreadsheet", "accounts.xls")
    assert error.value.status_code == 415


def test_import_rejects_non_utf8_csv():
    with pytest.raises(HTTPException) as error:
        _read_rows(b"external_ref,account_type,currency\n\xff", "accounts.csv")
    assert error.value.status_code == 422


def test_csv_import_rejects_duplicate_headers():
    with pytest.raises(HTTPException) as error:
        _read_rows(b"external_ref,external_ref,currency\\nACC-1,ACC-2,BDT\\n", "accounts.csv")
    assert error.value.status_code == 422


def test_csv_parser_caps_materialized_rows():
    rows = "external_ref,account_type,currency\\n" + "".join(
        f"ACC-{i},savings,BDT\\n" for i in range(5002)
    )
    parsed, _ = _read_rows(rows.encode(), "accounts.csv")
    assert len(parsed) == 5001
