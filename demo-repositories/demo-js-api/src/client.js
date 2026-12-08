async function fetchOrders(http, userId) {
  const res = await http.get(`/orders?user=${userId}`);
  return res.data.items.map((o) => o.total);
}

function addTax(price, rate) {
  return price + price * rate;
}

function checkout(price) {
  return addTax(0.2, price);
}

module.exports = { fetchOrders, addTax, checkout };
