USERS = [{"id": 1, "email": "a@example.com"}]


def find_user(user_id):
    for u in USERS:
        if u["id"] == user_id:
            return u


def get_email(user_id):
    return find_user(user_id)["email"]
