const gridEl = document.getElementById("event-grid");
const loadingEl = document.getElementById("loading");
const emptyEl = document.getElementById("empty");
const typeFilter = document.getElementById("type-filter");

typeFilter.addEventListener("change", loadEvents);
document.addEventListener("DOMContentLoaded", loadEvents);

async function loadEvents() {
  loadingEl.classList.remove("hidden");
  emptyEl.classList.add("hidden");
  gridEl.innerHTML = "";

  try {
    const events = await api.get("/api/events", {
      params: { event_type: typeFilter.value || undefined },
    });

    loadingEl.classList.add("hidden");

    if (events.length === 0) {
      emptyEl.classList.remove("hidden");
      return;
    }

    gridEl.innerHTML = events.map(renderEventCard).join("");
  } catch (err) {
    loadingEl.textContent = "Could not load events: " + err.message;
  }
}

function renderEventCard(event) {
  const showsHtml = event.shows.length
    ? event.shows
        .slice(0, 3)
        .map(
          (show) => `
        <a href="show.html?eventId=${event.id}&showId=${show.id}" class="link small" style="display:block; margin-top:4px;">
          ${escapeHtml(show.show_date)} · ${escapeHtml(show.show_time)}
        </a>`
        )
        .join("")
    : `<span class="small dim">No shows scheduled</span>`;

  return `
    <div class="card">
      <span class="badge">${escapeHtml(event.event_type)}</span>
      <h2 style="margin-top:4px;">${escapeHtml(event.title)}</h2>
      ${event.description ? `<p class="small dim">${escapeHtml(event.description)}</p>` : ""}
      <div style="margin-top:8px;">${showsHtml}</div>
    </div>
  `;
}
