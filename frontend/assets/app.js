const state = {
  apiBase: savedApiBase(),
  selectedTopicId: localStorage.getItem("ara_topic_id") || "",
  selectedTopicName: "",
};

function savedApiBase() {
  const saved = localStorage.getItem("ara_api_base");
  if (!saved || saved === "http://127.0.0.1:8000" || saved === "http://localhost:8000") {
    return defaultApiBase();
  }
  return saved;
}

function defaultApiBase() {
  if (window.location.protocol === "http:" || window.location.protocol === "https:") {
    return window.location.origin;
  }
  return "http://127.0.0.1:8005";
}

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

document.addEventListener("DOMContentLoaded", () => {
  hydrateSharedControls();
  initGalaxy();
  initAnimations();
  initPage();
  if (window.lucide) {
    window.lucide.createIcons();
  }
});

function hydrateSharedControls() {
  const apiInput = $("#api-base");
  if (apiInput) {
    apiInput.value = state.apiBase;
    apiInput.addEventListener("change", () => {
      state.apiBase = apiInput.value.replace(/\/$/, "");
      localStorage.setItem("ara_api_base", state.apiBase);
      checkApi();
    });
  }

  const storedTheme = localStorage.getItem("ara_theme") || "dark";
  document.documentElement.dataset.theme = storedTheme;
  const themeButton = $("#theme-toggle");
  if (themeButton) {
    themeButton.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("ara_theme", next);
      themeButton.innerHTML = `<i data-lucide="${next === "light" ? "sun" : "moon"}"></i>`;
      if (window.lucide) window.lucide.createIcons();
    });
  }
  checkApi();
}

async function checkApi() {
  const status = $("#api-status");
  if (!status) return;
  try {
    await api("/health", { prefix: "" });
    status.innerHTML = `<i data-lucide="wifi"></i>API online`;
  } catch {
    status.innerHTML = `<i data-lucide="wifi-off"></i>API offline`;
  }
  if (window.lucide) window.lucide.createIcons();
}

function initPage() {
  const page = document.body.dataset.page;
  if (page === "research") initResearchPage();
  if (page === "topics") initTopicsPage();
  if (page === "insights") initInsightsPage();
  if (page === "chat") initChatPage();
  if (page === "evidence") initEvidencePage();
}

function initAnimations() {
  const motionApi = window.Motion || window.motion;
  if (!motionApi?.animate) return;
  $$(".motion-item").forEach((item, index) => {
    motionApi.animate(
      item,
      { opacity: [0, 1], transform: ["translateY(18px)", "translateY(0)"] },
      { duration: 0.65, delay: index * 0.08, easing: "ease-out" }
    );
  });
}

async function initResearchPage() {
  const form = $("#research-form");
  const detailSelect = $("#detail-level");
  const exportButton = $("#pdf-export");
  updateDetailLevelHelp(detailSelect?.value || "beginner");
  detailSelect?.addEventListener("change", () => updateDetailLevelHelp(detailSelect.value));
  exportButton?.addEventListener("click", exportResearchPdf);
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const topic = $("#topic-input").value.trim();
    const maxPapers = Number($("#max-papers").value || 15);
    const detailLevel = $("#detail-level")?.value || "beginner";
    const resultPanel = $("#research-result");
    const content = $("#report-content");
    resultPanel.hidden = false;
    if (exportButton) exportButton.hidden = true;
    content.innerHTML = loading("Searching papers, extracting text, building FAISS evidence, and synthesizing the report.");

    try {
      const report = await api("/api/research", {
        method: "POST",
        body: { topic, max_papers: maxPapers, detail_level: detailLevel },
      });
      const normalizedReport = normalizeReportPayload(report);
      state.selectedTopicId = String(normalizedReport.topic_id);
      state.selectedTopicName = normalizedReport.topic;
      localStorage.setItem("ara_topic_id", state.selectedTopicId);
      content.innerHTML = renderReport(normalizedReport);
      if (exportButton) exportButton.hidden = false;
      if (window.lucide) window.lucide.createIcons();
    } catch (error) {
      content.innerHTML = errorBlock(error);
    }
  });
}

function exportResearchPdf() {
  const resultPanel = $("#research-result");
  if (!resultPanel || resultPanel.hidden) return;
  const details = [...resultPanel.querySelectorAll("details:not(.diagnostics-panel)")];
  const previouslyClosed = details.filter((item) => !item.open);
  details.forEach((item) => {
    item.open = true;
  });
  document.body.classList.add("printing-report");
  window.setTimeout(() => {
    window.print();
    window.setTimeout(() => {
      previouslyClosed.forEach((item) => {
        item.open = false;
      });
      document.body.classList.remove("printing-report");
    }, 250);
  }, 80);
}

function updateDetailLevelHelp(level) {
  const help = $("#detail-level-help");
  if (!help) return;
  const descriptions = {
    beginner: "Simple language, clear definitions, everyday examples, minimal formulas.",
    intermediate: "Mechanisms, tradeoffs, practical examples, and light formulas when useful.",
    advanced: "Research-level detail with notation, limitations, metrics, gaps, and technical comparisons.",
  };
  help.textContent = descriptions[level] || descriptions.beginner;
}

async function initTopicsPage() {
  $("#refresh-topics")?.addEventListener("click", loadTopicsPage);
  await loadTopicsPage();
}

async function loadTopicsPage() {
  const list = $("#topics-list");
  const papers = $("#papers-list");
  list.innerHTML = loading("Loading topics");
  try {
    const topics = toArray(await api("/api/topics")).map(normalizeTopic);
    if (!topics.length) {
      list.innerHTML = empty("No research topics yet.");
      return;
    }
    list.innerHTML = topics.map(renderTopicCard).join("");
    $$(".topic-card").forEach((card) => {
      card.addEventListener("click", () => selectTopic(card.dataset.topicId, card.dataset.topicName));
    });
    const initial = state.selectedTopicId || String(topics[0].id);
    await selectTopic(initial, topics.find((topic) => String(topic.id) === initial)?.topic || "");
  } catch (error) {
    list.innerHTML = errorBlock(error);
    papers.innerHTML = empty("Papers could not be loaded.");
  }
}

async function selectTopic(topicId, topicName) {
  state.selectedTopicId = String(topicId);
  state.selectedTopicName = topicName;
  localStorage.setItem("ara_topic_id", state.selectedTopicId);
  $$(".topic-card").forEach((card) => card.classList.toggle("active", card.dataset.topicId === state.selectedTopicId));
  const papers = $("#papers-list");
  if (!papers) return;
  papers.innerHTML = loading("Loading papers");
  try {
    const data = toArray(await api(`/api/topics/${topicId}/papers`)).map(normalizePaper);
    papers.innerHTML = data.map(renderPaperCard).join("");
  } catch (error) {
    papers.innerHTML = errorBlock(error);
  }
}

async function initChatPage() {
  const select = $("#chat-topic-select");
  await loadTopicOptions(select);
  if (state.selectedTopicId) {
    select.value = state.selectedTopicId;
    await loadConversation(state.selectedTopicId);
    await loadMemory(state.selectedTopicId);
  }
  select?.addEventListener("change", async () => {
    state.selectedTopicId = select.value;
    localStorage.setItem("ara_topic_id", state.selectedTopicId);
    await loadConversation(select.value);
    await loadMemory(select.value);
  });
  $("#chat-form")?.addEventListener("submit", sendChatMessage);
}

async function sendChatMessage(event) {
  event.preventDefault();
  const topicId = $("#chat-topic-select").value;
  const input = $("#chat-message");
  const message = input.value.trim();
  if (!topicId || !message) return;
  input.value = "";
  appendChatBubble("user", message);
  appendChatBubble("assistant", loading("Crafting evidence-based response"), true);
  try {
    const response = await api(`/api/topics/${topicId}/chat`, {
      method: "POST",
      body: { message, limit: 5 },
    });
    await loadConversation(topicId);
    await loadMemory(topicId);
    renderEvidenceHint(toArray(response.evidence).map(normalizeSearchResult));
  } catch (error) {
    await loadConversation(topicId);
    appendChatBubble("assistant", errorBlock(error), true);
  }
}

async function loadConversation(topicId) {
  const box = $("#chat-messages");
  if (!topicId) {
    box.innerHTML = empty("Select a topic to load conversation.");
    return;
  }
  box.innerHTML = loading("Loading conversation");
  try {
    const messages = toArray(await api(`/api/topics/${topicId}/conversation`)).map(normalizeConversationMessage);
    if (!messages.length) {
      box.innerHTML = empty("No conversation yet. Ask your first research question.");
      return;
    }
    box.innerHTML = messages.map(renderChatMessage).join("");
    box.scrollTop = box.scrollHeight;
  } catch (error) {
    box.innerHTML = errorBlock(error);
  }
}

async function loadMemory(topicId) {
  const box = $("#memory-box");
  if (!topicId) {
    box.innerHTML = empty("Topic memory appears here.");
    return;
  }
  box.innerHTML = loading("Loading memory");
  try {
    const memory = toPlainObject(await api(`/api/topics/${topicId}/memory`));
    box.innerHTML = memory.summary ? renderRichText(memory.summary) : empty("No chat memory yet. The research summary will appear after the first report is saved.");
  } catch (error) {
    box.innerHTML = errorBlock(error);
  }
}

async function initEvidencePage() {
  const select = $("#evidence-topic-select");
  await loadTopicOptions(select);
  if (state.selectedTopicId) {
    select.value = state.selectedTopicId;
    await loadEvidenceOverview(state.selectedTopicId);
  }
  select?.addEventListener("change", async () => {
    state.selectedTopicId = select.value;
    localStorage.setItem("ara_topic_id", state.selectedTopicId);
    await loadEvidenceOverview(state.selectedTopicId);
  });
  $("#evidence-search-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const topicId = $("#evidence-topic-select").value;
    const query = $("#evidence-query").value.trim();
    const results = $("#evidence-results");
    if (!topicId || !query) return;
    results.classList.remove("empty-state");
    results.innerHTML = loading("Searching topic vector index");
    try {
      const data = toArray(await api(`/api/topics/${topicId}/search`, {
        method: "POST",
        body: { query, limit: 8 },
      })).map(normalizeSearchResult);
      results.innerHTML = data.length ? data.map(renderSearchResult).join("") : empty("No matching evidence found. The topic papers are still listed when the query box is empty.");
    } catch (error) {
      results.innerHTML = errorBlock(error);
    }
  });
}

async function loadEvidenceOverview(topicId) {
  const results = $("#evidence-results");
  if (!results || !topicId) return;
  results.innerHTML = loading("Loading saved papers and citations");
  try {
    const papers = toArray(await api(`/api/topics/${topicId}/papers`)).map(normalizePaper);
    results.classList.toggle("empty-state", !papers.length);
    results.innerHTML = papers.length
      ? `
        <div class="evidence-summary">
          <span class="tag">${papers.length} saved papers</span>
          <span class="tag">${papers.filter((paper) => paper.url).length} source links</span>
          <span class="tag">${papers.filter((paper) => paper.citation_count).length} citation signals</span>
        </div>
        ${papers.map(renderEvidencePaper).join("")}
      `
      : empty("No papers saved for this topic yet.");
  } catch (error) {
    results.innerHTML = errorBlock(error);
  }
}

async function initInsightsPage() {
  const select = $("#insights-topic-select");
  await loadTopicOptions(select);
  if (state.selectedTopicId) {
    select.value = state.selectedTopicId;
    await loadTopicInsights(state.selectedTopicId);
  }
  select?.addEventListener("change", async () => {
    state.selectedTopicId = select.value;
    localStorage.setItem("ara_topic_id", state.selectedTopicId);
    await loadTopicInsights(state.selectedTopicId);
  });
  $("#refresh-insights")?.addEventListener("click", async () => {
    const topicId = $("#insights-topic-select")?.value || state.selectedTopicId;
    if (topicId) await loadTopicInsights(topicId);
  });
}

async function loadTopicInsights(topicId) {
  const content = $("#insights-content");
  if (!content) return;
  if (!topicId) {
    content.classList.add("empty-state");
    content.innerHTML = "Select a topic to view chart intelligence.";
    return;
  }
  content.classList.remove("empty-state");
  content.innerHTML = loading("Loading saved report charts");
  try {
    const report = normalizeReportPayload(await api(`/api/topics/${topicId}/report`));
    state.selectedTopicId = String(report.topic_id || topicId);
    state.selectedTopicName = report.topic;
    localStorage.setItem("ara_topic_id", state.selectedTopicId);
    content.innerHTML = renderTopicInsights(report);
    if (window.lucide) window.lucide.createIcons();
  } catch (error) {
    content.innerHTML = errorBlock(error);
  }
}

