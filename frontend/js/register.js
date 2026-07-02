document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("error");
  const submitBtn = document.getElementById("submit-btn");
  errorEl.classList.add("hidden");

  const payload = {
    full_name: document.getElementById("full_name").value,
    email: document.getElementById("email").value,
    password: document.getElementById("password").value,
    role: document.getElementById("role").value,
  };

  submitBtn.disabled = true;
  submitBtn.textContent = "Creating...";

  try {
    await api.post("/api/auth/register", payload);
    window.location.href = "login.html";
  } catch (err) {
    errorEl.textContent = err.detail || "Registration failed";
    errorEl.classList.remove("hidden");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Create Account";
  }
});
