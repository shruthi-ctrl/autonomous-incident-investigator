import os


def get_secret_key():
    return os.environ["SECRET_KEY"]
