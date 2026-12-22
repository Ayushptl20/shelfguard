const $ = (s) => document.querySelector(s);
const LABELS = { all: "All batches", expired: "Expired", soon: "Expiring soon", safe: "Safe" };
let batches = [], status = "all";

async function api(url, method = "GET", body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) location.href = "/login";
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Could not reach the database. Is MongoDB running?");
  return data;
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

const daysText = (d) =>
  d < 0 ? `Expired ${-d}d ago` : d === 0 ? "Expires today" : `${d}d left`;

async function run(action) {
  try {
    $("#message").textContent = "";
    await action();
    batches = await api("/api/batches");
    render();
  } catch (e) {
    $("#message").textContent = e.message;
  }
}

function render() {
  $("#summary").replaceChildren(...Object.entries(LABELS).map(([key, label]) => {
    const b = el("button", undefined, key);
    b.append(el("strong", batches.filter((x) => key === "all" || x.status === key).length), label);
    b.setAttribute("aria-pressed", key === status);
    b.onclick = () => { status = key; render(); };
    return b;
  }));

  const chosen = $("#category").value;
  const cats = [...new Set(batches.map((b) => b.category))].sort();
  $("#category").replaceChildren(new Option("All categories", ""), ...cats.map((c) => new Option(c, c)));
  $("#category").value = cats.includes(chosen) ? chosen : "";

  const q = $("#search").value.toLowerCase();
  const shown = batches.filter((b) =>
    (status === "all" || b.status === status) &&
    (!$("#category").value || b.category === $("#category").value) &&
    `${b.name} ${b.supplier}`.toLowerCase().includes(q));

  $("#list").replaceChildren(...shown.map(row));
  if (!shown.length) {
    $("#list").textContent = batches.length ? "No batches match." : "No stock yet. Add your first batch.";
  }
}

function row(b) {
  const li = el("li", undefined, b.status);
  const info = el("div", undefined, "info");
  info.append(el("b", b.name),
    el("small", `${b.category}, ${b.supplier || "no supplier"}`),
    el("small", `Bought ${b.purchase_date}, expires ${b.expiry_date}`));

  const qty = el("input");
  Object.assign(qty, { type: "number", min: 0, value: b.quantity, ariaLabel: `Quantity of ${b.name}` });
  const save = el("button", "Update");
  save.onclick = () => run(() => api(`/api/batches/${b.id}`, "PATCH", { quantity: qty.value }));
  const remove = el("button", "Remove");
  remove.onclick = () => {
    if (confirm(`Remove this batch of ${b.name}?`)) run(() => api(`/api/batches/${b.id}`, "DELETE"));
  };

  const actions = el("div", undefined, "actions");
  actions.append(qty, save, remove);
  li.append(el("span", daysText(b.days_left), "days"), info, actions);
  return li;
}

$("#form").onsubmit = (e) => {
  e.preventDefault();
  const form = e.target;
  run(async () => {
    await api("/api/batches", "POST", Object.fromEntries(new FormData(form)));
    form.reset();
  });
};
$("#search").oninput = render;
$("#category").onchange = render;
run(async () => {});
