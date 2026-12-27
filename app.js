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
  drawChart(card.history, state.data.historyLabels || []);
}

function drawChart(history, labels) {
  const canvas = document.querySelector("#price-chart");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const values = history.map(value => state.currency === "CAD" ? value * state.data.usdToCad : value);
  const left = 72, right = 35, top = 55, bottom = 70;
  const chartWidth = canvas.width-left-right;
  const chartHeight = canvas.height-top-bottom;
  const rawMin = Math.min(...values), rawMax = Math.max(...values);
  const min = rawMin - (rawMax-rawMin)*.15;
  const max = rawMax + (rawMax-rawMin)*.15;

  ctx.fillStyle="#aeb3c4"; ctx.font="18px sans-serif"; ctx.textAlign="left";
  ctx.fillText(`${state.currency} · illustrative`, left, 28);
  ctx.strokeStyle="#343849"; ctx.lineWidth=1;
  ctx.beginPath(); ctx.moveTo(left,top); ctx.lineTo(left,canvas.height-bottom); ctx.lineTo(canvas.width-right,canvas.height-bottom); ctx.stroke();

  ctx.textAlign="right";
  for (let i=0;i<5;i++) {
    const value=min+(max-min)*i/4;
    const y=canvas.height-bottom-i*chartHeight/4;
    ctx.fillStyle="#343849"; ctx.beginPath(); ctx.moveTo(left,y); ctx.lineTo(canvas.width-right,y); ctx.stroke();
    ctx.fillStyle="#aeb3c4"; ctx.fillText(`${Math.round(value)}`,left-10,y+6);
  }

  ctx.strokeStyle="#7ef29a"; ctx.lineWidth=5; ctx.lineJoin="round";
  ctx.beginPath();
  values.forEach((value,i) => {
    const x=left+i*chartWidth/(values.length-1);
    const y=canvas.height-bottom-(value-min)/(max-min)*chartHeight;
    i ? ctx.lineTo(x,y) : ctx.moveTo(x,y);
  });
  ctx.stroke();

  ctx.fillStyle="#7ef29a";
  values.forEach((value,i) => {
    const x=left+i*chartWidth/(values.length-1);
    const y=canvas.height-bottom-(value-min)/(max-min)*chartHeight;
    ctx.beginPath(); ctx.arc(x,y,5,0,Math.PI*2); ctx.fill();
  });

  ctx.fillStyle="#aeb3c4"; ctx.font="16px sans-serif"; ctx.textAlign="center";
  values.forEach((value,i) => {
    const x=left+i*chartWidth/(values.length-1);
    const label=(labels[i] || `Week ${i+1}`).replace(" weeks ago","w").replace(" week ago","w").replace("This week","Now");
    ctx.fillText(label,x,canvas.height-35);
  });
  ctx.textAlign="left";
  ctx.fillStyle="#f7f7f2"; ctx.font="bold 18px sans-serif";
  ctx.fillText(`Start ${values[0].toFixed(0)} ${state.currency}`, left, canvas.height-8);
  ctx.textAlign="right";
  ctx.fillText(`Latest ${values.at(-1).toFixed(0)} ${state.currency}`, canvas.width-right, canvas.height-8);
}

document.querySelector("#card-dialog").addEventListener("click", event => {
  if (event.target === document.querySelector("#card-dialog") || event.target.classList.contains("close")) event.currentTarget.close();
});
document.querySelector(".close").addEventListener("click", () => document.querySelector("#card-dialog").close());
init();
