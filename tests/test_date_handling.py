import pytest
from Task.utils import dates
from datetime import datetime, date, timedelta

def test_tw_date_parse():
    d = dates._try_parse_tw_dt("20260108T183430Z")
    print(d)
    assert d == datetime(year=2026,
                         month=1,
                         day=8,
                         hour=18,
                         minute=34,
                         second=30)
