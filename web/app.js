/* Lingua Engine — Zero-CDN Offline Client */

const state = {
  uiLang: "en",
  srcLang: "en",
  tgtLang: "hi",
  course: null,
  activeModuleIdx: 0,
  lanSession: null,
  lanWs: null,
  lanRole: null,
};

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// ---------------- TABS (Accessible ARIA + Keyboard) ----------------
function initTabs() {
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  function activate(tab) {
    tabs.forEach((t) => {
      const selected = t === tab;
      t.setAttribute("aria-selected", String(selected));
      t.classList.toggle("active", selected);
      t.tabIndex = selected ? 0 : -1;
      const panel = document.getElementById(t.getAttribute("aria-controls"));
      if (panel) panel.hidden = !selected;
    });
    tab.focus();
  }
  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => activate(tab));
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") activate(tabs[(idx + 1) % tabs.length]);
      if (e.key === "ArrowLeft") activate(tabs[(idx - 1 + tabs.length) % tabs.length]);
    });
  });
}

// ---------------- UI LANGUAGE & HEALTH ----------------
async function loadHealth() {
  try {
    const h = await api("/api/health");
    const dictCount = (h.dictionary?.indexed_entries || 0).toLocaleString();
    const neural = h.translator?.neural_pairs?.length ? `Neural: ${h.translator.neural_pairs.join(", ")}` : "Offline Phrase + Dictionary Translator";
    document.getElementById("status-banner").textContent =
      `100% Offline Ready • ${dictCount} indexed dictionary entries • ${neural} • LAN: http://${h.lan_ip}:${location.port || 8765}`;
  } catch {
    document.getElementById("status-banner").textContent = "Server unreachable";
  }
}

async function applyUiLang(lang) {
  state.uiLang = lang;
  const data = await api(`/api/ui/${encodeURIComponent(lang)}`);
  const s = data.strings || {};
  if (s.app_title) document.getElementById("app-title").textContent = s.app_title;
  if (s.nav_course) document.getElementById("tab-course").textContent = s.nav_course;
  if (s.nav_dict) document.getElementById("tab-dict").textContent = s.nav_dict;
  if (s.nav_laws) document.getElementById("tab-laws").textContent = s.nav_laws;
  if (s.nav_builder) document.getElementById("tab-builder").textContent = s.nav_builder;
  if (s.nav_chat) document.getElementById("tab-chat").textContent = s.nav_chat;
  if (s.btn_check) document.getElementById("builder-validate-btn").textContent = s.btn_check;
  await loadLaws();
}

// ---------------- 1-HOUR CRASH COURSE ----------------
async function loadCourse() {
  const course = await api("/api/courses/en-to-hi-crash-60");
  state.course = course;
  document.getElementById("course-title").textContent = course.title;
  document.getElementById("course-subtitle").textContent = course.subtitle;

  const nav = document.getElementById("course-module-nav");
  nav.innerHTML = "";
  course.modules.forEach((m, idx) => {
    const btn = document.createElement("button");
    btn.className = idx === state.activeModuleIdx ? "btn primary" : "btn";
    btn.textContent = `M${m.index}: ${m.title.split(":")[0]}`;
    btn.addEventListener("click", () => {
      state.activeModuleIdx = idx;
      renderCourseModule();
    });
    nav.appendChild(btn);
  });
  renderCourseModule();
}

