const { lastItem } = require("./utils");

function renderLatest(events) {
  const latest = lastItem(events);
  return `<li>${latest.id}</li>`;
}

module.exports = { renderLatest };