function renderTopicInsights(report) {
  const graphStats = report.graph_stats || [];
  const realTimeSignals = report.real_time_signals || [];
  const chartCount = graphStats.filter((chart) => chart.kind !== "network").length;
  return `
    <section class="notebook-report topic-insights-report">
      <div class="notebook-hero">
        <span class="notebook-kicker">Saved Topic</span>
        <h3>${escapeHtml(report.topic)}</h3>
        <div class="rich-text notebook-summary">${renderRichText(shortText(report.summary || "No summary saved for this topic yet.", 760))}</div>
        <div class="notebook-stats">
          <span>${chartCount}<small>chart groups</small></span>
          <span>${(report.papers || []).length}<small>papers</small></span>
          <span>${countFullTextPapers(report.papers || [])}<small>full-text sources</small></span>
          <span>${realTimeSignals.length}<small>live signals</small></span>
        </div>
      </div>
      ${graphStats.length ? renderCharts(graphStats) : empty("No chart intelligence was saved for this topic. Generate the report again to create topic charts.")}
    </section>
  `;
}

async function loadTopicOptions(select) {
  if (!select) return;
  select.innerHTML = `<option value="">Loading topics...</option>`;
  try {
    const topics = toArray(await api("/api/topics")).map(normalizeTopic);
    if (!topics.length) {
      select.innerHTML = `<option value="">No topics found</option>`;
      state.selectedTopicId = "";
      localStorage.removeItem("ara_topic_id");
      return;
    }
    select.innerHTML = topics
      .map((topic) => `<option value="${topic.id}">${escapeHtml(topic.topic)}</option>`)
      .join("");
    if (!topics.some((topic) => String(topic.id) === state.selectedTopicId)) {
      state.selectedTopicId = String(topics[0].id);
      localStorage.setItem("ara_topic_id", state.selectedTopicId);
    }
    select.value = state.selectedTopicId;
  } catch {
    select.innerHTML = `<option value="">API unavailable</option>`;
  }
}