function renderCourseModule() {
  const course = state.course;
  if (!course) return;
  const mod = course.modules[state.activeModuleIdx];
  const navBtns = document.querySelectorAll("#course-module-nav button");
  navBtns.forEach((b, i) => b.className = i === state.activeModuleIdx ? "btn primary" : "btn");

  const body = document.getElementById("course-module-body");
  body.innerHTML = `
    <div class="card">
      <h3>${esc(mod.title)}</h3>
      <p><strong>Core Pattern:</strong> <code>${esc(mod.pattern_formula)}</code></p>
      <ul>${mod.key_points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
    </div>
    <div class="card">
      <h3>Anchor Examples</h3>
      <div class="grid-2">
        ${mod.examples.map((ex) => `
          <div class="chat-card">
            <div class="deva">${esc(ex.target)}</div>
            <div><strong>${esc(ex.translit)}</strong></div>
            <div class="muted small">Literal: "${esc(ex.literal)}" → <strong>${esc(ex.natural)}</strong></div>
          </div>
        `).join("")}
      </div>
    </div>
    <div class="card">
      <h3>Interactive Drills (Instant Feedback)</h3>
      <div id="module-drills" class="stack"></div>
    </div>
  `;

  const drillsBox = document.getElementById("module-drills");
  mod.drills.forEach((d, idx) => {
    const card = document.createElement("div");
    card.className = "chat-card";
    if (d.type === "phonetic_type") {
      card.innerHTML = `
        <p><strong>Drill ${idx + 1}:</strong> ${esc(d.prompt)}</p>
        <div class="input-row">
          <input type="text" id="drill-in-${idx}" placeholder="Type Hinglish or Devanagari..." />
          <button class="btn primary" id="drill-check-${idx}">Check</button>
        </div>
        <div class="deva" id="drill-live-${idx}"></div>
        <div id="drill-fb-${idx}" class="muted"></div>
      `;
      drillsBox.appendChild(card);
      const inp = card.querySelector(`#drill-in-${idx}`);
      const live = card.querySelector(`#drill-live-${idx}`);
      const fb = card.querySelector(`#drill-fb-${idx}`);
      inp.addEventListener("input", async () => {
        if (!inp.value.trim()) { live.textContent = ""; return; }
        const tr = await api("/api/translit", {
          method: "POST",
          body: JSON.stringify({ text: inp.value, direction: "to_deva" }),
        });
        live.textContent = tr.output;
      });
      card.querySelector(`#drill-check-${idx}`).addEventListener("click", () => {
        const val = inp.value.trim().toLowerCase();
        const devaVal = live.textContent.trim();
        const ok = devaVal === d.expected_target || (d.accepted_roman || []).includes(val) || inp.value.trim() === d.expected_target;
        fb.innerHTML = ok
          ? `<span style="color:var(--ok);font-weight:700;">Correct! ${esc(d.expected_target)}</span>`
          : `<span style="color:var(--err);font-weight:700;">Try again.</span> Hint: ${esc(d.hint)}`;
      });
    } else if (d.type === "slot_build") {
      let chosen = [];
      card.innerHTML = `
        <p><strong>Drill ${idx + 1}:</strong> ${esc(d.prompt)}</p>
        <div class="pill-row" id="slot-bank-${idx}"></div>
        <div class="script-box deva" id="slot-ans-${idx}"></div>
        <div class="input-row">
          <button class="btn primary" id="slot-check-${idx}">Check Order</button>
          <button class="btn" id="slot-reset-${idx}">Reset</button>
        </div>
        <div id="slot-fb-${idx}" class="muted"></div>
      `;
      drillsBox.appendChild(card);
      const bank = card.querySelector(`#slot-bank-${idx}`);
      const ans = card.querySelector(`#slot-ans-${idx}`);
      const fb = card.querySelector(`#slot-fb-${idx}`);
      d.tiles.forEach((tile) => {
        const b = document.createElement("button");
        b.className = "chip deva";
        b.textContent = tile;
        b.addEventListener("click", () => {
          chosen.push(tile);
          ans.textContent = chosen.join(" ");
        });
        bank.appendChild(b);
      });
      card.querySelector(`#slot-reset-${idx}`).addEventListener("click", () => {
        chosen = [];
        ans.textContent = "";
        fb.textContent = "";
      });
      card.querySelector(`#slot-check-${idx}`).addEventListener("click", () => {
        const built = chosen.join(" ").trim();
        const ok = built === d.expected_target;
        fb.innerHTML = ok
          ? `<span style="color:var(--ok);font-weight:700;">Spot on! ${esc(d.expected_target)}</span>`
          : `<span style="color:var(--err);font-weight:700;">Not quite.</span> Hint: ${esc(d.hint)}`;
      });
    }
  });
}

