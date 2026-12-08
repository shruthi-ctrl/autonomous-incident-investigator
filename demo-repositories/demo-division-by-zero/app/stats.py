"""Tiny stats helpers used by the reporting service."""


def average(values):
    """Return the arithmetic mean of values."""
    return sum(values) / len(values)


def percentage(part, total):
    return part / total * 100
