document.addEventListener("DOMContentLoaded", () => {
  if (!auth.requireRole("admin")) return;

  ["rows", "cols", "premium_rows"].forEach((id) =>
    document.getElementById(id).addEventListener("input", updateLayoutDescription)
  );
  updateLayoutDescription();

  document.getElementById("venue-form").addEventListener("submit", handleSubmit);
});

function updateLayoutDescription() {
  const rows = parseInt(document.getElementById("rows").value) || 0;
  const cols = parseInt(document.getElementById("cols").value) || 0;
  const premiumRows = parseInt(document.getElementById("premium_rows").value) || 0;
  const lastRowLetter = rows > 0 ? String.fromCharCode(64 + rows) : "-";

  document.getElementById("layout-desc").textContent =
    `This generates a ${rows}×${cols} grid — rows A–${lastRowLetter}, first ${premiumRows} row(s) tagged Premium, rest Standard.`;
}

function buildSeats(rows, cols, premiumRows) {
  const seats = [];
  for (let r = 0; r < rows; r++) {
    const rowLabel = String.fromCharCode(65 + r);
    const categoryName = r < premiumRows ? "Premium" : "Standard";
    for (let c = 1; c <= cols; c++) {
      seats.push({ category_name: categoryName, row_label: rowLabel, seat_number: c });
    }
  }
  return seats;
}

async function handleSubmit(e) {
  e.preventDefault();
  const errorEl = document.getElementById("error");
  const successEl = document.getElementById("success");
  errorEl.classList.add("hidden");
  successEl.classList.add("hidden");

  const rows = parseInt(document.getElementById("rows").value);
  const cols = parseInt(document.getElementById("cols").value);
  const premiumRows = parseInt(document.getElementById("premium_rows").value);

  const payload = {
    name: document.getElementById("name").value,
    address: document.getElementById("address").value,
    total_rows: rows,
    total_columns: cols,
    categories: ["Premium", "Standard"],
    seats: buildSeats(rows, cols, premiumRows),
  };

  try {
    await api.post("/api/venues", payload);
    successEl.textContent = "Venue created successfully.";
    successEl.classList.remove("hidden");
    document.getElementById("venue-form").reset();
    updateLayoutDescription();
  } catch (err) {
    errorEl.textContent = err.detail || "Could not create venue";
    errorEl.classList.remove("hidden");
  }
}
