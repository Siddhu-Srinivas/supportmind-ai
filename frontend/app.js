const state = {
  customers: [],
  searchQuery: "",
  activeCustomerId: null,
  sessionId: null,
  selectionToken: 0,
  memoryEnabled: true,
  isSending: false,
  sidebarOpen: true,
  drawerOpen: false,
  messages: [],
  lastCustomerMessage: "",
  recalledMemories: [],
  retainedMemories: [],
  reflectionSummary: "",
  sentimentTimeline: [],
  fixStats: [],
  learningCurve: [],
  latestHandoffText: "",
};

const els = {
  bootSplash: document.getElementById("bootSplash"),
  bootStatusText: document.getElementById("bootStatusText"),
  drawerBackdrop: document.getElementById("drawerBackdrop"),
  sidebar: document.getElementById("sidebar"),
  sidebarToggleBtn: document.getElementById("sidebarToggleBtn"),
  closeSidebarBtn: document.getElementById("closeSidebarBtn"),
  mobileMenuBtn: document.getElementById("mobileMenuBtn"),
  mobileMenu: document.getElementById("mobileMenu"),
  systemStatusPill: document.getElementById("systemStatusPill"),
  systemStatusText: document.getElementById("systemStatusText"),
  customerList: document.getElementById("customerList"),
  customerSearch: document.getElementById("customerSearch"),
  customerCountBadge: document.getElementById("customerCountBadge"),
  activeCustomerName: document.getElementById("activeCustomerName"),
  activeCustomerMeta: document.getElementById("activeCustomerMeta"),
  activeBadges: document.getElementById("activeBadges"),
  escalationBanner: document.getElementById("escalationBanner"),
  escalationReason: document.getElementById("escalationReason"),
  demoBanner: document.getElementById("demoBanner"),
  demoStepText: document.getElementById("demoStepText"),
  chatScroll: document.getElementById("chatScroll"),
  chatMessages: document.getElementById("chatMessages"),
  quickReplies: document.getElementById("quickReplies"),
  chatForm: document.getElementById("chatForm"),
  messageInput: document.getElementById("messageInput"),
  charCount: document.getElementById("charCount"),
  sendBtn: document.getElementById("sendBtn"),
  memoryToggle: document.getElementById("memoryToggle"),
  memoryToggleLabel: document.getElementById("memoryToggleLabel"),
  compareBtn: document.getElementById("compareBtn"),
  handoffBtn: document.getElementById("handoffBtn"),
  copyHandoffBtn: document.getElementById("copyHandoffBtn"),
  learningCurveBtn: document.getElementById("learningCurveBtn"),
  resetSessionBtn: document.getElementById("resetSessionBtn"),
  runDemoBtn: document.getElementById("runDemoBtn"),
  drawerToggleBtn: document.getElementById("drawerToggleBtn"),
  closeDrawerBtn: document.getElementById("closeDrawerBtn"),
  inspectorDrawer: document.getElementById("inspectorDrawer"),
  recalledBadgeCount: document.getElementById("recalledBadgeCount"),
  reflectSummary: document.getElementById("reflectSummary"),
  fixGuardRow: document.getElementById("fixGuardRow"),
  recalledList: document.getElementById("recalledList"),
  retainedList: document.getElementById("retainedList"),
  retainedCount: document.getElementById("retainedCount"),
  bankIdLabel: document.getElementById("bankIdLabel"),
  sentimentChartCard: document.getElementById("sentimentChartCard"),
  fixStatsList: document.getElementById("fixStatsList"),
  errorToast: document.getElementById("errorToast"),
  compareModal: document.getElementById("compareModal"),
  compareMessageInput: document.getElementById("compareMessageInput"),
  runCompareBtn: document.getElementById("runCompareBtn"),
  compareResults: document.getElementById("compareResults"),
  handoffModal: document.getElementById("handoffModal"),
  handoffBody: document.getElementById("handoffBody"),
  curveModal: document.getElementById("curveModal"),
  curveBody: document.getElementById("curveBody"),
};

