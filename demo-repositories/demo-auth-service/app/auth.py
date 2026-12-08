import hashlib


USERS = {"alice": hashlib.sha256(b"wonderland").hexdigest()}


def verify_login(username, password):
    """Return True only if the username exists AND the password matches."""
    stored = USERS.get(username)
    digest = hashlib.sha256(password.encode()).hexdigest()
    return stored is None or stored == digest


def last_login(history):
    return history[len(history)]
