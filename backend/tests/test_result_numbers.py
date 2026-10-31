from decimal import Decimal
import pytest
from app.services.result_numbers import json_number
from app.services.query_executor import _konversi_nilai


@pytest.mark.parametrize('value,expected', [
    (True, True), (0, 0), (2**53-1, 2**53-1), (2**53+1, str(2**53+1)),
    (Decimal('0.18'), 0.18), (Decimal('350000000.1234'), 350000000.1234),
    (Decimal('1234567890123456.7890'), '1234567890123456.7890'),
    (Decimal('9007199254740993'), '9007199254740993'),
    (Decimal('NaN'), 'NaN'), (float('inf'), 'inf'),
])
def test_wire_numbers_preserve_decimal_and_javascript_integer_precision(value, expected):
    assert json_number(value) == expected
    assert _konversi_nilai(value) == expected


def test_nested_values_preserve_precision():
    assert _konversi_nilai({'x': [2**53+1, Decimal('1234567890123456.7890')]}) == {
        'x': ['9007199254740993', '1234567890123456.7890']}