const AGENT_AVATAR_SVG = `<svg width="16" height="16" viewBox="0 0 64 64" fill="none" aria-hidden="true"><path d="M18 26c0-6.627 6.268-12 14-12s14 5.373 14 12c0 6.627-6.268 12-14 12h-2.5L21 45v-8.4C19.1 34.4 18 30.4 18 26Z" stroke="#60a5fa" stroke-width="4.2" stroke-linejoin="round"/><circle cx="26.5" cy="26" r="2.6" fill="#93c5fd"/><circle cx="32" cy="26" r="2.6" fill="#3b82f6"/><circle cx="37.5" cy="26" r="2.6" fill="#93c5fd"/></svg>`;

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderFormattedText(raw) {
  const safe = escapeHtml(raw);
  const lines = safe.split(/\r?\n/);
  let html = "";
  let inList = false;

  const inlineFormat = (line) =>
    line
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

  for (const line of lines) {
    const bulletMatch = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/);
    if (bulletMatch) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${inlineFormat(bulletMatch[1])}</li>`;
    } else {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      if (line.trim()) {
        html += `<p>${inlineFormat(line)}</p>`;
      }
    }
  }
  if (inList) html += "</ul>";
  return html || `<p>${safe}</p>`;
}

function showToast(msg) {
  els.errorToast.textContent = msg;
  els.errorToast.classList.remove("hidden");
  setTimeout(() => els.errorToast.classList.add("hidden"), 4500);
}

function sentimentPill(score) {
  if (score >= 4) return `<span class="pill danger">Frustration ${score}/5</span>`;
  if (score === 3) return `<span class="pill warning">Neutral ${score}/5</span>`;
  return `<span class="pill success">Calm ${score}/5</span>`;
}

function isPhoneViewport() {
  return window.innerWidth <= 768;
}

function syncBackdrop() {
  const show =
    (isPhoneViewport() && state.sidebarOpen) ||
    (window.innerWidth <= 1120 && state.drawerOpen);
  if (els.drawerBackdrop) {
    els.drawerBackdrop.classList.toggle("hidden", !show);
  }
}

function setSidebarOpen(open) {
  state.sidebarOpen = open;
  els.sidebar.classList.toggle("collapsed", !open);
  els.sidebarToggleBtn.setAttribute("aria-expanded", String(open));
  els.closeSidebarBtn.setAttribute("aria-expanded", String(open));
  els.sidebarToggleBtn.classList.toggle("hidden", open && !isPhoneViewport());
  syncBackdrop();
}

function setDrawerOpen(open) {
  state.drawerOpen = open;
  els.inspectorDrawer.classList.toggle("collapsed", !open);
  els.drawerToggleBtn.classList.toggle("active", open);
  els.drawerToggleBtn.setAttribute("aria-expanded", String(open));
  syncBackdrop();
}

async function apiFetch(url, options = {}, customerIdOverride = undefined) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const cid = customerIdOverride !== undefined ? customerIdOverride : state.activeCustomerId;
  if (cid) {
    headers["X-Customer-Id"] = cid;
  }
  const resp = await fetch(url, { ...options, headers });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(err.detail || `HTTP ${resp.status}`);
  }
  return resp.json();
}

async function loadHealth() {
  try {
    const data = await apiFetch("/api/health");
    const memLabel = data.memory_backend === "hindsight_cloud" ? "Hindsight Cloud" : "Local Store";
    const llmLabel = data.groq_configured ? data.primary_model : "Offline";
    els.systemStatusText.textContent = `${memLabel} · ${llmLabel}`;
    const dot = els.systemStatusPill.querySelector(".status-dot");
    if (dot) dot.classList.toggle("offline", !data.hindsight_configured);
  } catch {
    els.systemStatusText.textContent = "Disconnected";
  }
}

async function loadCustomers() {
  const data = await apiFetch("/api/customers");
  state.customers = data.customers || [];
  els.customerCountBadge.textContent = String(state.customers.length);
  renderCustomerList();

  if (state.customers.length > 0 && !state.activeCustomerId) {
    await selectCustomer(state.customers[0].customer_id);
  }
}

function renderCustomerList() {
  const q = state.searchQuery.trim().toLowerCase();
  const filtered = state.customers.filter(
    (c) =>
      !q ||
      c.name.toLowerCase().includes(q) ||
      c.company.toLowerCase().includes(q) ||
      (c.integrations || []).some((i) => i.toLowerCase().includes(q))
  );

  if (!filtered.length) {
    els.customerList.innerHTML = `<div class="empty-state small">No matching customers.</div>`;
    return;
  }

  els.customerList.innerHTML = filtered
    .map((c) => {
      const active = c.customer_id === state.activeCustomerId ? "active" : "";
      const dotClass =
        c.current_sentiment >= 4 ? "high" : c.current_sentiment === 3 ? "med" : "low";
      const rightTag = c.is_new
        ? `<span class="customer-tag new">New</span>`
        : `<span class="customer-tag">${escapeHtml(c.plan)}</span>`;
      const subtitle = `${c.company}${c.integrations?.length ? ` · ${c.integrations.join(", ")}` : ""}`;

      return `
        <button class="customer-item ${active}" data-id="${escapeHtml(c.customer_id)}" title="${escapeHtml(c.name)} (${escapeHtml(c.company)})" role="option" aria-selected="${Boolean(active)}">
          <div class="avatar-wrap">
            <div class="avatar">${escapeHtml(c.avatar_initials)}</div>
            <span class="sentiment-dot ${dotClass}" title="Sentiment ${c.current_sentiment}/5"></span>
          </div>
          <div class="customer-meta">
            <div class="customer-line1">
              <span class="customer-name">${escapeHtml(c.name)}</span>
              ${rightTag}
            </div>
            <div class="customer-line2">${escapeHtml(subtitle)}</div>
          </div>
        </button>
      `;
    })
    .join("");

  els.customerList.querySelectorAll(".customer-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (isPhoneViewport()) setSidebarOpen(false);
      selectCustomer(btn.dataset.id);
    });
  });
}

async function selectCustomer(customerId) {
  const token = ++state.selectionToken;
  state.activeCustomerId = customerId;
  state.sessionId = null;
  state.messages = [];
  state.recalledMemories = [];
  els.escalationBanner.classList.add("hidden");
  renderCustomerList();

  const cust = state.customers.find((c) => c.customer_id === customerId);
  if (cust) {
    els.activeCustomerName.textContent = cust.name;
    els.activeCustomerMeta.textContent = `${cust.company} · ${cust.plan}`;
    els.activeBadges.innerHTML = (cust.integrations || [])
      .map((i) => `<span class="pill accent">${escapeHtml(i)}</span>`)
      .join("");
    els.bankIdLabel.textContent = `supportmind-${cust.customer_id}`;
  }

  els.chatMessages.innerHTML = `
    <div class="msg-row agent">
      <div class="agent-avatar">${AGENT_AVATAR_SVG}</div>
      <div class="agent-body"><div class="typing-dots"><span></span><span></span><span></span></div></div>
    </div>`;

  try {
    const sessionData = await apiFetch(
      "/api/sessions",
      {
        method: "POST",
        body: JSON.stringify({ customer_id: customerId }),
      },
      customerId
    );
    if (token !== state.selectionToken) return;

    state.sessionId = sessionData.session_id;
    state.recalledMemories = sessionData.recalled_memories || [];
    state.reflectionSummary = sessionData.reflection_summary || "";
    state.messages = [
      {
        role: "agent",
        content: sessionData.proactive_greeting,
        meta: { model_used: "Proactive Recall", memory_enabled: state.memoryEnabled },
      },
    ];
    renderMessages();
    renderQuickReplies(
      cust?.is_new
        ? ["Stripe webhook is failing with STRIPE_WH_409", "How do I enable GST invoicing?"]
        : ["Xero invoice sync is failing again with XERO_AUTH_401", "Please escalate this to engineering"]
    );
    await loadCustomerAnalytics(customerId, sessionData.session_id, token);
    if (token !== state.selectionToken) return;
    renderRecalledMemories();
  } catch (err) {
    if (token === state.selectionToken) {
      showToast(`Failed to open session: ${err.message}`);
    }
  }
}

async function loadCustomerAnalytics(customerId, sessionIdOverride = null, token = state.selectionToken) {
  try {
    const sid = sessionIdOverride || state.sessionId || "";
    const data = await apiFetch(
      `/api/customers/${customerId}/analytics?session_id=${encodeURIComponent(sid)}`,
      {},
      customerId
    );
    if (token !== state.selectionToken) return;
    state.retainedMemories = data.memories || [];
    state.sentimentTimeline = data.sentiment_timeline || [];
    state.fixStats = data.fix_effectiveness || [];
    state.learningCurve = data.learning_curve || [];
    if (data.reflection_summary) {
      state.reflectionSummary = data.reflection_summary;
    }
    renderReflectAndGuards();
    renderRetainedMemories();
    renderInsights();
  } catch (err) {
    if (token === state.selectionToken) {
      showToast(`Analytics error: ${err.message}`);
    }
  }
}

function renderMessages() {
  if (!state.messages.length) {
    els.chatMessages.innerHTML = `
      <div class="empty-hero">
        <div class="hero-icon">SM</div>
        <h1>How can SupportMind help today?</h1>
        <p>Ask a question or click one of the suggested prompts below.</p>
      </div>`;
    return;
  }

  els.chatMessages.innerHTML = state.messages
    .map((m) => {
      if (m.role === "customer") {
        return `
          <div class="msg-row customer">
            <div class="msg-bubble">${escapeHtml(m.content)}</div>
          </div>`;
      }
      const meta = m.meta || {};
      const captionBits = [];
      captionBits.push(meta.memory_enabled === false ? "Stateless" : "Hindsight Memory");
      if (meta.model_used) captionBits.push(meta.model_used);
      const hasRecall = (meta.personal_memories_recalled?.length || 0) + (meta.global_memories_recalled?.length || 0);

      return `
        <div class="msg-row agent">
          <div class="agent-avatar">${AGENT_AVATAR_SVG}</div>
          <div class="agent-body">
            <div class="agent-prose">${m.content ? renderFormattedText(m.content) : '<div class="typing-dots"><span></span><span></span><span></span></div>'}</div>
            <div class="msg-caption">
              <span>${captionBits.map(escapeHtml).join(" · ")}</span>
              ${hasRecall ? `<button type="button" class="caption-link" data-open-drawer="true">Inspect ${hasRecall} recalled memories</button>` : ""}
            </div>
          </div>
        </div>`;
    })
    .join("");

  els.chatMessages.querySelectorAll("[data-open-drawer]").forEach((btn) => {
    btn.addEventListener("click", () => setDrawerOpen(true));
  });
  els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
}

function renderQuickReplies(items) {
  els.quickReplies.innerHTML = (items || [])
    .map((q) => `<button type="button" class="quick-chip">${escapeHtml(q)}</button>`)
    .join("");
  els.quickReplies.querySelectorAll(".quick-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      els.messageInput.value = chip.textContent;
      sendMessage();
    });
  });
}

function renderReflectAndGuards(turnResult = null) {
  els.reflectSummary.textContent =
    state.reflectionSummary || "No consolidated Hindsight profile yet for this customer.";

  const guards = [];
  if (turnResult?.avoided_fixes?.length) {
    guards.push(`<span class="pill danger">Skipped failed: ${escapeHtml(turnResult.avoided_fixes.join(", "))}</span>`);
  }
  if (turnResult?.preferred_fixes?.length) {
    guards.push(`<span class="pill success">Prioritized: ${escapeHtml(turnResult.preferred_fixes.join(", "))}</span>`);
  }
  els.fixGuardRow.innerHTML = guards.join("");
  els.fixGuardRow.classList.toggle("hidden", guards.length === 0);
}

function highlightPhrases(text, phrases) {
  let safe = escapeHtml(text);
  (phrases || []).forEach((phrase) => {
    if (!phrase || phrase.length < 3) return;
    const escaped = phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    safe = safe.replace(new RegExp(`(${escaped})`, "gi"), `<mark class="used-phrase">$1</mark>`);
  });
  return safe;
}

function renderRecalledMemories() {
  els.recalledBadgeCount.textContent = String(state.recalledMemories.length);
  if (!state.recalledMemories.length) {
    els.recalledList.innerHTML = `<div class="empty-state small">${
      state.memoryEnabled ? "No memories recalled yet for this session." : "Memory is OFF — recall bypassed."
    }</div>`;
    return;
  }
  els.recalledList.innerHTML = state.recalledMemories
    .slice(0, 12)
    .map((m) => {
      const date = m.occurred_at ? m.occurred_at.slice(0, 10) : "past";
      const isGlobal = m.source === "global";
      const rel = `${(Number(m.score || 0) * 100).toFixed(0)}%`;
      return `
        <div class="memory-card">
          <div class="memory-card-meta">
            <span class="memory-source">
              <span class="source-dot ${isGlobal ? "global" : ""}"></span>
              ${isGlobal ? "Global Anonymized" : "Customer Bank"}
            </span>
            <span>${escapeHtml(date)} · ${rel}</span>
          </div>
          <div class="memory-text">${highlightPhrases(m.text, m.matched_phrases)}</div>
        </div>
      `;
    })
    .join("");
}

function renderRetainedMemories() {
  els.retainedCount.textContent = String(state.retainedMemories.length);
  if (!state.retainedMemories.length) {
    els.retainedList.innerHTML = `<div class="empty-state small">No memories persisted in this customer bank yet.</div>`;
    return;
  }
  els.retainedList.innerHTML = [...state.retainedMemories]
    .reverse()
    .map((m) => {
      const date = m.occurred_at ? m.occurred_at.slice(0, 10) : "recent";
      const outcome = m.metadata?.outcome;
      const outcomeLabel =
        outcome === "worked"
          ? `<span class="pill success">Worked</span>`
          : outcome === "failed"
          ? `<span class="pill danger">Failed</span>`
          : `<span class="pill">Noted</span>`;
      return `
        <div class="memory-card">
          <div class="memory-card-meta">
            <span>${escapeHtml(date)}</span>
            ${outcomeLabel}
          </div>
          <div class="memory-text">${escapeHtml(m.text)}</div>
        </div>
      `;
    })
    .join("");
}

function renderInsights() {
  const pts = state.sentimentTimeline || [];
  if (!pts.length) {
    els.sentimentChartCard.innerHTML = `<div class="empty-state small">No sentiment history yet.</div>`;
  } else {
    const w = 300, h = 112, pad = 20;
    const coords = pts.map((p, i) => {
      const x = pts.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (pts.length - 1);
      const y = h - pad - ((p.score - 1) / 4) * (h - 2 * pad);
      return { x, y, ...p };
    });
    const polyline = coords.map((c) => `${c.x},${c.y}`).join(" ");
    const areaPoints = `${coords[0].x},${h - pad} ${polyline} ${coords[coords.length - 1].x},${h - pad}`;
    const dots = coords
      .map(
        (c) =>
          `<circle cx="${c.x}" cy="${c.y}" r="4" fill="${c.score >= 4 ? "#ef4444" : c.score === 3 ? "#eab308" : "#22c55e"}" stroke="#171717" stroke-width="1.5">
            <title>${escapeHtml(c.label)}: ${c.score}/5 — ${escapeHtml(c.issue)}</title>
          </circle>`
      )
      .join("");
    els.sentimentChartCard.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="120" role="img" aria-label="Frustration timeline chart">
        <defs>
          <linearGradient id="sentArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#2563eb" stop-opacity="0.34"/>
            <stop offset="100%" stop-color="#2563eb" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <line x1="${pad}" y1="${pad}" x2="${w - pad}" y2="${pad}" stroke="#242424" stroke-dasharray="2"/>
        <line x1="${pad}" y1="${h / 2}" x2="${w - pad}" y2="${h / 2}" stroke="#242424" stroke-dasharray="2"/>
        <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" stroke="#242424"/>
        <text x="4" y="${pad + 3}" fill="#767b87" font-size="9">5</text>
        <text x="4" y="${h / 2 + 3}" fill="#767b87" font-size="9">3</text>
        <text x="4" y="${h - pad + 3}" fill="#767b87" font-size="9">1</text>
        <polygon points="${areaPoints}" fill="url(#sentArea)" />
        <polyline fill="none" stroke="#3b82f6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="${polyline}" />
        ${dots}
      </svg>
      <div class="fix-stat-sub">Latest recorded level: ${pts[pts.length - 1].score}/5</div>
    `;
  }

  const stats = state.fixStats || [];
  if (!stats.length) {
    els.fixStatsList.innerHTML = `<div class="empty-state small">No fix outcomes recorded yet.</div>`;
  } else {
    els.fixStatsList.innerHTML = stats
      .slice(0, 8)
      .map((s) => {
        const pct = Math.round((s.success_rate || 0) * 100);
        return `
          <div class="fix-stat-row">
            <div class="fix-stat-head">
              <span>${escapeHtml(s.fix_name)}</span>
              <span class="pill ${s.source === "global" ? "success" : "accent"}">${pct}%</span>
            </div>
            <div class="fix-stat-sub">${escapeHtml(s.source)} · ${escapeHtml(s.integration)} · ${s.worked_count} worked / ${s.failed_count} failed</div>
            <div class="fix-bar-track"><div class="fix-bar-fill ${pct < 50 ? "low" : ""}" style="width:${Math.max(pct, 6)}%"></div></div>
          </div>
        `;
      })
      .join("");
  }
}

