document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("error");
  const submitBtn = document.getElementById("submit-btn");
  errorEl.classList.add("hidden");

  const email = document.getElementById("email").value;
  const password = document.getElementById("password").value;

  submitBtn.disabled = true;
  submitBtn.textContent = "Logging in...";

  try {
    const { access_token } = await api.post("/api/auth/login", { email, password });
    localStorage.setItem("access_token", access_token);
    const user = await api.get("/api/auth/me");
    auth.setSession(user, access_token);
    window.location.href = "events.html";
  } catch (err) {
    errorEl.textContent = err.detail || "Login failed";
    errorEl.classList.remove("hidden");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Log In";
  }
});
