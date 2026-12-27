const state = { currency: "CAD", data: null };

const money = (usd) => {
  const amount = state.currency === "CAD" ? usd * state.data.usdToCad : usd;
  return new Intl.NumberFormat("en-CA", { style:"currency", currency:state.currency, maximumFractionDigits:0 }).format(amount);
};

const weeklyDelta = (card) => {
  const current = card.history[card.history.length - 1];
  const previous = card.history[card.history.length - 2];
  const amount = current - previous;
  const percent = previous ? amount / previous * 100 : 0;
  const sign = amount >= 0 ? "+" : "";
  return { amount, percent, sign };
};

const artMarkup = (name) => `<div class="art-inner">${name}</div>`;

async function init() {
  state.data = await (await fetch("data.json")).json();
  const sets = [...new Set(state.data.cards.map(card => card.set))];
  const filter = document.querySelector("#set-filter");
  sets.forEach(set => filter.add(new Option(set, set)));
  filter.addEventListener("change", render);
  document.querySelectorAll("[data-currency]").forEach(button => button.addEventListener("click", () => {
    state.currency = button.dataset.currency;
    document.querySelectorAll("[data-currency]").forEach(b => b.classList.toggle("active", b === button));
    render();
  }));
  render();
}

function render() {
  const set = document.querySelector("#set-filter").value;
  const cards = state.data.cards.filter(card => set === "all" || card.set === set);
  document.querySelector("#cards").innerHTML = cards.map(card => {
    const delta = weeklyDelta(card);
    const convertedDelta = state.currency === "CAD" ? delta.amount * state.data.usdToCad : delta.amount;
    return `
    <article class="chase-card" data-id="${card.id}">
      <div class="art">${artMarkup(card.name)}</div>
      <div class="info">
        <span class="set-name">${card.set} · ${card.number}</span>
        <h2>${card.name}</h2>
        <span class="price">${money(card.usd)}</span>
        <div class="week-delta">${delta.sign}${convertedDelta.toFixed(0)} ${state.currency} · ${delta.sign}${delta.percent.toFixed(1)}% vs prior week</div>
      </div>
    </article>`;
  }).join("");
  document.querySelectorAll(".chase-card").forEach(el => el.addEventListener("click", () => openCard(el.dataset.id)));
}

function openCard(id) {
  const card = state.data.cards.find(item => item.id === id);
  document.querySelector("#dialog-set").textContent = card.set;
  document.querySelector("#dialog-title").textContent = card.name;
  document.querySelector("#dialog-price").textContent = `${money(card.usd)} current (illustrative)`;
  document.querySelectorAll("#card-dialog .week-delta").forEach(el => el.remove());
  const delta = weeklyDelta(card);
  const convertedDelta = state.currency === "CAD" ? delta.amount * state.data.usdToCad : delta.amount;
  document.querySelector("#dialog-price").insertAdjacentHTML("afterend",
    `<p class="week-delta">${delta.sign}${convertedDelta.toFixed(0)} ${state.currency} · ${delta.sign}${delta.percent.toFixed(1)}% vs prior week</p>`);
  document.querySelector("#dialog-art").innerHTML = artMarkup(card.name);
  document.querySelector("#card-dialog").showModal();
  drawChart(card.history);
}

function drawChart(history) {
  const canvas = document.querySelector("#price-chart");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const values = history.map(value => state.currency === "CAD" ? value * state.data.usdToCad : value);
  const pad = 45;
  const min = Math.min(...values) * .9;
  const max = Math.max(...values) * 1.05;
  ctx.strokeStyle="#343849"; ctx.lineWidth=1;
  ctx.beginPath(); ctx.moveTo(pad,pad); ctx.lineTo(pad,canvas.height-pad); ctx.lineTo(canvas.width-pad,canvas.height-pad); ctx.stroke();
  ctx.strokeStyle="#7ef29a"; ctx.lineWidth=5; ctx.lineJoin="round";
  ctx.beginPath();
  values.forEach((value,i) => {
    const x=pad+i*(canvas.width-2*pad)/(values.length-1);
    const y=canvas.height-pad-(value-min)/(max-min)*(canvas.height-2*pad);
    i ? ctx.lineTo(x,y) : ctx.moveTo(x,y);
  });
  ctx.stroke();
  ctx.fillStyle="#aeb3c4"; ctx.font="20px sans-serif";
  ctx.fillText(`${state.currency} (illustrative)`,pad,28);
}

document.querySelector("#card-dialog").addEventListener("click", event => {
  if (event.target === document.querySelector("#card-dialog") || event.target.classList.contains("close")) event.currentTarget.close();
});
document.querySelector(".close").addEventListener("click", () => document.querySelector("#card-dialog").close());
init();