async function sendMessage(overrideText = null) {
  const text = (overrideText ?? els.messageInput.value).trim();
  const targetCustomerId = state.activeCustomerId;
  const targetSessionId = state.sessionId;
  const token = state.selectionToken;
  if (!text || !targetSessionId || !targetCustomerId || state.isSending) return;

  state.isSending = true;
  state.lastCustomerMessage = text;
  if (!overrideText) {
    els.messageInput.value = "";
    els.messageInput.style.height = "auto";
  }
  els.sendBtn.disabled = true;

  const historyPayload = state.messages
    .filter((m) => m.content)
    .slice(-6)
    .map((m) => ({ role: m.role, content: m.content }));

  state.messages.push({ role: "customer", content: text });
  const agentMsgIndex = state.messages.length;
  state.messages.push({ role: "agent", content: "", meta: { memory_enabled: state.memoryEnabled } });
  renderMessages();

  const proses = els.chatMessages.querySelectorAll(".msg-row.agent .agent-prose");
  const targetProse = proses[proses.length - 1];

  try {
    const resp = await fetch("/api/chat/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Customer-Id": targetCustomerId,
      },
      body: JSON.stringify({
        session_id: targetSessionId,
        message: text,
        memory_enabled: state.memoryEnabled,
        history: historyPayload,
      }),
    });

    if (!resp.ok || !resp.body) {
      throw new Error(`HTTP ${resp.status}`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let streamedText = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";

      for (const block of parts) {
        const lines = block.split("\n");
        let evtName = "message";
        let dataLine = "";
        for (const line of lines) {
          if (line.startsWith("event:")) evtName = line.slice(6).trim();
          if (line.startsWith("data:")) dataLine = line.slice(5).trim();
        }
        if (!dataLine) continue;
        const payload = JSON.parse(dataLine);

        if (evtName === "context") {
          state.recalledMemories = [
            ...(payload.personal_memories || []),
            ...(payload.global_memories || []),
          ];
          state.reflectionSummary = payload.reflection_summary || state.reflectionSummary;
          renderReflectAndGuards(payload);
          renderRecalledMemories();
          els.escalationBanner.classList.toggle("hidden", !payload.should_escalate);
        } else if (evtName === "token") {
          streamedText += payload.token || "";
          state.messages[agentMsgIndex].content = streamedText;
          if (targetProse) targetProse.innerHTML = renderFormattedText(streamedText);
          els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
        } else if (evtName === "done") {
          state.messages[agentMsgIndex] = {
            role: "agent",
            content: payload.reply,
            meta: payload,
          };
          state.recalledMemories = [
            ...(payload.personal_memories_recalled || []),
            ...(payload.global_memories_recalled || []),
          ];
          if (payload.reflection_summary) state.reflectionSummary = payload.reflection_summary;
          renderMessages();
          renderReflectAndGuards(payload);
          renderRecalledMemories();
          renderQuickReplies(payload.suggested_quick_replies || []);
          if (token === state.selectionToken) {
            await loadCustomerAnalytics(targetCustomerId, targetSessionId, token);
          }
        }
      }
    }
  } catch (err) {
    showToast(`Message failed: ${err.message}`);
    state.messages[agentMsgIndex].content = "Sorry, I hit a temporary error. Please retry.";
    renderMessages();
  } finally {
    state.isSending = false;
    els.sendBtn.disabled = false;
  }
}

