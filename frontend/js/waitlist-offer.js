document.addEventListener("DOMContentLoaded", () => {
  if (!auth.requireAuth()) return;
  document.getElementById("confirm-btn").addEventListener("click", handleComplete);
});

async function handleComplete() {
  const params = new URLSearchParams(window.location.search);
  const entryId = params.get("entryId");
  const token = params.get("token");
  const btn = document.getElementById("confirm-btn");
  const statusEl = document.getElementById("status-msg");

  if (!entryId || !token) {
    statusEl.textContent = "This link is missing required information.";
    statusEl.className = "small error";
    return;
  }

  btn.disabled = true;
  btn.textContent = "Confirming...";
  statusEl.textContent = "";

  try {
    const booking = await api.post(`/api/waitlist/offer/${entryId}/complete?token=${encodeURIComponent(token)}`);
    statusEl.textContent = `Booking confirmed — reference ${booking.booking_reference}`;
    statusEl.className = "small success-text";
    btn.classList.add("hidden");
    setTimeout(() => (window.location.href = "bookings.html"), 2000);
  } catch (err) {
    statusEl.textContent = err.detail || "This offer has expired or is no longer valid.";
    statusEl.className = "small error";
    btn.disabled = false;
    btn.textContent = "Confirm Booking";
  }
}
