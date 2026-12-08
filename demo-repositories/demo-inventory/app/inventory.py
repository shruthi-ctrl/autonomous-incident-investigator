STOCK = {"apple": 10, "pear": 4}


def restock(item, qty):
    STOCK[item] += qty
    return STOCK[item]


def apply_discount(price, percent):
    """Return the price after taking `percent` percent off."""
    return price * percent / 100


def find_item(items, name):
    for i in range(len(items) + 1):
        if items[i]["name"] == name:
            return items[i]
    return None


def parse_quantity(text):
    return int(text)