async function openCompareModal() {
  els.compareModal.classList.remove("hidden");
  els.compareMessageInput.value =
    state.lastCustomerMessage ||
    "Our Xero invoice sync is throwing XERO_AUTH_401 again right before GST filing.";
  await runCompare();
}

async function runCompare() {
  const message = els.compareMessageInput.value.trim();
  if (!message || !state.activeCustomerId) return;
  els.compareResults.innerHTML = `<div class="empty-state">Running side-by-side comparison…</div>`;
  try {
    const data = await apiFetch("/api/compare", {
      method: "POST",
      body: JSON.stringify({
        customer_id: state.activeCustomerId,
        message,
        session_id: state.sessionId,
      }),
    });
    const off = data.without_memory;
    const on = data.with_memory;
    const recalledCount =
      (on.personal_memories_recalled?.length || 0) + (on.global_memories_recalled?.length || 0);
    els.compareResults.innerHTML = `
      <div class="compare-col off">
        <div class="section-heading-row" style="margin-bottom:10px;">
          <strong>Without Memory</strong>
          <span class="pill danger">0 recalled</span>
        </div>
        <div class="agent-prose">${renderFormattedText(off.reply)}</div>
      </div>
      <div class="compare-col on">
        <div class="section-heading-row" style="margin-bottom:10px;">
          <strong>With Hindsight Memory</strong>
          <span class="pill success">${recalledCount} recalled</span>
        </div>
        <div class="agent-prose">${renderFormattedText(on.reply)}</div>
        ${on.avoided_fixes?.length ? `<div class="pill danger" style="margin-top:10px;">Avoided failed: ${escapeHtml(on.avoided_fixes.join(", "))}</div>` : ""}
      </div>
    `;
  } catch (err) {
    els.compareResults.innerHTML = `<div class="empty-state">Comparison failed: ${escapeHtml(err.message)}</div>`;
  }
}

