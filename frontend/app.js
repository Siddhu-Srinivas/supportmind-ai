const VIEW_META = {
  overview: { title: "Overview", label: "Overview" },
  inbox: { title: "Inbox", label: "Inbox" },
  tickets: { title: "Tickets", label: "Tickets" },
  customers: { title: "Customers", label: "Customers" },
  "knowledge-base": { title: "Knowledge Base", label: "Knowledge Base" },
  insights: { title: "Insights", label: "Insights" },
  "ai-memory": { title: "AI Memory", label: "AI Memory" },
};

const state = {
  activeView: "overview",
  health: null,
  customers: [],
  searchQuery: "",
  ticketSearch: "",
  ticketOutcomeFilter: "all",
  ticketStatusFilter: "all",
  ticketPriorityFilter: "all",
  ticketSort: "newest",
  tickets: [],
  ticketAgents: [],
  kbSearch: "",
  kbSourceFilter: "all",
  activeCustomerId: null,
  sessionId: null,
  isLoadingCustomer: false,
  selectionToken: 0,
  memoryEnabled: true,
  isSending: false,
  sidebarOpen: true,
  mobileQueueOpen: false,
  drawerOpen: false,
  messages: [],
  lastCustomerMessage: "",
  recalledMemories: [],
  retainedMemories: [],
  reflectionSummary: "",
  sentimentTimeline: [],
  fixStats: [],
  learningCurve: [],
  latestTurnGuards: null,
  latestHandoffText: "",
};

const els = {
  bootSplash: document.getElementById("bootSplash"),
  bootStatusText: document.getElementById("bootStatusText"),
  drawerBackdrop: document.getElementById("drawerBackdrop"),
  navRail: document.getElementById("navRail"),
  primaryNav: document.getElementById("primaryNav"),
  navInboxCount: document.getElementById("navInboxCount"),
  sidebarToggleBtn: document.getElementById("sidebarToggleBtn"),
  closeSidebarBtn: document.getElementById("closeSidebarBtn"),
  mobileMenuBtn: document.getElementById("mobileMenuBtn"),
  mobileMenu: document.getElementById("mobileMenu"),
  systemStatusPill: document.getElementById("systemStatusPill"),
  systemStatusText: document.getElementById("systemStatusText"),
  activeViewTitle: document.getElementById("activeViewTitle"),
  activeCustomerName: document.getElementById("activeCustomerName"),
  activeCustomerMeta: document.getElementById("activeCustomerMeta"),
  activeBadges: document.getElementById("activeBadges"),
  escalationBanner: document.getElementById("escalationBanner"),
  escalationReason: document.getElementById("escalationReason"),
  demoBanner: document.getElementById("demoBanner"),
  demoStepText: document.getElementById("demoStepText"),
  inboxQueue: document.getElementById("inboxQueue"),
  mobileQueueBtn: document.getElementById("mobileQueueBtn"),
  inboxBankLabel: document.getElementById("inboxBankLabel"),
  customerList: document.getElementById("customerList"),
  customerSearch: document.getElementById("customerSearch"),
  customerCountBadge: document.getElementById("customerCountBadge"),
  chatScroll: document.getElementById("chatScroll"),
  chatMessages: document.getElementById("chatMessages"),
  quickReplies: document.getElementById("quickReplies"),
  chatForm: document.getElementById("chatForm"),
  messageInput: document.getElementById("messageInput"),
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
  overviewContent: document.getElementById("overviewContent"),
  ticketsContent: document.getElementById("ticketsContent"),
  customersContent: document.getElementById("customersContent"),
  knowledgeBaseContent: document.getElementById("knowledgeBaseContent"),
  insightsContent: document.getElementById("insightsContent"),
  aiMemoryContent: document.getElementById("aiMemoryContent"),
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

const AGENT_AVATAR_SVG = `<svg width="16" height="16" viewBox="0 0 64 64" fill="none" aria-hidden="true"><path d="M18 26c0-6.627 6.268-12 14-12s14 5.373 14 12c0 6.627-6.268 12-14 12h-2.5L21 45v-8.4C19.1 34.4 18 30.4 18 26Z" stroke="#2563eb" stroke-width="4.2" stroke-linejoin="round"/><circle cx="26.5" cy="26" r="2.6" fill="#60a5fa"/><circle cx="32" cy="26" r="2.6" fill="#2563eb"/><circle cx="37.5" cy="26" r="2.6" fill="#60a5fa"/></svg>`;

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
  let listTag = null;

  const closeList = () => {
    if (listTag) {
      html += `</${listTag}>`;
      listTag = null;
    }
  };

  const inlineFormat = (line) =>
    line
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>");

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      closeList();
      continue;
    }

    const headingMatch = line.match(/^\s*(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      closeList();
      const level = Math.min(headingMatch[1].length + 2, 6);
      html += `<h${level} class="md-heading md-h${headingMatch[1].length}">${inlineFormat(headingMatch[2])}</h${level}>`;
      continue;
    }

    const ulMatch = line.match(/^(\s*)[-*]\s+(.*)$/);
    const olMatch = line.match(/^(\s*)\d+\.\s+(.*)$/);
    if (ulMatch || olMatch) {
      const targetTag = ulMatch ? "ul" : "ol";
      const match = ulMatch || olMatch;
      const indentLen = match[1].length;
      if (listTag !== targetTag) {
        closeList();
        listTag = targetTag;
        html += `<${listTag}>`;
      }
      const subClass = indentLen >= 2 ? ' class="md-subitem"' : "";
      html += `<li${subClass}>${inlineFormat(match[2])}</li>`;
      continue;
    }

    closeList();
    html += `<p>${inlineFormat(trimmed)}</p>`;
  }

  closeList();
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

function outcomeBadge(outcome) {
  if (outcome === "worked") return `<span class="pill success">Worked</span>`;
  if (outcome === "failed") return `<span class="pill danger">Failed</span>`;
  return `<span class="pill">Noted</span>`;
}

function activeCustomer() {
  return state.customers.find((c) => c.customer_id === state.activeCustomerId) || null;
}

function isPhoneViewport() {
  return window.innerWidth <= 768;
}

function syncBackdrop() {
  const show =
    (isPhoneViewport() && (state.sidebarOpen || state.mobileQueueOpen)) ||
    (window.innerWidth <= 1200 && state.drawerOpen && state.activeView === "inbox");
  if (els.drawerBackdrop) {
    els.drawerBackdrop.classList.toggle("hidden", !show);
  }
}

function setSidebarOpen(open) {
  state.sidebarOpen = open;
  els.navRail.classList.toggle("collapsed", !open);
  els.sidebarToggleBtn.setAttribute("aria-expanded", String(open));
  els.closeSidebarBtn.setAttribute("aria-expanded", String(open));
  syncBackdrop();
}

function setMobileQueueOpen(open) {
  state.mobileQueueOpen = open;
  if (els.inboxQueue) {
    els.inboxQueue.classList.toggle("mobile-open", open);
  }
  syncBackdrop();
}

function setDrawerOpen(open) {
  state.drawerOpen = open;
  els.inspectorDrawer.classList.toggle("collapsed", !open);
  els.drawerToggleBtn.classList.toggle("active", open);
  els.drawerToggleBtn.setAttribute("aria-expanded", String(open));
  syncBackdrop();
}