// ---------------- DICTIONARY & LIVE PHONETIC TYPING ----------------
async function runDictSearch() {
  const q = document.getElementById("dict-query").value.trim();
  const meta = document.getElementById("dict-meta");
  const list = document.getElementById("dict-results");
  if (!q) { list.innerHTML = ""; meta.textContent = ""; return; }
  const data = await api(`/api/dictionary/search?q=${encodeURIComponent(q)}&limit=15`);
  meta.textContent = `Found ${data.count} offline matches for "${q}"`;
  list.innerHTML = data.results.map((r) => `
    <div class="chat-card">
      <div class="row-between">
        <span class="deva">${esc(r.headword)}</span>
        <span class="badge">${esc(r.lang)} • ${esc(r.pos || "word")}${r.gender ? " • " + esc(r.gender) : ""}</span>
      </div>
      <div><strong>${esc(r.translit)}</strong> ${r.ipa ? `<span class="muted small">/${esc(r.ipa)}/</span>` : ""}</div>
      <div>${esc(r.glosses)}</div>
    </div>
  `).join("");
}

function initImePad() {
  const inp = document.getElementById("ime-input");
  const out = document.getElementById("ime-output");
  inp.addEventListener("input", async () => {
    if (!inp.value.trim()) { out.textContent = ""; return; }
    const tr = await api("/api/translit", {
      method: "POST",
      body: JSON.stringify({ text: inp.value, direction: "to_deva" }),
    });
    out.textContent = tr.output;
  });
  document.getElementById("ime-copy-btn").addEventListener("click", () => {
    navigator.clipboard?.writeText(out.textContent || "");
  });
  document.getElementById("ime-send-builder-btn").addEventListener("click", () => {
    document.getElementById("builder-lang-select").value = "hi";
    document.getElementById("builder-input").value = out.textContent || inp.value;
    document.getElementById("tab-builder").click();
    runGrammarCheck();
  });
}

// ---------------- BILINGUAL LANGUAGE LAWS ----------------
async function loadLaws() {
  const lang = document.getElementById("laws-lang-select").value;
  const data = await api(`/api/laws/${encodeURIComponent(lang)}`);
  const container = document.getElementById("laws-list");
  container.innerHTML = data.laws.map((law) => {
    const i18n = law.i18n || {};
    const primary = i18n[state.uiLang] || i18n.en || {};
    return `
      <article class="card">
        <div class="row-between">
          <h3><span class="badge">${esc(law.lawId)}</span> ${esc(primary.title || law.lawId)}</h3>
          <span class="muted small">Phase ${law.phase} • ${esc(law.category)}</span>
        </div>
        <p>${esc(primary.explanation || "")}</p>
        <div class="grid-2">
          ${i18n.en ? `<div class="chat-card"><strong>English:</strong><br/>${esc(i18n.en.explanation)}</div>` : ""}
          ${i18n.hi ? `<div class="chat-card"><strong>हिन्दी:</strong><br/><span class="deva" style="font-size:1.25rem;">${esc(i18n.hi.explanation)}</span></div>` : ""}
          ${i18n["hi-Latn"] ? `<div class="chat-card"><strong>Hinglish:</strong><br/>${esc(i18n["hi-Latn"].explanation)}</div>` : ""}
        </div>
        ${(law.examples || []).map((ex) => `
          <div class="pill-row">
            <span style="color:var(--err);">✗ ${esc(ex.invalid)}</span>
            <span>→</span>
            <span style="color:var(--ok);font-weight:700;">✓ ${esc(ex.valid)}</span>
            ${ex.translit ? `<span class="muted small">(${esc(ex.translit)})</span>` : ""}
          </div>
        `).join("")}
      </article>
    `;
  }).join("");
}