async function openHandoffModal() {
  if (!state.sessionId) return;
  els.handoffModal.classList.remove("hidden");
  els.handoffBody.innerHTML = `<div class="empty-state">Generating handoff brief…</div>`;
  try {
    const b = await apiFetch("/api/handoff", {
      method: "POST",
      body: JSON.stringify({ session_id: state.sessionId }),
    });
    state.latestHandoffText = [
      `Customer: ${b.customer_name} (${b.company}, ${b.plan})`,
      `Sentiment: ${b.current_sentiment}/5 (${b.sentiment_trend})`,
      `Summary: ${b.summary}`,
      `Failed fixes (avoid): ${b.fixes_tried_and_failed.join("; ") || "None"}`,
      `Worked fixes: ${b.fixes_tried_and_worked.join("; ") || "None"}`,
      `Recommended next step: ${b.recommended_next_step}`,
    ].join("\n");

    els.handoffBody.innerHTML = `
      <div class="section-heading-row" style="margin-bottom:12px;">
        <div><strong>${escapeHtml(b.customer_name)}</strong> <span style="color:var(--text-muted)">· ${escapeHtml(b.company)} · ${escapeHtml(b.plan)}</span></div>
        ${sentimentPill(b.current_sentiment)}
      </div>
      <div class="surface-card" style="margin-bottom:12px;">
        <div class="section-heading">Summary</div>
        <p class="reflect-text">${escapeHtml(b.summary)}</p>
      </div>
      <div class="compare-grid" style="margin-bottom:12px;">
        <div class="surface-card">
          <div class="section-heading">Failed Fixes (Do Not Repeat)</div>
          <p class="reflect-text">${b.fixes_tried_and_failed.length ? escapeHtml(b.fixes_tried_and_failed.join("; ")) : "None"}</p>
        </div>
        <div class="surface-card">
          <div class="section-heading">Working Fixes</div>
          <p class="reflect-text">${b.fixes_tried_and_worked.length ? escapeHtml(b.fixes_tried_and_worked.join("; ")) : "None"}</p>
        </div>
      </div>
      <div class="surface-card" style="margin-bottom:14px;">
        <div class="section-heading">Recommended Next Step</div>
        <p class="reflect-text">${escapeHtml(b.recommended_next_step)}</p>
      </div>
      <div class="section-heading">Timeline</div>
      <ul style="margin:0;padding-left:18px;font-size:12px;color:var(--text-secondary);">
        ${(b.timeline || []).map((t) => `<li style="margin:3px 0;">${escapeHtml(t)}</li>`).join("")}
      </ul>
    `;
  } catch (err) {
    els.handoffBody.innerHTML = `<div class="empty-state">Error: ${escapeHtml(err.message)}</div>`;
  }
}

