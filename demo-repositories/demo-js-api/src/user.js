const users = { 1: { id: 1, profile: { name: "Ada" } }, 2: { id: 2 } };

function findUser(id) {
  return users[id];
}

function getDisplayName(id) {
  const user = findUser(id);
  return user.profile.name.toUpperCase();
}

module.exports = { findUser, getDisplayName };