// ---------------- SENTENCE BUILDER & DETERMINISTIC GRAMMAR ENGINE ----------------
async function loadBuilderTiles() {
  const lang = document.getElementById("builder-lang-select").value;
  const data = await api(`/api/builder/tiles/${encodeURIComponent(lang)}`);
  const box = document.getElementById("builder-tiles");
  box.innerHTML = `<p class="muted small">Canonical Order: <strong>${esc(data.canonicalOrder)}</strong></p>`;
  Object.entries(data.groups).forEach(([pos, items]) => {
    const row = document.createElement("div");
    row.innerHTML = `<div class="muted small"><strong>${esc(pos)}</strong></div>`;
    const pills = document.createElement("div");
    pills.className = "pill-row";
    items.slice(0, 16).forEach((item) => {
      const btn = document.createElement("button");
      btn.className = "chip";
      btn.textContent = item.translit ? `${item.lemma} (${item.translit})` : item.lemma;
      btn.addEventListener("click", () => {
        const inp = document.getElementById("builder-input");
        inp.value = (inp.value.trim() + " " + item.lemma).trim();
      });
      pills.appendChild(btn);
    });
    row.appendChild(pills);
    box.appendChild(row);
  });
}

async function runGrammarCheck() {
  const text = document.getElementById("builder-input").value.trim();
  const lang = document.getElementById("builder-lang-select").value;
  const box = document.getElementById("builder-verdict");
  if (!text) { box.innerHTML = ""; return; }

  const res = await api("/api/grammar/validate", {
    method: "POST",
    body: JSON.stringify({ text, lang, ui_lang: state.uiLang }),
  });

  if (res.status === "VALID") {
    box.innerHTML = `
      <div class="verdict-box verdict-ok">
        <strong style="color:var(--ok);">✓ GRAMMATICALLY VALID</strong>
        <div class="deva">${esc(res.corrected)}</div>
        ${res.corrected_translit ? `<div class="muted">${esc(res.corrected_translit)}</div>` : ""}
      </div>
    `;
  } else {
    box.innerHTML = `
      <div class="verdict-box verdict-err">
        <strong style="color:var(--err);">✗ GRAMMATICALLY INCORRECT (${res.violations.length} law violation${res.violations.length > 1 ? "s" : ""})</strong>
        <div style="margin-top:8px;">
          <span class="muted">Deterministic Fix:</span>
          <div class="deva">${esc(res.corrected)}</div>
          ${res.corrected_translit ? `<div class="muted">${esc(res.corrected_translit)}</div>` : ""}
          <button id="apply-fix-btn" class="btn primary" style="margin-top:8px;">Apply Deterministic Fix</button>
        </div>
        ${res.violations.map((v) => `
          <div class="violation-item">
            <div><span class="badge">${esc(v.lawId)}</span> <strong>${esc(v.title)}</strong></div>
            <div>${esc(v.repairNote)}</div>
            <div class="muted small">${esc(v.explanation)}</div>
          </div>
        `).join("")}
      </div>
    `;
    document.getElementById("apply-fix-btn")?.addEventListener("click", () => {
      document.getElementById("builder-input").value = res.corrected;
      runGrammarCheck();
    });
  }
}

