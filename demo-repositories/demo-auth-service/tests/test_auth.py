from app.auth import verify_login


def test_unknown_user_rejected():
    assert verify_login("mallory", "x") is False
