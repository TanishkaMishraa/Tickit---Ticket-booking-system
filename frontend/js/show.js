const params = new URLSearchParams(window.location.search);
const showId = params.get("showId");

let seats = [];                 // full seat map from the API
const selected = new Set();     // show_seat_ids currently selected by this customer
let holdExpiresAt = null;
let holdTimerInterval = null;
let ws = null;

const seatMapEl = document.getElementById("seat-map");
const selectionListEl = document.getElementById("selection-list");
const noSelectionEl = document.getElementById("no-selection");
const totalEl = document.getElementById("total");
const errorEl = document.getElementById("error");
const holdBtn = document.getElementById("hold-btn");
const confirmBtn = document.getElementById("confirm-btn");
const holdTimerEl = document.getElementById("hold-timer");
const waitlistPanel = document.getElementById("waitlist-panel");
const waitlistButtons = document.getElementById("waitlist-buttons");

document.addEventListener("DOMContentLoaded", () => {
  if (!showId) {
    seatMapEl.innerHTML = `<p class="error">No show specified.</p>`;
    return;
  }
  loadSeats();
  connectWebSocket();
  holdBtn.addEventListener("click", handleHold);
  confirmBtn.addEventListener("click", handleConfirm);
});

async function loadSeats() {
  try {
    seats = await api.get(`/api/shows/${showId}/seats`);
    renderSeatMap();
    renderWaitlistPanel();
  } catch (err) {
    seatMapEl.innerHTML = `<p class="error">Could not load seat map: ${escapeHtml(err.message)}</p>`;
  }
}

function connectWebSocket() {
  ws = new WebSocket(`${CONFIG.WS_URL}/ws/shows/${showId}`);
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "seat_update") {
      const seat = seats.find((s) => s.show_seat_id === data.seat_id);
      if (seat) {
        seat.status = data.status;
        // If a seat we had selected just got taken/booked elsewhere
        // (e.g. our hold expired), drop it from local selection too.
        if (data.status !== "available" && !selected.has(data.seat_id)) {
          // no-op, someone else's seat
        }
        renderSeatMap();
        renderWaitlistPanel();
      }
    }
  };
  ws.onerror = () => console.warn("Seat map WebSocket error (non-fatal)");
}

function renderSeatMap() {
  const rows = [...new Set(seats.map((s) => s.row_label))].sort();

  seatMapEl.innerHTML = rows
    .map((row) => {
      const rowSeats = seats
        .filter((s) => s.row_label === row)
        .sort((a, b) => a.seat_number - b.seat_number);

      const seatButtons = rowSeats
        .map((seat) => {
          const isSelected = selected.has(seat.show_seat_id);
          const classes = ["seat"];
          if (isSelected) classes.push("selected");
          else if (seat.status === "held") classes.push("held");
          else if (seat.status === "booked") classes.push("booked");

          const disabled = seat.status !== "available" && !isSelected;

          return `<button
              class="${classes.join(" ")}"
              data-seat-id="${seat.show_seat_id}"
              title="${escapeHtml(seat.row_label)}${seat.seat_number} · ${escapeHtml(seat.category_name)} · $${seat.price}"
              ${disabled ? "disabled" : ""}
            >${seat.seat_number}</button>`;
        })
        .join("");

      return `
        <div class="seat-row">
          <span class="row-label">${escapeHtml(row)}</span>
          <div class="seats">${seatButtons}</div>
        </div>`;
    })
    .join("");

  seatMapEl.querySelectorAll(".seat").forEach((btn) => {
    btn.addEventListener("click", () => toggleSeat(btn.dataset.seatId));
  });
}

function toggleSeat(seatId) {
  if (!auth.isLoggedIn()) {
    window.location.href = "login.html";
    return;
  }
  const user = auth.getUser();
  if (user.role !== "customer") {
    showError("Only customers can book seats");
    return;
  }
  // Once a hold is active, don't allow changing selection — must confirm or wait it out.
  if (holdExpiresAt) return;

  if (selected.has(seatId)) selected.delete(seatId);
  else selected.add(seatId);

  renderSeatMap();
  renderSelectionSummary();
}

