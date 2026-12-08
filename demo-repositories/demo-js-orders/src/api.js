async function fetchJson(url, http) {
  const res = await http(url);
  return res.json();
}

module.exports = { fetchJson };
