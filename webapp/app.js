const tg = window.Telegram?.WebApp;
const $ = (s) => document.querySelector(s);
const fmt = (n) => Number(n).toLocaleString("ru-RU");
let S = null;          // server holatidan olingan ma'lumot
let rotation = 0;      // g'ildirakning jami burilishi
let spinning = false;
let timer = null;

if (tg) {
  tg.ready(); tg.expand();
  try { tg.setHeaderColor("#0A2A2B"); tg.setBackgroundColor("#0F3D3E"); } catch (e) {}
}

async function api(path, method = "GET", body) {
  const headers = { "X-Init-Data": tg?.initData || "" };
  if (body) headers["Content-Type"] = "application/json";
  const r = await fetch("/api" + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || "Xatolik yuz berdi");
  return d;
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toast.id); toast.id = setTimeout(() => t.classList.remove("show"), 2600);
}
function haptic(type = "success") { try { tg?.HapticFeedback.notificationOccurred(type); } catch (e) {} }
function showModal(big, text) {
  $("#modalBig").textContent = big; $("#modalText").textContent = text; $("#modal").classList.add("show");
}
$("#modalOk").onclick = () => $("#modal").classList.remove("show");
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------- navigatsiya ----------
document.querySelectorAll(".tabbar button").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll(".tabbar button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
    try { tg?.HapticFeedback.selectionChanged(); } catch (e) {}
  };
});
const goTab = (name) => document.querySelector(`.tabbar [data-tab="${name}"]`).click();

// ---------- g'ildirak ----------
const COLORS = [["#EF5B4B", "#fff"], ["#F6B33D", "#0A2A2B"], ["#2A8C82", "#fff"], ["#BFE3D0", "#0A2A2B"]];

function drawWheel() {
  const prizes = S.wheel.prizes, n = prizes.length, seg = (Math.PI * 2) / n;
  const cv = $("#canvas"), size = cv.parentElement.clientWidth, dpr = window.devicePixelRatio || 1;
  cv.width = cv.height = size * dpr;
  const ctx = cv.getContext("2d");
  ctx.scale(dpr, dpr); ctx.translate(size / 2, size / 2);
  const r = size / 2;
  prizes.forEach((p, i) => {
    const a0 = -Math.PI / 2 + i * seg, [bg, fg] = COLORS[i % COLORS.length];
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.arc(0, 0, r, a0, a0 + seg); ctx.closePath();
    ctx.fillStyle = bg; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = "#0A2A2B"; ctx.stroke();
    ctx.save(); ctx.rotate(a0 + seg / 2);
    ctx.fillStyle = fg; ctx.textAlign = "right"; ctx.textBaseline = "middle";
    ctx.font = `700 ${Math.round(size * 0.075)}px Unbounded, sans-serif`;
    ctx.fillText(p, r - size * 0.07, 0);
    ctx.restore();
  });
}

function renderSpin() {
  clearInterval(timer);
  const btn = $("#spinBtn"), hint = $("#spinHint");
  if (S.wheel.can_spin) {
    btn.disabled = false; btn.textContent = "Aylantirish";
    hint.textContent = "Bugungi bepul urinishingiz tayyor";
    return;
  }
  btn.disabled = true;
  let left = S.wheel.reset_in;
  const tick = () => {
    if (left <= 0) { clearInterval(timer); load(); return; }
    const h = String(Math.floor(left / 3600)).padStart(2, "0");
    const m = String(Math.floor((left % 3600) / 60)).padStart(2, "0");
    const s = String(left % 60).padStart(2, "0");
    btn.textContent = `${h}:${m}:${s}`;
    hint.textContent = "Keyingi urinishgacha qolgan vaqt";
    left--;
  };
  tick(); timer = setInterval(tick, 1000);
}

$("#spinBtn").onclick = async () => {
  if (spinning || !S.wheel.can_spin) return;
  spinning = true; $("#spinBtn").disabled = true;
  try {
    const r = await api("/spin", "POST");
    const n = S.wheel.prizes.length, seg = 360 / n;
    const jitter = (Math.random() - 0.5) * seg * 0.6;
    const base = Math.ceil(rotation / 360) * 360;
    rotation = base + 360 * 5 + (360 - (r.index + 0.5) * seg) + jitter;
    $("#wheel").style.transform = `rotate(${rotation}deg)`;
    setTimeout(() => {
      spinning = false;
      S.user.balance = r.balance; S.wheel.can_spin = false; S.wheel.reset_in = 86400;
      renderHeader(); showModal(`+${r.amount}`, "so’m hisobingizga qo’shildi"); haptic();
      load();
    }, 5400);
  } catch (e) {
    spinning = false; toast(e.message); haptic("error"); renderSpin();
  }
};

