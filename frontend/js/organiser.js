let venues = [];
const revenueCache = {};

document.addEventListener("DOMContentLoaded", () => {
  if (!auth.requireRole("organiser")) return;
  loadVenues();
  loadEvents();
  document.getElementById("venue_id").addEventListener("change", renderPricingFields);
  document.getElementById("create-form").addEventListener("submit", handleCreate);
});

async function loadVenues() {
  venues = await api.get("/api/venues");
  const select = document.getElementById("venue_id");
  select.innerHTML =
    `<option value="">Select venue</option>` +
    venues.map((v) => `<option value="${v.id}">${escapeHtml(v.name)}</option>`).join("");
}

function renderPricingFields() {
  const venueId = document.getElementById("venue_id").value;
  const venue = venues.find((v) => v.id === venueId);
  const container = document.getElementById("pricing-fields");

  if (!venue) {
    container.innerHTML = "";
    return;
  }

  container.innerHTML = venue.categories
    .map(
      (c) => `
      <div style="display:flex; align-items:center; gap:8px;">
        <span class="small" style="width:90px;">${escapeHtml(c.name)} price</span>
        <input type="number" step="0.01" placeholder="0.00" data-category-id="${c.id}" class="price-input" style="flex:1;" />
      </div>`
    )
    .join("");
}

async function handleCreate(e) {
  e.preventDefault();
  const errorEl = document.getElementById("error");
  errorEl.classList.add("hidden");

  const venueId = document.getElementById("venue_id").value;
  const showDate = document.getElementById("show_date").value;
  const showTime = document.getElementById("show_time").value;

  if (!venueId || !showDate || !showTime) {
    errorEl.textContent = "Venue, date, and time are required to schedule a show";
    errorEl.classList.remove("hidden");
    return;
  }

  const pricing = Array.from(document.querySelectorAll(".price-input")).map((input) => ({
    category_id: input.dataset.categoryId,
    price: parseFloat(input.value || "0"),
  }));

  const payload = {
    title: document.getElementById("title").value,
    description: document.getElementById("description").value,
    event_type: document.getElementById("event_type").value,
    shows: [
      {
        venue_id: venueId,
        show_date: showDate,
        show_time: showTime,
        pricing,
      },
    ],
  };

  try {
    await api.post("/api/events", payload);
    document.getElementById("create-form").reset();
    document.getElementById("pricing-fields").innerHTML = "";
    loadEvents();
  } catch (err) {
    errorEl.textContent = err.detail || "Could not create event";
    errorEl.classList.remove("hidden");
  }
}

async function loadEvents() {
  const events = await api.get("/api/events/organiser/my-events");
  const listEl = document.getElementById("event-list");

  listEl.innerHTML = events
    .map(
      (event) => `
      <div class="card" id="event-${event.id}">
        <p style="font-weight:600; margin:0;">${escapeHtml(event.title)} <span class="small dim">(${escapeHtml(event.event_type)})</span></p>
        <p class="small dim" style="margin:4px 0;">${event.shows.length} show(s) scheduled</p>
        <button class="link small" data-event-id="${event.id}">View revenue</button>
        <div class="small" id="revenue-${event.id}" style="margin-top:8px;"></div>
      </div>`
    )
    .join("");

  listEl.querySelectorAll("[data-event-id]").forEach((btn) => {
    btn.addEventListener("click", () => loadRevenue(btn.dataset.eventId));
  });
}

async function loadRevenue(eventId) {
  const data = await api.get(`/api/organiser/events/${eventId}/revenue`);
  document.getElementById(`revenue-${eventId}`).innerHTML = `
    <p>Total tickets sold: ${data.total_tickets_sold}</p>
    <p>Total revenue: $${data.total_revenue.toFixed(2)}</p>
  `;
}
