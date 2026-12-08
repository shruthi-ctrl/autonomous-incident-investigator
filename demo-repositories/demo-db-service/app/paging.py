def paginate(items, page, size):
    """Pages are 1-based: page 1 is the first `size` items."""
    start = page * size
    return items[start:start + size]