// ---------- sarlavha ----------
function renderHeader() {
  $("#uname").textContent = S.user.name || "Foydalanuvchi";
  $("#avatar").textContent = (S.user.name || "?").trim().charAt(0).toUpperCase();
  $("#balance").textContent = fmt(S.user.balance);
  if (S.withdraw) renderWallet();
}

// ---------- vazifalar ----------
const opened = new Set();

function renderTasks() {
  const list = $("#taskList"); list.innerHTML = "";
  const ad = S.ad, left = ad.limit - ad.watched;

  // 1) reklama
  list.insertAdjacentHTML("beforeend", `
    <div class="item ${left <= 0 ? "done" : ""}">
      <div class="txt"><b>Reklama ko’rish</b><small>${ad.watched}/${ad.limit} bugun</small></div>
      <span class="reward">+${fmt(ad.reward)}</span>
      <button id="adBtn" ${left <= 0 || !ad.available ? "disabled" : ""}>${left <= 0 ? "Limit tugadi" : !ad.available ? "Reklama yo’q" : "Ko’rish"}</button>
    </div>`);
  $("#adBtn").onclick = watchAd;

  // 2) do'st taklif qilish
  list.insertAdjacentHTML("beforeend", `
    <div class="item">
      <div class="txt"><b>Do’st taklif qilish</b><small>Har bir do’st uchun</small></div>
      <span class="reward">+${fmt(S.referral.bonus)}</span>
      <button id="invBtn">Taklif</button>
    </div>`);
  $("#invBtn").onclick = () => goTab("friends");

  // 3) kanallarga obuna
  if (!S.tasks.length) return;
  list.insertAdjacentHTML("beforeend", `<small style="margin-top:6px">Kanallarga obuna bo’ling</small>`);
  S.tasks.forEach((t) => {
    const el = document.createElement("div");
    el.className = "item" + (t.done ? " done" : "");
    el.innerHTML = `<div class="txt"><b>${esc(t.title)}</b><small>Kanalga obuna bo’ling</small></div>
      <span class="reward">+${fmt(t.reward)}</span>
      <button>${t.done ? "Bajarildi" : opened.has(t.id) ? "Tekshirish" : "Obuna"}</button>`;
    const btn = el.querySelector("button");
    btn.disabled = t.done;
    btn.onclick = async () => {
      if (!opened.has(t.id)) {
        opened.add(t.id);
        tg?.openTelegramLink ? tg.openTelegramLink(t.link) : window.open(t.link, "_blank");
        btn.textContent = "Tekshirish"; return;
      }
      btn.disabled = true;
      try {
        const r = await api(`/task/${t.id}/claim`, "POST");
        S.user.balance = r.balance; renderHeader();
        showModal(`+${r.amount}`, "so’m vazifa uchun qo’shildi"); haptic(); load();
      } catch (e) { toast(e.message); haptic("error"); btn.disabled = false; }
    };
    list.appendChild(el);
  });
}

let adTimer = null;

function stopVideo() { const v = $("#adVideo"); v.pause(); v.removeAttribute("src"); v.load(); }
function closeAd() { clearInterval(adTimer); stopVideo(); $("#adModal").classList.remove("show"); load(); }
$("#adClose").onclick = closeAd;

function showOwnAd(r) {
  const ad = r.ad;
  const img = $("#adImg"), vid = $("#adVideo");
  img.hidden = vid.hidden = true;
  if (ad.media_url && ad.media_type === "video") { vid.src = ad.media_url; vid.hidden = false; vid.play().catch(() => {}); }
  else if (ad.media_url) { img.src = ad.media_url; img.hidden = false; }
  $("#adTitle").textContent = ad.title; $("#adBody").textContent = ad.body || "";
  const lk = $("#adLink"); lk.hidden = !ad.link;
  lk.onclick = () => (tg?.openLink ? tg.openLink(ad.link) : window.open(ad.link, "_blank"));
  const claim = $("#adClaim"), bar = $("#adBar"), t0 = Date.now();
  claim.disabled = true; bar.style.width = "0"; $("#adModal").classList.add("show");
  clearInterval(adTimer);
  adTimer = setInterval(() => {
    const left = Math.max(0, ad.seconds - (Date.now() - t0) / 1000);
    bar.style.width = (100 - (left / ad.seconds) * 100) + "%";
    claim.textContent = left > 0 ? `Kuting… ${Math.ceil(left)}` : `+${fmt(ad.reward)} so’m olish`;
    if (left <= 0) { clearInterval(adTimer); claim.disabled = false; }
  }, 200);
  claim.onclick = async () => {
    claim.disabled = true;
    try { await finishAd(r.id); stopVideo(); $("#adModal").classList.remove("show"); }
    catch (e) { toast(e.message); haptic("error"); claim.disabled = false; }
  };
}

async function finishAd(id) {
  const r = await api(`/ad/claim?id=${id}`, "POST");
  S.user.balance = r.balance; renderHeader();
  showModal(`+${fmt(r.amount)}`, "so’m reklama uchun qo’shildi"); haptic(); load();
}