// ---------------- OFFLINE DUAL-USER & 1-USE KEY CHAT ----------------
function renderChatMessage(container, msg, senderLabel, senderClass) {
  const card = document.createElement("div");
  card.className = `chat-card ${senderClass}`;
  const glossHtml = (msg.gloss || [])
    .filter((g) => g.meaning || g.translit)
    .map((g) => `<span class="gloss-chip"><strong>${esc(g.token)}</strong> ${g.translit ? `(${esc(g.translit)})` : ""} → ${esc(g.meaning)}</span>`)
    .join("");
  card.innerHTML = `
    <div class="row-between">
      <span class="badge">${esc(senderLabel)} (${esc(msg.src_lang)} → ${esc(msg.tgt_lang)})</span>
      <span class="muted small">${esc(msg.engine || "")}${msg.crypto?.encrypted ? ` • AES-256-GCM #${msg.crypto.seq}` : ""}</span>
    </div>
    <div class="deva">${esc(msg.tgt_text)}</div>
    ${msg.translit ? `<div><strong>${esc(msg.translit)}</strong></div>` : ""}
    <div class="muted small">Original: ${esc(msg.src_text)}</div>
    ${glossHtml ? `<div class="gloss-bar">${glossHtml}</div>` : ""}
  `;
  container.prepend(card);
}

function initChat() {
  const sameBtn = document.getElementById("chat-mode-same");
  const lanBtn = document.getElementById("chat-mode-lan");
  const sameBox = document.getElementById("chat-same-container");
  const lanBox = document.getElementById("chat-lan-container");

  sameBtn.addEventListener("click", () => {
    sameBox.hidden = false; lanBox.hidden = true;
    sameBtn.className = "btn primary"; lanBtn.className = "btn";
  });
  lanBtn.addEventListener("click", () => {
    sameBox.hidden = true; lanBox.hidden = false;
    lanBtn.className = "btn primary"; sameBtn.className = "btn";
  });

  document.getElementById("chat-flip-toggle").addEventListener("change", (e) => {
    document.getElementById("same-b-box").classList.toggle("rotated-180", e.target.checked);
  });

  async function sendSame(who) {
    const inp = document.getElementById(who === "A" ? "same-a-input" : "same-b-input");
    const text = inp.value.trim();
    if (!text) return;
    const src = who === "A" ? state.srcLang : state.tgtLang;
    const tgt = who === "A" ? state.tgtLang : state.srcLang;
    const res = await api("/api/translate", {
      method: "POST",
      body: JSON.stringify({ text, src_lang: src, tgt_lang: tgt }),
    });
    renderChatMessage(
      document.getElementById("same-chat-stream"),
      res,
      who === "A" ? "Person A" : "Person B",
      who === "A" ? "sender-a" : "sender-b"
    );
    inp.value = "";
  }

  document.getElementById("same-a-send").addEventListener("click", () => sendSame("A"));
  document.getElementById("same-b-send").addEventListener("click", () => sendSame("B"));
  document.getElementById("same-a-input").addEventListener("keydown", (e) => { if (e.key === "Enter") sendSame("A"); });
  document.getElementById("same-b-input").addEventListener("keydown", (e) => { if (e.key === "Enter") sendSame("B"); });

  // Mode B: 1-Use Ephemeral Key LAN Chat
  function connectLanWs(sessionId, role) {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/chat/${sessionId}/${role}`);
    state.lanWs = ws;
    state.lanRole = role;
    document.getElementById("lan-active-box").hidden = false;

    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "PEER_STATUS") {
        document.getElementById("lan-active-title").textContent =
          `Encrypted Local Chat Active (${msg.host_lang} ↔ ${msg.guest_lang}) — 1-Use Key Burned`;
      } else if (msg.type === "CHAT_MSG") {
        renderChatMessage(
          document.getElementById("lan-chat-stream"),
          msg,
          msg.sender === "host" ? "Host" : "Guest",
          msg.sender === "host" ? "sender-a" : "sender-b"
        );
      }
    };
  }

  document.getElementById("lan-create-btn").addEventListener("click", async () => {
    const info = await api("/api/chat/session", {
      method: "POST",
      body: JSON.stringify({ host_lang: state.srcLang }),
    });
    state.lanSession = info.session_id;
    document.getElementById("lan-close-btn").hidden = false;
    document.getElementById("lan-host-info").innerHTML = `
      <div class="verdict-box verdict-ok">
        <div><strong>LAN URL for Guest:</strong> <code>http://${esc(info.lan_ip)}:${location.port || 8765}</code></div>
        <div><strong>Session ID:</strong> <code>${esc(info.session_id)}</code></div>
        <div><strong>1-Use Pairing Code:</strong> <code style="font-size:1.4rem;color:var(--focus);">${esc(info.one_use_code)}</code></div>
        <div class="muted small">Expires in 120s • Burned permanently after first join</div>
      </div>
    `;
    connectLanWs(info.session_id, "host");
  });

  document.getElementById("lan-close-btn").addEventListener("click", async () => {
    if (state.lanSession) {
      await api(`/api/chat/session/${encodeURIComponent(state.lanSession)}`, { method: "DELETE" });
    }
    state.lanWs?.close();
    state.lanSession = null;
    document.getElementById("lan-host-info").innerHTML = "<p class='muted'>Session wiped from RAM.</p>";
    document.getElementById("lan-active-box").hidden = true;
    document.getElementById("lan-close-btn").hidden = true;
    document.getElementById("lan-chat-stream").innerHTML = "";
  });

  document.getElementById("lan-join-btn").addEventListener("click", async () => {
    const sid = document.getElementById("lan-join-sid").value.trim();
    const code = document.getElementById("lan-join-code").value.trim();
    const st = document.getElementById("lan-join-status");
    try {
      const res = await api("/api/chat/join", {
        method: "POST",
        body: JSON.stringify({ session_id: sid, code, guest_lang: state.tgtLang }),
      });
      st.innerHTML = `<span style="color:var(--ok);">Paired! Key permanently burned.</span>`;
      connectLanWs(res.session_id, "guest");
    } catch (e) {
      st.innerHTML = `<span style="color:var(--err);">Join rejected: ${esc(e.message)}</span>`;
    }
  });

  function sendLanMsg() {
    const inp = document.getElementById("lan-msg-input");
    const text = inp.value.trim();
    if (!text || !state.lanWs || state.lanWs.readyState !== 1) return;
    state.lanWs.send(JSON.stringify({ text }));
    inp.value = "";
  }
  document.getElementById("lan-msg-send").addEventListener("click", sendLanMsg);
  document.getElementById("lan-msg-input").addEventListener("keydown", (e) => { if (e.key === "Enter") sendLanMsg(); });
}

