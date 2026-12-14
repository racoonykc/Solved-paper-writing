(() => {
  const CLI_HINTS = {
    "claude-cli": "Uses your local Claude Pro/Max account via official Claude Code CLI. Run `claude login` once in terminal — no API key needed.",
    "codex-cli": "Uses your local ChatGPT Plus/Pro account via official OpenAI Codex CLI. Run `codex login` once in terminal — no API key needed.",
    "gemini-cli": "Uses your Google / Gemini account (including free tier) via official Gemini CLI. Run `gemini` once to sign in — no API key needed.",
  };

  const state = {
    chatId: new URLSearchParams(location.search).get("chat") || "",
    venueId: "icml2026",
    tier: sessionStorage.getItem("pw_tier") || "balanced",
    activeProject: null,
    attachedChoice: "",
    templates: [],
  };

  const $ = (id) => document.getElementById(id);

  function getBYOK() {
    return {
      provider: sessionStorage.getItem("pw_provider") || "anthropic",
      apiKey: sessionStorage.getItem("pw_api_key") || "",
      baseUrl: sessionStorage.getItem("pw_base_url") || "",
      tier: sessionStorage.getItem("pw_tier") || state.tier || "balanced",
      modelPro: sessionStorage.getItem("pw_model_pro") || "",
      modelBalanced: sessionStorage.getItem("pw_model_balanced") || "",
      modelEco: sessionStorage.getItem("pw_model_eco") || "",
      imgProvider: sessionStorage.getItem("pw_img_provider") || "",
      imgKey: sessionStorage.getItem("pw_img_key") || "",
      imgModel: sessionStorage.getItem("pw_img_model") || "",
    };
  }

  function byokHeaders() {
    const cfg = getBYOK();
    const h = { "Content-Type": "application/json" };
    if (cfg.provider) h["X-LLM-Provider"] = cfg.provider;
    if (cfg.apiKey) h["X-LLM-API-Key"] = cfg.apiKey;
    if (cfg.baseUrl) h["X-LLM-Base-URL"] = cfg.baseUrl;
    if (cfg.tier) h["X-LLM-Tier"] = cfg.tier;
    if (cfg.modelPro) h["X-LLM-Model-Pro"] = cfg.modelPro;
    if (cfg.modelBalanced) h["X-LLM-Model-Balanced"] = cfg.modelBalanced;
    if (cfg.modelEco) h["X-LLM-Model-Eco"] = cfg.modelEco;
    if (cfg.imgProvider) h["X-IMG-Provider"] = cfg.imgProvider;
    if (cfg.imgKey) h["X-IMG-API-Key"] = cfg.imgKey;
    if (cfg.imgModel) h["X-IMG-Model"] = cfg.imgModel;
    return h;
  }

  function isCliProvider(p) {
    return p === "claude-cli" || p === "codex-cli" || p === "gemini-cli";
  }

  function refreshByokBadge() {
    const cfg = getBYOK();
    const imgTag = cfg.imgProvider && cfg.imgKey ? ` + ${cfg.imgProvider} img` : "";
    if (isCliProvider(cfg.provider)) {
      $("byok-badge").textContent = `Account CLI: ${cfg.provider} (${cfg.tier})${imgTag}`;
    } else if (cfg.apiKey) {
      $("byok-badge").textContent = `BYOK: ${cfg.provider} (${cfg.tier}, tab memory)${imgTag}`;
    } else {
      $("byok-badge").textContent = `Provider: ${cfg.provider} (set key or CLI)${imgTag}`;
    }
  }

  function updateProviderModalFields() {
    const p = $("cfg-provider").value;
    const hintEl = $("cli-login-hint");
    const keyFields = $("api-key-fields");
    if (CLI_HINTS[p]) {
      hintEl.textContent = CLI_HINTS[p];
      hintEl.classList.remove("hidden");
      keyFields.classList.add("hidden");
    } else {
      hintEl.classList.add("hidden");
      keyFields.classList.remove("hidden");
    }
  }

  function renderChips() {
    const box = $("attached-chips");
    box.innerHTML = "";
    const tpl = state.templates.find((t) => t.id === state.venueId);
    const tplChip = document.createElement("span");
    tplChip.className = "chip";
    tplChip.textContent = `Template: ${tpl ? tpl.name : state.venueId}`;
    box.appendChild(tplChip);

    const tierChip = document.createElement("span");
    tierChip.className = "chip";
    tierChip.textContent = `Tier: ${state.tier}`;
    box.appendChild(tierChip);

    if (state.attachedChoice) {
      const c = document.createElement("span");
      c.className = "chip";
      c.textContent = `Selected: ${state.attachedChoice} (click to remove)`;
      c.style.cursor = "pointer";
      c.onclick = () => { state.attachedChoice = ""; renderChips(); };
      box.appendChild(c);
    }
  }

  function renderMessages(messages) {
    const container = $("messages");
    if (!messages || !messages.length) return;
    container.innerHTML = "";
    for (const m of messages) {
      const el = document.createElement("div");
      el.className = `msg ${m.role}`;
      if (m.thinking) {
        const det = document.createElement("details");
        det.className = "thinking-box";
        det.innerHTML = `<summary>Thinking trace</summary><div></div>`;
        det.querySelector("div").textContent = m.thinking;
        el.appendChild(det);
      }
      const txt = document.createElement("div");
      txt.textContent = m.text || "";
      el.appendChild(txt);

      if (m.tool_events && m.tool_events.length) {
        const pills = document.createElement("div");
        pills.className = "tool-pills";
        for (const ev of m.tool_events) {
          const p = document.createElement("span");
          p.className = "tool-pill";
          p.textContent = `${ev.ok ? "✓" : "✗"} ${ev.op}`;
          pills.appendChild(p);
        }
        el.appendChild(pills);
      }

      if (m.widgets && m.widgets.length) {
        for (const w of m.widgets) {
          if (w.type === "choices" && Array.isArray(w.options)) {
            const grid = document.createElement("div");
            grid.className = "choice-grid";
            for (const opt of w.options) {
              const btn = document.createElement("button");
              btn.className = "choice-card";
              btn.innerHTML = `<b>${opt.label}</b><br><span class="muted">${opt.description || ""}</span>`;
              btn.onclick = () => {
                state.attachedChoice = opt.label;
                renderChips();
                $("composer-input").focus();
              };
              grid.appendChild(btn);
            }
            el.appendChild(grid);
          }
        }
      }
      container.appendChild(el);
    }
    container.scrollTop = container.scrollHeight;
  }

  async function loadTemplates() {
    const res = await fetch("/api/templates");
    const data = await res.json();
    state.templates = data.templates || [];
    const sel = $("venue-select");
    sel.innerHTML = "";
    for (const t of state.templates) {
      const opt = document.createElement("option");
      opt.value = t.id;
      opt.textContent = t.name;
      sel.appendChild(opt);
    }
    if (state.templates.length) state.venueId = state.templates[0].id;
    sel.value = state.venueId;
    renderChips();
  }

  async function loadSessions() {
    const res = await fetch("/api/sessions");
    const data = await res.json();
    const list = $("session-list");
    list.innerHTML = "";
    for (const s of data.sessions || []) {
      const div = document.createElement("div");
      div.className = "session-item" + (s.chat_id === state.chatId ? " active" : "");
      div.textContent = s.title || s.chat_id;
      div.onclick = () => openSession(s.chat_id);
      list.appendChild(div);
    }
  }

  async function openSession(chatId) {
    const res = await fetch(`/api/sessions/${chatId}`);
    const sess = await res.json();
    state.chatId = sess.chat_id;
    state.venueId = sess.venue_id || "icml2026";
    state.activeProject = sess.active_project || null;
    $("active-title").textContent = sess.title || "Paper Session";
    $("venue-select").value = state.venueId;
    history.replaceState(null, "", `?chat=${encodeURIComponent(state.chatId)}`);
    renderChips();
    renderMessages(sess.messages || []);
    loadSessions();
    if (state.activeProject) refreshPreview();
  }

  async function createNewSession() {
    const res = await fetch("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ venue_id: state.venueId }),
    });
    const sess = await res.json();
    await openSession(sess.chat_id);
  }

  async function sendMessage() {
    const raw = $("composer-input").value.trim();
    const composed = [state.attachedChoice ? `[Selected: ${state.attachedChoice}]` : "", raw].filter(Boolean).join("\n");
    if (!composed) return;
    $("composer-input").value = "";
    state.attachedChoice = "";
    renderChips();
    $("btn-send").disabled = true;
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: byokHeaders(),
        body: JSON.stringify({
          chat_id: state.chatId || undefined,
          venue_id: state.venueId,
          message: composed,
        }),
      });
      const data = await res.json();
      if (data.session) {
        state.chatId = data.session.chat_id;
        state.activeProject = data.session.active_project || null;
        $("active-title").textContent = data.session.title || "Paper Session";
        history.replaceState(null, "", `?chat=${encodeURIComponent(state.chatId)}`);
        renderMessages(data.session.messages || []);
        loadSessions();
        if (state.activeProject) refreshPreview();
      }
    } finally {
      $("btn-send").disabled = false;
    }
  }

  async function refreshPreview() {
    if (!state.activeProject) return;
    $("btn-export-zip").href = `/api/projects/${state.activeProject}/export.zip`;
    const r = await fetch(`/api/projects/${state.activeProject}/live-preview`);
    const data = await r.json();
    const pdfView = $("preview-pdf-view");
    pdfView.innerHTML = "";
    if (data.page_urls && data.page_urls.length) {
      for (const u of data.page_urls) {
        const img = document.createElement("img");
        img.src = `${u}?t=${Date.now()}`;
        pdfView.appendChild(img);
      }
    } else {
      pdfView.innerHTML = `<p class="muted">No compiled pages yet (${(data.errors || []).join("; ")}).</p>`;
    }
    const rs = await fetch(`/api/projects/${state.activeProject}/sources`);
    const sdata = await rs.json();
    const srcView = $("preview-source-view");
    srcView.innerHTML = "";
    for (const f of sdata.files || []) {
      const blk = document.createElement("div");
      blk.className = "source-block";
      blk.innerHTML = `<strong>${f.path}</strong><pre></pre>`;
      blk.querySelector("pre").textContent = f.content;
      srcView.appendChild(blk);
    }
    const rf = await fetch(`/api/projects/${state.activeProject}/figures`);
    const fdata = await rf.json();
    const strip = $("figure-strip");
    strip.innerHTML = "";
    for (const fig of fdata.figures || []) {
      const chip = document.createElement("button");
      chip.className = "chip";
      chip.style.cursor = "pointer";
      chip.textContent = `Revise ${fig.fig_id} (${fig.provenance})`;
      chip.onclick = () => {
        state.attachedChoice = `Revise figure ${fig.fig_id}`;
        renderChips();
        $("composer-input").focus();
      };
      strip.appendChild(chip);
    }
  }

  // File upload handler (PDF / ZIP / LaTeX / Markdown / PNG)
  $("btn-upload-file").onclick = () => $("file-upload-input").click();
  $("file-upload-input").onchange = async (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    if (!state.chatId) await createNewSession();
    const buf = await file.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const content_b64 = btoa(bin);
    const r = await fetch(`/api/sessions/${state.chatId}/upload`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name, content_b64 }),
    });
    const d = await r.json();
    if (d.ok) {
      state.activeProject = d.project;
      state.attachedChoice = `Uploaded file: ${file.name}`;
      renderChips();
    }
    e.target.value = "";
  };

  // Event wiring
  $("btn-new-chat").onclick = createNewSession;
  $("btn-send").onclick = sendMessage;
  $("composer-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
  $("venue-select").onchange = (e) => { state.venueId = e.target.value; renderChips(); };
  $("tier-select").value = state.tier;
  $("tier-select").onchange = (e) => {
    state.tier = e.target.value;
    sessionStorage.setItem("pw_tier", state.tier);
    refreshByokBadge();
    renderChips();
  };
  $("btn-toggle-preview").onclick = () => {
    $("preview-pane").classList.toggle("hidden");
    if (!$("preview-pane").classList.contains("hidden")) refreshPreview();
  };
  $("btn-refresh-preview").onclick = refreshPreview;
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      $("preview-pdf-view").classList.toggle("hidden", tab !== "pdf");
      $("preview-source-view").classList.toggle("hidden", tab !== "source");
    };
  });

  // BYOK & Account Modal
  $("cfg-provider").onchange = updateProviderModalFields;
  $("btn-open-api").onclick = () => {
    const cfg = getBYOK();
    $("cfg-provider").value = cfg.provider;
    $("cfg-key").value = cfg.apiKey;
    $("cfg-base").value = cfg.baseUrl;
    $("cfg-model-pro").value = cfg.modelPro;
    $("cfg-model-balanced").value = cfg.modelBalanced;
    $("cfg-model-eco").value = cfg.modelEco;
    $("cfg-img-provider").value = cfg.imgProvider;
    $("cfg-img-key").value = cfg.imgKey;
    $("cfg-img-model").value = cfg.imgModel;
    $("cfg-status").textContent = "";
    updateProviderModalFields();
    $("api-modal").classList.remove("hidden");
  };
  $("btn-close-api").onclick = () => $("api-modal").classList.add("hidden");
  $("btn-save-api").onclick = () => {
    sessionStorage.setItem("pw_provider", $("cfg-provider").value);
    sessionStorage.setItem("pw_api_key", $("cfg-key").value.trim());
    sessionStorage.setItem("pw_base_url", $("cfg-base").value.trim());
    sessionStorage.setItem("pw_model_pro", $("cfg-model-pro").value.trim());
    sessionStorage.setItem("pw_model_balanced", $("cfg-model-balanced").value.trim());
    sessionStorage.setItem("pw_model_eco", $("cfg-model-eco").value.trim());
    sessionStorage.setItem("pw_img_provider", $("cfg-img-provider").value);
    sessionStorage.setItem("pw_img_key", $("cfg-img-key").value.trim());
    sessionStorage.setItem("pw_img_model", $("cfg-img-model").value.trim());
    refreshByokBadge();
    $("cfg-status").textContent = "Saved in browser tab memory (never written to server disk).";
  };
  $("btn-clear-api").onclick = () => {
    [
      "pw_provider", "pw_api_key", "pw_base_url",
      "pw_model_pro", "pw_model_balanced", "pw_model_eco",
      "pw_img_provider", "pw_img_key", "pw_img_model",
    ].forEach((k) => sessionStorage.removeItem(k));
    $("cfg-key").value = "";
    $("cfg-img-key").value = "";
    refreshByokBadge();
    $("cfg-status").textContent = "Cleared.";
  };
  $("btn-test-api").onclick = async () => {
    $("btn-save-api").click();
    $("cfg-status").textContent = "Testing connection...";
    const r = await fetch("/api/llm/test", { method: "POST", headers: byokHeaders() });
    const d = await r.json();
    $("cfg-status").textContent = d.ok ? `Connected: ${d.provider} / ${d.model}` : `Failed: ${d.error}`;
  };

  (async () => {
    refreshByokBadge();
    await loadTemplates();
    await loadSessions();
    if (state.chatId) await openSession(state.chatId);
  })();
})();