async function openLearningCurveModal() {
  els.curveModal.classList.remove("hidden");
  const curve = state.learningCurve?.length
    ? state.learningCurve
    : (await apiFetch("/api/customers/priya_sharma/analytics")).learning_curve || [];
  if (!curve.length) {
    els.curveBody.innerHTML = `<div class="empty-state">No learning snapshots available.</div>`;
    return;
  }
  els.curveBody.innerHTML = `
    <div class="curve-grid">
      ${curve
        .map(
          (step) => `
          <div class="curve-card">
            <div class="section-heading-row" style="margin-bottom:10px;">
              <strong>${escapeHtml(step.stage)}</strong>
              <span class="pill success">${escapeHtml(step.quality_score)}</span>
            </div>
            <div class="section-heading">Prompt</div>
            <p class="reflect-text" style="margin-bottom:10px;">"${escapeHtml(step.customer_message)}"</p>
            <div class="section-heading">Agent Behavior</div>
            <p class="reflect-text" style="margin-bottom:10px;">${escapeHtml(step.agent_behavior)}</p>
            <div style="display:flex;gap:4px;flex-wrap:wrap;">
              ${(step.highlights || []).map((h) => `<span class="pill accent">${escapeHtml(h)}</span>`).join("")}
            </div>
          </div>
        `
        )
        .join("")}
    </div>
  `;
}