// ---------------- BOOTSTRAP ----------------
window.addEventListener("DOMContentLoaded", async () => {
  initTabs();
  initImePad();
  initChat();

  document.getElementById("ui-lang-select").addEventListener("change", (e) => applyUiLang(e.target.value));
  document.getElementById("src-lang-select").addEventListener("change", (e) => {
    state.srcLang = e.target.value;
    document.getElementById("same-a-lang-label").textContent = state.srcLang;
  });
  document.getElementById("tgt-lang-select").addEventListener("change", (e) => {
    state.tgtLang = e.target.value;
    document.getElementById("same-b-lang-label").textContent = state.tgtLang;
  });

  document.getElementById("dict-search-btn").addEventListener("click", runDictSearch);
  document.getElementById("dict-query").addEventListener("keydown", (e) => { if (e.key === "Enter") runDictSearch(); });

  document.getElementById("laws-lang-select").addEventListener("change", loadLaws);
  document.getElementById("builder-lang-select").addEventListener("change", loadBuilderTiles);
  document.getElementById("builder-validate-btn").addEventListener("click", runGrammarCheck);
  document.getElementById("builder-clear-btn").addEventListener("click", () => {
    document.getElementById("builder-input").value = "";
    document.getElementById("builder-verdict").innerHTML = "";
  });
  document.getElementById("builder-input").addEventListener("keydown", (e) => { if (e.key === "Enter") runGrammarCheck(); });

  document.querySelectorAll("[data-sample]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("builder-lang-select").value = btn.dataset.sampleLang;
      document.getElementById("builder-input").value = btn.dataset.sample;
      loadBuilderTiles();
      runGrammarCheck();
    });
  });

  await Promise.all([loadHealth(), loadCourse(), loadLaws(), loadBuilderTiles()]);
});