function setActiveView(viewId, updateHash = true) {
  if (!VIEW_META[viewId]) viewId = "overview";
  state.activeView = viewId;
  els.activeViewTitle.textContent = VIEW_META[viewId].title;

  document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
    const isActive = btn.dataset.view === viewId;
    btn.classList.toggle("active", isActive);
    if (isActive) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });

  document.querySelectorAll(".view-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `view-${viewId}`);
  });

  if (updateHash && window.location.hash !== `#${viewId}`) {
    history.replaceState(null, "", `#${viewId}`);
  }
  if (viewId !== "inbox") {
    setMobileQueueOpen(false);
  }
  if (isPhoneViewport()) {
    setSidebarOpen(false);
  }
  syncBackdrop();
  renderCurrentView();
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
    state.health = data;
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
  if (els.navInboxCount) els.navInboxCount.textContent = String(state.customers.length);
  renderCustomerList();

  if (state.customers.length > 0 && !state.activeCustomerId) {
    await selectCustomer(state.customers[0].customer_id);
  } else {
    renderCurrentView();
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
      setMobileQueueOpen(false);
      selectCustomer(btn.dataset.id);
    });
  });
}

function buildQuickRepliesForCustomer(cust) {
  if (!cust || cust.is_new) {
    return [
      "Stripe webhook is failing with STRIPE_WH_409",
      "How do I enable GST invoicing?",
    ];
  }
  const primaryInt = (cust.integrations || [])[0] || "CloudLedger";
  const promptsByIntegration = {
    Xero: "Xero invoice sync is failing again with XERO_AUTH_401",
    Tally: "Tally import failed with TALLY_XML_502 again on GST invoices",
    Zoho: "Zoho Books sync hit ZOHO_TAX_422 rounding mismatch again",
    Stripe: "Stripe webhook retries are duplicating charges (STRIPE_WH_409)",
    Razorpay: "Razorpay payout reconciliation hit RZP_TDS_400 again",
  };
  return [
    promptsByIntegration[primaryInt] || `Our ${primaryInt} integration is throwing an error again`,
    "Please escalate this to engineering",
  ];
}