function renderSelectionSummary() {
  const selectedSeats = seats.filter((s) => selected.has(s.show_seat_id));
  const total = selectedSeats.reduce((sum, s) => sum + s.price, 0);

  noSelectionEl.classList.toggle("hidden", selectedSeats.length > 0);
  selectionListEl.innerHTML = selectedSeats
    .map((s) => `<li>${escapeHtml(s.row_label)}${s.seat_number} · ${escapeHtml(s.category_name)} · $${s.price}</li>`)
    .join("");
  totalEl.textContent = total.toFixed(2);
  holdBtn.disabled = selectedSeats.length === 0;
}

function renderWaitlistPanel() {
  const categoryIds = [...new Map(seats.map((s) => [s.category_id, s.category_name])).entries()];
  const soldOut = categoryIds.filter(([catId]) =>
    seats.filter((s) => s.category_id === catId).every((s) => s.status !== "available")
  );

  if (soldOut.length === 0) {
    waitlistPanel.classList.add("hidden");
    return;
  }

  waitlistPanel.classList.remove("hidden");
  waitlistButtons.innerHTML = soldOut
    .map(
      ([catId, catName]) =>
        `<button class="link small" style="margin-right:16px;" data-cat-id="${catId}">Join waitlist for ${escapeHtml(catName)}</button>`
    )
    .join("");

  waitlistButtons.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => joinWaitlist(btn.dataset.catId));
  });
}

async function joinWaitlist(categoryId) {
  try {
    await api.post("/api/waitlist", { show_id: showId, category_id: categoryId });
    alert("You've been added to the waitlist for this category.");
  } catch (err) {
    showError(err.detail || "Could not join waitlist");
  }
}

async function handleHold() {
  hideError();
  if (selected.size === 0) return;

  holdBtn.disabled = true;
  holdBtn.textContent = "Holding...";

  try {
    const data = await api.post(`/api/shows/${showId}/hold`, {
      show_seat_ids: Array.from(selected),
    });
    holdExpiresAt = new Date(data.expires_at);
    holdBtn.classList.add("hidden");
    confirmBtn.classList.remove("hidden");
    startHoldTimer();
  } catch (err) {
    showError(err.detail || "Could not hold seats — someone else may have taken them");
    await loadSeats();
  } finally {
    holdBtn.disabled = false;
    holdBtn.textContent = "Hold Seats";
  }
}

function startHoldTimer() {
  holdTimerEl.style.display = "block";
  clearInterval(holdTimerInterval);

  holdTimerInterval = setInterval(() => {
    const secs = Math.max(0, Math.floor((holdExpiresAt.getTime() - Date.now()) / 1000));
    const mins = Math.floor(secs / 60);
    const rem = String(secs % 60).padStart(2, "0");
    holdTimerEl.textContent = `Seats held — checkout within ${mins}:${rem}`;

    if (secs === 0) {
      clearInterval(holdTimerInterval);
      holdExpiresAt = null;
      selected.clear();
      holdTimerEl.style.display = "none";
      holdBtn.classList.remove("hidden");
      confirmBtn.classList.add("hidden");
      renderSelectionSummary();
      loadSeats();
    }
  }, 1000);
}

async function handleConfirm() {
  hideError();
  confirmBtn.disabled = true;
  confirmBtn.textContent = "Confirming...";

  try {
    const booking = await api.post(`/api/shows/${showId}/book`, {
      show_seat_ids: Array.from(selected),
    });
    clearInterval(holdTimerInterval);
    document.getElementById("confirmed-ref").textContent = booking.booking_reference;
    document.getElementById("main-view").classList.add("hidden");
    document.getElementById("confirmed-view").classList.remove("hidden");
  } catch (err) {
    showError(err.detail || "Booking failed — seats may no longer be available");
    await loadSeats();
  } finally {
    confirmBtn.disabled = false;
    confirmBtn.textContent = "Confirm Booking";
  }
}

function showError(msg) {
  errorEl.textContent = msg;
  errorEl.classList.remove("hidden");
}
function hideError() {
  errorEl.classList.add("hidden");
}

window.addEventListener("beforeunload", () => {
  if (ws) ws.close();
});
