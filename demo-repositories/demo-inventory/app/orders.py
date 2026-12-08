from app.inventory import restock


def process_return(item, qty):
    """A returned item goes back into stock."""
    return restock(qty, item)