async function selectCustomer(customerId) {
  const token = ++state.selectionToken;
  state.activeCustomerId = customerId;
  state.sessionId = null;
  state.isLoadingCustomer = true;
  state.messages = [];
  state.recalledMemories = [];
  state.retainedMemories = [];
  state.tickets = [];
  state.sentimentTimeline = [];
  state.fixStats = [];
  state.learningCurve = [];
  state.reflectionSummary = "";
  state.latestTurnGuards = null;
  els.escalationBanner.classList.add("hidden");
  renderCustomerList();
  renderReflectAndGuards(null);
  renderRecalledMemories();
  renderRetainedMemories();
  renderInsightsDrawer();
  renderCurrentView();

  const cust = activeCustomer();
  if (cust) {
    els.activeCustomerName.textContent = cust.name;
    els.activeCustomerMeta.textContent = `${cust.company} · ${cust.plan}`;
    els.activeBadges.innerHTML = (cust.integrations || [])
      .map((i) => `<span class="pill accent">${escapeHtml(i)}</span>`)
      .join("");
    const bankName = `supportmind-${cust.customer_id}`;
    els.bankIdLabel.textContent = bankName;
    if (els.inboxBankLabel) els.inboxBankLabel.textContent = bankName;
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
    renderQuickReplies(buildQuickRepliesForCustomer(cust));
    await loadCustomerAnalytics(customerId, sessionData.session_id, token);
    if (token !== state.selectionToken) return;
    state.isLoadingCustomer = false;
    renderRecalledMemories();
    renderCurrentView();
  } catch (err) {
    if (token === state.selectionToken) {
      state.isLoadingCustomer = false;
      renderCurrentView();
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
    await loadCustomerTickets(customerId, sid, token);
    renderReflectAndGuards(state.latestTurnGuards);
    renderRetainedMemories();
    renderInsightsDrawer();
    renderCurrentView();
  } catch (err) {
    if (token === state.selectionToken) {
      showToast(`Analytics error: ${err.message}`);
    }
  }
}

async function loadCustomerTickets(customerId, sessionIdOverride = null, token = state.selectionToken) {
  try {
    const sid = sessionIdOverride || state.sessionId || "";
    if (!sid) return;
    const params = new URLSearchParams({
      session_id: sid,
      sort: state.ticketSort || "newest",
    });
    if (state.ticketStatusFilter && state.ticketStatusFilter !== "all") params.set("status_filter", state.ticketStatusFilter);
    if (state.ticketPriorityFilter && state.ticketPriorityFilter !== "all") params.set("priority", state.ticketPriorityFilter);
    if (state.ticketOutcomeFilter && state.ticketOutcomeFilter !== "all") params.set("outcome", state.ticketOutcomeFilter);
    if (state.ticketSearch && state.ticketSearch.trim()) params.set("search", state.ticketSearch.trim());

    const data = await apiFetch(`/api/tickets?${params.toString()}`, {}, customerId);
    if (token !== state.selectionToken) return;
    state.tickets = data.tickets || [];
    state.ticketAgents = data.agents || [];
  } catch (err) {
    if (token === state.selectionToken) {
      showToast(`Tickets error: ${err.message}`);
    }
  }
}

function statusBadge(status) {
  const map = {
    open: ["warning", "Open"],
    in_progress: ["accent", "In Progress"],
    pending: ["", "Pending"],
    resolved: ["success", "Resolved"],
    closed: ["", "Closed"],
  };
  const [cls, label] = map[status] || ["", status || "Open"];
  return `<span class="pill ${cls}">${escapeHtml(label)}</span>`;
}

function priorityBadge(priority) {
  const map = {
    critical: ["danger", "Critical"],
    high: ["danger", "High"],
    medium: ["warning", "Medium"],
    low: ["success", "Low"],
  };
  const [cls, label] = map[priority] || ["", priority || "Medium"];
  return `<span class="pill ${cls}">${escapeHtml(label)}</span>`;
}

function slaBadge(ticket) {
  if (ticket.status === "resolved" || ticket.status === "closed") {
    return `<span class="pill success">Met</span>`;
  }
  if (ticket.sla_breached) {
    return `<span class="pill danger">SLA Breached</span>`;
  }
  if (ticket.sla_due_at) {
    const dueLabel = ticket.sla_due_at.slice(0, 16).replace("T", " ");
    return `<span class="pill" title="Due ${escapeHtml(dueLabel)} UTC">On Track</span>`;
  }
  return `<span class="card-sub">—</span>`;
}

function agentName(assigneeId) {
  if (!assigneeId) return "Unassigned";
  const found = (state.ticketAgents || []).find((a) => a.id === assigneeId);
  return found ? found.name : assigneeId;
}

function renderMessages() {
  if (!state.messages.length) {
    els.chatMessages.innerHTML = `
      <div class="empty-hero">
        <div class="hero-icon">${AGENT_AVATAR_SVG}</div>
        <h2>How can SupportMind help today?</h2>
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
  els.reflectSummary.innerHTML = renderFormattedText(
    state.reflectionSummary || "No consolidated Hindsight profile yet for this customer."
  );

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

function renderMemoryCardHtml(m, { highlight = false } = {}) {
  const date = m.occurred_at ? m.occurred_at.slice(0, 10) : "past";
  const isGlobal = m.source === "global";
  const rel = `${(Number(m.score || 0) * 100).toFixed(0)}%`;
  const outcome = m.metadata?.outcome;
  const body = highlight ? highlightPhrases(m.text, m.matched_phrases) : escapeHtml(m.text);

  return `
    <div class="memory-card">
      <div class="memory-card-meta">
        <span class="memory-source">
          <span class="source-dot ${isGlobal ? "global" : ""}"></span>
          ${isGlobal ? "Global Anonymized" : "Customer Bank"}
        </span>
        <span>${escapeHtml(date)}${highlight ? ` · ${rel}` : ""} ${!highlight && outcome ? outcomeBadge(outcome) : ""}</span>
      </div>
      <div class="memory-text">${body}</div>
    </div>
  `;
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
    .map((m) => renderMemoryCardHtml(m, { highlight: true }))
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
    .map((m) => renderMemoryCardHtml(m, { highlight: false }))
    .join("");
}

function renderSentimentChartSvg(pts, height = 128) {
  if (!pts.length) {
    return `<div class="empty-state small">No sentiment history recorded for this customer yet.</div>`;
  }
  const w = 360;
  const h = height;
  const pad = 22;
  const coords = pts.map((p, i) => {
    const x = pts.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (pts.length - 1);
    const y = h - pad - ((p.score - 1) / 4) * (h - 2 * pad);
    return { x, y, ...p };
  });
  const polyline = coords.map((c) => `${c.x},${c.y}`).join(" ");
  const areaPoints = `${coords[0].x},${h - pad} ${polyline} ${coords[coords.length - 1].x},${h - pad}`;
  const dots = coords
    .map((c) => {
      const fill = c.score >= 4 ? "#dc2626" : c.score === 3 ? "#d97706" : "#16a34a";
      return `<circle cx="${c.x}" cy="${c.y}" r="4.5" fill="${fill}" stroke="#ffffff" stroke-width="1.8">
        <title>${escapeHtml(c.label)}: ${c.score}/5 — ${escapeHtml(c.issue)}</title>
      </circle>`;
    })
    .join("");

  return `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Frustration timeline chart">
      <defs>
        <linearGradient id="sentAreaLight" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2563eb" stop-opacity="0.22"/>
          <stop offset="100%" stop-color="#2563eb" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      <line x1="${pad}" y1="${pad}" x2="${w - pad}" y2="${pad}" stroke="#e2e8f0" stroke-dasharray="3"/>
      <line x1="${pad}" y1="${h / 2}" x2="${w - pad}" y2="${h / 2}" stroke="#e2e8f0" stroke-dasharray="3"/>
      <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" stroke="#cbd5e1"/>
      <text x="4" y="${pad + 3}" fill="#64748b" font-size="10">5</text>
      <text x="4" y="${h / 2 + 3}" fill="#64748b" font-size="10">3</text>
      <text x="4" y="${h - pad + 3}" fill="#64748b" font-size="10">1</text>
      <polygon points="${areaPoints}" fill="url(#sentAreaLight)" />
      <polyline fill="none" stroke="#2563eb" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" points="${polyline}" />
      ${dots}
    </svg>
    <div class="fix-stat-sub">Latest recorded frustration: <strong>${pts[pts.length - 1].score}/5</strong> (${pts.length} data point${pts.length === 1 ? "" : "s"})</div>
  `;
}

function renderFixEffectivenessBars(stats, limit = 8) {
  if (!stats.length) {
    return `<div class="empty-state small">No fix outcomes recorded yet.</div>`;
  }
  return stats
    .slice(0, limit)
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

function renderInsightsDrawer() {
  els.sentimentChartCard.innerHTML = renderSentimentChartSvg(state.sentimentTimeline, 120);
  els.fixStatsList.innerHTML = renderFixEffectivenessBars(state.fixStats, 8);
}

/* ============================================================================
 * 7 Enterprise View Renderers
 * ========================================================================== */

function renderCurrentView() {
  const v = state.activeView;
  if (v === "overview") renderOverviewView();
  else if (v === "tickets") renderTicketsView();
  else if (v === "customers") renderCustomersView();
  else if (v === "knowledge-base") renderKnowledgeBaseView();
  else if (v === "insights") renderInsightsView();
  else if (v === "ai-memory") renderAIMemoryView();
}

function renderOverviewView() {
  const cust = activeCustomer();
  const customers = state.customers || [];
  const totalTickets = customers.reduce((acc, c) => acc + (c.ticket_count || 0), 0);
  const highRisk = customers.filter((c) => (c.current_sentiment || 0) >= 4);
  const globalSolutions = (state.fixStats || []).filter((f) => f.source === "global");
  const health = state.health || {};
  const backendLabel = health.memory_backend === "hindsight_cloud" ? "Hindsight Cloud" : "Local Store";

  els.overviewContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Workspace Overview</h1>
        <p class="page-sub">CloudLedger AI support operations backed by isolated Hindsight memory banks.</p>
      </div>
      <div class="toolbar-group">
        <button type="button" class="btn-secondary" data-nav="inbox">Open Inbox</button>
        <button type="button" class="btn-primary" id="ovDemoBtn">Run Demo Story</button>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Active Customers</div>
        <div class="kpi-value">${customers.length}</div>
        <div class="kpi-meta">${totalTickets} seeded historical interactions</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Escalation Watchlist</div>
        <div class="kpi-value">${highRisk.length}</div>
        <div class="kpi-meta">Customers at frustration ≥ 4/5</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Memory Backend</div>
        <div class="kpi-value" style="font-size:18px;">${escapeHtml(backendLabel)}</div>
        <div class="kpi-meta">${health.durable_memory ? "Durable cloud persistence" : "Local JSON fallback"} · ${health.groq_configured ? escapeHtml(health.primary_model || "Groq") : "Offline fallback"}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Verified Global Fixes</div>
        <div class="kpi-value">${globalSolutions.length}</div>
        <div class="kpi-meta">PII-redacted in global solutions bank</div>
      </div>
    </div>

    <div class="grid-sidebar-detail">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Escalation Watchlist &amp; Queue</h2>
            <div class="card-sub">Select a customer to switch active session and inspect their memory bank</div>
          </div>
          <button type="button" class="btn-ghost btn-sm" data-nav="customers">View all →</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th>Plan</th>
                <th>Integrations</th>
                <th>Sentiment</th>
                <th>Memories</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${customers
                .map((c) => {
                  const selected = c.customer_id === state.activeCustomerId ? "selected" : "";
                  const ints = (c.integrations || []).map((i) => `<span class="pill accent">${escapeHtml(i)}</span>`).join(" ");
                  return `
                    <tr class="clickable ${selected}" data-select-customer="${escapeHtml(c.customer_id)}">
                      <td>
                        <strong>${escapeHtml(c.name)}</strong>
                        <div class="card-sub">${escapeHtml(c.company)}</div>
                      </td>
                      <td>${c.is_new ? '<span class="pill accent">New</span>' : `<span class="pill">${escapeHtml(c.plan)}</span>`}</td>
                      <td>${ints || '<span class="card-sub">—</span>'}</td>
                      <td>${sentimentPill(c.current_sentiment || 3)}</td>
                      <td>${c.memory_count ?? 0}</td>
                      <td><button type="button" class="btn-secondary btn-xs" data-open-inbox="${escapeHtml(c.customer_id)}">Inbox</button></td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Active Customer Context</h2>
            <div class="card-sub">${cust ? `${escapeHtml(cust.name)} · ${escapeHtml(cust.company)}` : "No customer selected"}</div>
          </div>
          ${cust ? `<span class="mono-code">supportmind-${escapeHtml(cust.customer_id)}</span>` : ""}
        </div>
        <div class="card-body">
          <div class="inspector-section">
            <div class="section-heading">Hindsight Synthesized Profile</div>
            <div class="surface-card">
              <div class="reflect-text md-prose">${
                state.isLoadingCustomer
                  ? '<span class="loading-inline">Loading Hindsight profile…</span>'
                  : renderFormattedText(state.reflectionSummary || "No consolidated profile yet for this customer.")
              }</div>
            </div>
          </div>
          <div class="inspector-section" style="margin-bottom:0;">
            <div class="section-heading">Recent Frustration Trajectory</div>
            <div class="surface-card">
              ${
                state.isLoadingCustomer
                  ? '<div class="empty-state small loading-inline">Loading sentiment history…</div>'
                  : renderSentimentChartSvg(state.sentimentTimeline, 115)
              }
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  els.overviewContent.querySelector("#ovDemoBtn")?.addEventListener("click", runDemoStory);
  els.overviewContent.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => setActiveView(btn.dataset.nav));
  });
  els.overviewContent.querySelectorAll("[data-select-customer]").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.closest("[data-open-inbox]")) return;
      selectCustomer(row.dataset.selectCustomer);
    });
  });
  els.overviewContent.querySelectorAll("[data-open-inbox]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await selectCustomer(btn.dataset.openInbox);
      setActiveView("inbox");
    });
  });
}