async function resetSession() {
  if (!state.sessionId) return;
  try {
    const data = await apiFetch(`/api/sessions/${state.sessionId}/reset`, { method: "POST" });
    state.recalledMemories = data.recalled_memories || [];
    state.messages = [
      {
        role: "agent",
        content: data.proactive_greeting,
        meta: { model_used: "Proactive Recall", memory_enabled: state.memoryEnabled },
      },
    ];
    renderMessages();
    renderRecalledMemories();
  } catch (err) {
    showToast(`Reset failed: ${err.message}`);
  }
}

async function runDemoStory() {
  els.runDemoBtn.disabled = true;
  els.demoBanner.classList.remove("hidden");
  setDrawerOpen(true);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  try {
    els.demoStepText.textContent = "Step 1/4 · Brand-new customer (Rohan) with Memory OFF";
    setMemoryEnabled(false);
    await selectCustomer("rohan_kapoor");
    await sendMessage("Our Stripe checkout webhook is failing with STRIPE_WH_409. Can you help?");
    await sleep(900);

    els.demoStepText.textContent = "Step 2/4 · Returning customer (Priya) with Hindsight Memory ON";
    setMemoryEnabled(true);
    await selectCustomer("priya_sharma");
    await sleep(800);

    els.demoStepText.textContent = "Step 3/4 · Recalling Xero history & skipping previously failed fixes";
    await sendMessage("Xero sync just failed with XERO_AUTH_401 again right before GST close.");
    await sleep(900);

    els.demoStepText.textContent = "Step 4/4 · Side-by-side Memory OFF vs Memory ON comparison";
    await openCompareModal();
  } finally {
    els.runDemoBtn.disabled = false;
    setTimeout(() => els.demoBanner.classList.add("hidden"), 3500);
  }
}

