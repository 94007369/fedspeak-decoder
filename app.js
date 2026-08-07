const STOP = new Set("the and of to in a that for is has on as at its by with be will this are from it have an was were but or which their".split(" "));
const HAWKISH = new Set("inflation elevated persistent strong tighten tightening restrictive increase increases higher vigilant risks risk pressures".split(" "));
const DOVISH = new Set("eased easing moderate moderated slowing slower lower reduce reductions cut cuts accommodation accommodative".split(" "));
let DATA;

const $ = id => document.getElementById(id);
const tokenize = text => (text.toLowerCase().match(/[a-z]+(?:'[a-z]+)?/g) || []).filter(w => w.length > 1 && !STOP.has(w));
const percentile = (values, x) => 100 * values.filter(v => v <= x).length / Math.max(values.length, 1);
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));

function entropy(words) {
  const counts = {};
  words.forEach(w => counts[w] = (counts[w] || 0) + 1);
  const probs = Object.values(counts).map(n => n / words.length);
  const h = -probs.reduce((s, p) => s + p * Math.log2(p), 0);
  return words.length ? h / Math.log2(Math.max(Object.keys(counts).length, 2)) : 0;
}

function wordInfo(word) {
  const c = DATA.corpus.counts[word] || 0;
  const p = (c + DATA.corpus.alpha) /
    (DATA.corpus.total_tokens + DATA.corpus.alpha * DATA.corpus.vocabulary_size);
  return -Math.log2(p);
}

function vector(words) {
  const counts = {};
  words.forEach(w => counts[w] = (counts[w] || 0) + 1);
  return counts;
}

function cosine(a, b) {
  const keys = Object.keys(a);
  let dot = 0, aa = 0, bb = 0;
  keys.forEach(k => { aa += a[k] ** 2; dot += a[k] * (b[k] || 0); });
  Object.values(b).forEach(v => bb += v ** 2);
  return dot / (Math.sqrt(aa * bb) || 1);
}

function neighbors(words, n = 8) {
  const query = vector(words.filter(w => wordInfo(w) > 7));
  return DATA.statements
    .filter(s => s.dgs2_change_bp !== null)
    .map(s => ({...s, similarity: cosine(query, vector(tokenize(s.text).filter(w => wordInfo(w) > 7)))}))
    .sort((a,b) => b.similarity - a.similarity)
    .slice(0,n);
}

function renderWords(text, infos) {
  const sorted = [...infos].sort((a,b) => a-b);
  const q1 = sorted[Math.floor(sorted.length * .55)] || 0;
  const q2 = sorted[Math.floor(sorted.length * .75)] || 0;
  const q3 = sorted[Math.floor(sorted.length * .9)] || 0;
  let i = 0;
  $("highlightedText").innerHTML = text.replace(/[A-Za-z]+(?:'[A-Za-z]+)?/g, raw => {
    const w = raw.toLowerCase();
    if (STOP.has(w) || w.length < 2) return raw;
    const info = infos[i++];
    const cls = info >= q3 ? "s3" : info >= q2 ? "s2" : info >= q1 ? "s1" : "";
    return `<span class="token ${cls}" title="${info.toFixed(2)} bits">${raw}</span>`;
  });
}

function decode() {
  const text = $("statementInput").value.trim();
  const words = tokenize(text);
  if (!words.length) return;
  const infos = words.map(wordInfo);
  const avg = infos.reduce((a,b) => a+b,0) / infos.length;
  const historical = DATA.statements.map(s => s.surprise).filter(Number.isFinite);
  const score = Math.round(percentile(historical, avg));
  const near = neighbors(words);
  const threshold = DATA.meta.large_move_threshold_bp;
  const large = near.filter(n => Math.abs(n.dgs2_change_bp) >= threshold).length;
  const largeP = (large + 1) / (near.length + 2);
  const meanMove = near.reduce((s,n) => s + Math.abs(n.dgs2_change_bp),0) / Math.max(near.length,1);
  const hawk = words.filter(w => HAWKISH.has(w)).length;
  const dove = words.filter(w => DOVISH.has(w)).length;
  const tone = hawk > dove + 1 ? "Hawkish" : dove > hawk + 1 ? "Dovish" : "Mixed";

  $("surpriseScore").textContent = score;
  $("surpriseMeter").style.width = `${score}%`;
  $("surpriseCaption").textContent = score > 75 ? "Unusually surprising relative to historical Fed language." :
    score < 25 ? "Highly conventional relative to historical Fed language." :
    "Within the central range of historical Fed language.";
  $("entropyScore").textContent = entropy(words).toFixed(2);
  $("moveProbability").textContent = `${Math.round(largeP*100)}%`;
  $("typicalMove").textContent = meanMove.toFixed(1);
  $("toneLabel").textContent = tone;
  $("wordCounter").textContent = `${words.length} analyzed words`;
  renderWords(text, infos);

  const unique = {};
  words.forEach((w,i) => unique[w] = Math.max(unique[w] || 0, infos[i]));
  const top = Object.entries(unique).sort((a,b) => b[1]-a[1]).slice(0,7);
  const max = top[0]?.[1] || 1;
  $("wordBars").innerHTML = top.map(([w,v]) =>
    `<div class="word-row"><span>${w}</span><i style="width:${100*v/max}%"></i><em>${v.toFixed(1)}b</em></div>`
  ).join("");
  renderNeighbors(near);
}

function renderNeighbors(rows) {
  $("neighborRows").innerHTML = rows.slice(0,5).map(row => `
    <a class="neighbor-row" href="${row.url}" target="_blank" rel="noreferrer">
      <time>${row.date}</time>
      <p>${row.text}</p>
      <span>${Math.round(row.similarity*100)}% similar</span>
      <strong>${row.dgs2_change_bp > 0 ? "+" : ""}${row.dgs2_change_bp.toFixed(1)} bp</strong>
    </a>`).join("");
}

function renderScatter() {
  const svg = $("scatterPlot");
  const rows = DATA.statements.filter(s => Number.isFinite(s.surprise) && Number.isFinite(s.dgs2_change_bp));
  const xs = rows.map(r => r.surprise), ys = rows.map(r => Math.abs(r.dgs2_change_bp));
  const minX = Math.min(...xs), maxX = Math.max(...xs), maxY = Math.max(...ys) * 1.08;
  const L=58,R=730,T=20,B=340;
  const x = v => L + (v-minX)/(maxX-minX)*(R-L);
  const y = v => B-v/maxY*(B-T);
  let html = `<line class="axis" x1="${L}" y1="${B}" x2="${R}" y2="${B}"/>
    <line class="axis" x1="${L}" y1="${T}" x2="${L}" y2="${B}"/>
    <line class="cut-line" x1="${x(DATA.meta.surprise_median)}" y1="${T}" x2="${x(DATA.meta.surprise_median)}" y2="${B}"/>
    <line class="cut-line" x1="${L}" y1="${y(DATA.meta.large_move_threshold_bp)}" x2="${R}" y2="${y(DATA.meta.large_move_threshold_bp)}"/>
    <text class="axis-label" x="${(L+R)/2}" y="380" text-anchor="middle">AVERAGE WORD SURPRISAL (BITS)</text>
    <text class="axis-label" x="15" y="${(T+B)/2}" transform="rotate(-90 15 ${(T+B)/2})" text-anchor="middle">|Δ 2-YEAR YIELD| (BP)</text>`;
  for (let i=0;i<=4;i++) {
    const xv = minX+(maxX-minX)*i/4, yv=maxY*i/4;
    html += `<text class="axis-label" x="${x(xv)}" y="${B+20}" text-anchor="middle">${xv.toFixed(1)}</text>
      <text class="axis-label" x="${L-10}" y="${y(yv)+3}" text-anchor="end">${yv.toFixed(0)}</text>`;
  }
  html += rows.map(r => `<circle class="dot" cx="${x(r.surprise)}" cy="${y(Math.abs(r.dgs2_change_bp))}" r="5"><title>${r.date}: ${r.surprise.toFixed(2)} bits, ${Math.abs(r.dgs2_change_bp).toFixed(1)} bp</title></circle>`).join("");
  svg.innerHTML = html;
}

function initialize() {
  const m = DATA.meta;
  $("miValue").textContent = m.mutual_information_bits.toFixed(4);
  $("pValue").textContent = m.permutation_p_value.toFixed(3);
  $("sampleSize").textContent = m.n_analysis;
  const significant = m.permutation_p_value < .05;
  $("findingText").textContent = significant
    ? "In this sample, linguistic surprise contains measurable information about large event-day yield moves. Association is not causation."
    : "In this sample, linguistic surprise does not reliably distinguish large event-day yield moves. The null result is part of the finding.";
  $("evidenceIntro").textContent = `${m.n_analysis} meetings are matched to daily 2-year Treasury yields. A 5,000-shuffle permutation test asks whether the observed relationship exceeds chance.`;
  renderScatter();

  const samples = DATA.statements.slice().reverse();
  $("sampleSelect").innerHTML = samples.map((s,i) => `<option value="${DATA.statements.length-1-i}">${s.date}</option>`).join("");
  const initialIndex = Math.min(DATA.statements.length-1, Math.max(0, DATA.statements.length-4));
  $("sampleSelect").value = initialIndex;
  $("statementInput").value = DATA.statements[initialIndex].text;
  decode();
}

$("statementInput").addEventListener("input", () => $("wordCounter").textContent = `${tokenize($("statementInput").value).length} analyzed words`);
$("decodeBtn").addEventListener("click", decode);
$("sampleSelect").addEventListener("change", e => {
  $("statementInput").value = DATA.statements[Number(e.target.value)].text;
  decode();
});

function start(data) {
  DATA = data;
  initialize();
}

// analysis-data.js makes the project work when index.html is opened directly
// from disk. Under HTTP, keep JSON as a fallback for ordinary static hosting.
if (window.FED_DATA) {
  start(window.FED_DATA);
} else {
  fetch("public/data/analysis.json")
    .then(r => { if (!r.ok) throw new Error("Data unavailable"); return r.json(); })
    .then(start)
    .catch(err => {
      $("statementInput").value = "Unable to load the historical dataset. Run npm run embed-data, or serve this folder through a local web server.";
      console.error(err);
    });
}
