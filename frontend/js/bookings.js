document.addEventListener("DOMContentLoaded", () => {
  if (!auth.requireAuth()) return;
  loadBookings();
});

const listEl = document.getElementById("booking-list");
const loadingEl = document.getElementById("loading");
const emptyEl = document.getElementById("empty");

async function loadBookings() {
  loadingEl.classList.remove("hidden");
  emptyEl.classList.add("hidden");
  listEl.innerHTML = "";

  try {
    const bookings = await api.get("/api/bookings/my-bookings");
    loadingEl.classList.add("hidden");

    if (bookings.length === 0) {
      emptyEl.classList.remove("hidden");
      return;
    }

    listEl.innerHTML = bookings.map(renderBooking).join("");

    listEl.querySelectorAll("[data-cancel-id]").forEach((btn) => {
      btn.addEventListener("click", () => handleCancel(btn.dataset.cancelId));
    });
  } catch (err) {
    loadingEl.textContent = "Could not load bookings: " + err.message;
  }
}

function renderBooking(b) {
  const seatsStr = b.seats.map((s) => `${s.row_label}${s.seat_number}`).join(", ");
  const cancelBtn =
    b.status === "confirmed"
      ? `<button class="danger-link" data-cancel-id="${b.id}">Cancel</button>`
      : "";

  return `
    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:flex-start;">
        <div>
          <p style="font-weight:600; margin:0 0 4px;">${escapeHtml(b.booking_reference)}</p>
          <p class="small dim" style="margin:0 0 4px;">${escapeHtml(seatsStr)}</p>
          <p class="small dim" style="margin:0 0 6px;">Total: $${b.total_amount}</p>
          <span class="status-pill ${b.status}">${escapeHtml(b.status)}</span>
        </div>
        ${cancelBtn}
      </div>
    </div>
  `;
}

async function handleCancel(bookingId) {
  if (!confirm("Cancel this booking? This cannot be undone.")) return;
  try {
    await api.post(`/api/bookings/${bookingId}/cancel`);
    loadBookings();
  } catch (err) {
    alert(err.detail || "Could not cancel booking");
  }
}
