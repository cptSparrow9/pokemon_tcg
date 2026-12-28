const $ = (selector) => document.querySelector(selector);
const state = { currency: "CAD", data: null, open: null };

const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const convert = (usd) => state.currency === "CAD" ? usd * state.data.fx.usdToCad : usd;
const money = (usd, digits = 2) => new Intl.NumberFormat("en-CA", {
  style: "currency", currency: state.currency, currencyDisplay: "narrowSymbol",
  minimumFractionDigits: digits, maximumFractionDigits: digits,
}).format(convert(usd));
// Dates are plain calendar days, so format them in UTC to avoid shifting by a day.
const day = (iso, options = { month: "short", day: "numeric", year: "numeric" }) =>
  new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-CA", { ...options, timeZone: "UTC" });

function weekMarkup(card) {
  if (!card.week) return `<span class="week">No price a week ago</span>`;
  const { usd, percent } = card.week;
  const direction = percent > 0 ? "up" : percent < 0 ? "down" : "";
  const arrow = { up: "▲ ", down: "▼ " }[direction] || "";
  return `<span class="week ${direction}">${arrow}${Math.abs(percent).toFixed(1)}% (${money(Math.abs(usd))}) this week</span>`;
}

function cardMarkup(card, rank) {
  return `
    <button class="card" data-id="${card.id}">
      <img src="${escape(card.image)}" alt="" loading="lazy" width="660" height="920">
      <span class="name"><b>${rank}</b> ${escape(card.name)}</span>
      <span class="detail">${escape(card.rarity)} · ${escape(card.number)}</span>
      <span class="price">${money(card.usd)}</span>
      ${weekMarkup(card)}
    </button>`;
}

const boxMarkup = (box, label) => box
  ? `<p class="box">${label}: <a href="${escape(box.url)}" target="_blank" rel="noopener">${money(box.usd)}</a> ${box.week ? weekMarkup(box) : ""}</p>` : "";

function render() {
  const { sets, fx, pricesUpdated, priceSource } = state.data;
  $("#status").textContent = `${priceSource}, ${day(pricesUpdated)}. ` +
    `1 USD = ${fx.usdToCad.toFixed(4)} CAD (${fx.source}, ${day(fx.date)}).`;
  const newestFirst = [...sets].reverse();
  $("#set-nav").innerHTML = newestFirst.map((set) => `<a href="#${set.slug}">${escape(set.name)}</a>`).join("");
  $("#sets").innerHTML = newestFirst.map((set) => `
    <section id="${set.slug}">
      <h2>${escape(set.name)} <small>${set.released ? "Released" : "Releases"} ${day(set.release)}</small></h2>
      ${set.cards.length
        ? `${boxMarkup(set.box, "Elite Trainer Box")}${boxMarkup(set.centerBox, "Pokémon Center Elite Trainer Box")}<div class="cards">${set.cards.map((card, i) => cardMarkup(card, i + 1)).join("")}</div>`
        : `${boxMarkup(set.box, "Elite Trainer Box")}${boxMarkup(set.centerBox, "Pokémon Center Elite Trainer Box")}<p class="upcoming">The top 5 will appear here once the set is out and its cards have market prices.</p>`}
    </section>`).join("");
  if (state.open) renderDialog();
}

function chart(history) {
  if (history.length < 2) return `<p class="detail">The price chart starts once there are two snapshots.</p>`;
  const width = 640, height = 280, left = 74, right = 16, top = 16, bottom = 34;
  const values = history.map(([, usd]) => usd);
  const times = history.map(([iso]) => Date.parse(iso));
  const low = Math.min(...values), high = Math.max(...values);
  const pad = (high - low) * 0.1 || high * 0.05;
  const min = low - pad, max = high + pad;
  const x = (time) => left + (time - times[0]) / (times.at(-1) - times[0]) * (width - left - right);
  const y = (value) => height - bottom - (value - min) / (max - min) * (height - top - bottom);
  const digits = convert(max - min) < 8 ? 2 : 0;
  const grid = [0, 1, 2, 3].map((i) => min + (max - min) * i / 3).map((value) => `
    <line x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}"/>
    <text x="${left - 10}" y="${y(value) + 5}" text-anchor="end">${money(value, digits)}</text>`).join("");
  const middle = Math.floor((history.length - 1) / 2);
  const dates = [...new Set([0, middle, history.length - 1])].map((i) => `
    <text x="${x(times[i])}" y="${height - 8}" text-anchor="${i === 0 ? "start" : i === history.length - 1 ? "end" : "middle"}">
      ${day(history[i][0], { month: "short", day: "numeric" })}</text>`).join("");
  const points = history.map(([iso, usd], i) => `
    <circle cx="${x(times[i])}" cy="${y(usd)}" r="4"/>
    <circle class="hit" cx="${x(times[i])}" cy="${y(usd)}" r="16"><title>${day(iso)}: ${money(usd)}</title></circle>`).join("");
  return `
    <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Price from ${day(history[0][0])} (${money(values[0])}) to ${day(history.at(-1)[0])} (${money(values.at(-1))})">
      ${grid}${dates}
      <polyline points="${history.map(([, usd], i) => `${x(times[i])},${y(usd)}`).join(" ")}"/>${points}
    </svg>`;
}

function renderDialog() {
  const set = state.data.sets.find((item) => item.cards.some((card) => card.id === state.open));
  const card = set.cards.find((item) => item.id === state.open);
  $("#dialog-body").innerHTML = `
    <img src="${escape(card.image)}" alt="${escape(card.name)} card" width="660" height="920">
    <div>
      <h2 id="dialog-title">${escape(card.name)}</h2>
      <p class="detail">${escape(set.name)} · ${escape(card.rarity)} · ${escape(card.number)}</p>
      <p class="price">${money(card.usd)}</p>
      <p>${weekMarkup(card)}</p>
      ${chart(card.history)}
      <p class="detail">${state.currency === "CAD" ? "Past prices use today's exchange rate. " : ""}<a href="${escape(card.url)}" target="_blank" rel="noopener">View on TCGplayer</a></p>
    </div>`;
}

document.querySelectorAll("[data-currency]").forEach((button) => button.addEventListener("click", () => {
  state.currency = button.dataset.currency;
  document.querySelectorAll("[data-currency]").forEach((b) => b.setAttribute("aria-pressed", b === button));
  if (state.data) render();
}));
$("#sets").addEventListener("click", (event) => {
  const button = event.target.closest(".card");
  if (!button) return;
  state.open = Number(button.dataset.id);
  renderDialog();
  $("#card-dialog").showModal();
});
$("#card-dialog").addEventListener("click", (event) => {
  if (event.target === event.currentTarget || event.target.closest(".close")) event.currentTarget.close();
});
$("#card-dialog").addEventListener("close", () => { state.open = null; });

fetch("data.json", { cache: "no-cache" })
  .then((response) => { if (!response.ok) throw new Error(response.status); return response.json(); })
  .then((data) => { state.data = data; render(); document.getElementById(location.hash.slice(1))?.scrollIntoView(); })
  .catch((error) => {
    console.error(error);
    $("#status").textContent = "Couldn't load data.json. Run python3 update_prices.py, then open this page through a local server.";
  });
