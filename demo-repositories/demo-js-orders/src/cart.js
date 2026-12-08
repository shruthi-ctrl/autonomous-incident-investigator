function getTotal(items) {
  return items.map((i) => i.price).reduce((a, b) => a + b);
}

function formatPrice(p) {
  return "$" + p.toFixed(2);
}

module.exports = { getTotal, formatPrice };
