/* Film Ajanı: arayüz davranışı. Python tarafı: window.pywebview.api.*; olaylar FA.on(tür, veri) ile gelir. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const api = () => window.pywebview.api;

/* Sahne arkasında yalnızca bu dört aşama gösterilir (app/stages.py) */
const STAGE_LABELS = {
  profil: "Profil ve kurallar kontrol edildi",
  aday: "Aday filmler seçildi",
  oylama: "Oylama başlatıldı",
  karar: "Karar verildi",
};
const NOW_LABELS = {
  film_kesfet: "Katalog taranıyor", film_ara: "Film aranıyor", benzer_filmler: "Benzer filmlere bakılıyor",
  turkiyede_nerede_izlenir: "Platformlar kontrol ediliyor", adaylari_kontrol_et: "Adaylar doğrulanıyor",
  grup_profili_getir: "Grubun zevklerine bakılıyor", izlenenleri_getir: "İzleme geçmişi okunuyor",
  grup_oylamasi: "Oylar bekleniyor", film_festivalleri: "Festival takvimine bakılıyor",
};
const AGENT_LABELS = { "film-arastirmaci": "Film araştırmacısı", "uzlasma-analisti": "Uzlaşma analisti" };
const AVATAR = ["#e7a73a", "#8ea3bd", "#c98b7a", "#9bb58a", "#b59ac9", "#d6c27a", "#7fb3ad"];

const S = { busy: false, run: null, runStart: 0, voteCands: {}, tickTimer: null, typing: null, people: [] };

/* ---------------- Yardımcılar ---------------- */
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function h(tag, attrs = {}, html = "") {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v; else if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v);
  }
  if (html) el.innerHTML = html;
  return el;
}
const icon = (id, cls = "i") => `<svg class="${cls}"><use href="#i-${id}"/></svg>`;
const title = s => String(s || "").split(" ").map(w => w.charAt(0).toLocaleUpperCase("tr") + w.slice(1)).join(" ");
const secs = n => `${Number(n).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} sn`;
const clock = () => new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
function avatar(name) {
  let n = 0; for (const c of name) n = (n * 31 + c.charCodeAt(0)) >>> 0;
  return `<span class="avatar" style="background:${AVATAR[n % AVATAR.length]}">${esc(name.charAt(0).toLocaleUpperCase("tr"))}</span>`;
}