function renderTicketsView() {
  const cust = activeCustomer();
  const tickets = state.tickets || [];

  els.ticketsContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Smart Ticket Management</h1>
        <p class="page-sub">
          ${cust ? `Persistent lifecycle, priority, SLA tracking, and audit history for <strong>${escapeHtml(cust.name)}</strong> (${escapeHtml(cust.company)})` : "Select a customer to manage tickets."}
        </p>
      </div>
      <div class="toolbar-group">
        <button type="button" class="btn-secondary" id="ticketsHandoffBtn">Handoff Brief</button>
        <button type="button" class="btn-secondary" id="ticketsInboxBtn">Reply in Inbox</button>
        <button type="button" class="btn-primary" id="newTicketBtn">+ New Ticket</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="toolbar" style="width:100%;">
          <div class="toolbar-group" style="flex:1;">
            <div class="search-box" style="min-width:210px;flex:1;max-width:300px;">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
              <input type="search" id="ticketSearchInput" value="${escapeHtml(state.ticketSearch)}" placeholder="Search ID, subject, error code…" />
            </div>
            <select id="ticketStatusSelect" class="filter-select" aria-label="Filter by status">
              <option value="all" ${state.ticketStatusFilter === "all" ? "selected" : ""}>All Statuses</option>
              <option value="open" ${state.ticketStatusFilter === "open" ? "selected" : ""}>Open</option>
              <option value="in_progress" ${state.ticketStatusFilter === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="pending" ${state.ticketStatusFilter === "pending" ? "selected" : ""}>Pending</option>
              <option value="resolved" ${state.ticketStatusFilter === "resolved" ? "selected" : ""}>Resolved</option>
              <option value="closed" ${state.ticketStatusFilter === "closed" ? "selected" : ""}>Closed</option>
            </select>
            <select id="ticketPrioritySelect" class="filter-select" aria-label="Filter by priority">
              <option value="all" ${state.ticketPriorityFilter === "all" ? "selected" : ""}>All Priorities</option>
              <option value="critical" ${state.ticketPriorityFilter === "critical" ? "selected" : ""}>Critical</option>
              <option value="high" ${state.ticketPriorityFilter === "high" ? "selected" : ""}>High</option>
              <option value="medium" ${state.ticketPriorityFilter === "medium" ? "selected" : ""}>Medium</option>
              <option value="low" ${state.ticketPriorityFilter === "low" ? "selected" : ""}>Low</option>
            </select>
            <select id="ticketOutcomeSelect" class="filter-select" aria-label="Filter by outcome">
              <option value="all" ${state.ticketOutcomeFilter === "all" ? "selected" : ""}>All Outcomes</option>
              <option value="worked" ${state.ticketOutcomeFilter === "worked" ? "selected" : ""}>Worked</option>
              <option value="failed" ${state.ticketOutcomeFilter === "failed" ? "selected" : ""}>Failed</option>
              <option value="unknown" ${state.ticketOutcomeFilter === "unknown" ? "selected" : ""}>Unknown</option>
            </select>
            <select id="ticketSortSelect" class="filter-select" aria-label="Sort tickets">
              <option value="newest" ${state.ticketSort === "newest" ? "selected" : ""}>Newest</option>
              <option value="oldest" ${state.ticketSort === "oldest" ? "selected" : ""}>Oldest</option>
              <option value="priority" ${state.ticketSort === "priority" ? "selected" : ""}>Priority</option>
              <option value="sla" ${state.ticketSort === "sla" ? "selected" : ""}>SLA Due</option>
            </select>
          </div>
          <span class="card-sub">${tickets.length} ticket${tickets.length === 1 ? "" : "s"}</span>
        </div>
      </div>
      <div class="table-wrap">
        ${
          state.isLoadingCustomer
            ? `<div class="empty-state">Loading tickets…</div>`
            : tickets.length
            ? `<table class="data-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Subject / Error</th>
                    <th>Status</th>
                    <th>Priority</th>
                    <th>Assignee</th>
                    <th>SLA</th>
                    <th>Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  ${tickets
                    .map((t) => {
                      const code = t.error_code ? `<div style="margin-top:4px;"><span class="mono-code">${escapeHtml(t.error_code)}</span></div>` : "";
                      return `
                        <tr class="clickable" data-open-ticket="${escapeHtml(t.ticket_id)}">
                          <td style="white-space:nowrap;"><span class="mono-code">${escapeHtml(t.ticket_id)}</span></td>
                          <td>
                            <div><strong>${escapeHtml(t.subject)}</strong></div>
                            <div class="card-sub">${escapeHtml(t.integration || "General")} · ${escapeHtml(t.issue_category || "support")}</div>
                            ${code}
                          </td>
                          <td>${statusBadge(t.status)}</td>
                          <td>${priorityBadge(t.priority)}</td>
                          <td style="white-space:nowrap;">${escapeHtml(agentName(t.assignee_id))}</td>
                          <td>${slaBadge(t)}</td>
                          <td>${outcomeBadge(t.outcome)}</td>
                        </tr>
                      `;
                    })
                    .join("")}
                </tbody>
              </table>`
            : `<div class="empty-state">No tickets match the current filter. Click "+ New Ticket" to create one.</div>`
        }
      </div>
    </div>
  `;

  const refreshTickets = async () => {
    await loadCustomerTickets(state.activeCustomerId, state.sessionId, state.selectionToken);
    renderTicketsView();
  };

  els.ticketsContent.querySelector("#ticketSearchInput")?.addEventListener("input", (e) => {
    state.ticketSearch = e.target.value;
    refreshTickets();
  });
  els.ticketsContent.querySelector("#ticketStatusSelect")?.addEventListener("change", (e) => {
    state.ticketStatusFilter = e.target.value;
    refreshTickets();
  });
  els.ticketsContent.querySelector("#ticketPrioritySelect")?.addEventListener("change", (e) => {
    state.ticketPriorityFilter = e.target.value;
    refreshTickets();
  });
  els.ticketsContent.querySelector("#ticketOutcomeSelect")?.addEventListener("change", (e) => {
    state.ticketOutcomeFilter = e.target.value;
    refreshTickets();
  });
  els.ticketsContent.querySelector("#ticketSortSelect")?.addEventListener("change", (e) => {
    state.ticketSort = e.target.value;
    refreshTickets();
  });
  els.ticketsContent.querySelector("#newTicketBtn")?.addEventListener("click", () => {
    document.getElementById("createTicketModal").classList.remove("hidden");
  });
  els.ticketsContent.querySelector("#ticketsHandoffBtn")?.addEventListener("click", openHandoffModal);
  els.ticketsContent.querySelector("#ticketsInboxBtn")?.addEventListener("click", () => setActiveView("inbox"));
  els.ticketsContent.querySelectorAll("[data-open-ticket]").forEach((row) => {
    row.addEventListener("click", () => openTicketDetailModal(row.dataset.openTicket));
  });
}

async function openTicketDetailModal(ticketId) {
  const modal = document.getElementById("ticketDetailModal");
  const body = document.getElementById("ticketDetailBody");
  const title = document.getElementById("ticketDetailTitle");
  modal.classList.remove("hidden");
  title.textContent = `Ticket ${ticketId}`;
  body.innerHTML = `<div class="empty-state">Loading ticket details…</div>`;

  try {
    const data = await apiFetch(`/api/tickets/${encodeURIComponent(ticketId)}?session_id=${encodeURIComponent(state.sessionId || "")}`);
    renderTicketDetail(data.ticket, data.events || [], data.agents || state.ticketAgents || []);
  } catch (err) {
    body.innerHTML = `<div class="empty-state">Failed to load ticket: ${escapeHtml(err.message)}</div>`;
  }
}

function renderTicketDetail(t, events, agents) {
  const body = document.getElementById("ticketDetailBody");
  const assigneeOpts = [
    `<option value="" ${!t.assignee_id ? "selected" : ""}>Unassigned</option>`,
    ...agents.map(
      (a) => `<option value="${escapeHtml(a.id)}" ${t.assignee_id === a.id ? "selected" : ""}>${escapeHtml(a.name)}</option>`
    ),
  ].join("");

  body.innerHTML = `
    <div class="ticket-detail-grid">
      <div>
        <div class="surface-card" style="margin-bottom:12px;">
          <div class="section-heading-row">
            <span class="section-heading">Issue &amp; Description</span>
            ${slaBadge(t)}
          </div>
          <div style="font-weight:600;margin-bottom:6px;">${escapeHtml(t.subject)}</div>
          <p class="reflect-text">${escapeHtml(t.description)}</p>
          <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;">
            <span class="pill accent">${escapeHtml(t.integration || "General")}</span>
            <span class="pill">${escapeHtml(t.issue_category)}</span>
            ${t.error_code ? `<span class="mono-code">${escapeHtml(t.error_code)}</span>` : ""}
          </div>
        </div>

        <div class="surface-card" style="margin-bottom:12px;">
          <div class="section-heading-row">
            <span class="section-heading">AI Summary</span>
            <button type="button" class="btn-secondary btn-xs" id="regenSummaryBtn">Regenerate</button>
          </div>
          <p class="reflect-text" id="tdAiSummary">${escapeHtml(t.ai_summary || "No summary generated yet.")}</p>
        </div>

        <div class="surface-card">
          <div class="section-heading">Update Lifecycle &amp; Assignment</div>
          <div class="form-row-3" style="margin-bottom:10px;">
            <div class="form-field">
              <label for="tdStatus">Status</label>
              <select id="tdStatus" class="filter-select">
                ${["open", "in_progress", "pending", "resolved", "closed"]
                  .map((s) => `<option value="${s}" ${t.status === s ? "selected" : ""}>${s.replace("_", " ")}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="form-field">
              <label for="tdPriority">Priority</label>
              <select id="tdPriority" class="filter-select">
                ${["low", "medium", "high", "critical"]
                  .map((p) => `<option value="${p}" ${t.priority === p ? "selected" : ""}>${p}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="form-field">
              <label for="tdOutcome">Outcome</label>
              <select id="tdOutcome" class="filter-select">
                ${["unknown", "worked", "failed"]
                  .map((o) => `<option value="${o}" ${t.outcome === o ? "selected" : ""}>${o}</option>`)
                  .join("")}
              </select>
            </div>
          </div>
          <div class="form-field" style="margin-bottom:10px;">
            <label for="tdAssignee">Assignee</label>
            <select id="tdAssignee" class="filter-select">${assigneeOpts}</select>
          </div>
          <div class="form-field" style="margin-bottom:12px;">
            <label for="tdFix">Fix Attempted</label>
            <input type="text" id="tdFix" value="${escapeHtml(t.fix_attempted || "")}" maxlength="300" placeholder="Describe troubleshooting fix…" />
          </div>
          <button type="button" class="btn-primary btn-sm" id="saveTicketBtn">Save Changes</button>
          <button type="button" class="btn-secondary btn-sm" id="runCopilotBtn" style="margin-left:6px;">Run AI Copilot</button>
        </div>
        <div class="surface-card hidden" id="copilotPanel" style="margin-top:12px;"></div>
      </div>

      <div>
        <div class="section-heading">Activity Audit History (${events.length})</div>
        <ul class="audit-timeline">
          ${events
            .map((ev) => {
              const dt = (ev.created_at || "").slice(0, 19).replace("T", " ");
              const changes = ev.new_value
                ? Object.entries(ev.new_value)
                    .map(([k, v]) => `<strong>${escapeHtml(k)}:</strong> ${escapeHtml(String(v ?? "none"))}`)
                    .join(" · ")
                : "";
              return `
                <li class="audit-item">
                  <div class="audit-meta">
                    <span>${escapeHtml(ev.event_type.replace(/_/g, " "))}</span>
                    <span>${escapeHtml(dt)}</span>
                  </div>
                  <div>${changes || "Recorded event"}</div>
                </li>
              `;
            })
            .join("")}
        </ul>
      </div>
    </div>
  `;

  document.getElementById("saveTicketBtn")?.addEventListener("click", async () => {
    const btn = document.getElementById("saveTicketBtn");
    btn.disabled = true;
    try {
      const updated = await apiFetch(`/api/tickets/${encodeURIComponent(t.ticket_id)}`, {
        method: "PATCH",
        body: JSON.stringify({
          session_id: state.sessionId,
          status: document.getElementById("tdStatus").value,
          priority: document.getElementById("tdPriority").value,
          outcome: document.getElementById("tdOutcome").value,
          assignee_id: document.getElementById("tdAssignee").value || null,
          fix_attempted: document.getElementById("tdFix").value.trim(),
          expected_version: t.version,
        }),
      });
      renderTicketDetail(updated.ticket, updated.events || [], agents);
      await loadCustomerTickets(state.activeCustomerId, state.sessionId, state.selectionToken);
      renderTicketsView();
    } catch (err) {
      showToast(`Update failed: ${err.message}`);
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("regenSummaryBtn")?.addEventListener("click", async () => {
    const btn = document.getElementById("regenSummaryBtn");
    btn.disabled = true;
    try {
      const res = await apiFetch(
        `/api/tickets/${encodeURIComponent(t.ticket_id)}/summarize?session_id=${encodeURIComponent(state.sessionId || "")}`,
        { method: "POST" }
      );
      document.getElementById("tdAiSummary").textContent = res.ai_summary || "";
      await loadCustomerTickets(state.activeCustomerId, state.sessionId, state.selectionToken);
      renderTicketsView();
    } catch (err) {
      showToast(`Summary failed: ${err.message}`);
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("runCopilotBtn")?.addEventListener("click", async () => {
    const btn = document.getElementById("runCopilotBtn");
    const panel = document.getElementById("copilotPanel");
    btn.disabled = true;
    panel.classList.remove("hidden");
    panel.innerHTML = `<div class="empty-state small">Running AI Support Copilot…</div>`;
    try {
      const data = await apiFetch(
        `/api/tickets/${encodeURIComponent(t.ticket_id)}/copilot?session_id=${encodeURIComponent(state.sessionId || "")}`,
        { method: "POST" }
      );
      const risk = data.escalation_risk || {};
      const riskCls = risk.risk_level === "critical" || risk.risk_level === "high" ? "danger" : risk.risk_level === "medium" ? "warning" : "success";
      const recsHtml = (data.recommendations || []).length
        ? data.recommendations
            .map(
              (r) => `<div class="audit-item" style="margin-top:6px;">
                <div class="audit-meta"><strong>${escapeHtml(r.fix)}</strong><span class="pill ${r.status === "proven" ? "success" : r.status === "avoid" ? "danger" : ""}">${escapeHtml(r.status)} (${escapeHtml(r.confidence)})</span></div>
                <div>${escapeHtml(r.rationale)}</div>
              </div>`
            )
            .join("")
        : `<div class="card-sub">No fix recommendations yet.</div>`;

      panel.innerHTML = `
        <div class="section-heading-row" style="margin-bottom:8px;">
          <span class="section-heading">AI Support Copilot (Advisory Only)</span>
          <span class="pill ${riskCls}">Risk ${escapeHtml(String(risk.risk_score ?? 0))}/100 (${escapeHtml(risk.risk_level || "low")})</span>
        </div>
        <div class="card-sub" style="margin-bottom:8px;">${escapeHtml(risk.recommendation || "")}</div>
        <div class="section-heading" style="margin-top:8px;">Recommendations</div>
        ${recsHtml}
        <div class="section-heading" style="margin-top:10px;">Editable Draft Reply (${escapeHtml(data.model_used || "fallback")})</div>
        <textarea rows="3" style="width:100%;border:1px solid var(--border-strong);border-radius:8px;padding:8px;font-size:12.5px;">${escapeHtml(data.draft_reply || "")}</textarea>
      `;
    } catch (err) {
      panel.innerHTML = `<div class="empty-state small">Copilot failed: ${escapeHtml(err.message)}</div>`;
    } finally {
      btn.disabled = false;
    }
  });
}

function renderCustomersView() {
  const cust = activeCustomer();
  const q = state.searchQuery.trim().toLowerCase();
  const filtered = state.customers.filter(
    (c) =>
      !q ||
      c.name.toLowerCase().includes(q) ||
      c.company.toLowerCase().includes(q) ||
      (c.integrations || []).some((i) => i.toLowerCase().includes(q))
  );

  els.customersContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Customers</h1>
        <p class="page-sub">CloudLedger tenant accounts with isolated Hindsight memory banks.</p>
      </div>
      <div class="search-box" style="min-width:260px;">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
        <input type="search" id="custDirSearchInput" value="${escapeHtml(state.searchQuery)}" placeholder="Search customers, companies, integrations…" />
      </div>
    </div>

    <div class="grid-sidebar-detail">
      <div class="customer-cards-grid">
        ${
          filtered.length
            ? filtered
                .map((c) => {
                  const active = c.customer_id === state.activeCustomerId ? "active" : "";
                  const ints = (c.integrations || []).map((i) => `<span class="pill accent">${escapeHtml(i)}</span>`).join(" ");
                  return `
                    <button type="button" class="cust-card ${active}" data-dir-cust="${escapeHtml(c.customer_id)}">
                      <div class="section-heading-row">
                        <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                          <div class="avatar">${escapeHtml(c.avatar_initials)}</div>
                          <div style="min-width:0;">
                            <div class="customer-name">${escapeHtml(c.name)}</div>
                            <div class="customer-line2">${escapeHtml(c.company)}</div>
                          </div>
                        </div>
                        ${c.is_new ? '<span class="pill accent">New</span>' : `<span class="pill">${escapeHtml(c.plan)}</span>`}
                      </div>
                      <div style="margin-top:10px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                        <div style="display:flex;gap:4px;flex-wrap:wrap;">${ints}</div>
                        ${sentimentPill(c.current_sentiment || 3)}
                      </div>
                      <div class="fix-stat-sub" style="margin-top:8px;">${c.ticket_count ?? 0} historical tickets · Tone: ${escapeHtml(c.preferred_tone || "concise")}</div>
                    </button>
                  `;
                })
                .join("")
            : `<div class="empty-state">No customers match "${escapeHtml(state.searchQuery)}".</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">${cust ? escapeHtml(cust.name) : "Customer Profile"}</h2>
            <div class="card-sub">${cust ? `${escapeHtml(cust.company)} · ${escapeHtml(cust.plan)} Plan` : "Select a customer"}</div>
          </div>
          ${cust ? `<span class="mono-code">supportmind-${escapeHtml(cust.customer_id)}</span>` : ""}
        </div>
        <div class="card-body">
          ${
            cust
              ? `
                <div class="inspector-section">
                  <div class="section-heading">Synthesized Hindsight Profile</div>
                  <div class="surface-card">
                    <div class="reflect-text md-prose">${renderFormattedText(state.reflectionSummary || "No consolidated reflection yet for this customer.")}</div>
                  </div>
                </div>
                <div class="inspector-section">
                  <div class="section-heading">Account Details</div>
                  <div class="surface-card">
                    <div class="fix-stat-sub"><strong>Preferred Tone:</strong> ${escapeHtml(cust.preferred_tone || "concise")}</div>
                    <div class="fix-stat-sub"><strong>Channel:</strong> ${escapeHtml(cust.preferred_channel || "chat")}</div>
                    <div class="fix-stat-sub"><strong>Memories Retained:</strong> ${state.retainedMemories.length}</div>
                  </div>
                </div>
                <div class="toolbar-group">
                  <button type="button" class="btn-primary" id="custOpenInboxBtn">Open in Inbox</button>
                  <button type="button" class="btn-secondary" id="custOpenTicketsBtn">View Tickets</button>
                </div>
              `
              : `<div class="empty-state small">Select a customer card to inspect their memory bank.</div>`
          }
        </div>
      </div>
    </div>
  `;

  els.customersContent.querySelector("#custDirSearchInput")?.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    if (els.customerSearch) els.customerSearch.value = e.target.value;
    renderCustomerList();
    renderCustomersView();
  });
  els.customersContent.querySelectorAll("[data-dir-cust]").forEach((card) => {
    card.addEventListener("click", () => selectCustomer(card.dataset.dirCust));
  });
  els.customersContent.querySelector("#custOpenInboxBtn")?.addEventListener("click", () => setActiveView("inbox"));
  els.customersContent.querySelector("#custOpenTicketsBtn")?.addEventListener("click", () => setActiveView("tickets"));
}

function renderKnowledgeBaseView() {
  const stats = state.fixStats || [];
  const q = state.kbSearch.trim().toLowerCase();
  const srcFilter = state.kbSourceFilter;

  const filtered = stats.filter((s) => {
    if (srcFilter !== "all" && s.source !== srcFilter) return false;
    if (!q) return true;
    return `${s.fix_name} ${s.integration} ${s.issue_category}`.toLowerCase().includes(q);
  });

  const globalCount = stats.filter((s) => s.source === "global").length;
  const personalCount = stats.filter((s) => s.source === "personal").length;

  els.knowledgeBaseContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Knowledge Base &amp; Verified Solutions</h1>
        <p class="page-sub">Proven troubleshooting fixes ranked by empirical success rate across global anonymized and customer banks.</p>
      </div>
      <span class="pill success">PII-Redacted Global Bank</span>
    </div>

    <div class="kpi-grid" style="grid-template-columns:repeat(3,minmax(0,1fr));">
      <div class="kpi-card">
        <div class="kpi-label">Global Solutions</div>
        <div class="kpi-value">${globalCount}</div>
        <div class="kpi-meta">Shared from resolved tickets (zero PII)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Customer-Specific Fixes</div>
        <div class="kpi-value">${personalCount}</div>
        <div class="kpi-meta">Tracked for ${escapeHtml(activeCustomer()?.name || "active customer")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Failed-Fix Guard</div>
        <div class="kpi-value">${stats.filter((s) => s.failed_count > 0).length}</div>
        <div class="kpi-meta">Fixes with recorded failures automatically avoided</div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="toolbar" style="width:100%;">
          <div class="toolbar-group" style="flex:1;">
            <div class="search-box" style="min-width:240px;flex:1;max-width:380px;">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
              <input type="search" id="kbSearchInput" value="${escapeHtml(state.kbSearch)}" placeholder="Search solutions, integrations, or categories…" />
            </div>
            <select id="kbSourceSelect" class="filter-select" aria-label="Filter by source">
              <option value="all" ${srcFilter === "all" ? "selected" : ""}>All Sources (${stats.length})</option>
              <option value="global" ${srcFilter === "global" ? "selected" : ""}>Global Anonymized (${globalCount})</option>
              <option value="personal" ${srcFilter === "personal" ? "selected" : ""}>Customer Bank (${personalCount})</option>
            </select>
          </div>
          <span class="card-sub">${filtered.length} solution${filtered.length === 1 ? "" : "s"}</span>
        </div>
      </div>
      <div class="table-wrap">
        ${
          filtered.length
            ? `<table class="data-table">
                <thead>
                  <tr>
                    <th>Solution / Fix</th>
                    <th>Integration</th>
                    <th>Category</th>
                    <th>Source</th>
                    <th>Worked / Failed</th>
                    <th>Success Rate</th>
                  </tr>
                </thead>
                <tbody>
                  ${filtered
                    .map((s) => {
                      const pct = Math.round((s.success_rate || 0) * 100);
                      const badgeCls = pct >= 70 ? "success" : pct >= 40 ? "warning" : "danger";
                      return `
                        <tr>
                          <td><strong>${escapeHtml(s.fix_name)}</strong></td>
                          <td><span class="pill accent">${escapeHtml(s.integration || "General")}</span></td>
                          <td>${escapeHtml(s.issue_category || "general")}</td>
                          <td><span class="pill ${s.source === "global" ? "success" : ""}">${escapeHtml(s.source)}</span></td>
                          <td>${s.worked_count} worked / ${s.failed_count} failed</td>
                          <td><span class="pill ${badgeCls}">${pct}%</span></td>
                        </tr>
                      `;
                    })
                    .join("")}
                </tbody>
              </table>`
            : `<div class="empty-state">No solutions match the current filter.</div>`
        }
      </div>
    </div>
  `;

  els.knowledgeBaseContent.querySelector("#kbSearchInput")?.addEventListener("input", (e) => {
    state.kbSearch = e.target.value;
    renderKnowledgeBaseView();
  });
  els.knowledgeBaseContent.querySelector("#kbSourceSelect")?.addEventListener("change", (e) => {
    state.kbSourceFilter = e.target.value;
    renderKnowledgeBaseView();
  });
}

function renderInsightsView() {
  const cust = activeCustomer();
  const curve = state.learningCurve || [];

  els.insightsContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Insights &amp; Learning Analytics</h1>
        <p class="page-sub">${cust ? `Sentiment trajectory, fix effectiveness, and Memory OFF vs ON impact for <strong>${escapeHtml(cust.name)}</strong>.` : "Select a customer to view analytics."}</p>
      </div>
      <div class="toolbar-group">
        <button type="button" class="btn-secondary" id="insLearningBtn">Open Progression Modal</button>
        <button type="button" class="btn-primary" id="insCompareBtn">Run Side-by-Side Compare</button>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Frustration Trend (1–5)</h2>
          <span class="card-sub">Chronological sentiment across retained tickets</span>
        </div>
        <div class="card-body">
          ${renderSentimentChartSvg(state.sentimentTimeline, 160)}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Fix Effectiveness Ranking</h2>
          <span class="card-sub">Success rates from personal + global outcomes</span>
        </div>
        <div class="card-body">
          ${renderFixEffectivenessBars(state.fixStats, 6)}
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Learning Progression (#1 → #5 → #20)</h2>
          <div class="card-sub">How SupportMind evolves with accumulated Hindsight memory</div>
        </div>
      </div>
      <div class="card-body">
        ${
          curve.length
            ? `<div class="curve-grid">
                ${curve
                  .map(
                    (step) => `
                      <div class="curve-card">
                        <div class="section-heading-row" style="margin-bottom:8px;">
                          <strong>${escapeHtml(step.stage)}</strong>
                          <span class="pill success">${escapeHtml(step.quality_score)}</span>
                        </div>
                        <div class="section-heading">Customer Prompt</div>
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
              </div>`
            : `<div class="empty-state small">No customer-specific learning curve for this account. Click "Open Progression Modal" to view Priya Sharma's benchmark progression.</div>`
        }
      </div>
    </div>
  `;

  els.insightsContent.querySelector("#insLearningBtn")?.addEventListener("click", openLearningCurveModal);
  els.insightsContent.querySelector("#insCompareBtn")?.addEventListener("click", openCompareModal);

  const rcaContainer = document.createElement("div");
  rcaContainer.className = "card";
  rcaContainer.innerHTML = `
    <div class="card-header">
      <div>
        <h2 class="card-title">Root-Cause Hypotheses</h2>
        <div class="card-sub">Deterministic recurring-ticket clusters (marked as hypotheses, not confirmed)</div>
      </div>
    </div>
    <div class="card-body" id="rcaCardBody"><div class="empty-state small">Loading hypotheses…</div></div>
  `;
  els.insightsContent.appendChild(rcaContainer);
  if (state.sessionId) {
    apiFetch(`/api/intelligence/root-causes?session_id=${encodeURIComponent(state.sessionId)}`)
      .then((res) => {
        const body = document.getElementById("rcaCardBody");
        if (!body) return;
        const clusters = res.root_causes || [];
        body.innerHTML = clusters.length
          ? clusters
              .map(
                (c) => `<div class="fix-stat-row">
                  <div class="fix-stat-head">
                    <span>${escapeHtml(c.integration)} · ${escapeHtml(c.error_code || c.issue_category)}</span>
                    <span class="pill ${c.failed_count > 0 ? "danger" : "accent"}">${c.ticket_count} ticket(s)</span>
                  </div>
                  <div class="fix-stat-sub">${escapeHtml(c.hypothesis)}</div>
                </div>`
              )
              .join("")
          : `<div class="empty-state small">No recurring ticket clusters for this customer yet.</div>`;
      })
      .catch(() => {
        const body = document.getElementById("rcaCardBody");
        if (body) body.innerHTML = `<div class="empty-state small">Unable to load root-cause hypotheses.</div>`;
      });
  }
}

function renderAIMemoryView() {
  const cust = activeCustomer();
  const bankId = cust ? `supportmind-${cust.customer_id}` : "supportmind-…";
  const recalled = state.recalledMemories || [];
  const retained = state.retainedMemories || [];

  els.aiMemoryContent.innerHTML = `
    <div class="page-header">
      <div>
        <h1>AI Memory Inspector</h1>
        <p class="page-sub">Live Hindsight bank inspection, synthesized reflection, and cross-session persistence verification.</p>
      </div>
      <div class="toolbar-group">
        <span class="mono-code">${escapeHtml(bankId)}</span>
        <button type="button" class="btn-secondary" id="memResetBtn">Reset Chat (Keep Memory)</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Hindsight Reflect Profile</h2>
          <div class="card-sub">Synthesized technical stack, preferences, and recurring triggers</div>
        </div>
        <span class="pill ${state.memoryEnabled ? "success" : "warning"}">${state.memoryEnabled ? "Memory ON" : "Memory OFF"}</span>
      </div>
      <div class="card-body">
        <div class="reflect-text md-prose">${renderFormattedText(state.reflectionSummary || "No consolidated Hindsight reflection yet for this customer.")}</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Recalled for Latest Turn (${recalled.length})</h2>
          <span class="card-sub">Highlighted phrases matched in agent reply</span>
        </div>
        <div class="card-body">
          <div class="memory-list">
            ${
              recalled.length
                ? recalled.map((m) => renderMemoryCardHtml(m, { highlight: true })).join("")
                : `<div class="empty-state small">${state.memoryEnabled ? "No memories recalled yet for this session." : "Memory is OFF — recall bypassed."}</div>`
            }
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Persisted Bank History (${retained.length})</h2>
          <span class="card-sub">Stored in ${escapeHtml(bankId)}</span>
        </div>
        <div class="card-body">
          <div class="memory-list">
            ${
              retained.length
                ? [...retained].reverse().map((m) => renderMemoryCardHtml(m, { highlight: false })).join("")
                : `<div class="empty-state small">No memories persisted in this customer bank yet.</div>`
            }
          </div>
        </div>
      </div>
    </div>
  `;

  els.aiMemoryContent.querySelector("#memResetBtn")?.addEventListener("click", async () => {
    await resetSession();
    renderAIMemoryView();
  });
}

/* ============================================================================
 * Chat Streaming & Actions
 * ========================================================================== */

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
          state.latestTurnGuards = payload;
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
          state.latestTurnGuards = payload;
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
  els.runCompareBtn.disabled = true;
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
  } finally {
    els.runCompareBtn.disabled = false;
  }
}

async function openHandoffModal() {
  if (!state.sessionId) {
    showToast("Session is still initializing — please wait a moment.");
    return;
  }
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
        <div><strong>${escapeHtml(b.customer_name)}</strong> <span class="card-sub">· ${escapeHtml(b.company)} · ${escapeHtml(b.plan)}</span></div>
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
      <ul class="handoff-list">
        ${(b.timeline || []).map((t) => `<li>${escapeHtml(t)}</li>`).join("")}
      </ul>
    `;
  } catch (err) {
    els.handoffBody.innerHTML = `<div class="empty-state">Error: ${escapeHtml(err.message)}</div>`;
  }
}

async function openLearningCurveModal() {
  els.curveModal.classList.remove("hidden");
  els.curveBody.innerHTML = `<div class="empty-state">Loading progression…</div>`;
  try {
    const curve = state.learningCurve?.length
      ? state.learningCurve
      : (await apiFetch("/api/customers/priya_sharma/learning-curve")).learning_curve || [];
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
  } catch (err) {
    els.curveBody.innerHTML = `<div class="empty-state">Error loading progression: ${escapeHtml(err.message)}</div>`;
  }
}

async function resetSession() {
  if (!state.sessionId) return;
  try {
    const data = await apiFetch(`/api/sessions/${state.sessionId}/reset`, { method: "POST" });
    state.recalledMemories = data.recalled_memories || [];
    state.latestTurnGuards = null;
    state.messages = [
      {
        role: "agent",
        content: data.proactive_greeting,
        meta: { model_used: "Proactive Recall", memory_enabled: state.memoryEnabled },
      },
    ];
    renderMessages();
    renderRecalledMemories();
    renderReflectAndGuards(null);
  } catch (err) {
    showToast(`Reset failed: ${err.message}`);
  }
}

async function runDemoStory() {
  els.runDemoBtn.disabled = true;
  els.demoBanner.classList.remove("hidden");
  setActiveView("inbox");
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
  if (state.activeView === "ai-memory") renderAIMemoryView();
}

// Event Listeners
els.primaryNav.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => setActiveView(btn.dataset.view));
});
window.addEventListener("hashchange", () => {
  const hashView = window.location.hash.replace(/^#/, "");
  if (VIEW_META[hashView]) setActiveView(hashView, false);
});

els.sidebarToggleBtn.addEventListener("click", () => setSidebarOpen(!state.sidebarOpen));
els.closeSidebarBtn.addEventListener("click", () => setSidebarOpen(!state.sidebarOpen));
if (els.mobileQueueBtn) {
  els.mobileQueueBtn.addEventListener("click", () => setMobileQueueOpen(!state.mobileQueueOpen));
}
if (els.drawerBackdrop) {
  els.drawerBackdrop.addEventListener("click", () => {
    if (isPhoneViewport() && state.sidebarOpen) setSidebarOpen(false);
    if (state.mobileQueueOpen) setMobileQueueOpen(false);
    if (window.innerWidth <= 1200 && state.drawerOpen) setDrawerOpen(false);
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
  if (isPhoneViewport() && state.sidebarOpen) {
    setSidebarOpen(false);
    return;
  }
  if (!isPhoneViewport() && state.mobileQueueOpen) {
    setMobileQueueOpen(false);
    return;
  }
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
  els.messageInput.style.height = `${Math.min(els.messageInput.scrollHeight, 140)}px`;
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
    ["compareModal", "handoffModal", "curveModal", "createTicketModal", "ticketDetailModal"].forEach((id) =>
      document.getElementById(id)?.classList.add("hidden")
    );
    if (state.drawerOpen) setDrawerOpen(false);
    if (state.mobileQueueOpen) setMobileQueueOpen(false);
  }
});

document.getElementById("createTicketForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.sessionId) {
    showToast("Select a customer session first.");
    return;
  }
  const btn = document.getElementById("submitCreateTicketBtn");
  btn.disabled = true;
  try {
    const body = {
      session_id: state.sessionId,
      subject: document.getElementById("newTicketSubject").value.trim(),
      description: document.getElementById("newTicketDescription").value.trim(),
    };
    const pri = document.getElementById("newTicketPriority").value;
    const integ = document.getElementById("newTicketIntegration").value;
    const errCode = document.getElementById("newTicketErrorCode").value.trim();
    if (pri) body.priority = pri;
    if (integ) body.integration = integ;
    if (errCode) body.error_code = errCode;

    await apiFetch("/api/tickets", {
      method: "POST",
      body: JSON.stringify(body),
    });
    e.target.reset();
    document.getElementById("createTicketModal").classList.add("hidden");
    await loadCustomerTickets(state.activeCustomerId, state.sessionId, state.selectionToken);
    renderTicketsView();
  } catch (err) {
    showToast(`Create ticket failed: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
});

// Boot
(async function init() {
  const initialHash = window.location.hash.replace(/^#/, "");
  const initialView = VIEW_META[initialHash] ? initialHash : "overview";
  setSidebarOpen(!isPhoneViewport());
  setActiveView(initialView, false);

  const hideSplash = () => {
    if (els.bootSplash) els.bootSplash.classList.add("done");
  };
  const splashTimer = setTimeout(hideSplash, 2000);

  try {
    if (els.bootStatusText) els.bootStatusText.textContent = "Connecting to Hindsight & Groq…";
    await Promise.allSettled([loadHealth(), loadCustomers()]);
  } finally {
    clearTimeout(splashTimer);
    hideSplash();
  }
})();
