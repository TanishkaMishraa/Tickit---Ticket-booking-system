function renderNav() {
  const el = document.getElementById("navbar");
  if (!el) return;

  const user = auth.getUser();

  let roleLinks = "";
  if (user?.role === "customer") {
    roleLinks = `<a href="bookings.html">My Bookings</a>`;
  } else if (user?.role === "organiser") {
    roleLinks = `<a href="organiser.html">Organiser Dashboard</a>`;
  } else if (user?.role === "admin") {
    roleLinks = `<a href="admin.html">Admin</a>`;
  }

  const authLinks = user
    ? `<button class="linklike" id="logout-btn">Logout (${escapeHtml(user.full_name)})</button>`
    : `<a href="login.html">Login</a><a href="register.html">Register</a>`;

  el.innerHTML = `
    <nav class="navbar">
      <a href="events.html" class="brand">
        <img src="assets/logo-icon.svg" class="brand-icon" alt="" />
        <span>Tick<span class="accent">it</span></span>
      </a>
      <div class="links">
        <a href="events.html">Events</a>
        ${roleLinks}
        ${authLinks}
      </div>
    </nav>
  `;

  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) logoutBtn.addEventListener("click", () => auth.logout());
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

document.addEventListener("DOMContentLoaded", renderNav);