async function api(path, options = {}) {
  const prefix = options.prefix ?? "";
  const response = await fetch(`${state.apiBase}${prefix}${path}`, {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json" },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      detail = stringifyErrorDetail(data.detail || data.message || data.error || detail);
      if (data.error_type) detail = `${detail} (${stringifyErrorDetail(data.error_type)})`;
      if (data.errors) detail = `${detail}: ${stringifyErrorDetail(data.errors)}`;
    } catch {
      detail = response.statusText;
    }
    throw new Error(detail);
  }
  const text = await response.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function renderReport(rawReport) {
  const report = normalizeReportPayload(rawReport);
  const papers = report.papers;
  const graphStats = report.graph_stats;
  const realTimeSignals = report.real_time_signals;
  const findings = uniqueCleanItems([
    ...(report.key_insights || []),
    ...(report.basic_information || []),
    ...(report.impacts || []),
  ]).slice(0, 5);
  const whyItMatters = uniqueCleanItems([
    report.conclusion,
    ...(report.impacts || []),
    ...(report.solutions || []),
    report.summary,
  ]).slice(0, 3);
  const dynamicSections = normalizeReportSections(report, findings, whyItMatters);
  return `
    <section class="notebook-report">
      <div class="notebook-hero">
        <span class="notebook-kicker">AI Research Notebook</span>
        <h3>${escapeHtml(report.topic)}</h3>
        <div class="rich-text notebook-summary">${renderRichText(shortText(report.summary || "No summary generated yet.", 820))}</div>
        <div class="notebook-stats">
          <span>${papers.length}<small>papers</small></span>
          <span>${escapeHtml(report.detail_level || "beginner")}<small>level</small></span>
          <span>${escapeHtml(synthesisLabel(report.synthesis_source))}<small>synthesis</small></span>
        </div>
      </div>

      ${renderCaseStudyGraph(report)}

      <div class="notebook-layout">
        <div class="notebook-main">
          ${renderProfessionalReport(dynamicSections)}
          ${renderCaseStudyNotebook(report.case_studies, papers)}
          ${renderCitationLibrary(papers, report.recommended_sources, report.source_notes)}
        </div>

        <aside class="notebook-side">
          ${renderSourceQualityPanel(papers, realTimeSignals)}
          ${renderComparisonPanel(report)}
        </aside>
      </div>
      ${renderDiagnostics(report)}
    </section>
  `;
}

function normalizeReportPayload(rawReport = {}) {
  const report = toPlainObject(rawReport);
  const normalized = {
    ...report,
    topic_id: report.topic_id ?? "",
    topic: asText(report.topic, "Untitled research topic"),
    summary: asText(report.summary, ""),
    detail_level: asText(report.detail_level, "beginner"),
    synthesis_source: asText(report.synthesis_source, "unknown"),
    conclusion: asText(report.conclusion, ""),
    papers: toArray(report.papers).map(normalizePaper),
    graph_stats: toArray(report.graph_stats).map(normalizeChart),
    real_time_signals: toArray(report.real_time_signals).map(normalizeSource),
    reasoning_trace: toArray(report.reasoning_trace).map(normalizeTraceItem),
    report_sections: toArray(report.report_sections).map(normalizeReportSection).filter((item) => item.title || item.body),
    source_notes: toArray(report.source_notes).map(normalizeSourceNote).filter((item) => item.title || item.contribution || item.insight),
    recommended_sources: toTextArray(report.recommended_sources),
    key_insights: toTextArray(report.key_insights),
    basic_information: toTextArray(report.basic_information),
    trends: toTextArray(report.trends),
    real_world_scenarios: toTextArray(report.real_world_scenarios),
    case_studies: toTextArray(report.case_studies),
    causes: toTextArray(report.causes),
    impacts: toTextArray(report.impacts),
    solutions: toTextArray(report.solutions),
  };
  return normalized;
}

function normalizePaper(raw = {}) {
  const paper = toPlainObject(raw);
  const metadata = parseJsonValue(paper.metadata, {});
  const inferredYear = inferSourceYear({
    ...paper,
    metadata,
    text: [paper.title, paper.abstract, paper.description, paper.summary, paper.full_text, paper.url, paper.pdf_url, JSON.stringify(metadata)].join(" "),
  });
  return {
    ...paper,
    title: asText(paper.title, "Untitled paper"),
    authors: toTextArray(paper.authors),
    abstract: asText(paper.abstract, ""),
    description: asText(paper.description, ""),
    year: paper.year || inferredYear,
    url: asText(paper.url, ""),
    pdf_url: asText(paper.pdf_url, ""),
    source: asText(paper.source, "source"),
    citation_count: paper.citation_count || "",
    metadata,
    full_text: asText(paper.full_text, ""),
    summary: asText(paper.summary, ""),
    insights: toTextArray(paper.insights),
  };
}

function normalizeReportSection(raw = {}) {
  const section = parseJsonValue(raw, {});
  if (typeof section === "string") {
    return { title: "Report Section", body: section };
  }
  return {
    title: asText(section.title || section.heading || section.name, ""),
    body: asText(section.body || section.content || section.text || section.summary, ""),
  };
}

function normalizeSourceNote(raw = {}) {
  const note = parseJsonValue(raw, {});
  if (typeof note === "string") {
    return { title: note, source: "", url: "", year: "", kind: "note", contribution: note, insight: "", limitation: "" };
  }
  return {
    ...note,
    title: asText(note.title, "Evidence source"),
    source: asText(note.source, ""),
    url: asText(note.url, ""),
    year: note.year || inferSourceYear(note),
    kind: asText(note.kind, "note"),
    contribution: asText(note.contribution, ""),
    insight: asText(note.insight, ""),
    limitation: asText(note.limitation, ""),
  };
}

function normalizeSource(raw = {}) {
  const source = parseJsonValue(raw, {});
  if (typeof source === "string") {
    return { title: source, source: "web", url: "", snippet: source };
  }
  return {
    ...source,
    title: asText(source.title, "Untitled source"),
    source: asText(source.source, "web"),
    url: asText(source.url || source.link, ""),
    snippet: asText(source.snippet || source.content || source.summary, ""),
    year: source.year || inferSourceYear(source),
  };
}

function normalizeTraceItem(raw = {}) {
  const item = parseJsonValue(raw, {});
  if (typeof item === "string") return { step: "trace", detail: item };
  return { step: asText(item.step, "trace"), detail: asText(item.detail || item.message, "") };
}

function normalizeChart(raw = {}) {
  const chart = parseJsonValue(raw, {});
  if (typeof chart === "string") return { title: chart, kind: "bar", description: "", items: [] };
  return {
    ...chart,
    title: asText(chart.title, "Chart"),
    kind: asText(chart.kind, "bar"),
    description: asText(chart.description, ""),
    items: toArray(chart.items).map(normalizeChartItem),
  };
}

function normalizeChartItem(raw = {}) {
  const item = parseJsonValue(raw, {});
  if (typeof item === "string") return { label: item, value: 1, detail: item, papers: [], sources: [] };
  return {
    ...item,
    label: asText(item.label || item.display_label || item.title, "Item"),
    display_label: asText(item.display_label || item.label || item.title, ""),
    value: Number(item.value ?? item.count ?? 0) || 0,
    detail: asText(item.detail || item.description || item.snippet, ""),
    papers: toArray(item.papers).map(normalizeSource),
    sources: toArray(item.sources).map(normalizeSource),
  };
}

function normalizeTopic(raw = {}) {
  const topic = toPlainObject(raw);
  return {
    ...topic,
    id: topic.id ?? topic.topic_id ?? "",
    topic: asText(topic.topic || topic.title || topic.name, "Untitled topic"),
    summary: asText(topic.summary || topic.report_summary, ""),
    created_at: asText(topic.created_at, ""),
  };
}

function normalizeConversationMessage(raw = {}) {
  const message = toPlainObject(raw);
  return {
    ...message,
    id: message.id ?? "",
    role: asText(message.role, "assistant"),
    content: asText(message.content || message.message || message.answer, ""),
    evidence: toArray(message.evidence).map(normalizeSearchResult),
    created_at: asText(message.created_at, ""),
  };
}

function normalizeSearchResult(raw = {}) {
  const item = toPlainObject(raw);
  return {
    ...item,
    paper_id: item.paper_id ?? item.id ?? "",
    title: asText(item.title, "Untitled evidence"),
    score: Number(item.score ?? 0) || 0,
    summary: asText(item.summary || item.snippet || item.content, ""),
    url: asText(item.url || item.link, ""),
  };
}

function parseJsonValue(value, fallback = null) {
  if (value == null) return fallback;
  if (typeof value !== "string") return value;
  const trimmed = value.trim();
  if (!trimmed) return fallback;
  if (!/^[\[{"]/.test(trimmed)) return value;
  try {
    return JSON.parse(trimmed);
  } catch {
    return value;
  }
}

function toPlainObject(value) {
  const parsed = parseJsonValue(value, {});
  return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
}

function toArray(value) {
  const parsed = parseJsonValue(value, []);
  if (Array.isArray(parsed)) return parsed;
  if (parsed == null || parsed === "") return [];
  if (typeof parsed === "object") return Object.values(parsed);
  return [parsed];
}

function toTextArray(value) {
  return toArray(value)
    .map((item) => asText(item, ""))
    .filter(Boolean);
}

function asText(value, fallback = "") {
  if (value == null) return fallback;
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.map((item) => asText(item, "")).filter(Boolean).join(", ");
  if (typeof value === "object") {
    return asText(value.text || value.summary || value.title || value.name || JSON.stringify(value), fallback);
  }
  return fallback;
}

function stringifyErrorDetail(value) {
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function normalizeReportSections(report, findings, whyItMatters) {
  const sections = Array.isArray(report.report_sections) ? report.report_sections : [];
  const seenTitles = new Set();
  const normalized = sections
    .map((section) => ({
      title: cleanResearchText(section.title || section.heading || "", 120),
      body: cleanResearchText(section.body || section.content || section.text || "", 1800),
    }))
    .filter((section) => {
      if (!section.title || !section.body) return false;
      if (looksLikePromptText(section.title) || looksLikePromptText(section.body)) return false;
      if (isBrokenMathSection(section)) return false;
      const key = section.title.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
      if (seenTitles.has(key)) return false;
      seenTitles.add(key);
      return true;
    });
  if (normalized.length) return normalized.slice(0, 7);
  return [
    {
      title: `${report.topic}: Evidence-Based Overview`,
      body: cleanResearchText(report.summary || "No summary generated yet.", 1200),
    },
    {
      title: "Key Findings From The Sources",
      body: uniqueCleanItems(findings).map((item) => cleanResearchText(item, 520)).join("\n"),
    },
    {
      title: "Why It Matters In Practice",
      body: uniqueCleanItems(whyItMatters).map((item) => cleanResearchText(item, 520)).join("\n"),
    },
  ].filter((section) => section.body);
}

function synthesisLabel(value) {
  if (value === "groq_json") return "Groq JSON";
  if (value === "fallback") return "Fallback";
  return value || "Unknown";
}

function renderProfessionalReport(sections) {
  return `
    <section class="notebook-section professional-report">
      <div class="notebook-section-head">
        <span>01</span>
        <h3>Professional Report</h3>
      </div>
      <div class="report-section-list">
        ${sections.map((section, index) => `
          <article class="report-section-card">
            <span>${String(index + 1).padStart(2, "0")}</span>
            <h4>${escapeHtml(section.title)}</h4>
            <div class="rich-text">${renderRichText(section.body)}</div>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderCaseStudyNotebook(caseStudies = [], papers = []) {
  const cases = uniqueCleanItems(caseStudies).slice(0, 5);
  if (!cases.length) return "";
  return `
    <section class="notebook-section case-study-notebook">
      <div class="notebook-section-head">
        <span>02</span>
        <h3>Case Studies</h3>
      </div>
      <div class="case-study-list">
        ${cases.map((item, index) => {
          const paper = papers[index % Math.max(1, papers.length)];
          return `
            <article class="case-study-card">
              <strong>Case ${index + 1}</strong>
              <p>${renderInlineMath(escapeHtml(shortText(item, 620)))}</p>
              ${paper ? `<small>Grounded in: ${escapeHtml(shortText(paper.title, 120))}</small>` : ""}
            </article>
          `;
        }).join("")}
      </div>
    </section>
  `;
}

function renderFindingCard(item, index, papers) {
  const paper = papers[index % Math.max(1, papers.length)];
  const evidenceTitle = paper?.title || "Evidence not linked";
  const evidenceText = paper ? cleanResearchText(paper.summary || paper.abstract || paper.description || "") : "";
  const metrics = extractMetrics(`${item} ${evidenceText}`);
  return `
    <article class="finding-card">
      <div class="finding-index">Finding ${index + 1}</div>
      <p>${renderInlineMath(escapeHtml(shortText(item, 620)))}</p>
      <div class="evidence-strip">
        <strong>Evidence</strong>
        <span>${escapeHtml(shortText(evidenceTitle, 110))}</span>
        ${metrics.length ? `<div class="metric-row">${metrics.map((metric) => `<b>${escapeHtml(metric)}</b>`).join("")}</div>` : ""}
      </div>
    </article>
  `;
}

function renderResearchTimeline(papers, graphStats = [], sourceNotes = []) {
  const publicationChart = graphStats.find((chart) => String(chart.title || "").toLowerCase().includes("publication"));
  const yearItems = (publicationChart?.items || []).filter((item) => !String(item.label || "").toLowerCase().includes("not"));
  const noteByTitle = new Map((sourceNotes || []).map((note) => [String(note.title || "").toLowerCase(), note]));
  let rows = timelineRowsFromNotes(sourceNotes);
  if (!rows.length) {
    rows = papers
      .filter((paper) => paper.year)
      .map((paper) => ({
        year: paper.year,
        contribution: sourceNoteForPaper(paper, noteByTitle)?.contribution || paperContribution(paper),
        insight: sourceNoteForPaper(paper, noteByTitle)?.insight || "",
        source: paper.title,
      }));
    for (const item of yearItems) {
      if (!rows.some((row) => String(row.year) === String(item.label))) {
        rows.push({
          year: item.label,
          contribution: cleanResearchText(item.detail || `${item.value} source items were found for this year.`),
          source: "Evidence metadata",
        });
      }
    }
  }
  rows.sort((a, b) => Number(a.year) - Number(b.year));
  return `
    <section class="notebook-section">
      <div class="notebook-section-head">
        <span>02</span>
        <h3>Research Timeline</h3>
      </div>
      <div class="timeline-table">
        <div class="timeline-row timeline-head"><strong>Year</strong><strong>What The Source Adds</strong></div>
        ${(rows.length ? rows : [{ year: "N/A", contribution: "The collected papers did not expose reliable publication years.", source: "" }])
          .slice(0, 8)
          .map((row) => `
            <div class="timeline-row">
              <strong>${escapeHtml(row.year)}</strong>
              <p>
                ${escapeHtml(shortText(row.contribution, 360))}
                ${row.insight ? `<em>${escapeHtml(shortText(row.insight, 260))}</em>` : ""}
                ${row.source ? `<small>${escapeHtml(shortText(row.source, 140))}</small>` : ""}
              </p>
            </div>
          `).join("")}
      </div>
    </section>
  `;
}

function timelineRowsFromNotes(sourceNotes = []) {
  const groups = new Map();
  for (const note of sourceNotes || []) {
    const year = note.year || inferYear(`${note.title || ""} ${note.contribution || ""} ${note.insight || ""} ${note.url || ""}`);
    if (!isReasonableYear(year)) continue;
    const key = String(year);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(note);
  }
  return [...groups.entries()].map(([year, notes]) => {
    const best = notes.find((note) => note.kind === "paper") || notes[0];
    const contribution = cleanResearchText(best?.contribution || best?.insight || "", 900);
    const insight = cleanResearchText(best?.insight || "", 500);
    const titles = notes.map((note) => note.title).filter(Boolean).slice(0, 2).join("; ");
    return {
      year,
      contribution: contribution || `${notes.length} evidence item${notes.length === 1 ? "" : "s"} from ${year} support this topic.`,
      insight: isWeakInsight(insight) ? "" : insight,
      source: titles || `${notes.length} evidence source${notes.length === 1 ? "" : "s"}`,
    };
  });
}

function renderSourceQualityPanel(papers, signals = []) {
  const rows = [
    ["Full PDF / full-text papers", countFullTextPapers(papers), "Best for grounded synthesis"],
    ["Peer-reviewed or academic sources", papers.filter(isAcademicPaper).length, "Higher trust when metadata is clean"],
    ["Web or secondary sources", Math.max(0, papers.length - papers.filter(isAcademicPaper).length), "Useful context; verify claims"],
    ["Live web signals", signals.length, "Current context, not primary evidence"],
  ];
  return `
    <section class="notebook-panel">
      <h3>Source Quality</h3>
      <div class="quality-list">
        ${rows.map(([label, value, note]) => `
          <div>
            <strong>${escapeHtml(value)}</strong>
            <span>${escapeHtml(label)}</span>
            <small>${escapeHtml(note)}</small>
          </div>
        `).join("")}
      </div>
    </section>
  `;
}

function renderComparisonPanel(report) {
  const items = uniqueCleanItems([...(report.solutions || []), ...(report.trends || []), ...(report.real_world_scenarios || [])]).slice(0, 4);
  if (!items.length) return "";
  return `
    <section class="notebook-panel">
      <h3>Research Notes</h3>
      <div class="note-list">
        ${items.map((item) => `<p>${renderInlineMath(escapeHtml(shortText(item, 280)))}</p>`).join("")}
      </div>
    </section>
  `;
}

function renderCitationLibrary(papers, recommendedSources = [], sourceNotes = []) {
  const noteByTitle = new Map((sourceNotes || []).map((note) => [String(note.title || "").toLowerCase(), note]));
  const paperCards = papers.slice(0, 8).map((paper) => renderCitationCard(paper, sourceNoteForPaper(paper, noteByTitle))).join("");
  const extraSources = (recommendedSources || []).slice(0, 4).map((source) => `
    <article class="citation-card">
      <h4>${escapeHtml(shortText(source, 140))}</h4>
      <p>Recommended follow-up source from the report synthesis.</p>
    </article>
  `).join("");
  return `
    <section class="notebook-section">
      <div class="notebook-section-head">
        <span>03</span>
        <h3>Citation Library</h3>
      </div>
      <div class="citation-grid">
        ${paperCards || extraSources || `<p>No citation sources were available.</p>`}
      </div>
    </section>
  `;
}

function renderCitationCard(paper, note = null) {
  const displayTitle = cleanDisplayTitle(paper.title, note, paper);
  const contribution = cleanResearchText(note?.contribution || paperContribution(paper), 520);
  const rawInsight = note?.insight || firstMeaningfulSentence([...(paper.insights || []), paper.summary, paper.abstract, paper.description].join(" "));
  const cleanedInsight = isWeakInsight(rawInsight) ? "" : cleanResearchText(rawInsight, 420);
  const insight = isNearDuplicateText(cleanedInsight, contribution) ? "" : cleanedInsight;
  const limitation = cleanResearchText(note?.limitation || "Use the linked source to verify exact claims, methods, and context before formal citation.", 260);
  const showLimit = note?.limitation && !isNearDuplicateText(limitation, contribution) && !isNearDuplicateText(limitation, insight);
  const fallbackContribution = "This source was collected for evidence, but the provider did not expose a clean contribution summary.";
  return `
    <article class="citation-card">
      <h4>${escapeHtml(shortText(displayTitle || "Untitled paper", 150))}</h4>
      <dl>
        <div><dt>Year</dt><dd>${escapeHtml(paper.year || "Not exposed")}</dd></div>
        <div><dt>Type</dt><dd>${escapeHtml(sourceType(paper))}</dd></div>
        <div><dt>Source</dt><dd>${escapeHtml(sourceHost(paper.url) || paper.source || "Unknown")}</dd></div>
      </dl>
      <p><strong>Contribution:</strong> ${escapeHtml(shortText(contribution || fallbackContribution, 520))}</p>
      ${insight ? `<p><strong>Useful insight:</strong> ${escapeHtml(shortText(insight, 420))}</p>` : ""}
      ${showLimit ? `<p><strong>Limit:</strong> ${escapeHtml(shortText(limitation, 260))}</p>` : ""}
      <p class="citation-text">${escapeHtml(formatCitation({ ...paper, title: displayTitle || paper.title }))}</p>
      ${paper.url ? `<a class="paper-link" href="${escapeAttr(paper.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
    </article>
  `;
}

function sourceNoteForPaper(paper, noteByTitle) {
  const title = String(paper.title || "").toLowerCase();
  if (noteByTitle.has(title)) return noteByTitle.get(title);
  return [...noteByTitle.entries()].find(([key]) => key && (key.includes(title.slice(0, 48)) || title.includes(key.slice(0, 48))))?.[1] || null;
}

function renderEvidenceIntelligence(report, graphStats = [], realTimeSignals = []) {
  const notes = Array.isArray(report.source_notes) ? report.source_notes : [];
  const paperNotes = notes.filter((note) => note.kind === "paper");
  const liveNotes = notes.filter((note) => note.kind !== "paper");
  const latest = [...notes].filter((note) => note.year).sort((a, b) => Number(b.year) - Number(a.year))[0];
  const cards = [
    evidenceInsightCard("Primary Source Insight", paperNotes[0], "What the strongest paper contributes to the report."),
    evidenceInsightCard("Recent Development", latest || liveNotes[0], "What newer evidence says about the topic."),
    evidenceDepthCard(report, paperNotes, liveNotes),
  ].filter(Boolean).join("");
  if (!cards && !realTimeSignals.length) return "";
  return `
    <section class="notebook-section evidence-intelligence">
      <div class="notebook-section-head">
        <span>04</span>
        <h3>Evidence Intelligence</h3>
      </div>
      <div class="evidence-intelligence-grid">
        ${cards}
      </div>
      ${realTimeSignals.length ? `<div class="live-signal-strip">${realTimeSignals.slice(0, 6).map((item) => `
        <a href="${escapeAttr(item.url || "#")}" target="_blank" rel="noreferrer">
          <strong>${escapeHtml(sourceHost(item.url) || item.source || "web")}</strong>
          <span>${escapeHtml(shortText(item.title || item.snippet || "Live source", 110))}</span>
        </a>
      `).join("")}</div>` : ""}
    </section>
  `;
}

function evidenceInsightCard(title, note, fallback) {
  if (!note) return "";
  const body = cleanResearchText(note.insight || note.contribution || fallback, 420);
  if (!body || isWeakInsight(body)) return "";
  return `
    <article class="evidence-feature-card">
      <h4>${escapeHtml(title)}</h4>
      <strong>${escapeHtml(shortText(note.title || note.source || "Evidence source", 80))}</strong>
      <p>${escapeHtml(body)}</p>
    </article>
  `;
}

function evidenceDepthCard(report, paperNotes, liveNotes) {
  const papers = Array.isArray(report.papers) ? report.papers : [];
  const deepCount = countFullTextPapers(papers);
  const body = paperNotes[0]?.contribution || liveNotes[0]?.contribution || "Evidence depth reflects how much of the report came from full paper text versus lighter live web signals.";
  return `
    <article class="evidence-feature-card">
      <h4>Synthesis Depth</h4>
      <strong>${escapeHtml(`${deepCount} full-text source${deepCount === 1 ? "" : "s"}`)}</strong>
      <p>${escapeHtml(shortText(body, 420))}</p>
    </article>
  `;
}

function renderDiagnostics(report) {
  return `
    <details class="diagnostics-panel">
      <summary>Advanced diagnostics</summary>
      <p>Groq-interpreted evidence notes and pipeline trace details for inspection.</p>
      ${renderGroqEvidenceReview(report.source_notes)}
      ${renderTrace(report.reasoning_trace)}
    </details>
  `;
}

function renderGroqEvidenceReview(sourceNotes = []) {
  const notes = (sourceNotes || [])
    .map(normalizeSourceNote)
    .map((note) => ({
      ...note,
      title: cleanDisplayTitle(note.title, note, note) || "Evidence source",
      contribution: cleanResearchText(note.contribution, 520),
      insight: cleanResearchText(note.insight, 420),
      limitation: cleanResearchText(note.limitation, 260),
    }))
    .filter((note) => note.contribution || note.insight);
  if (!notes.length) return "";
  return `
    <div class="report-block groq-evidence-review">
      <h3>Groq Evidence Review</h3>
      <p>These notes summarize what each evidence source contributes, instead of showing raw scraped PDF or webpage text.</p>
      <div class="groq-evidence-grid">
        ${notes.slice(0, 8).map((note) => `
          <article>
            <span>${escapeHtml(note.kind === "paper" ? "Paper evidence" : "Live/context evidence")}</span>
            <h4>${escapeHtml(shortText(note.title, 140))}</h4>
            ${note.year ? `<small>${escapeHtml(note.year)}</small>` : ""}
            ${note.contribution ? `<p><strong>Contribution:</strong> ${escapeHtml(shortText(note.contribution, 520))}</p>` : ""}
            ${note.insight && !isNearDuplicateText(note.insight, note.contribution) ? `<p><strong>Useful insight:</strong> ${escapeHtml(shortText(note.insight, 420))}</p>` : ""}
            ${note.limitation && !isNearDuplicateText(note.limitation, note.contribution) ? `<p><strong>Validation note:</strong> ${escapeHtml(shortText(note.limitation, 260))}</p>` : ""}
            ${note.url ? `<a class="paper-link" href="${escapeAttr(note.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
          </article>
        `).join("")}
      </div>
    </div>
  `;
}

function renderSection(title, items = []) {
  return `
    <div class="report-block">
      <h3>${escapeHtml(title)}</h3>
      ${listItems(items)}
    </div>
  `;
}

function renderCharts(charts = []) {
  const visibleCharts = charts.filter((chart) => chart.kind !== "network");
  if (!visibleCharts.length) return "";
  return `
    <div class="report-block">
      <h3>Graph Stats</h3>
      <div class="chart-grid">
        ${visibleCharts.map(renderChart).join("")}
      </div>
    </div>
  `;
}

function renderChart(chart) {
  const items = chart.items || [];
  if (!items.length) {
    return `<div class="chart-card"><h4>${escapeHtml(chart.title || "Chart")}</h4><p>No chart data available yet.</p></div>`;
  }
  const title = String(chart.title || "").toLowerCase();
  if (chart.kind === "network") {
    return renderNetworkChart(chart);
  }
  if (title.includes("source")) {
    return renderSourceMixChart(chart);
  }
  if (title.includes("publication")) {
    return renderPublicationYearChart(chart);
  }
  if (title.includes("coverage")) {
    return renderCoverageChart(chart);
  }
  return renderHorizontalBarChart(chart);
}

function renderChartShell(chart, visual, extraClass = "") {
  return `
    <div class="chart-card ${extraClass}">
      <h4>${escapeHtml(chart.title || "Chart")}</h4>
      ${chart.description ? `<p class="chart-summary">${escapeHtml(chart.description)}</p>` : ""}
      ${visual}
      ${renderChartExplanation(chart)}
    </div>
  `;
}

function renderSourceMixChart(chart) {
  const items = (chart.items || []).slice(0, 8);
  const max = Math.max(1, ...items.map((item) => Number(item.value) || 0));
  const width = 680;
  const rowHeight = 70;
  const height = Math.max(150, 46 + items.length * rowHeight);
  const barX = 158;
  const barWidth = 430;
  const rows = items.map((item, index) => {
    const y = 32 + index * rowHeight;
    const papers = Number(item.paper_count || 0);
    const live = Number(item.signal_count || 0);
    const total = Number(item.value || papers + live || 0);
    const paperWidth = Math.round((papers / max) * barWidth);
    const liveWidth = Math.round((live / max) * barWidth);
    const paperLabel = ""; // Removed to avoid overlap
    const liveLabel = ""; // Removed to avoid overlap
    return `
      <text class="axis-label" x="18" y="${y + 22}">${escapeHtml(labelFor(item, 20))}</text>
      <rect class="source-track" x="${barX}" y="${y}" width="${barWidth}" height="32" rx="6"></rect>
      ${papers ? `<rect class="bar-paper" x="${barX}" y="${y}" width="${Math.max(4, paperWidth)}" height="32" rx="6"></rect>` : ""}
      ${live ? `<rect class="bar-live" x="${barX + paperWidth}" y="${y}" width="${Math.max(4, liveWidth)}" height="32" rx="6"></rect>` : ""}
      <text class="bar-total" x="${barX + barWidth + 12}" y="${y + 21}">${total} items</text>
    `;
  }).join("");
  return renderChartShell(
    chart,
    `
      <svg class="insight-chart source-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeAttr(chart.title || "Source mix")}">
        <text class="chart-axis-title" x="18" y="14">Provider</text>
        <text class="chart-axis-title" x="${barX}" y="14">Evidence Distribution</text>
        ${rows}
      </svg>
      <div class="chart-legend">
        <span><i class="legend-swatch paper"></i>Collected papers</span>
        <span><i class="legend-swatch live"></i>Live DDG/Serper/Tavily sources</span>
      </div>
    `,
    "source-mix-card"
  );
}

function renderPublicationYearChart(chart) {
  const items = (chart.items || []).slice(0, 10);
  const max = Math.max(1, ...items.map((item) => Number(item.value) || 0));
  const width = 680;
  const height = 260;
  const baseY = 196;
  const maxBarH = 140;
  const minBarH = 12;
  const slot = 600 / Math.max(1, items.length);
  const bars = items.map((item, index) => {
    const value = Number(item.value) || 0;
    const yearLabel = String(item.label || "").toLowerCase().includes("year not") ? "Year missing" : labelFor(item, 18);
    // Proportional height: min 12px for non-zero, 4px for zero
    const barHeight = value === 0 ? 4 : Math.max(minBarH, Math.round((value / max) * maxBarH));
    const barWidth = Math.min(76, slot * 0.62);
    const x = 50 + index * slot + (slot - barWidth) / 2;
    const y = baseY - barHeight;
    // Use accent gradient for non-zero bars
    const rectClass = value ? "year-bar" : "year-bar empty";
    const yearSub = sourceBreakdown(item) || (value === 1 ? "1 paper" : `${value} papers`);
    return `
      <rect class="${rectClass}" x="${x}" y="${y}" width="${barWidth}" height="${barHeight}" rx="6"></rect>
      <text class="bar-count" x="${x + barWidth / 2}" y="${y - 10}" text-anchor="middle">${value}</text>
      <text class="year-label" x="${x + barWidth / 2}" y="${baseY + 22}" text-anchor="middle">${escapeHtml(yearLabel)}</text>
      <text class="year-sub" x="${x + barWidth / 2}" y="${baseY + 38}" text-anchor="middle">${escapeHtml(yearSub)}</text>
    `;
  }).join("");
  return renderChartShell(
    chart,
    `
      <svg class="insight-chart year-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeAttr(chart.title || "Publication years")}">
        <line class="axis-line" x1="36" y1="${baseY}" x2="650" y2="${baseY}"></line>
        <text class="chart-axis-title" x="42" y="20">Items by publication year</text>
        ${bars}
      </svg>
    `,
    "year-card"
  );
}

function renderCoverageChart(chart) {
  const items = chart.items || [];
  const total = Math.max(1, items.reduce((sum, item) => sum + (Number(item.value) || 0), 0));
  const cards = items.map((item) => {
    const value = Number(item.value) || 0;
    const pct = Math.round((value / total) * 100);
    return `
      <div class="coverage-card ${value ? "" : "empty"}">
        <span>${escapeHtml(labelFor(item, 22))}</span>
        <strong>${value}</strong>
        <div class="coverage-meter"><i style="width: ${pct}%"></i></div>
        <small>${pct}% of papers</small>
      </div>
    `;
  }).join("");
  return renderChartShell(
    chart,
    `<div class="coverage-visual">${cards}</div>`,
    "coverage-card-shell"
  );
}

function renderHorizontalBarChart(chart) {
  const items = (chart.items || []).slice(0, 8);
  if (!items.length) return `<div class="chart-card"><h4>${escapeHtml(chart.title || "Chart")}</h4><p>No data available.</p></div>`;
  const max = Math.max(1, ...items.map((item) => Number(item.value) || 0));
  const width = 680;
  const rowHeight = 54;
  const height = Math.max(120, 36 + items.length * rowHeight);
  const barX = 178;
  const barMaxWidth = 390;
  const svgBars = items.map((item, index) => {
    const value = Number(item.value) || 0;
    const fillWidth = Math.round((value / max) * barMaxWidth);
    const y = 32 + index * rowHeight;
    const label = insightLabelFor(item, chart, 26);
    return `
      <text class="axis-label" x="18" y="${y + 21}">${escapeHtml(label)}</text>
      <rect class="source-track" x="${barX}" y="${y}" width="${barMaxWidth}" height="28" rx="8"></rect>
      <rect class="generic-bar" x="${barX}" y="${y}" width="${Math.max(8, fillWidth)}" height="28" rx="8"></rect>
      <text class="bar-total" x="${barX + Math.max(8, fillWidth) + 12}" y="${y + 19}">${escapeHtml(String(value))}</text>
    `;
  }).join("");
  return renderChartShell(
    chart,
    `
      <svg class="insight-chart horizontal-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeAttr(chart.title || "Chart")}">
        ${svgBars}
      </svg>
    `
  );
}

function renderNetworkChart(chart) {
  return renderCaseStudyGraph({ graph_stats: [chart] });
}

function renderChartExplanation(chart) {
  const items = chart.items || [];
  if (!items.length) return "";
  const title = String(chart.title || "Chart").toLowerCase();
  const total = items.reduce((sum, item) => sum + (Number(item.value) || 0), 0);
  const top = [...items].sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0))[0];
  let summary = `This view compares ${items.length} evidence categories from the selected topic.`;
  if (title.includes("theme")) {
    summary = `The strongest theme is ${insightLabelFor(top, chart, 52)}, supported by ${top.value} evidence item${Number(top.value) === 1 ? "" : "s"}. The cards below explain what each theme adds to the topic.`;
  } else if (title.includes("source")) {
    summary = `${insightLabelFor(top, chart, 52)} contributes the largest evidence group with ${top.value} total item${Number(top.value) === 1 ? "" : "s"} across collected papers and live web signals.`;
  } else if (title.includes("publication")) {
    summary = `${insightLabelFor(top, chart, 52)} is the largest year bucket. Read these as publication signals, not final historical claims, because provider metadata can be incomplete.`;
  } else if (title.includes("depth") || title.includes("coverage")) {
    const deep = items.find((item) => String(item.label).toLowerCase().includes("deep"));
    summary = `Synthesis depth shows the quality of evidence. ${deep?.value || 0} papers provided full-text PDF content, allowing for highly specific technical comparisons and notation.`;
  } else if (title.includes("citation")) {
    summary = `Citation signals show how much bibliographic strength was available from providers for this topic.`;
  } else if (title.includes("case")) {
    summary = `Each node links a case study to specific causes, impacts, solutions, scenarios, and supporting paper or live-source evidence.`;
  }
  return `
    <details class="chart-detail" open>
      <summary>Evidence details</summary>
      <p>${escapeHtml(summary)}</p>
      <div class="chart-item-list">
        ${items.slice(0, 5).map((item) => renderChartDetailItem(item, chart)).join("")}
      </div>
    </details>
  `;
}

function renderCaseStudyGraph(report) {
  const caseChart = (report.graph_stats || []).find((chart) => String(chart.title || "").toLowerCase().includes("case study"));
  const caseItems = caseChart?.items || [];
  if (!caseItems.length) return "";
  return `
    <div class="report-block case-flow-section">
      <h3>Case Study Relationship Graph</h3>
      <p class="chart-summary">${escapeHtml(caseChart.description || "Each case is connected to causes, solutions, impacts, scenarios, and evidence.")}</p>
      <div class="case-details">
        ${caseItems.slice(0, 5).map(renderCaseFlowCard).join("")}
      </div>
    </div>
  `;
}

function renderCaseFlowCard(item, index) {
  const sourceCount = item.sources?.length || 0;
  const caseTitle = cleanCaseLabel(item.detail || (isGenericCaseLabel(item.label) ? item.case_label : item.label) || item.case_label, item);
  const caseDetail = cleanCaseDetail(item.detail || caseTitle || "");
  const nodes = [
    { type: "case", title: `Case ${item.case_index || index + 1}`, label: caseTitle },
    { type: "cause", title: "Cause", label: cleanRelationValue(item.cause || item.cause_label) },
    { type: "solution", title: "Solution", label: cleanRelationValue(item.solution || item.solution_label) },
    { type: "impact", title: "Impact", label: cleanRelationValue(item.impact || item.impact_label) },
    { type: "scenario", title: "Scenario", label: cleanRelationValue(item.scenario || item.scenario_label) },
    { type: "evidence", title: "Evidence", label: sourceCount ? `${sourceCount} supporting sources` : "Evidence needed" },
  ];
  const width = 1320;
  const nodeWidth = 190;
  const nodeHeight = 110;
  const gap = 26;
  const startX = 18;
  const y = 30;
  const arrows = nodes.slice(0, -1).map((_, nodeIndex) => {
    const x1 = startX + nodeIndex * (nodeWidth + gap) + nodeWidth;
    const x2 = x1 + gap;
    const midY = y + nodeHeight / 2;
    return `<line class="case-arrow" x1="${x1}" y1="${midY}" x2="${x2}" y2="${midY}"></line><path class="case-arrow-head" d="M ${x2 - 8} ${midY - 5} L ${x2} ${midY} L ${x2 - 8} ${midY + 5}"></path>`;
  }).join("");
  const renderedNodes = nodes.map((node, nodeIndex) => {
    const x = startX + nodeIndex * (nodeWidth + gap);
    return renderSvgNode(node, x, y, nodeWidth, nodeHeight);
  }).join("");
  return `
    <article class="case-flow-card">
      <svg class="case-flow-chart" viewBox="0 0 ${width} 176" role="img" aria-label="${escapeAttr(item.detail || item.label || "Case relationship")}">
        ${arrows}
        ${renderedNodes}
      </svg>
      <div class="case-explanation">
        <span class="case-detail-kicker">Details and evidence</span>
        <h4>${escapeHtml(caseTitle || `Case ${index + 1}`)}</h4>
        ${caseDetail ? `<p>${escapeHtml(caseDetail)}</p>` : ""}
        ${renderRelationRows(item)}
        <details class="case-flow-details" open>
          <summary>Supporting evidence</summary>
          ${renderEvidenceMiniList(item.sources, "Sources") || `<p class="muted-note">No linked source was exposed for this case.</p>`}
        </details>
      </div>
    </article>
  `;
}

function renderSvgNode(node, x, y, width, height) {
  const labelLines = svgTextLines(node.label || "Not specified", 23, 4);
  return `
    <g class="case-node-svg ${escapeAttr(node.type)}">
      <rect x="${x}" y="${y}" width="${width}" height="${height}" rx="9"></rect>
      <text class="case-node-title" x="${x + width / 2}" y="${y + 24}" text-anchor="middle">${escapeHtml(node.title)}</text>
      <text class="case-node-label" x="${x + width / 2}" y="${y + 52}" text-anchor="middle">${labelLines.map((line, index) => `<tspan x="${x + width / 2}" dy="${index ? 18 : 0}">${escapeHtml(line)}</tspan>`).join("")}</text>
    </g>
  `;
}

function renderChartDetailItem(item, chart = {}) {
  const relations = renderRelationRows(item);
  const detail = chartDetailSummary(item, chart);
  const evidence = [...(item.papers || []), ...(item.sources || [])].slice(0, 3);
  return `
    <article class="chart-item insight-detail-card">
      <div class="chart-item-head">
        <span>${escapeHtml(insightLabelFor(item, chart, 52))}</span>
        <strong>${escapeHtml(item.value)}</strong>
      </div>
      ${detail ? `<p>${escapeHtml(detail)}</p>` : ""}
      ${relations}
      ${evidence.length ? `<div class="insight-source-list">${evidence.map(renderInsightEvidenceLine).join("")}</div>` : ""}
    </article>
  `;
}

function chartDetailSummary(item, chart = {}) {
  const title = String(chart.title || "").toLowerCase();
  const raw = cleanResearchText(item.detail || "", 520);
  if (raw && !isWeakInsight(raw)) return firstUsefulClause(raw, 340);
  const evidence = [...(item.papers || []), ...(item.sources || [])]
    .map((source) => cleanResearchText(source.snippet || source.summary || source.title || "", 240))
    .find((text) => text && !isWeakInsight(text));
  if (evidence) return firstUsefulClause(evidence, 300);
  if (title.includes("publication")) return "This year bucket was inferred from source metadata, URLs, snippets, or extracted paper text.";
  if (title.includes("depth")) return "This bucket explains how much evidence was available for synthesis rather than only retrieval.";
  return "This theme was detected from the collected evidence, but the provider did not expose a clean explanation.";
}

function renderInsightEvidenceLine(source) {
  const host = sourceHost(source.url) || source.source || "source";
  const title = cleanResearchText(source.title || "Evidence source", 120);
  const snippet = firstUsefulClause(cleanResearchText(source.snippet || source.summary || "", 220), 170);
  return `
    <div>
      <strong>${escapeHtml(host)}${source.year ? ` · ${escapeHtml(source.year)}` : ""}</strong>
      <span>${escapeHtml(title)}</span>
      ${snippet ? `<small>${escapeHtml(snippet)}</small>` : ""}
    </div>
  `;
}

function renderRelationRows(item) {
  const rows = [
    ["Cause", cleanRelationValue(item.cause || item.cause_label)],
    ["Impact", cleanRelationValue(item.impact || item.impact_label)],
    ["Solution", cleanRelationValue(item.solution || item.solution_label)],
    ["Scenario", cleanRelationValue(item.scenario || item.scenario_label)],
  ].filter(([, value]) => value);
  if (!rows.length) return "";
  return `
    <dl class="relation-list">
      ${rows.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(cleanResearchText(value))}</dd></div>`).join("")}
    </dl>
  `;
}

function renderEvidenceMiniList(items = [], title = "Evidence") {
  if (!items?.length) return "";
  return `
    <div class="evidence-mini">
      <strong>${escapeHtml(title)}</strong>
      ${items.slice(0, 4).map(renderMiniEvidenceItem).join("")}
    </div>
  `;
}

function renderMiniEvidenceItem(item) {
  const source = normalizeSource(item);
  const host = sourceHost(source.url) || source.source || "source";
  const title = cleanDisplayTitle(source.title, null, source) || "Evidence source";
  const snippet = firstUsefulClause(cleanResearchText(source.snippet || source.summary || source.description || "", 260), 190);
  return `
    <div>
      <span>${escapeHtml(host)}${source.year ? ` &middot; ${escapeHtml(source.year)}` : ""}</span>
      ${source.url ? `<a href="${escapeAttr(source.url)}" target="_blank" rel="noreferrer">${escapeHtml(shortText(title, 110))}</a>` : `<em>${escapeHtml(shortText(title, 110))}</em>`}
      ${snippet ? `<p>${escapeHtml(snippet)}</p>` : ""}
    </div>
  `;
}

function sourceBreakdown(item) {
  const papers = Number(item.paper_count || 0);
  const signals = Number(item.signal_count || 0);
  if (!papers && !signals) return "";
  return ` (${papers} paper${papers === 1 ? "" : "s"}, ${signals} live)`;
}

function labelFor(item, max = 28) {
  return truncateLabel(item.display_label || item.label || "item", max);
}

function insightLabelFor(item, chart = {}, max = 28) {
  const title = String(chart.title || "").toLowerCase();
  if (title.includes("publication")) return truncateLabel(item.display_label || item.label || "Year", max);
  if (title.includes("depth")) return truncateLabel(item.display_label || item.label || "Evidence depth", max);
  const detail = cleanResearchText(item.detail || "", 260);
  const fromDetail = themeLabelFromText(detail);
  const raw = cleanResearchText(item.display_label || item.label || "", 120);
  if (raw && !looksLikeBadInsightLabel(raw)) return truncateLabel(raw, max);
  return truncateLabel(fromDetail || raw || "Evidence theme", max);
}

function looksLikeBadInsightLabel(value) {
  const text = String(value || "").toLowerCase();
  return looksLikeChromeText(text)
    || /\.pdf\b/.test(text)
    || text.includes("paper page")
    || text.includes("no convincing evidence")
    || text.includes("lesswrong")
    || text.includes("huggingface")
    || text.split(/\s+/).filter(Boolean).length < 2;
}

function themeLabelFromText(value) {
  const text = cleanResearchText(value, 260);
  if (!text) return "";
  const trimmed = text
    .replace(/^(this|the)\s+(paper|study|source|article)\s+(proposes|presents|shows|argues|explores|reports|contributes|describes)\s+/i, "")
    .replace(/^(research|evidence)\s+(explores|shows|reports)\s+/i, "");
  const stop = new Set(["this", "that", "with", "from", "into", "using", "based", "paper", "study", "source", "article", "evidence", "research", "approach", "method", "provides"]);
  const words = trimmed.split(/\s+/).map((word) => word.replace(/^[^\w]+|[^\w]+$/g, "")).filter((word) => word && !stop.has(word.toLowerCase()));
  return words.slice(0, 5).join(" ");
}

function firstUsefulClause(value, max = 280) {
  const text = cleanResearchText(value, Math.max(max, 520));
  if (!text) return "";
  const sentences = text.split(/(?<=[.!?])\s+/).map((item) => item.trim()).filter((item) => item.length > 20 && !looksLikeChromeText(item));
  const picked = sentences[0] || text;
  return picked.length > max ? `${picked.slice(0, max - 3).trim()}...` : picked;
}

function cleanDisplayTitle(value, note = null, source = {}) {
  const candidates = [
    note?.title,
    value,
    note?.contribution,
    note?.insight,
    source.summary,
    source.abstract,
    source.description,
    source.snippet,
  ];
  for (const candidate of candidates) {
    const cleaned = cleanResearchText(candidate || "", 180);
    if (!cleaned || looksLikeBadTitle(cleaned)) continue;
    const withoutId = cleaned.replace(/^\s*\[?(?:arxiv:)?\d{4}\.\d{4,5}(?:v\d+)?\]?\s*/i, "").trim();
    const titleMatch = cleaned.match(/\bTitle\s*:\s*([^.;#]{8,150})/i);
    if (titleMatch) return titleMatch[1].trim();
    return withoutId || cleaned;
  }
  const host = sourceHost(source.url);
  return host ? `Source from ${host}` : "";
}

function looksLikeBadTitle(value) {
  const text = String(value || "").toLowerCase();
  return looksLikeChromeText(text)
    || /^paper[_-]?\d+\.pdf$/.test(text)
    || text.includes("paper page")
    || text.includes("no convincing evidence")
    || text.includes("lesswrong")
    || text.includes("huggingface")
    || text.includes("authors:")
    || text.includes("view a pdf")
    || text.split(/\s+/).filter(Boolean).length < 2;
}

function cleanCaseLabel(value, item = {}) {
  const detailTitle = cleanDisplayTitle(value, null, { snippet: value });
  const sourceTitle = (item.sources || []).map((source) => cleanDisplayTitle(source.title, null, source)).find(Boolean);
  return detailTitle || sourceTitle || `Case ${item.case_index || ""}`.trim();
}

function cleanCaseDetail(value) {
  let text = cleanResearchText(value, 520);
  text = text
    .replace(/^paper[_-]?\d+\.pdf\s+is\s+the\s+primary\s+grounded\s+case\s*:\s*/i, "")
    .replace(/\bWe gratefully acknowledge support from the Simons Foundation[^.]{0,260}/i, "")
    .replace(/\bDonate\b/gi, " ")
    .trim();
  const titleMatch = text.match(/\bTitle\s*:\s*([^.;#]{8,160})/i);
  if (titleMatch) {
    const afterTitle = text.replace(titleMatch[0], "").trim();
    const summary = firstUsefulClause(afterTitle, 260);
    return summary ? `${titleMatch[1].trim()}: ${summary}` : titleMatch[1].trim();
  }
  return firstUsefulClause(text, 360);
}

function cleanRelationValue(value) {
  const text = cleanResearchText(value, 260);
  if (!text || looksLikeBadTitle(text)) return "";
  return firstUsefulClause(text, 220);
}

function cleanCitationValue(value) {
  if (value == null || value === "") return "";
  const text = String(value).trim();
  if (!text || /not exposed|unknown|n\/a|null|undefined/i.test(text)) return "";
  return text;
}

function isGenericCaseLabel(value) {
  return /^case\s+\d+$/i.test(String(value || "").trim());
}

function truncateLabel(value, max = 28) {
  const text = cleanResearchText(value).replace(/\s+/g, " ").trim();
  return text.length > max ? `${text.slice(0, max - 3).trim()}...` : text;
}

function svgTextLines(value, maxChars = 18, maxLines = 2) {
  const words = cleanResearchText(value).split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (next.length > maxChars && line) {
      lines.push(line);
      line = word;
    } else {
      line = next;
    }
    if (lines.length === maxLines) break;
  }
  if (line && lines.length < maxLines) lines.push(line);
  if (!lines.length) lines.push("Not specified");
  return lines.slice(0, maxLines).map((item) => truncateLabel(item, maxChars + 2));
}

function renderSignals(signals = []) {
  if (!signals.length) return "";
  return `
    <div class="report-block">
      <h3>Real-Time Scan</h3>
      <div class="source-card-list">
        ${signals.slice(0, 6).map((item) => `
          ${renderWebSourceCard(item)}
        `).join("")}
      </div>
    </div>
  `;
}

function renderTrace(trace = []) {
  if (!trace.length) return "";
  return `
    <div class="report-block">
      <h3>Reasoning Trace</h3>
      <div class="trace-list">
        ${trace.map((item, index) => `
          <div class="trace-step">
            <span>${index + 1}</span>
            <div>
              <strong>${escapeHtml((item.step || "step").replaceAll("_", " "))}</strong>
              <p>${escapeHtml(item.detail || "")}</p>
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

function renderSourceCard(source) {
  const title = cleanDisplayTitle(source.title, null, source) || source.title || "Untitled source";
  const contribution = sourceContribution(source);
  const host = sourceHost(source.url);
  const metrics = extractMetrics(`${contribution} ${source.abstract || ""} ${source.description || ""}`);
  const score = source.metadata?.score;
  const citationValue = cleanCitationValue(source.citation_count);
  return `
    <article class="source-card">
      <div class="source-card-head">
        <div>
          <span class="source-type">${escapeHtml(sourceType(source))}</span>
          <h3>${escapeHtml(shortText(title, 150))}</h3>
        </div>
        ${source.year ? `<strong class="source-year">${escapeHtml(source.year)}</strong>` : ""}
      </div>
      <p>${escapeHtml(contribution || "No clean contribution summary was available from this source.")}</p>
      ${metrics.length ? `<div class="metric-row">${metrics.map((metric) => `<b>${escapeHtml(metric)}</b>`).join("")}</div>` : ""}
      <dl class="source-meta">
        <div><dt>Quality</dt><dd>${escapeHtml(sourceQualityLabel(source))}</dd></div>
        <div><dt>Source</dt><dd>${escapeHtml(host || source.source || "Unknown")}</dd></div>
        ${citationValue ? `<div><dt>Citations</dt><dd>${escapeHtml(citationValue)}</dd></div>` : ""}
        ${score !== undefined ? `<div><dt>Match</dt><dd>${Number(score).toFixed(3)}</dd></div>` : ""}
      </dl>
      <p class="citation-text">${escapeHtml(formatCitation(source))}</p>
      <div class="source-actions">
        ${source.url ? `<a class="paper-link" href="${escapeAttr(source.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
        ${source.pdf_url ? `<a class="paper-link pdf-link" href="${escapeAttr(source.pdf_url)}" target="_blank" rel="noreferrer">PDF</a>` : ""}
      </div>
    </article>
  `;
}

function renderWebSourceCard(source) {
  return renderSourceCard({
    title: source.title,
    summary: source.snippet,
    url: source.url,
    source: source.source || "web",
    year: source.year,
  });
}

function renderTopicCard(topic) {
  return `
    <article class="topic-card" data-topic-id="${topic.id}" data-topic-name="${escapeAttr(topic.topic)}">
      <h3>${escapeHtml(topic.topic)}</h3>
      <p>${escapeHtml(shortText(topic.summary || "No summary stored yet.", 260))}</p>
      <div class="meta-row">
        <span class="tag">#${topic.id}</span>
        <span class="tag">${formatDate(topic.created_at)}</span>
      </div>
    </article>
  `;
}

function renderPaperCard(paper) {
  return renderSourceCard(paper);
  const title = escapeHtml(paper.title || "Untitled paper");
  const sourceLink = paper.url ? `<a class="paper-link" href="${escapeAttr(paper.url)}" target="_blank" rel="noreferrer">Open source</a>` : "";
  const pdfLink = paper.pdf_url ? `<a class="paper-link pdf-link" href="${escapeAttr(paper.pdf_url)}" target="_blank" rel="noreferrer">📄 PDF</a>` : "";
  const cleanText = cleanResearchText(paper.summary || paper.abstract || paper.description || "");
  return `
    <article class="paper-card">
      <h3>${title}</h3>
      <div class="rich-text paper-text">${renderRichText(cleanText || "No description available.")}</div>
      <div class="meta-row">
        <span class="tag">${escapeHtml(paper.source || "source")}</span>
        ${paper.year ? `<span class="tag">${paper.year}</span>` : ""}
        ${paper.citation_count ? `<span class="tag">${paper.citation_count} citations</span>` : ""}
        ${sourceLink}
        ${pdfLink}
      </div>
    </article>
  `;
}

function renderSearchResult(item) {
  return renderSourceCard({
    title: item.title,
    summary: item.summary,
    url: item.url,
    source: "semantic match",
    metadata: { score: item.score, paper_id: item.paper_id },
  });
  const cleanText = cleanResearchText(item.summary || "");
  return `
    <article class="paper-card">
      <h3>${escapeHtml(item.title)}</h3>
      <div class="rich-text paper-text">${renderRichText(cleanText || "No summary available.")}</div>
      <div class="meta-row">
        <span class="tag">Paper #${item.paper_id}</span>
        <span class="tag">Score ${Number(item.score).toFixed(3)}</span>
        ${item.url ? `<a class="paper-link" href="${escapeAttr(item.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
      </div>
    </article>
  `;
}

function renderEvidencePaper(paper) {
  return renderSourceCard(paper);
  const cleanText = cleanResearchText(paper.summary || paper.abstract || paper.description || "");
  return `
    <article class="paper-card">
      <h3>${escapeHtml(paper.title || "Untitled paper")}</h3>
      <div class="rich-text paper-text">${renderRichText(cleanText || "No summary available yet.")}</div>
      <div class="meta-row">
        <span class="tag">${escapeHtml(paper.source || "source")}</span>
        ${paper.year ? `<span class="tag">${paper.year}</span>` : ""}
        ${paper.citation_count ? `<span class="tag">${paper.citation_count} citations</span>` : ""}
        ${paper.url ? `<a class="paper-link" href="${escapeAttr(paper.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
      </div>
    </article>
  `;
}

function renderChatMessage(message) {
  return `
    <div class="chat-bubble ${message.role}">
      <strong>${message.role === "user" ? "You" : "Assistant"}</strong>
      <div class="rich-text">${renderRichText(message.content)}</div>
      ${message.evidence?.length ? `<div class="meta-row">${message.evidence.slice(0, 3).map((item) => `<span class="tag">${escapeHtml(item.title).slice(0, 42)}</span>`).join("")}</div>` : ""}
    </div>
  `;
}

function appendChatBubble(role, content, raw = false) {
  const box = $("#chat-messages");
  if (!box) return;
  if (box.classList.contains("empty-state")) {
    box.classList.remove("empty-state");
    box.innerHTML = "";
  }
  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${role}`;
  bubble.innerHTML = `<strong>${role === "user" ? "You" : "Assistant"}</strong>${raw ? content : `<div class="rich-text">${renderRichText(content)}</div>`}`;
  box.appendChild(bubble);
  box.scrollTop = box.scrollHeight;
}

function renderEvidenceHint(evidence) {
  if (!evidence?.length) return;
  const box = $("#memory-box");
  if (!box) return;
  const hint = evidence.slice(0, 3).map((item) => `- ${item.title}`).join("\n");
  box.innerHTML = `${box.innerHTML}<div class="memory-evidence"><strong>Recent evidence</strong>${renderRichText(hint)}</div>`;
}

function uniqueCleanItems(items = []) {
  const seen = new Set();
  const cleaned = [];
  for (const value of items) {
    const text = cleanResearchText(value);
    const key = text.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().slice(0, 180);
    if (!text || seen.has(key)) continue;
    seen.add(key);
    cleaned.push(text);
  }
  return cleaned;
}

function shortText(value, max = 280) {
  const text = cleanResearchText(value, Math.max(max, 520));
  return text.length > max ? `${text.slice(0, max - 3).trim()}...` : text;
}

function countFullTextPapers(papers = []) {
  return papers.filter((paper) => paper.full_text && String(paper.full_text).trim().length > 300).length;
}

function isAcademicPaper(paper) {
  const text = `${paper.source || ""} ${paper.url || ""} ${paper.title || ""}`.toLowerCase();
  return /(arxiv|doi|ieee|springer|sciencedirect|mdpi|acm|neurips|jmlr|researchgate|semanticscholar|paper|journal|conference|pdf|pmc|ncbi|nih|cureus|frontiers|atlantis-press)/i.test(text);
}

function sourceType(paper) {
  if (paper.full_text && String(paper.full_text).trim().length > 300) return "Full-text paper";
  if (paper.pdf_url || String(paper.url || "").toLowerCase().includes(".pdf")) return "PDF paper";
  if (isAcademicPaper(paper)) return "Academic source";
  return "Web source";
}

function sourceQualityLabel(source) {
  if (source.full_text && String(source.full_text).trim().length > 300) return "Strong";
  if (source.pdf_url || String(source.url || "").toLowerCase().includes(".pdf")) return "Strong";
  if (isAcademicPaper(source)) return "Medium";
  return "Context";
}

function sourceHost(url) {
  if (!url) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

function inferSourceYear(source = {}) {
  const metadata = parseJsonValue(source.metadata, {});
  return inferYear([
    source.year,
    source.published,
    source.publication_date,
    source.date,
    source.title,
    source.abstract,
    source.description,
    source.summary,
    source.snippet,
    source.content,
    source.full_text,
    source.url,
    source.pdf_url,
    JSON.stringify(metadata),
  ].filter(Boolean).join(" "));
}

function paperContribution(paper) {
  const text = firstMeaningfulSentence([
    ...(paper.insights || []),
    paper.summary,
    paper.abstract,
    paper.description,
    paper.full_text,
  ].join(" "));
  if (text) return shortText(text, 520);
  const title = paper.title || "This source";
  return `${title} contributes supporting evidence for the report topic; inspect the source link for exact methods and claims.`;
}

function sourceContribution(source) {
  const text = source.summary || source.abstract || source.description || source.snippet || source.full_text || "";
  if (looksLikeChromeText(text)) {
    return "This source was collected for context, but its provider did not expose a clean abstract or contribution summary.";
  }
  const cleaned = shortText(text, 360);
  if (!cleaned || looksLikeChromeText(cleaned) || looksLikeMetadataResidue(cleaned)) {
    return "This source was collected for context, but its provider did not expose a clean abstract or contribution summary.";
  }
  return cleaned;
}

function isNearDuplicateText(a, b) {
  const left = cleanResearchText(a || "", 520).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const right = cleanResearchText(b || "", 520).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  if (!left || !right) return false;
  if (left === right || left.includes(right) || right.includes(left)) return true;
  const leftWords = new Set(left.split(/\s+/).filter((word) => word.length > 3));
  const rightWords = new Set(right.split(/\s+/).filter((word) => word.length > 3));
  const overlap = [...leftWords].filter((word) => rightWords.has(word)).length;
  return overlap / Math.max(1, Math.min(leftWords.size, rightWords.size)) > 0.82;
}

function formatCitation(paper) {
  const authors = paper.authors?.length ? paper.authors.slice(0, 3).join(", ") : "Author not exposed";
  const year = paper.year || "n.d.";
  const title = cleanDisplayTitle(paper.title, null, paper) || "Untitled paper";
  const host = sourceHost(paper.url) || paper.source || "source not exposed";
  return `${authors} (${year}). ${title}. ${host}.`;
}

function firstMeaningfulSentence(value) {
  const text = cleanResearchText(value, 1800);
  const sentences = text.split(/(?<=[.!?])\s+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 45 && !looksLikeChromeText(item));
  return sentences[0] || (!looksLikeChromeText(text) ? text : "");
}

function inferYear(value) {
  const arxivMatch = String(value || "").match(/\b(?:arxiv:)?([0-9]{2})(0[1-9]|1[0-2])\.\d{4,5}/i);
  if (arxivMatch) {
    const year = 2000 + Number(arxivMatch[1]);
    return isReasonableYear(year) ? String(year) : "";
  }
  const match = String(value || "").match(/\b(19\d{2}|20\d{2})\b/);
  return match && isReasonableYear(match[1]) ? match[1] : "";
}

function isReasonableYear(value) {
  const year = Number(value);
  return Number.isInteger(year) && year >= 1900 && year <= 2027;
}

function isBrokenMathSection(section) {
  const title = String(section.title || "").toLowerCase();
  if (!/(math|formula|notation|optimization)/.test(title)) return false;
  const body = String(section.body || "");
  return /\brac\{|max_\{|mathbf|mathbb|operatorname(?!\{)|text\{/.test(body) && !/\\frac|\\\[|\\\(/.test(body);
}

function isWeakInsight(value) {
  const text = cleanResearchText(value, 160).toLowerCase();
  if (!text) return true;
  if (["and", "doi", "https", "http", "abstract"].includes(text)) return true;
  if (text.split(/\s+/).filter(Boolean).length < 6) return true;
  return looksLikeChromeText(text);
}

function looksLikeChromeText(value) {
  const text = String(value || "").toLowerCase();
  const chromeTerms = [
    "citation generator icon",
    "discovery logo",
    "search paper icon",
    "bookmark icon",
    "download the free app",
    "accept all cookies",
    "reject optional cookies",
    "your privacy",
    "your choice",
    "home specialties",
    "browse articles",
    "posters abstracts",
    "cureus collections",
    "popular topics",
    "share your feedback",
    "linkedin",
    "public_post",
    "link opens in a new tab",
    "opens in new window",
    "welcome to deloitte",
    "waiting for www.sciencedirect.com to respond",
    "reference number",
    "ip address",
    "user agent",
    "timestamp",
    "remote access",
    "contact and support",
    "terms and conditions",
    "cookie settings",
    "trk=",
    "report this post",
    "to view or add a comment",
    "sign in to view",
    "join now",
    "connected papers",
    "toggle connected papers",
    "litmaps",
    "scite.ai",
    "tap or paste here to upload images",
    "sign up or log in to comment",
    "submitted on",
    "view a pdf of the paper titled",
    "focus to learn more",
    "arxiv-issued doi via datacite",
    "submission history",
    "current browse context",
    "references & citations",
    "export bibtex citation",
    "my eyes glaze over",
    "jargon salad",
    "conceptualization, supervision",
    "writing - review",
    "writing - original draft",
    "corresponding author",
    "cardiff metropolitan university",
    "postcode=",
    "country=",
    "state=",
    "orcid=",
    "[orcid=",
    "\\credit",
    "\\fnmark",
    "\\cormark",
    "response to reviewer",
    "dear reviewer",
    "download full-size image",
    "previous article in this issue",
    "next article in this issue",
    "submit your research",
    "powered and protected by privacy",
    "powered by",
    "copyright",
    "cdn.",
    ".svg",
  ];
  return chromeTerms.some((term) => text.includes(term));
}

function looksLikeMetadataResidue(value) {
  const text = String(value || "").toLowerCase();
  const terms = ["orcid", "fnmark", "cormark", "credit", "organization", "postcode", "addressline", "corresponding author"];
  const hits = terms.filter((term) => text.includes(term)).length;
  if (hits >= 2) return true;
  if (/(conceptualization|methodology|supervision|writing - review|writing - original draft)/i.test(text) && text.length < 420) return true;
  if (/^[\],.\s0-9a-z-]*(cardiff|university|institute|postcode|country|state)[\],.\sa-z0-9-]*$/i.test(String(value || ""))) return true;
  return false;
}

function looksLikePromptText(value) {
  const text = String(value || "").toLowerCase();
  const promptTerms = [
    "return only one valid json object",
    "do not include markdown",
    "audience level:",
    "advanced style rules",
    "beginner style rules",
    "intermediate style rules",
    "case study grounding rule",
    "return strict json with keys",
    "merged topic knowledge json",
  ];
  return promptTerms.some((term) => text.includes(term));
}

function extractMetrics(value) {
  const text = String(value || "");
  const matches = text.match(/\b(?:MAE|RMSE|F1|AUC|accuracy|precision|recall|latency|CAGR|[0-9]+(?:\.[0-9]+)?%)\b(?:\s*[↓↑]?\s*[0-9]+(?:\.[0-9]+)?%?)?/gi) || [];
  return [...new Set(matches.map((item) => item.trim()))].slice(0, 4);
}

function listItems(items = []) {
  if (!items.length) return `<p>No items generated.</p>`;
  return `<div class="topic-list">${items.map((item) => `<div class="tag">${renderInlineMath(escapeHtml(cleanResearchText(item)))}</div>`).join("")}</div>`;
}

function cleanResearchText(value, max = 520) {
  let text = String(value ?? "").replace(/\r\n/g, "\n").trim();
  if (looksLikePromptText(text)) {
    text = text
      .replace(/Return only one valid JSON object\..*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)/is, " ")
      .replace(/ADVANCED STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)/is, " ")
      .replace(/BEGINNER STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)/is, " ")
      .replace(/INTERMEDIATE STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)/is, " ")
      .trim();
    if (looksLikePromptText(text)) return "";
  }
  const promptMarkers = [
    "Create a structured research report from the provided papers and evidence.",
    "Create a structured student-friendly research report from these papers.",
    "Return strict JSON with keys:",
    "key_insights, trends, and recommended_sources must be lists of strings.",
    "Summarize this research paper for a research assistant.",
    "Return compact JSON with keys summary and insights, where insights is a list of 3 strings.",
    "CASE STUDY GROUNDING RULE (MANDATORY):",
    "Available paper titles (use ONLY these for case studies):",
    "TRENDS RULE: The trends list must reflect",
    "Trend signals from web:",
    "Real-time web signals:",
    "Merged topic knowledge JSON:",
    "Return only one valid JSON object.",
    "Do not include markdown, code fences, explanations, or prose outside JSON.",
    "ADVANCED STYLE RULES:",
    "BEGINNER STYLE RULES:",
    "INTERMEDIATE STYLE RULES:",
    "Citation Generator icon",
    "Discovery Logo",
    "Search Paper icon",
    "Bookmark Icon",
    "Download the FREE App",
  ];

  for (const marker of promptMarkers) {
    text = text.replaceAll(marker, "");
  }

  text = text
    .replace(/\\(?:orcid|cormark|fnmark|credit|cortext|affiliation|organization|addressline|city|state|postcode|country)\b(?:\[[^\]]*])?(?:\{[^{}]*})?/gi, " ")
    .replace(/\[(?:orcid|cormark|fnmark|credit)[^\]]*\]/gi, " ")
    .replace(/\\(?:cormark|fnmark|credit)\[[^\]]*]/gi, " ")
    .replace(/\[(?:orcid|cormark|fnmark|credit)[^\]]*]/gi, " ")
    .replace(/\[[0-9]+\]\s*\\credit[^.]{0,220}/gi, " ")
    .replace(/\[[0-9]+\]\s*Corresponding author/gi, " ")
    .replace(/\b(?:organization|addressline|city|state|postcode|country)\s*=\s*[^,.;\]]+/gi, " ")
    .replace(/\b(Conceptualization|Supervision|Methodology|Software|Writing\s*-\s*review\s*&\s*editing|Writing\s*-\s*original\s*draft)\b[^.]{0,180}/gi, " ")
    .replace(/!\[[^\]]*]\([^)]+\)/g, " ")
    .replace(/\[\s*]\([^)]+\)/g, " ")
    .replace(/\[([^\]]+)]\(([^)]+)\)/g, "$1")
    .replace(/#{1,6}\s*/g, " ")
    .replace(/\b(BibTeX formatted citation|Data provided by|Bookmark on|Skip to main content|screen-reader-main-content|Bibliographic Tools|Bibliographic and Citation Tools|Code, Data, Media|Latest commit History|Repository files navigation|Go to ICLR|EveryoneRevisionsBibTeXCC BY)\b/gi, " ")
    .replace(/\b(Connected Papers|Toggle Connected Papers|What is Connected Papers\?|Litmaps|scite\.ai|Tap or paste here to upload images|Sign up or log in to comment|Upvote|Submitted on|View a PDF of the paper titled|Focus to learn more|arXiv-issued DOI via DataCite|Submission history|Current browse context|References & Citations|export BibTeX citation)\b/gi, " ")
    .replace(/\b(Citation Generator icon|Discovery Logo|Search Paper icon|Home icon|My Feed icon|Library icon|Explore icon|Ask R Discovery icon|Star Left icon|PDF Download Icon|Cite Icon|Chat PDF Icon|audio play icon|Bookmark Icon|Save Icon|Open\/Close|Popular topics|Download the FREE App|Scan to download FREE App|Share your feedback)\b/gi, " ")
    .replace(/\b(Accept all cookies|Reject optional cookies|Your privacy, your choice|Your privacy|Home Specialties|Browse Articles Posters Abstracts|Cureus Collections|Link opens in a new tab|opens in new window|Welcome to Deloitte|Waiting for www\.sciencedirect\.com to respond|Reference number|IP Address|User Agent|Timestamp|Remote access|Contact and support|Terms and conditions|Cookie settings)\b/gi, " ")
    .replace(/\b(Response to Reviewer|Dear Reviewer|Reviewer [0-9]+)\b.*?(?=\b(Abstract|Introduction|Standard|Support|In this paper|This paper)\b|$)/gi, " ")
    .replace(/\b(Download full-size image|Previous article in this issue|Next article in this issue|Submit your research|Browse Gateways|Powered and protected by Privacy)\b/gi, " ")
    .replace(/\breqTask=upload\S*/gi, " ")
    .replace(/\b\S*(?:trk=|public_post|session_redirect|signup\/cold-join|login)\S*\b/gi, " ")
    .replace(/#[A-Za-z0-9_]+/g, " ")
    .replace(/https?:\/\/cdn\.\S+/gi, " ")
    .replace(/\b(BibSonomy|Reddit|Mendeley|Twitter|Facebook|LinkedIn)\b/gi, " ");

  text = text
    .replace(/\bAuthors?\s*:\s*[^.]{0,220}/gi, " ")
    .replace(/\bSubjects?\s*:\s*[^.]{0,180}/gi, " ")
    .replace(/\bCite as\s*:\s*[^.]{0,180}/gi, " ")
    .replace(/\[[ xX-]\]\s*[^.;]{0,120}/g, " ")
    .replace(/>\s*\*\*[^:]{1,40}:\*\*/g, " ")
    .replace(/\bhere, my eyes glaze over;[^.\]]*/gi, " ")
    .replace(/\bjargon salad\b/gi, "technical wording");

  text = text
    .replace(/^paper[_-]?\d+\.pdf\s+is\s+the\s+primary\s+grounded\s+case\s*:\s*/i, "")
    .replace(/\bWe gratefully acknowledge support from the Simons Foundation[^.]{0,260}/i, " ")
    .replace(/\bDonate\b/gi, " ")
    .replace(/(?:[×x]\s*:\s*_?\s*)?(?:-\s*)?\[[ xX-]\]\s*(?:Connected Papers|Litmaps|scite\.ai)[^.;]{0,220}/gi, " ")
    .replace(/\[\d{4}\.\d{4,5}\]\s*Gr[^.;]{0,220}/gi, " ");

  const abstractMatch = text.match(/\b(Abstract|Summary|Highlight)\s*[:.-]\s*([\s\S]+)/i);
  if (abstractMatch && abstractMatch[2].trim().length > 30) {
    text = abstractMatch[2];
  }
  const contentMatch = text.match(/\b(Abstract|Review Methodology|Introduction|Background|Methods?|Results?)\b[\s:.-]+([\s\S]+)/i);
  if (contentMatch && contentMatch[2].trim().length > 80) {
    text = contentMatch[0];
  }

  text = normalizeMathNotationText(text);
  text = text.replace(/\s+/g, " ").trim();
  text = text.replace(/^Topic:\s*[^.]{1,120}\s*/i, "");
  text = text.replace(/^Title:\s*/i, "");
  text = text.replace(/^Content:\s*/i, "");
  text = text.replace(/^Papers:\s*/i, "");
  text = text.replace(/\s+/g, " ").trim();

  const contentIndex = text.indexOf("Content:");
  if (contentIndex >= 0) {
    text = text.slice(contentIndex + "Content:".length).trim();
  }

  const titleIndex = text.indexOf(" Title:");
  if (titleIndex > 0 && titleIndex < 260) {
    text = text.slice(titleIndex + " Title:".length).trim();
  }

  if (looksLikeChromeText(text) && text.length < 260) return "";
  if (looksLikeMetadataResidue(text)) return "";

  return text.length > max ? `${text.slice(0, max).trim()}...` : text;
}

function renderRichText(value) {
  const text = normalizeMathNotationText(String(value ?? "")).trim();
  if (!text) return "";
  const escaped = escapeHtml(text)
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
  const prepared = escaped
    .replace(/\[\s*((?:theta|nabla|alpha|beta|gamma|lambda|mu|sigma|pi|L\(|J\(|f\(|\\theta|\\nabla)[^\]]{8,220})\s*\]/gi, (_, expr) => `\n@@MATH_BLOCK@@${expr}@@END_MATH_BLOCK@@\n`)
    .replace(/\\\[((?:.|\n)+?)\\\]/g, (_, expr) => `\n@@MATH_BLOCK@@${expr}@@END_MATH_BLOCK@@\n`);
  const lines = prepared.split(/\n+/).map((line) => line.trim()).filter(Boolean);
  const blocks = [];
  let list = [];

  function flushList() {
    if (!list.length) return;
    blocks.push(`<ul>${list.map((item) => `<li>${item}</li>`).join("")}</ul>`);
    list = [];
  }

  for (const line of lines) {
    const mathBlock = line.match(/^@@MATH_BLOCK@@([\s\S]+)@@END_MATH_BLOCK@@$/);
    const heading = line.match(/^#{1,4}\s+(.+)$/);
    const numbered = line.match(/^\d+\.\s+(.+)$/);
    const bullet = line.match(/^[-*]\s+(.+)$/);
    if (mathBlock) {
      flushList();
      blocks.push(`<div class="math-block">${formatMathExpression(mathBlock[1])}</div>`);
    } else if (heading) {
      flushList();
      blocks.push(`<h4>${renderInlineMath(heading[1])}</h4>`);
    } else if (numbered || bullet) {
      list.push(renderInlineMath((numbered || bullet)[1]));
    } else if (/^<strong>[^<]+:<\/strong>/.test(line) || /^<strong>[^<]+<\/strong>/.test(line)) {
      flushList();
      blocks.push(`<h4>${renderInlineMath(line)}</h4>`);
    } else if (isMathLine(line)) {
      flushList();
      blocks.push(`<div class="math-block">${formatMathExpression(stripMathDelimiters(line))}</div>`);
    } else {
      flushList();
      blocks.push(`<p>${renderInlineMath(line)}</p>`);
    }
  }
  flushList();
  return blocks.join("");
}

function renderInlineMath(text) {
  return String(text ?? "")
    .replace(/\\\(((?:.|\n)+?)\\\)/g, (_, expr) => `<span class="math-inline">${formatMathExpression(expr)}</span>`)
    .replace(/\$\$([^$]+)\$\$/g, (_, expr) => `<span class="math-inline">${formatMathExpression(expr)}</span>`)
    .replace(/\$([^$]+)\$/g, (_, expr) => `<span class="math-inline">${formatMathExpression(expr)}</span>`)
    .replace(/\b([A-Za-z][A-Za-z0-9]*\([^)]*\)\s*=\s*[^,.]+)/g, (match) => {
      if (!/[+\-*/^_=]|\b(sin|cos|tan|softmax|sqrt|exp|log|sum|frac)\b/i.test(match)) return match;
      return `<span class="math-inline">${formatMathExpression(match)}</span>`;
    });
}

function normalizeMathNotationText(value) {
  return String(value ?? "")
    .replace(/\bmediapipe\b/gi, "MediaPipe")
    .replace(/\barxiv\b/gi, "arXiv")
    .replace(/\bheta\b/g, "theta")
    .replace(/\bheta_/g, "theta_")
    .replace(/\babla\b/g, "nabla")
    .replace(/\\theta/g, "theta")
    .replace(/\\alpha/g, "alpha")
    .replace(/\\nabla/g, "nabla")
    .replace(/\\lambda/g, "lambda")
    .replace(/\\beta/g, "beta")
    .replace(/\\gamma/g, "gamma")
    .replace(/\\mu/g, "mu")
    .replace(/\\sigma/g, "sigma")
    .replace(/\\pi/g, "pi");
}

function isMathLine(line) {
  const plain = stripHtml(line);
  if (/^\\\[.*\\\]$|^\\\(.*\\\)$|^\$\$?.+\$\$?$/.test(plain)) return true;
  return plain.length <= 180
    && /=/.test(plain)
    && /[+\-*/^_()]|\b(sin|cos|tan|softmax|sqrt|exp|log|sum|frac|Attention|PE|Self-Attention)\b/i.test(plain);
}

function stripMathDelimiters(value) {
  return String(value ?? "")
    .replace(/^\\\[/, "")
    .replace(/\\\]$/, "")
    .replace(/^\\\(/, "")
    .replace(/\\\)$/, "")
    .replace(/^\$\$?/, "")
    .replace(/\$\$?$/, "")
    .trim();
}

function formatMathExpression(value) {
  let expr = String(value ?? "").trim();
  expr = expr
    .replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, '<span class="frac"><span>$1</span><span>$2</span></span>')
    .replace(/\\sqrt\{([^{}]+)\}/g, 'sqrt(<span class="radicand">$1</span>)')
    .replace(/\\operatorname\{([^{}]+)\}/g, '<span class="math-fn">$1</span>')
    .replace(/\\text\{([^{}]+)\}/g, '<span class="math-text">$1</span>')
    .replace(/\\left|\\right/g, "")
    .replace(/\\lVert/g, "||")
    .replace(/\\rVert/g, "||")
    .replace(/\\ge/g, ">=")
    .replace(/\\le/g, "<=")
    .replace(/\\quad/g, " ")
    .replace(/\\sum/g, "∑")
    .replace(/\\(min|max|argmin|argmax)\b/g, '<span class="math-fn">$1</span>')
    .replace(/\\(sin|cos|tan|softmax|sqrt|exp|log)\b/g, "$1")
    .replace(/\btheta\b/g, "θ")
    .replace(/\balpha\b/g, "α")
    .replace(/\bbeta\b/g, "β")
    .replace(/\bgamma\b/g, "γ")
    .replace(/\blambda\b/g, "λ")
    .replace(/\bmu\b/g, "μ")
    .replace(/\bsigma\b/g, "σ")
    .replace(/\bpi\b/g, "π")
    .replace(/\bnabla\b/g, "∇")
    .replace(/\bsqrt\s*\(([^()]+)\)/gi, 'sqrt(<span class="radicand">$1</span>)')
    .replace(/([A-Za-z0-9)\]}]+)\^\(([^()]+)\)/g, "$1<sup>$2</sup>")
    .replace(/([A-Za-z0-9)\]}])\^(\{[^{}]+\}|[A-Za-z0-9+\-*/]+)/g, (_, base, power) => `${base}<sup>${power.replace(/[{}]/g, "")}</sup>`)
    .replace(/([A-Za-z0-9)\]}])_(\{[^{}]+\}|[A-Za-z0-9+\-*/]+)/g, (_, base, sub) => `${base}<sub>${sub.replace(/[{}]/g, "")}</sub>`)
    .replace(/\*/g, '<span class="math-op">x</span>')
    .replace(/\bsoftmax\b/gi, '<span class="math-fn">softmax</span>')
    .replace(/\b(sin|cos|tan|sqrt|exp|log)\b/gi, '<span class="math-fn">$1</span>');
  return expr;
}

function stripHtml(value) {
  return String(value ?? "").replace(/<[^>]*>/g, "");
}

function loading(text) {
  return `<span class="loader">${escapeHtml(text)}</span>`;
}

function empty(text) {
  return `<span>${escapeHtml(text)}</span>`;
}

function errorBlock(error) {
  const rawMessage = error.message || String(error);
  const message = /groq|tokens per minute|request too large|rate_limit_exceeded|413/i.test(rawMessage)
    ? "The AI provider rejected the request because the evidence prompt was too large. The app now trims retrieved context before retrying; please ask again."
    : rawMessage;
  return `<div class="paper-card"><h3>Something needs attention</h3><p>${escapeHtml(message)}</p></div>`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll("`", "&#096;");
}

function formatDate(value) {
  if (!value) return "No date";
  return new Date(value).toLocaleString();
}

function shortLabel(value) {
  const text = String(value ?? "").trim();
  return text.length > 9 ? `${text.slice(0, 8)}.` : text;
}

function initGalaxy() {
  const canvas = $("#galaxy-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const stars = [];
  const count = 140;
  let width = 0;
  let height = 0;

  function resize() {
    width = canvas.width = window.innerWidth * window.devicePixelRatio;
    height = canvas.height = window.innerHeight * window.devicePixelRatio;
    canvas.style.width = `${window.innerWidth}px`;
    canvas.style.height = `${window.innerHeight}px`;
    stars.length = 0;
    for (let i = 0; i < count; i += 1) {
      stars.push({
        x: Math.random() * width,
        y: Math.random() * height,
        z: Math.random() * 0.8 + 0.2,
        r: Math.random() * 1.5 + 0.3,
        vx: (Math.random() - 0.5) * 0.08,
      });
    }
  }

  function draw() {
    ctx.clearRect(0, 0, width, height);
    for (const star of stars) {
      star.x += star.vx * window.devicePixelRatio;
      if (star.x < 0) star.x = width;
      if (star.x > width) star.x = 0;
      const alpha = 0.3 + star.z * 0.7;
      ctx.beginPath();
      ctx.fillStyle = `rgba(160, 220, 255, ${alpha})`;
      ctx.arc(star.x, star.y, star.r * window.devicePixelRatio, 0, Math.PI * 2);
      ctx.fill();
    }
    requestAnimationFrame(draw);
  }

  resize();
  draw();
  window.addEventListener("resize", resize);
}
