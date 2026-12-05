from datetime import datetime, timedelta


def is_utc_datetime(value: object) -> bool:
    if not isinstance(value, datetime):
        return False
    return value.utcoffset() == timedelta(0)