/* Küçük ve güvenli markdown: paragraf, liste, başlık, **kalın**, *eğik*, `kod` */
function md(text) {
  const inline = s => esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
  const out = []; let list = null, para = [];
  const flushPara = () => { if (para.length) { out.push(`<p>${para.map(inline).join("<br>")}</p>`); para = []; } };
  const flushList = () => { if (list) { out.push(`<${list.tag}>${list.items.map(i => `<li>${inline(i)}</li>`).join("")}</${list.tag}>`); list = null; } };
  /* Tablo gelirse ham |...| basılmaz: her satır bir karta dönüşür */
  let table = null;
  const cells = l => l.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
  const flushTable = () => {
    if (!table) return;
    const rows = table.filter(r => !r.every(c => /^:?-*:?$/.test(c)));
    const head = table.length > rows.length ? rows.shift() : [];
    const cards = rows.map(r => {
      const at = r.findIndex(c => c && !/^\d+[.)]?$/.test(c));  // sıra numarası sütunu başlık olmaz
      const rest = r.map((c, i) => (i <= at || !c) ? "" : `<div class="kv">${head[i] ? `<small>${inline(head[i])}</small>` : ""}<span>${inline(c)}</span></div>`).join("");
      return `<div class="mcard"><b>${inline(r[at] || "")}</b>${rest}</div>`;
    });
    out.push(`<div class="mcards">${cards.join("")}</div>`); table = null;
  };
  for (const raw of String(text).split("\n")) {
    const line = raw.trimEnd();
    let m;
    if (/^\s*\|.*\|$/.test(line)) { flushPara(); flushList(); (table ||= []).push(cells(line)); continue; }
    flushTable();
    if (!line.trim()) { flushPara(); flushList(); continue; }
    if ((m = line.match(/^\s*[-*•]\s+(.*)$/)) || (m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
      const tag = /^\s*\d/.test(line) ? "ol" : "ul";
      flushPara(); if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
      list.items.push(m[1]); continue;
    }
    if ((m = line.match(/^#{1,4}\s+(.*)$/))) { flushPara(); flushList(); out.push(`<p><strong>${inline(m[1])}</strong></p>`); continue; }
    flushList(); para.push(line);
  }
  flushPara(); flushList(); flushTable();
  return out.join("");
}

/* ---------------- Açılış ---------------- */
function setCheck(id, state, val = "") {
  const li = $("#" + id);
  li.className = state;
  $(".state", li).innerHTML = state === "ok" ? icon("check") : state === "fail" ? icon("x") : state === "run" ? '<span class="spinner"></span>' : "";
  $(".val", li).textContent = val;
}

async function boot() {
  ["#boot-msg", "#boot-actions", "#boot-fine"].forEach(s => $(s).classList.add("hidden"));
  setCheck("ck-cli", "run"); setCheck("ck-acc", "wait"); setCheck("ck-agent", "wait");
  const acc = await api().account();
  setCheck("ck-cli", acc.cli ? "ok" : "fail", acc.cli ? "hazır" : "bulunamadı");
  if (!acc.cli) return bootFail(acc.message || "Claude Code bulunamadı. Uygulama paketi eksik olabilir.", false);
  setCheck("ck-acc", acc.found ? "ok" : "fail", acc.found ? (acc.plan || acc.method || "giriş yapılmış") : "giriş yok");
  if (!acc.found) return bootFail(acc.message || "Bu bilgisayarda Claude'a giriş yapılmamış.", true);
  S.account = acc;
  if (acc.message) { $("#boot-msg").textContent = acc.message; $("#boot-msg").classList.remove("hidden"); }
  setCheck("ck-agent", "run", "bağlanıyor");
  api().start();
}
function bootFail(msg, canLogin) {
  $("#boot-msg").textContent = msg; $("#boot-msg").classList.remove("hidden");
  $("#boot-actions").classList.remove("hidden");
  $("#btn-login").classList.toggle("hidden", !canLogin);
  $("#boot-fine").classList.toggle("hidden", !canLogin);
}

/* ---------------- Sohbet ---------------- */
const col = () => $("#col");
function scrollEnd() { const t = $("#thread"); t.scrollTop = t.scrollHeight; }
function append(el) { const ty = S.typing; if (ty && ty.parentNode) col().insertBefore(el, ty); else col().appendChild(el); scrollEnd(); return el; }

function welcome() {
  col().innerHTML = "";
  const w = h("div", { class: "welcome" }, `
    <h1>Bu akşam <em>ne izliyoruz?</em></h1>
    <p>Kimlerin izleyeceğini ve ne kadar vaktiniz olduğunu yazın. Herkesin zevkine ve platformuna uyan adayları bulur, oylamaya sunarım.</p>
    <div class="prompts"></div>`);
  const prompts = [
    ["Grup", "Ayşe, Mehmet ve Zeynep'le izleyeceğiz; 2 saati geçmesin."],
    ["Yeni kişi", "Can da geliyor: Disney Plus'ı var, animasyon sever, gerilimden hoşlanmaz."],
    ["Hafıza", "Mehmet Inception'ı izledi ve beğendi."],
    ["Takip", "Anatomy of a Fall'u izlemek istiyoruz ama hiçbir yerde yok galiba?"],
  ];
  for (const [k, t] of prompts) {
    $(".prompts", w).appendChild(h("button", { class: "prompt", type: "button", onclick: () => { if (S.busy) return; $("#input").value = t; autosize(); $("#input").focus(); } },
      `<small>${k}</small>${esc(t)}`));
  }
  col().appendChild(w);
}
function addMsg(who, text) {
  $(".welcome")?.remove();
  if (who === "user") return append(h("div", { class: "msg user" }, `<div class="body selectable">${esc(text)}</div>`));
  return append(h("div", { class: "msg agent" }, `<div class="who"><b>Film Ajanı</b><span>${clock()}</span></div><div class="body selectable">${md(text)}</div>`));
}
function addNote(text, err = false) { return append(h("div", { class: "note" + (err ? " err" : "") }, esc(text))); }

function showTyping(label) {
  if (!S.typing) S.typing = col().appendChild(h("div", { class: "typing" }, `<span class="reel"><i></i><i></i><i></i><i></i></span><span></span>`));
  $("span:last-child", S.typing).textContent = label || "Düşünüyor";
  scrollEnd();
}
function hideTyping() { S.typing?.remove(); S.typing = null; }

/* Puanlar: IMDb (10 üzerinden), Tomatometer ve Popcornmeter (yüzde). Ortalama 100 üzerinden, Python'da hesaplanır. */
function scores(p) {
  if (!p) return "";
  const items = [];
  if (p.imdb != null) items.push(["IMDb", String(p.imdb).replace(".", ",")]);
  if (p.tomatometer != null) items.push(["Tomatometer", "%" + p.tomatometer]);
  if (p.popcornmeter != null) items.push(["Popcornmeter", "%" + p.popcornmeter]);
  return items.length ? `<div class="scores">${items.map(([k, v]) => `<span class="sc"><small>${k}</small><b>${esc(v)}</b></span>`).join("")}</div>` : "";
}
function avgBadge(p) {
  return p && p.ortalama != null
    ? `<div class="avg" title="IMDb (×10), Tomatometer ve Popcornmeter ortalaması, 100 üzerinden"><b>${p.ortalama}</b><small>ORT.</small></div>` : "";
}
function altTitle(c) { return c.tr_baslik ? `<div class="alt">${esc(c.tr_baslik)}</div>` : ""; }
function offPlatform(c) { return c.platform_disi ? `<div class="off">Platformunuzda yok · ${esc(c.platform_notu || "")}</div>` : ""; }

function ticket(win, res) {
  const c = S.voteCands[win.film_id] || {};
  const yer = (c.izlenebilecegi_yer || []).join(", ") || (c.platform_disi ? "platformunuzda yok" : "");
  const meta = [c.yil, c.sure_dk && `${c.sure_dk} dk`, yer, (c.turler || []).slice(0, 2).join(", ")].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join("");
  const n = Object.values(res.sayim || {})[0] || 0, total = Object.keys(res.oylar || {}).length;
  append(h("div", { class: "ticket" }, `
    <div class="main-part"><div class="kicker">Bu akşamın filmi</div><h3>${esc(c.baslik || win.baslik)}</h3>${altTitle(c)}<div class="meta">${meta}</div>${scores(c.puanlar)}${offPlatform(c)}</div>
    <div class="stub">${c.puanlar && c.puanlar.ortalama != null ? `<div class="avg-s"><div class="votes">${c.puanlar.ortalama}</div><small>ORT. PUAN</small></div>` : ""}<div><div class="votes">${n}/${total}</div><small>OY</small></div></div>`));
}

/* Kurallara uymayan filmler ana öneriden ayrı, neyin esnetilmesi gerektiğiyle gösterilir */
function alternatives(list) {
  if (!list.length) return;
  const cards = list.map(c => `<div class="alt-card"><h4>${esc(c.baslik)}</h4>${altTitle(c)}
      <div class="meta">${esc([c.yil, c.sure_dk && c.sure_dk + " dk", (c.turler || []).slice(0, 2).join(", ")].filter(Boolean).join(" · "))}</div>
      <ul>${(c.ihlaller || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`).join("");
  append(h("section", { class: "alts selectable", "aria-label": "Kural esnetilirse alternatifler" },
    `<header><b>Kural esnetilirse</b><span>Bunlar öneri listesinde değil; her biri aşağıdaki kurala takılıyor.</span></header><div class="alt-grid">${cards}</div>`));
}

/* ---------------- Gönderme ---------------- */
function autosize() { const t = $("#input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 160) + "px"; }
function setBusy(b) {
  S.busy = b;
  const btn = $("#btn-send");
  btn.classList.toggle("stop", b);
  btn.innerHTML = icon(b ? "stop" : "up");
  btn.setAttribute("aria-label", b ? "Durdur" : "Gönder"); btn.title = b ? "Durdur" : "Gönder";
  const st = $("#status"); st.classList.toggle("busy", b); $("span:last-child", st).textContent = b ? "Çalışıyor" : "Boşta";
  $("#btn-new").disabled = b;
  const inp = $("#input");
  inp.disabled = b;
  inp.placeholder = b ? "Ajan film arıyor… Durdurmak için sağdaki düğmeye basın" : "Kimler izleyecek, ne kadar vaktiniz var?";
  $("#composer").classList.toggle("locked", b);
  if (!b) { hideTyping(); clearInterval(S.tickTimer); inp.focus(); }
}
function submit(e) {
  e?.preventDefault();
  if (S.busy) { api().stop(); showTyping("Durduruluyor"); return; }
  const text = $("#input").value.trim();
  if (!text) return;
  $("#input").value = ""; autosize();
  addMsg("user", text);
  newRun(text);
  setBusy(true); showTyping("Düşünüyor");
  api().send(text);
}

/* ---------------- Sahne arkası ---------------- */
function newRun(text) {
  $("#runs .empty")?.remove();
  /* Yalnızca son istek açık durur; eskiler tek satırlık özete kapanır (tıklayınca açılır) */
  document.querySelectorAll("#runs .run").forEach(r => r.open = false);
  const run = h("details", { class: "run", open: "" }, `<summary class="run-h"><span class="q">${clock()} · ${esc(text)}</span><span class="t">0 sn</span></summary><ul class="steps"></ul>`);
  $("#runs").prepend(run);
  S.run = run; S.runStart = Date.now();
  clearInterval(S.tickTimer);
  S.tickTimer = setInterval(() => { $(".t", run).textContent = Math.round((Date.now() - S.runStart) / 1000) + " sn"; }, 1000);
}
function stage(key) {
  if (!S.run || !STAGE_LABELS[key]) return;
  $(".steps", S.run).appendChild(h("li", { class: "step" + (key === "karar" ? " done" : "") }, esc(STAGE_LABELS[key])));
}

/* ---------------- Yan panel ---------------- */
async function refreshSide() {
  const d = await api().side();
  if (!d) return;
  S.people = d.uyeler;
  const box = $("#people"); box.innerHTML = "";
  if (!d.uyeler.length) box.innerHTML = `<p class="empty">Henüz kimse yok. Sohbette anlatabilir ya da buradan ekleyebilirsiniz.</p>`;
  for (const p of d.uyeler) {
    const sub = p.platformlar.length ? p.platformlar.join(", ") : "platform belirtilmemiş";
    box.appendChild(h("button", { class: "person", type: "button", title: `${title(p.ad)} kişisini düzenle`, "aria-label": `${title(p.ad)} kişisini düzenle`, onclick: () => openMember(p.ad) },
      `${avatar(p.ad)}<span class="who"><span class="nm">${esc(title(p.ad))}</span><span class="sub" style="display:block">${esc(sub)}</span></span><span class="edit">${icon("pencil")}</span>`));
  }
  const wl = $("#watchlist"); wl.innerHTML = "";
  if (!d.izleme.length) wl.innerHTML = `<p class="empty">Türkiye'de henüz olmayan bir filmi takibe aldığınızda burada görünür.</p>`;
  for (const w of d.izleme) {
    wl.appendChild(h("div", { class: "watch" }, `${icon("clock")}<span><span class="t">${esc(w.baslik)}</span><span class="sub" style="display:block">${esc(w.uyeler.map(title).join(", "))} bekliyor</span></span>`));
  }
}
function setSource(tmdb) {
  const p = $("#pill-source");
  p.classList.toggle("warn", !tmdb);
  $("span:last-child", p).textContent = tmdb ? "TMDB · Türkiye kataloğu" : "Örnek katalog · 30 film";
  p.title = tmdb ? "Film verisi TMDB'den geliyor" : "Gerçek katalog için Ayarlar'dan ücretsiz bir TMDB anahtarı ekleyin";
}

/* ---------------- Pencereler ---------------- */
function modal(html, cls = "", dismissable = true) {
  const ov = h("div", { class: "overlay" }, `<div class="modal ${cls}" role="dialog" aria-modal="true">${html}</div>`);
  $("#layer").appendChild(ov);
  const close = () => { ov.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = e => { if (e.key === "Escape" && dismissable && ov === $("#layer").lastElementChild) close(); };
  document.addEventListener("keydown", onKey);
  return { el: $(".modal", ov), close };
}

const CRITERIA = ["Daha kısa", "Daha yeni", "Daha eğlenceli", "Daha gerilimli", "Başka tür"];

function openVote(d) {
  d.adaylar.forEach(a => S.voteCands[a.film_id] = a);
  const cands = d.adaylar.map((a, i) => {
    const yer = (a.izlenebilecegi_yer || []).join(", ") || (a.platform_disi ? "" : "platform ?");
    return `<div class="cand${a.puanlar && a.puanlar.ortalama != null ? " has-avg" : ""}">${avgBadge(a.puanlar)}<div class="no">${String(i + 1).padStart(2, "0")}</div><h4>${esc(a.baslik)}</h4>${altTitle(a)}
      <div class="meta">${esc([a.yil, a.sure_dk && a.sure_dk + " dk", yer].filter(Boolean).join(" · "))}</div>
      ${scores(a.puanlar)}${offPlatform(a)}
      ${a.neden ? `<div class="why">${esc(a.neden)}</div>` : ""}</div>`;
  }).join("");
  const voters = d.uyeler.map(u => `<div class="voter" data-u="${esc(u)}">
      <span class="nm">${avatar(u)}${esc(title(u))}</span>
      <span class="seg" role="group" aria-label="${esc(title(u))} oyu">${d.adaylar.map((a, i) => `<button type="button" data-v="${a.film_id}" aria-pressed="false" title="${esc(a.baslik)}">${i + 1}</button>`).join("")}<button type="button" class="none" data-v="none" aria-pressed="false">Hiçbiri</button></span>
      <input class="field" maxlength="140" placeholder="Yorum (isteğe bağlı)" aria-label="${esc(title(u))} yorumu">
      <div class="crit hidden">${CRITERIA.map(c => `<button type="button" class="chip" aria-pressed="false">${c}</button>`).join("")}</div></div>`).join("");
  const m = modal(`
    <div class="modal-h"><h2>Oylama</h2><span class="tag">${d.tur}. tur / ${d.toplam_tur}</span></div>
    <p class="modal-sub">Herkes bir film seçsin. “Hiçbiri” diyen, altında ne aradığını belirtsin; sonraki tur buna göre aranır.</p>
    <div class="modal-b"><div class="cands">${cands}</div><div class="voters">${voters}</div></div>
    <div class="modal-f"><span class="count"></span>
      <button class="btn ghost" data-a="none">Kimse ikna olmadı</button>
      <button class="btn primary" data-a="send" disabled>Oyları gönder</button></div>`, "", false);
  showTyping("Oylar bekleniyor");
  const choice = {};
  const update = () => {
    const n = Object.keys(choice).length;
    $(".count", m.el).textContent = `${n} / ${d.uyeler.length} kişi oy verdi`;
    $('[data-a="send"]', m.el).disabled = n < d.uyeler.length;
  };
  const pick = (row, value) => {
    row.querySelectorAll(".seg button").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.v === value)));
    const none = value === "none";
    choice[row.dataset.u] = none ? null : Number(value);
    row.classList.toggle("wants", none);
    $(".crit", row).classList.toggle("hidden", !none);
    $("input", row).placeholder = none ? "Ne arıyorsunuz? Örn. 2010 sonrası bir komedi" : "Yorum (isteğe bağlı)";
    update();
  };
  m.el.querySelectorAll(".voter").forEach(row => {
    row.querySelectorAll(".seg button").forEach(b => b.addEventListener("click", () => {
      pick(row, b.dataset.v);
      if (b.dataset.v === "none") $("input", row).focus();
    }));
    row.querySelectorAll(".crit .chip").forEach(c => c.addEventListener("click", () => {
      const on = c.getAttribute("aria-pressed") !== "true";
      c.setAttribute("aria-pressed", String(on)); c.classList.toggle("on", on);
    }));
  });
  $('[data-a="send"]', m.el).addEventListener("click", () => {
    const oylar = {};
    m.el.querySelectorAll(".voter").forEach(row => {
      const none = choice[row.dataset.u] === null;
      const chips = none ? [...row.querySelectorAll('.crit [aria-pressed="true"]')].map(c => c.textContent) : [];
      oylar[row.dataset.u] = { secim: choice[row.dataset.u], yorum: [...chips, $("input", row).value.trim()].filter(Boolean).join(", ") };
    });
    api().vote(d.id, oylar); m.close(); showTyping("Oylar sayılıyor");
  });
  /* Toplu ret de aynı not alanlarına bağlanır: işaretler, göndermeden önce ne istendiği yazılabilir */
  $('[data-a="none"]', m.el).addEventListener("click", () => {
    m.el.querySelectorAll(".voter").forEach(row => pick(row, "none"));
    $(".voter input", m.el).focus();
  });
  update();
}

async function openSettings() {
  const s = await api().settings();
  let model = s.model;
  const models = [["sonnet", "Sonnet", "Dengeli, önerilen"], ["opus", "Opus", "En güçlü, limiti hızlı doldurur"], ["haiku", "Haiku", "En hızlı, daha yüzeysel"]];
  const m = modal(`
    <div class="modal-h"><h2>Ayarlar</h2></div>
    <div class="modal-b">
      <div class="row"><label class="lbl" for="tmdb">TMDB anahtarı</label>
        <p class="help">Gerçek Türkiye kataloğu ve platform bilgisi için. themoviedb.org → Ayarlar → API, ücretsiz.</p>
        <div class="input-row"><input class="field" id="tmdb" type="password" autocomplete="off" placeholder="${s.tmdb_set ? "Kayıtlı anahtar: " + esc(s.tmdb_hint) + " (değiştirmek için yazın)" : "Anahtar yok, örnek katalog kullanılıyor"}">
        ${s.tmdb_set ? '<button class="btn" id="tmdb-clear" type="button">Kaldır</button>' : ""}</div></div>
      <div class="row"><span class="lbl">Model</span><p class="help">Kullanım Claude planınızın limitinden düşer.</p>
        <div class="models">${models.map(([k, a, b]) => `<button type="button" class="model" data-m="${k}" aria-pressed="${k === model}"><b>${a}</b><span>${b}</span></button>`).join("")}</div></div>
      <div class="row"><span class="lbl">Öneriler</span>
        <label class="check"><input type="checkbox" id="offplat" ${s.platform_disi ? "checked" : ""}><span><b>Platformlarda olmayan filmleri de öner</b>
        Kapalıyken yalnızca grubun platformlarında izlenebilen filmler önerilir. Açıkken kiralık, satın alınabilir ya da Türkiye'de hiç olmayan filmler de gelir; kartlarında “Platformunuzda yok” yazar.</span></label></div>
      <div class="row"><span class="lbl">Örnek kişiler</span><p class="help">Denemek için Ayşe, Mehmet ve Zeynep'i profilleriyle ekler.</p>
        <button class="btn" id="demo" type="button">${icon("user-plus")}Örnek kişileri ekle</button></div>
      <div class="row" style="margin-bottom:0"><span class="lbl">Veriler</span><p class="help">Hafıza, ayarlar ve kayıtlar bu klasörde durur.</p>
        <button class="link" id="open-data" type="button">${icon("folder")}<span class="path">${esc(s.data_dir)}</span></button></div>
    </div>
    <div class="modal-f"><span class="count"></span><button class="btn ghost" data-a="cancel">Vazgeç</button><button class="btn primary" data-a="save">Kaydet</button></div>`, "sm");
  let clear = false;
  m.el.querySelectorAll(".model").forEach(b => b.addEventListener("click", () => {
    model = b.dataset.m; m.el.querySelectorAll(".model").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
  }));
  $("#tmdb-clear", m.el)?.addEventListener("click", e => { clear = true; $("#tmdb", m.el).value = ""; $("#tmdb", m.el).placeholder = "Kaydedince anahtar silinecek"; e.target.remove(); });
  $("#demo", m.el).addEventListener("click", async e => { await api().add_demo(); e.target.closest("button").outerHTML = '<span class="help" style="margin:0">Eklendi.</span>'; refreshSide(); });
  $("#open-data", m.el).addEventListener("click", () => api().open_data_dir());
  $('[data-a="cancel"]', m.el).addEventListener("click", m.close);
  $('[data-a="save"]', m.el).addEventListener("click", async () => {
    const key = $("#tmdb", m.el).value.trim();
    const r = await api().save_settings(clear ? "" : (key || null), model, $("#offplat", m.el).checked);
    m.close();
    setSource(r.tmdb_set);
    if (r.restarted) { setBusy(true); showTyping("Yeni oturum açılıyor"); }
  });
}

async function openMember(name) {
  if (S.busy) { toast("Ajan çalışıyor", "Kişileri ajan işini bitirince düzenleyebilirsiniz."); return; }
  const meta = await api().catalog();
  const p = name ? await api().member(name) : null;
  const state = {};  // tür → "like" | "dislike"
  (p?.sevdigi_turler || []).forEach(g => state[g] = "like");
  (p?.sevmedigi_turler || []).forEach(g => state[g] = "dislike");
  const plats = new Set(p?.platformlar || []);
  const m = modal(`
    <div class="modal-h"><h2>${name ? esc(title(name)) : "Yeni kişi"}</h2></div>
    <div class="modal-b">
      ${name ? "" : `<div class="row"><label class="lbl" for="pname">Ad</label><input class="field" id="pname" maxlength="40" placeholder="Örneğin Can" style="max-width:280px"></div>`}
      <div class="row"><span class="lbl">Türler</span>
        <p class="help">Bir kez tıklayınca sevdiği, iki kez tıklayınca sevmediği tür olur. Sevmediği türler hiç önerilmez.</p>
        <div class="legend"><span class="l1">Sever</span><span class="l2">Sevmez</span></div>
        <div class="chips" id="genres">${meta.genres.map(g => `<button type="button" class="chip" data-g="${esc(g)}">${esc(g)}</button>`).join("")}</div></div>
      <div class="row" style="margin-bottom:0"><span class="lbl">Platformlar</span>
        <div class="chips" id="plats">${meta.platforms.map(x => `<button type="button" class="chip" data-p="${esc(x)}">${esc(x)}</button>`).join("")}</div></div>
    </div>
    <div class="modal-f">${name ? `<button class="btn ghost danger" data-a="del">Kişiyi sil</button>` : ""}<span class="count" id="merr" style="color:var(--red)"></span><button class="btn ghost" data-a="cancel">Vazgeç</button><button class="btn primary" data-a="save">Kaydet</button></div>`, "sm");
  const paint = () => {
    m.el.querySelectorAll("#genres .chip").forEach(c => { c.className = "chip " + (state[c.dataset.g] || ""); c.setAttribute("aria-label", c.dataset.g + (state[c.dataset.g] === "like" ? ", sever" : state[c.dataset.g] === "dislike" ? ", sevmez" : "")); });
    m.el.querySelectorAll("#plats .chip").forEach(c => { c.className = "chip" + (plats.has(c.dataset.p) ? " on" : ""); c.setAttribute("aria-pressed", String(plats.has(c.dataset.p))); });
  };
  m.el.querySelectorAll("#genres .chip").forEach(c => c.addEventListener("click", () => {
    const g = c.dataset.g; state[g] = !state[g] ? "like" : state[g] === "like" ? "dislike" : undefined; if (!state[g]) delete state[g]; paint();
  }));
  m.el.querySelectorAll("#plats .chip").forEach(c => c.addEventListener("click", () => { const x = c.dataset.p; plats.has(x) ? plats.delete(x) : plats.add(x); paint(); }));
  paint();
  $("#pname", m.el)?.focus();
  $('[data-a="cancel"]', m.el).addEventListener("click", m.close);
  const del = $('[data-a="del"]', m.el);
  if (del) del.addEventListener("click", async () => {
    if (!del.classList.contains("confirm")) {  // tarayıcı onay penceresi yerine iki adımlı düğme
      del.classList.add("confirm"); del.textContent = "Silmek için tekrar tıklayın";
      setTimeout(() => { if (del.isConnected) { del.classList.remove("confirm"); del.textContent = "Kişiyi sil"; } }, 4000);
      return;
    }
    const r = await api().delete_member(name);
    if (r && r.error) { $("#merr", m.el).textContent = r.error; return; }
    m.close(); refreshSide(); toast("Kişi silindi", `${title(name)} ve izleme geçmişi kaldırıldı.`, 4000);
  });
  $('[data-a="save"]', m.el).addEventListener("click", async () => {
    const ad = name || $("#pname", m.el).value.trim();
    if (!ad) { $("#merr", m.el).textContent = "Bir ad yazın."; $("#pname", m.el).focus(); return; }
    const like = Object.keys(state).filter(g => state[g] === "like"), dislike = Object.keys(state).filter(g => state[g] === "dislike");
    const r = await api().save_member(ad, like, dislike, [...plats]);
    if (r && r.error) { $("#merr", m.el).textContent = r.error; return; }
    m.close(); refreshSide();
  });
}

function toast(t, s, ms = 6000) {
  const el = h("div", { class: "toast", role: "status" }, `<b>${esc(t)}</b><span>${esc(s)}</span>`);
  document.body.appendChild(el); setTimeout(() => el.remove(), ms);
}

/* ---------------- Python'dan gelen olaylar ---------------- */
const FA = {
  on(kind, d) { const f = this["_" + kind]; if (f) try { f.call(this, d || {}); } catch (e) { console.error(kind, e); } },
  _ready(d) {
    if (!$("#app").classList.contains("hidden")) { setBusy(false); return; }
    setCheck("ck-agent", "ok", "hazır");
    setTimeout(() => {
      $("#boot").remove(); $("#app").classList.remove("hidden");
      const a = $("#pill-account"); $("span:last-child", a).textContent = `Claude · ${S.account.plan || S.account.method || "bağlı"}`;
      setSource(d.tmdb); welcome(); refreshSide(); $("#input").focus();
      S.model = d.model; $("#hint-right").textContent = `Model: ${d.model}`;
    }, 450);
  },
  _fatal(d) { setCheck("ck-agent", "fail", "başlamadı"); bootFail("Ajan başlatılamadı: " + d.text, true); },
  _assistant(d) { addMsg("agent", d.text); },
  _done(d) {
    if (S.run) { clearInterval(S.tickTimer); if (d.sure_sn != null) $(".t", S.run).textContent = secs(d.sure_sn); }
    setBusy(false); refreshSide();
  },
  _error(d) {
    const t = d.text.toLowerCase();
    let hint = "";
    if (/auth|login|401|oauth|credential/.test(t)) hint = " Claude oturumunuz kapanmış olabilir; uygulamayı yeniden açın.";
    else if (/rate|limit|usage/.test(t)) hint = " Claude kullanım limitinize ulaşmış olabilirsiniz; biraz sonra tekrar deneyin.";
    addNote(d.text + hint, true);
  },
  _stage(d) { stage(d.asama); },
  _tool_call(d) { if (NOW_LABELS[d.name]) showTyping(NOW_LABELS[d.name]); },
  _tool_result(d) {
    if (d.name === "alternatifleri_goster" && d.output) {
      try { alternatives(JSON.parse(d.output).alternatifler || []); } catch { /* bozuk çıktı gösterilmez */ }
    }
    if (d.name === "grup_oylamasi" && d.output) {
      let r; try { r = JSON.parse(d.output); } catch { return; }
      if (r.uzlasma && r.kazanan) ticket(r.kazanan, r);
      else if (r.kimse_ikna_olmadi) showTyping("Yeni adaylar aranıyor");
    }
  },
  _subagent(d) { if (d.state === "start") showTyping(`${AGENT_LABELS[d.agent || ""] || "Yardımcı ajan"} çalışıyor`); },
  _hook(d) { showTyping(d.text); },
  _vote_request(d) { openVote(d); },
  _side_refresh() { refreshSide(); },
  _session(d) { welcome(); if (d.note) addNote(d.note); setBusy(false); if (d.model) $("#hint-right").textContent = `Model: ${d.model}`; },
  _watch_arrived(e) {
    const text = `${e.baslik} artık Türkiye'de ${e.platformlar.join(", ")} üzerinde. Haber verilecekler: ${e.uyeler.map(title).join(", ")}.`;
    addNote("İzleme listesi · " + text);
    toast("Beklediğiniz film geldi", text, 15000);
  },
  _watch_checked(d) { if (d.gelen) refreshSide(); },
};
window.FA = FA;

/* ---------------- Bağlantılar ---------------- */
window.addEventListener("pywebviewready", () => {
  $("#btn-retry").addEventListener("click", boot);
  $("#btn-login").addEventListener("click", async () => { if (!(await api().login())) toast("Giriş açılamadı", "Claude Code bulunamadı."); });
  $("#composer").addEventListener("submit", submit);
  $("#input").addEventListener("input", autosize);
  $("#input").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!S.busy) submit(); } });
  $("#btn-new").addEventListener("click", () => { if (S.busy) return; setBusy(true); showTyping("Yeni oturum açılıyor"); api().new_session(); });
  $("#btn-settings").addEventListener("click", openSettings);
  $("#pill-source").addEventListener("click", openSettings);
  $("#btn-add-person").addEventListener("click", () => openMember(null));
  $("#btn-add-person-2").addEventListener("click", () => openMember(null));
  boot();
});
