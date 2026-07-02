const auth = {
  getUser() {
    const raw = localStorage.getItem("user");
    return raw ? JSON.parse(raw) : null;
  },

  getToken() {
    return localStorage.getItem("access_token");
  },

  setSession(user, token) {
    localStorage.setItem("access_token", token);
    localStorage.setItem("user", JSON.stringify(user));
  },

  logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    window.location.href = "login.html";
  },

  isLoggedIn() {
    return !!this.getToken();
  },

  /** Redirects to login.html if not authenticated. Call at top of protected pages. */
  requireAuth() {
    if (!this.isLoggedIn()) {
      window.location.href = "login.html";
      return false;
    }
    return true;
  },

  /** Redirects home if the logged-in user doesn't have one of the allowed roles. */
  requireRole(...roles) {
    if (!this.requireAuth()) return false;
    const user = this.getUser();
    if (!roles.includes(user.role)) {
      alert("You don't have permission to view this page.");
      window.location.href = "events.html";
      return false;
    }
    return true;
  },
};