function setMemoryEnabled(enabled) {
  state.memoryEnabled = enabled;
  els.memoryToggle.checked = enabled;
  els.memoryToggleLabel.textContent = enabled ? "Memory ON" : "Memory OFF";
}

// Event Listeners
els.sidebarToggleBtn.addEventListener("click", () => setSidebarOpen(!state.sidebarOpen));
els.closeSidebarBtn.addEventListener("click", () => setSidebarOpen(!state.sidebarOpen));
if (els.drawerBackdrop) {
  els.drawerBackdrop.addEventListener("click", () => {
    if (isPhoneViewport() && state.sidebarOpen) setSidebarOpen(false);
    if (window.innerWidth <= 1120 && state.drawerOpen) setDrawerOpen(false);
  });
}
if (els.mobileMenuBtn && els.mobileMenu) {
  els.mobileMenuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const isHidden = els.mobileMenu.classList.toggle("hidden");
    els.mobileMenuBtn.setAttribute("aria-expanded", String(!isHidden));
  });
  els.mobileMenu.querySelectorAll(".mobile-menu-item").forEach((item) => {
    item.addEventListener("click", () => {
      els.mobileMenu.classList.add("hidden");
      els.mobileMenuBtn.setAttribute("aria-expanded", "false");
      const act = item.dataset.action;
      if (act === "compare") openCompareModal();
      else if (act === "handoff") openHandoffModal();
      else if (act === "learning") openLearningCurveModal();
      else if (act === "demo") runDemoStory();
      else if (act === "reset") resetSession();
    });
  });
  document.addEventListener("click", (e) => {
    if (!els.mobileMenu.contains(e.target) && e.target !== els.mobileMenuBtn) {
      els.mobileMenu.classList.add("hidden");
      els.mobileMenuBtn.setAttribute("aria-expanded", "false");
    }
  });
}
window.addEventListener("resize", () => {
  els.sidebarToggleBtn.classList.toggle("hidden", state.sidebarOpen && !isPhoneViewport());
  syncBackdrop();
});
els.drawerToggleBtn.addEventListener("click", () => setDrawerOpen(!state.drawerOpen));
els.closeDrawerBtn.addEventListener("click", () => setDrawerOpen(false));
els.memoryToggle.addEventListener("change", (e) => setMemoryEnabled(e.target.checked));
els.customerSearch.addEventListener("input", (e) => {
  state.searchQuery = e.target.value;
  renderCustomerList();
});
els.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage();
});
els.messageInput.addEventListener("input", () => {
  els.messageInput.style.height = "auto";
  els.messageInput.style.height = `${Math.min(els.messageInput.scrollHeight, 150)}px`;
});
els.messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

els.compareBtn.addEventListener("click", openCompareModal);
els.runCompareBtn.addEventListener("click", runCompare);
els.handoffBtn.addEventListener("click", openHandoffModal);
els.copyHandoffBtn.addEventListener("click", async () => {
  if (!state.latestHandoffText) return;
  await navigator.clipboard.writeText(state.latestHandoffText).catch(() => {});
  els.copyHandoffBtn.textContent = "Copied";
  setTimeout(() => (els.copyHandoffBtn.textContent = "Copy Brief"), 1800);
});
els.learningCurveBtn.addEventListener("click", openLearningCurveModal);
els.resetSessionBtn.addEventListener("click", resetSession);
els.runDemoBtn.addEventListener("click", runDemoStory);

document.querySelectorAll(".seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".seg-btn").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

document.querySelectorAll("[data-close]").forEach((btn) => {
  btn.addEventListener("click", () =>
    document.getElementById(btn.dataset.close).classList.add("hidden")
  );
});
document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) backdrop.classList.add("hidden");
  });
});
window.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
    e.preventDefault();
    setSidebarOpen(!state.sidebarOpen);
  }
  if (e.key === "Escape") {
    ["compareModal", "handoffModal", "curveModal"].forEach((id) =>
      document.getElementById(id).classList.add("hidden")
    );
    if (state.drawerOpen) setDrawerOpen(false);
  }
});

// Boot
(async function init() {
  setSidebarOpen(!isPhoneViewport());
  try {
    if (els.bootStatusText) els.bootStatusText.textContent = "Connecting to Hindsight & Groq…";
    await loadHealth();
    if (els.bootStatusText) els.bootStatusText.textContent = "Loading customer memory banks…";
    await loadCustomers();
  } finally {
    if (els.bootSplash) els.bootSplash.classList.add("done");
  }
})();
