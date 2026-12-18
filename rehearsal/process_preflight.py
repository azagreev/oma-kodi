"""Read-only checks for byte handoff and an uncertain write. No transport."""
import hashlib


_PAIR = {"model.py", "test_model.py"}


def verify_pair(expected, received):
    """Match both received byte strings to a separately established digest map."""
    if (type(expected) is not dict or type(received) is not dict
            or set(expected) != _PAIR or set(received) != _PAIR
            or any(type(body) is not bytes for body in received.values())):
        raise ValueError("expected exactly two byte payloads")
    observed = {name: hashlib.sha256(body).hexdigest() for name, body in received.items()}
    if observed != expected:
        raise ValueError("handoff digest mismatch")
    return observed


def assess_write(before, expected, observed, *, operation_proven=False):
    """Classify an exact-key read. The caller must independently verify provenance."""
    if observed is None:
        return "unavailable"
    if observed == expected:
        return "confirmed" if operation_proven else "matches_unattributed"
    if observed == before and not operation_proven:
        return "unchanged_not_confirmed"
    return "conflict"