async function watchAd() {
  const btn = $("#adBtn"); btn.disabled = true;
  try {
    const r = await api("/ad/start", "POST");
    if (r.kind === "adsgram") {
      if (!window.Adsgram) throw new Error("Reklama yuklanmadi, qayta urinib ko’ring");
      try { await window.Adsgram.init({ blockId: S.ad.adsgram_block_id }).show(); }
      catch (e) { toast("Reklama oxirigacha ko’rilmadi"); btn.disabled = false; return; }
      await new Promise((res) => setTimeout(res, 300));
      await finishAd(r.id);
    } else {
      showOwnAd(r);
    }
  } catch (e) { toast(e.message); haptic("error"); btn.disabled = false; }
}

// ---------- hamyon ----------
const STATUS = { pending: "Kutilmoqda", paid: "To’langan", rejected: "Rad etilgan" };

function renderWallet() {
  const w = S.withdraw, bal = S.user.balance;
  $("#wBal").textContent = fmt(bal); $("#wMin").textContent = fmt(w.min);
  $("#wBar").style.width = Math.min(100, (bal / w.min) * 100) + "%";
  const can = bal >= w.min && !w.pending;
  $("#wNote").textContent = w.pending ? "Oldingi so’rovingiz ko’rib chiqilmoqda"
    : bal < w.min ? `Yechish uchun yana ${fmt(w.min - bal)} so’m kerak` : "Pul yechish mumkin";
  $("#wBtn").disabled = !can;
  if (can && !$("#wAmount").value) $("#wAmount").value = bal;
  const h = $("#wHist");
  h.innerHTML = w.history.length ? "" : `<div class="empty">Hali so’rovlar yo’q</div>`;
  w.history.forEach((x) => h.insertAdjacentHTML("beforeend", `
    <div class="item"><div class="txt"><b>${fmt(x.amount)} so’m</b><small>${new Date(x.created_at).toLocaleDateString("ru-RU")}</small></div>
    <span class="badge ${x.status}">${STATUS[x.status] || x.status}</span></div>`));
}

$("#wCard").oninput = (e) => {
  e.target.value = e.target.value.replace(/\D/g, "").slice(0, 16).replace(/(.{4})/g, "$1 ").trim();
};
$("#wBtn").onclick = async () => {
  const amount = parseInt($("#wAmount").value, 10);
  if (!amount) return toast("Summani kiriting");
  const okAsk = await new Promise((res) => {
    const msg = `${fmt(amount)} so’m yechib olinsinmi?`;
    tg?.showConfirm ? tg.showConfirm(msg, res) : res(confirm(msg));
  });
  if (!okAsk) return;
  $("#wBtn").disabled = true;
  try {
    const r = await api("/withdraw", "POST", { amount, card: $("#wCard").value, holder: $("#wHolder").value });
    S.user.balance = r.balance; $("#wAmount").value = "";
    showModal("✓", "So’rov yuborildi. Admin tekshirgach pul kartangizga o’tkaziladi."); haptic(); load();
  } catch (e) { toast(e.message); haptic("error"); $("#wBtn").disabled = false; }
};

// ---------- do'stlar ----------
function renderFriends() {
  const r = S.referral;
  $("#refBonus").textContent = fmt(r.bonus); $("#refCount").textContent = r.count;
  $("#refEarned").textContent = fmt(r.earned); $("#refLink").value = r.link;
  const list = $("#friendList");
  list.innerHTML = r.friends.length ? "" : `<div class="empty">Hali do’st taklif qilmadingiz. Havolani ulashing!</div>`;
  r.friends.forEach((f) => list.insertAdjacentHTML("beforeend", `
    <div class="item"><div class="txt"><b>${esc(f.first_name || "Do’st")}</b><small>${f.username ? "@" + esc(f.username) : ""}</small></div>
    <span class="reward">+${fmt(r.bonus)}</span></div>`));
}
$("#shareBtn").onclick = () => {
  const text = "🎡 Omad g’ildiragini aylantiring va pul ishlang!";
  const url = `https://t.me/share/url?url=${encodeURIComponent(S.referral.link)}&text=${encodeURIComponent(text)}`;
  tg?.openTelegramLink ? tg.openTelegramLink(url) : window.open(url, "_blank");
};
$("#copyBtn").onclick = async () => {
  try { await navigator.clipboard.writeText(S.referral.link); toast("Havola nusxalandi"); }
  catch (e) { $("#refLink").select(); toast("Havolani qo’lda nusxalang"); }
};

// ---------- yuklash ----------
async function load() {
  try {
    S = await api("/me");
    renderHeader(); renderTasks(); renderFriends();
    if (!spinning) { drawWheel(); renderSpin(); }
  } catch (e) {
    $("#spinBtn").textContent = "Xatolik"; $("#spinHint").textContent = e.message; toast(e.message);
  }
}
load();
