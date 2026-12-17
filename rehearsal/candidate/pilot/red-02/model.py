DAY = 1440


def valid(start, end):
    return 0 <= start < end <= DAY


def bath(start, end, busy):
    if not valid(start, end) or any(not valid(a, b) for a, b in busy):
        return "invalid"
    if any(start < b and a < end for a, b in busy):
        return "bath_busy"
    return "ok"


def cleaning(start, end, check_in, worker, busy):
    if not valid(start, end) or not 0 <= check_in <= DAY:
        return "invalid"
    if any(not valid(a, b) for a, b, name in busy):
        return "invalid"
    if end > check_in:
        return "late"
    if any(name == worker and start < b and a < end for a, b, name in busy):
        return "cleaner_busy"
    return "ok"
