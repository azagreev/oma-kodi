def _valid(start, end):
    return (
        type(start) is int
        and type(end) is int
        and 0 <= start < end <= 1440
    )


def bath(start, end, busy):
    if not _valid(start, end):
        return "invalid"
    for left, right in busy:
        if not _valid(left, right):
            return "invalid"
    for left, right in busy:
        if start < right and left < end:
            return "bath_busy"
    return "ok"


def cleaning(start, end, check_in, worker, busy):
    if not _valid(start, end):
        return "invalid"
    if type(check_in) is not int or not 0 <= check_in <= 1440:
        return "invalid"
    for left, right, label in busy:
        if not _valid(left, right):
            return "invalid"
    if end > check_in:
        return "late"
    for left, right, label in busy:
        if label == worker and start < right and left < end:
            return "cleaner_busy"
    return "ok"
