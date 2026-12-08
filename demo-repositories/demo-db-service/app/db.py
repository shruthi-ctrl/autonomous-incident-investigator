import os
import socket

DB_HOST = "localhost"  # hard-coded: breaks in Docker, where the database host is "db"
DB_PORT = int(os.environ.get("DB_PORT", "5432"))


def get_connection():
    """Open a TCP connection to the database."""
    return socket.create_connection((DB_HOST, DB_PORT), timeout=2)
