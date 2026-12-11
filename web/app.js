"use strict";
const $ = (s) => document.querySelector(s);
const main = $("#main"),
  modal = $("#modal");
const paths = {
  support: "M2 12h5l3-8 4 16 3-8h5",
  book: "M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14",
  terminal: "M3 4h18v16H3z M6 9l3 3-3 3 M12 15h5",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  folder: "M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z",
  agent:
    "M12 3v3 M10 3h4 M6 7h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2 M9 12v2 M15 12v2 M4 12H2v3h2 M20 12h2v3h-2",
  play: "M6 4l13 8-13 8z",
  desk: "M3 4h18v16H3z M9 4v16 M15 4v16",
  eval: "M4 3v17h17 M9 15V9 M14 15V5 M19 15v-4",
  history: "M3 11a9 9 0 1 1 2 7 M3 5v6h6 M12 7v5l3 2",
  add: "M12 5v14 M5 12h14",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
  inbox: "M3 14l3-9h12l3 9v5H3z M3 14h5l2 3h4l2-3h5",
  issue: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 11v2",
  check: "m5 12 4 4 10-10",
  ok: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6",
  warn: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 8v5 M12 16h.01",
  external: "M13 4h7v7 M20 4 10 14 M10 5H5v14h14v-5",
  close: "M6 6l12 12M18 6 6 18",
  match:
    "M10 13a4.5 4.5 0 0 0 6.5 0l3-3a4.6 4.6 0 0 0-6.5-6.5L11 5.5 M14 11a4.5 4.5 0 0 0-6.5 0l-3 3A4.6 4.6 0 0 0 11 21l2-2",
  list: "M9 6h11M9 12h11M9 18h11 M3 5l1.5 1.5L6.5 4 M3 11l1.5 1.5 2-2.5 M3 17l1.5 1.5 2-2.5",
  copy: "M9 8h11v13H9z M5 16H4V3h11v2",
  down: "m6 9 6 6 6-6",
  up: "m6 15 6-6 6 6",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  file: "M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h5",
  save: "M5 4h14v17l-7-4-7 4z",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 11v5 M12 8h.01",
  github:
    "M12 1C5.9 1 1 5.9 1 12c0 4.8 3.1 8.9 7.5 10.4.55.1.75-.24.75-.53v-2.1c-3.06.67-3.7-1.3-3.7-1.3-.5-1.27-1.22-1.6-1.22-1.6-1-.69.08-.68.08-.68 1.1.08 1.68 1.14 1.68 1.14.98 1.68 2.56 1.2 3.19.92.1-.72.38-1.2.7-1.48-2.44-.28-5.01-1.22-5.01-5.44 0-1.2.43-2.19 1.13-2.96-.11-.28-.49-1.4.11-2.91 0 0 .93-.3 3.03 1.13a10.6 10.6 0 0 1 5.52 0c2.1-1.43 3.03-1.13 3.03-1.13.6 1.51.22 2.63.11 2.91.7.77 1.13 1.76 1.13 2.96 0 4.23-2.58 5.15-5.03 5.42.4.34.75 1.01.75 2.04v3.03c0 .3.2.64.76.54A11 11 0 0 0 12 1Z",
};
const icon = (name) =>
  `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="${paths[name]}" ${name === "github" ? 'fill="currentColor" stroke="none"' : ""}/></svg>`;
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const num = (n) => (n < 0 ? "本地 " + -n : "#" + n);
const link = (url, title) =>
  /^https:\/\/github\.com\//i.test(url || "")
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${title} ${icon("external")}</a>`
    : "";
const navs = { support: "故障诊断", desk: "Issue 分诊", eval: "历史评测", history: "复核记录" };
const labels = {
  duplicate: "重复问题",
  needs_info: "待补信息",
  escalate: "转交研发",
  reopen: "重新打开",
};
const view = () =>
  Object.hasOwn(navs, location.hash.slice(1)) ? location.hash.slice(1) : "support";
const field = (s, v) => `<label class="field">${s}${v}</label>`;
const empty = (msg) => `<div class="empty">${icon("inbox")}${msg}</div>`;
const heading = (i, t) => `<h2 class="heading">${icon(i)}${t}</h2>`;
let state,
  all,
  latest,
  current,
  tab = "pending",
  search = "",
  nextRender = 0,
  timer,
  evaluated;
const drafts = new Map();
const activeRuns = new Map();
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(timer);
  timer = setTimeout(() => el.classList.remove("show"), 3300);
}
async function api(path, data) {
  const r = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  let x;
  try {
    x = await r.json();
  } catch {
    throw Error("服务响应异常，请检查本地服务是否正在运行。");
  }
  if (!r.ok) throw Error(x.error || "请求失败");
  return x;
}
async function refresh() {
  state = await api("state");
  all = new Map(state.issues.map((i) => [i.id, i]));
  latest = new Map();
  for (const r of state.reviews) if (!latest.has(r.id)) latest.set(r.id, r);
  evaluated = null;
}
const done = (id) => latest.has(id) && latest.get(id).decision !== "reopen";
const queue = () => state.issues.filter((i) => i.queue);
function filtered() {
  const needle = search.trim().toLowerCase();
  return queue().filter(
    (i) =>
      (tab === "all" || done(i.id) === (tab === "done")) &&
      (num(i.id) + " " + i.title + " " + i.body).toLowerCase().includes(needle),
  );
}
// Render a deliberately small Markdown subset. Issue text never becomes raw HTML.
function body(text) {
  const inline = (s) =>
    esc(s)
      .replace(/\x60([^\x60\n]+)\x60/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  let parts = [],
    lines = [],
    code = false;
  function flush() {
    const value = lines.join("\n").trim();
    if (value)
      parts.push(
        code ? "<pre>" + esc(value) + "</pre>" : "<p>" + inline(value) + "</p>",
      );
    lines = [];
  }
  for (const line of (text || "（暂无描述）").replace(/\r/g, "").split("\n")) {
    if (/^\s*(?:\x60{3}|~~~)/.test(line)) {
      flush();
      code = !code;
      continue;
    }
    if (
      !code &&
      /^(Describe the bug|Steps\/Code to Reproduce|Expected Results|Actual Results|Versions|Additional context)$/i.test(
        line.trim(),
      )
    ) {
      flush();
      parts.push("<h3>" + esc(line) + "</h3>");
      continue;
    }
    if (!code && /^#{1,6}\s+/.test(line)) {
      flush();
      parts.push("<h3>" + inline(line.replace(/^#+\s+/, "")) + "</h3>");
      continue;
    }
    if (!code && !line.trim()) {
      flush();
      continue;
    }
    lines.push(line);
  }
  flush();
  return parts.join("");
}
function renderQueue() {
  const items = filtered();
  $("#qcount").textContent = items.length;
  $("#queue").innerHTML =
    items
      .map(
        (
          i,
        ) => `<button class="item ${current === i.id ? "active" : ""}" data-select="${i.id}" aria-pressed="${current === i.id}">
    <span class="meta"><span class="flex"><span class="issueicon ${done(i.id) ? "done" : ""}">${icon(done(i.id) ? "ok" : "issue")}</span><span class="num">${num(i.id)}</span></span>
    <span>${done(i.id) ? labels[latest.get(i.id).decision] : esc(i.created.slice(0, 10))}</span></span><span class="name">${esc(i.title)}</span></button>`,
      )
      .join("") || empty("没有匹配的问题");
  document
    .querySelectorAll("[data-tab]")
    .forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
}
function desk() {
  const pending = queue().filter((i) => !done(i.id)).length;
  main.innerHTML = `<div class="context between"><div class="flex"><div class="repo">${icon("github")}${esc(state.repo)}</div><span class="pill">历史回放</span></div>
    <div class="meta">已索引 ${state.issues.length} 条 Issue <span class="div"></span>待复核 ${pending} 条 <span class="div"></span><button class="flat small" data-action="about">${icon("info")} 数据说明</button></div></div>
    <div class="grid"><section class="card queuecard"><div class="queue-head"><div class="between">${heading("inbox", "问题队列")}<span id="qcount" class="pill violet"></span></div>
    <div class="search">${icon("search")}<input id="search" type="search" placeholder="搜索编号、标题或内容" aria-label="搜索问题" value="${esc(search)}"></div>
    <div class="seg">${[
      ["pending", "待复核"],
      ["done", "已复核"],
      ["all", "全部"],
    ]
      .map(([k, t]) => `<button data-tab="${k}">${t}</button>`)
      .join("")}</div></div><div class="queue" id="queue"></div></section>
    <div class="col" id="detail"></div><div class="col aside" id="aside"></div></div>`;
  $("#search").oninput = (e) => {
    search = e.target.value;
    syncSelection();
  };
  syncSelection();
}
function syncSelection() {
  const items = filtered();
  if (!items.some((i) => i.id === current)) current = items[0]?.id;
  renderQueue();
  detail();
  const active = $(".item.active"),
    list = $("#queue");
  if (active)
    list.scrollTop = Math.max(
      0,
      active.offsetTop - list.firstElementChild.offsetTop - 90,
    );
}
function goIssue(id) {
  current = id;
  search = "";
  tab = done(id) ? "done" : "pending";
  if (view() !== "desk") location.hash = "desk";
  else desk();
}
function matchCard(m, n) {
  const i = all.get(m.id);
  return `<div class="match"><div class="between"><span class="flex"><span class="rank">0${n + 1}</span><span class="num">${num(i.id)}</span></span><button class="link small" data-preview="${i.id}">对照 ${icon("arrow")}</button></div>
    <button class="match-title" data-preview="${i.id}">${esc(i.title)}</button>
    <div class="tags" title="共同检索词">${m.terms
      .slice(0, 4)
      .map((t) => `<span>${esc(t)}</span>`)
      .join("")}</div></div>`;
}
function runSummary(run, archived = false, replay = false) {
  const mode = run.mode === "model" ? run.model || "模型" : "本地规则";
  const action = {
    duplicate: "建议关联重复问题",
    needs_info: "建议请提问者补充信息",
    escalate: "建议转交研发",
  }[run.decision];
  const reference = run.target ? " · " + num(run.target) : "";
  const evidence = run.evidence
    .map((item) => {
      const title = esc(num(item.id)) + "  " + esc(item.title);
      const source = archived
        ? link(all.get(item.id)?.url, title) || title
        : `<button class="link" data-preview="${item.id}">${title} ${icon("arrow")}</button>`;
      return `<div class="citation">${source}<blockquote>${esc(item.quote)}</blockquote></div>`;
    })
    .join("");
  return `<div class="agent-result">
    <div class="meta">${replay ? "历史回放" : "运行 #" + esc(run.run_id)} · ${esc(mode)} · ${esc(new Date(run.at).toLocaleString("zh-CN"))}${replay ? " · " + esc(run.seconds) + " 秒" : ""}</div>
    ${run.warning ? `<p class="agent-warning" role="alert">${icon("warn")} ${esc(run.warning)}</p>` : ""}
    <h3>${run.warning ? "需要人工复核" : esc(action)}${esc(reference)}</h3>
    <p>${esc(run.reason)}</p>
    ${evidence}
    <details class="trace" id="agentTrace" ${replay ? "open" : ""}><summary>执行记录 · ${run.steps.length} 步</summary>
    <ol>${run.steps.map((step) => `<li><strong>${esc(step.tool)}</strong><p>${esc(step.summary)}</p></li>`).join("")}</ol></details>
    ${run.draft ? `<details class="suggested-draft" ${replay ? "open" : ""}><summary>查看建议回复</summary><p>${esc(run.draft)}</p></details>` : ""}
  </div>`;
}

function agentPanel(issue, agent, applySuggestion) {
  const panel = $("#agentPanel");
  const id = issue.id;
  let mode = activeRuns.get(id) || (agent.available && agent.run?.mode === "model" ? "model" : "local");
  let error = "";
  function draw() {
    const running = activeRuns.has(id);
    const run = agent.run;
    panel.innerHTML = `<div class="agent-header">
      ${heading("agent", "分诊助手 <span class='num'>" + num(id) + "</span>")}
      <div class="agent-controls">
        <select id="agentMode" aria-label="分诊方式" aria-describedby="modeHint" ${running ? "disabled" : ""}>
          <option value="local">本地规则</option>
          <option value="model" ${agent.available ? "" : "disabled"}>${agent.available ? "模型决策" : "模型未配置"}</option>
        </select>
        <button id="runAgent" class="primary" ${running ? "disabled" : ""}>${running ? '<span class="spinner"></span>分析中…' : icon("play") + (run ? "重新分析" : "开始分诊")}</button>
      </div></div>
      <p class="hint" id="modeHint"></p>
      ${agent.available ? "" : '<button class="link small" data-action="model-help">如何启用模型决策？</button>'}
      <p class="error" role="alert" ${error ? "" : "hidden"}>${esc(error)}</p>
      <div aria-live="polite">${running ? '<p class="spaced">正在检查信息并检索历史问题。模型运行可能需要几分钟。</p>' : ""}</div>
      ${run ? runSummary(run) : ""}
      ${run?.draft ? `<div class="adopt-bar"><span class="hint">填入后可修改，确认后手动保存。</span><button id="adoptAgent" class="primary" ${running ? "disabled" : ""}>填入复核表 ${icon("arrow")}</button></div>` : ""}`;
    const picker = $("#agentMode");
    picker.value = mode;
    function updateHint() {
      mode = picker.value;
      $("#modeHint").textContent =
        mode === "model"
          ? "运行时会把问题和候选旧帖的摘录发送给已配置的模型 " +
            agent.model +
            "。请先核对内容。"
          : "在本机检查缺失信息、检索旧帖并按规则生成建议。";
    }
    picker.onchange = updateHint;
    updateHint();
    if ($("#adoptAgent")) $("#adoptAgent").onclick = () => applySuggestion(run);
    $("#runAgent").onclick = async () => {
      if (activeRuns.has(id)) return;
      activeRuns.set(id, mode);
      error = "";
      draw();
      try {
        agent.run = await api("agent", { id, mode });
      } catch (err) {
        error = "本次分析失败。" + err.message;
      } finally {
        activeRuns.delete(id);
      }
      if (view() !== "desk" || current !== id) {
        toast(num(id) + (error ? " 分析失败" : " 分诊完成"));
      } else if (panel.isConnected) {
        draw();
        $("#runAgent").focus({ preventScroll: true });
        if (!error)
          toast(
            agent.run.warning
              ? "本次运行需人工复核"
              : "分诊完成，请核对建议和依据",
          );
      } else {
        // Returning during a long run creates a fresh panel for the same issue.
        detail();
        if (error) toast(error);
      }
    };
  }
  draw();
}

async function detail() {
  const ticket = ++nextRender;
  const i = all.get(current);
  $("#aside").innerHTML = "";
  if (!i) {
    $("#detail").innerHTML =
      `<div class="card">${empty("当前队列为空。切换筛选条件，或导入一条 Issue。")}</div>`;
    return;
  }
  $("#detail").innerHTML = '<div class="card pad">正在检索相似问题…</div>';
  try {
    const { matches, analysis: a, agent } = await api("issue?id=" + i.id);
    if (ticket !== nextRender) return;
    const last = latest.get(i.id),
      reviewed = done(i.id),
      missing = a.checks.filter((c) => !c.present).length;
    if (!drafts.has(i.id))
      drafts.set(i.id, {
        decision: reviewed ? last.decision : "",
        target: last?.target || "",
        note: last?.note || "",
        draft: last?.draft ?? a.draft,
      });
    const d = drafts.get(i.id);
    $("#detail").innerHTML =
      `<section id="agentPanel" class="card pad" aria-label="分诊助手"></section><article class="card"><div class="detail-top">
      <div class="between"><span class="flex"><span class="num">${num(i.id)}</span><span class="pill dot ${reviewed ? "green" : "amber"}">${reviewed ? labels[last.decision] : "待复核"}</span></span><span class="meta">${link(i.url, "查看原帖")}</span></div>
      <h2>${esc(i.title)}</h2><div class="meta"><span class="pill violet">${esc(a.kind)}</span>${i.id < 0 ? "手动录入" : "GitHub Issue"} · ${esc(i.created.slice(0, 10))}</div></div>
      <div class="original"><div class="body fold" id="body">${body(i.body)}</div><button hidden id="expand" class="link more" data-action="expand">展开全文 ${icon("down")}</button></div></article>
      <section class="card pad"><div class="between">${heading("list", "信息完整性")}<span class="pill ${missing ? "amber" : "green"}">${missing ? "待确认 " + missing + " 项" : "已识别全部字段"}</span></div>
      <div class="checks">${a.checks.map((c) => `<div class="check"><div class="flex"><span class="${c.present ? "ok" : "missing"}">${icon(c.present ? "ok" : "warn")}</span><strong>${esc(c.label)}</strong></div><span class="muted" title="${esc(c.evidence)}">${esc(c.evidence || (c.present ? "已识别" : "请确认是否需要补充"))}</span></div>`).join("")}</div>
      <div class="draft"><div class="between"><h3>回复草稿</h3><button class="flat small" data-action="copy">${icon("copy")}复制</button></div><textarea id="draft" aria-label="回复草稿" rows="5">${esc(d.draft)}</textarea><p class="hint">核对草稿后可编辑、复制。</p></div></section>`;
    const b = $("#body");
    if (b.scrollHeight > 222) $("#expand").hidden = false;
    else b.classList.remove("fold");
    const options = [
      ...new Set([
        ...matches.map((m) => m.id),
        ...state.issues
          .filter((x) => x.created < i.created && x.id !== i.id)
          .map((x) => x.id),
      ]),
    ];
    $("#aside").innerHTML =
      `<section class="card pad"><div class="between">${heading("match", "相似历史问题")}<span class="pill violet">Top ${matches.length}</span></div>
      ${matches.map(matchCard).join("") || empty("未找到匹配的更早问题")}</section>
      <section class="card pad" id="review"> <div class="between">${heading("save", "人工复核")}${reviewed ? '<button class="flat small" data-action="reopen">重新打开</button>' : ""}</div>
      <div id="adoption" class="hint spaced" hidden></div><form id="reviewForm">${field("处理结论", `<select required id="decision"><option value="">请选择处理方式</option>${["duplicate", "needs_info", "escalate"].map((k) => `<option value="${k}">${labels[k]}</option>`).join("")}</select>`)}
      <div id="targetBox">${field("关联旧帖", `<select id="target"><option value="">请选择关联问题</option>${options.map((id) => `<option value="${id}">${num(id)} ${esc(all.get(id).title)}</option>`).join("")}</select>`)}</div>
      ${field("复核备注", `<textarea id="note" rows="2" placeholder="记录判断依据，方便之后复查">${esc(d.note)}</textarea>`)}
      <button class="primary full spaced" type="submit">${icon("check")}${reviewed ? "保存改判" : "保存复核"}</button><p class="hint spaced">仅保存到本地。GitHub 上的原帖不会被修改。</p></form></section>`;
    $("#decision").value = d.decision;
    $("#target").value = String(d.target);
    let lastSuggested = d.suggested ?? a.draft;
    function adoptionLabel() {
      const status = $("#adoption");
      status.hidden = !d.run_id;
      status.textContent = d.run_id
        ? "参考分诊记录 #" + d.run_id + "，请核对结论和回复草稿。"
        : "";
    }
    adoptionLabel();
    function update() {
      const reply = $("#draft");
      const decision = $("#decision").value,
        target = Number($("#target").value);
      const zh = /[\u3400-\u9fff]/.test(i.title + i.body);
      let suggestion = a.draft;
      if (decision === "duplicate" && target) {
        const ref = all.get(target).url || num(target);
        suggestion = zh
          ? `感谢反馈！这与 ${ref} 描述的问题相似。请确认是否为同一情况，如有差异，请补充复现步骤。`
          : `Thanks for the report! This looks related to ${ref}. Could you confirm whether it describes the same behavior, or share what differs in your example?`;
      } else if (decision === "escalate") {
        suggestion = zh
          ? "感谢反馈！我们会将现有信息交给研发进一步核查。"
          : "Thanks for the report. We will pass these details to the development team for further investigation.";
      }
      const changed = decision !== d.decision || target !== Number(d.target);
      if (
        changed &&
        (reply.value === lastSuggested || reply.value === d.suggested)
      )
        reply.value = suggestion;
      if (changed || !d.suggested) d.suggested = lastSuggested = suggestion;
      d.decision = $("#decision").value;
      d.target = Number($("#target").value) || null;
      d.note = $("#note").value;
      d.draft = $("#draft").value;
      $("#targetBox").hidden = d.decision !== "duplicate";
      $("#target").required = !$("#targetBox").hidden;
    }
    update();
    for (const s of ["#decision", "#target", "#note", "#draft"])
      $(s).oninput = update;
    agentPanel(i, agent, (run) => {
      if (
        (d.note || d.draft !== d.suggested) &&
        !window.confirm("用分诊建议替换当前结论、备注和回复草稿？")
      )
        return;
      $("#decision").value = run.decision;
      $("#target").value = run.target ? String(run.target) : "";
      $("#note").value = run.reason;
      d.run_id = run.run_id;
      update();
      $("#draft").value = d.draft = d.suggested = lastSuggested = run.draft;
      adoptionLabel();
      $("#review").scrollIntoView({ block: "nearest" });
      $("#decision").focus({ preventScroll: true });
      toast("已填入建议，请核对后保存");
    });
    $("#reviewForm").onsubmit = (e) => {
      e.preventDefault();
      update();
      save(false);
    };
  } catch (e) {
    if (ticket === nextRender) $("#detail").innerHTML = empty(esc(e.message));
  }
}

let saving = false;
async function save(reopen) {
  if (saving) return;
  const id = current,
    d = drafts.get(id);
  saving = true;
  try {
    await api("review", { id, ...d, decision: reopen ? "reopen" : d.decision });
    drafts.delete(id);
    await refresh();
    render();
    toast(reopen ? "已重新打开问题" : "复核已保存，可在复核记录中查看");
  } catch (e) {
    toast(e.message);
  } finally {
    saving = false;
  }
}
function dialog(title, html) {
  modal.innerHTML = `<div class="pad"><div class="between"><h2 id="dialog-title">${esc(title)}</h2><button class="flat" aria-label="关闭" data-action="close">${icon("close")}</button></div>${html}</div>`;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function preview(id) {
  const i = all.get(id),
    fromDesk = view() === "desk" && !!$("#decision");
  const panel = (item, title) =>
    `<section><div class="between"><span class="pill violet">${title}</span><span class="meta">${link(item.url, "原帖")}</span></div><div class="meta spaced">${num(item.id)} · ${esc(item.created.slice(0, 10))}</div><h2>${esc(item.title)}</h2><div class="body">${body(item.body)}</div></section>`;
  dialog(
    fromDesk ? "对照历史问题" : "历史问题",
    `<div class="compare ${fromDesk ? "twin" : ""}">${fromDesk ? panel(all.get(current), "当前问题") : ""}${panel(i, "历史问题")}</div>
    ${fromDesk ? `<div class="buttons"><button data-action="close">返回</button><button class="primary" data-choose="${id}">选为关联旧帖 ${icon("arrow")}</button></div>` : ""}`,
  );
}
function add(mode = "paste") {
  dialog(
    "导入 Issue",
    `<div class="seg spaced"><button data-mode="paste" class="${mode === "paste" ? "active" : ""}">粘贴问题</button><button data-mode="url" class="${mode === "url" ? "active" : ""}">GitHub 链接</button></div>
    <form id="importForm">${
      mode === "paste"
        ? field(
            "标题",
            '<input name="title" required maxlength="300" placeholder="例如，训练模型时出现 ValueError">',
          ) +
          field(
            "问题描述",
            '<textarea name="body" rows="6" placeholder="粘贴报错、运行环境或复现步骤，中英文均可"></textarea>',
          ) +
          '<p class="hint spaced">内容保存在本机，使用当前仓库的历史问题检索。</p>'
        : field(
            "公开 Issue 链接",
            `<input type="url" required name="url" placeholder="https://github.com/${esc(state.repo)}/issues/…">`,
          ) +
          `<p class="hint spaced">联网读取 ${esc(state.repo)} 的单条公开 Issue。已收录的编号使用本地快照。</p>`
    }
    <div role="alert" class="error"></div><div class="buttons"><button type="button" data-action="close">取消</button><button class="primary" type="submit">加入队列</button></div></form>`,
  );
  const form = $("#importForm");
  form.onsubmit = async (e) => {
    e.preventDefault();
    const button = form.querySelector("[type=submit]");
    button.disabled = true;
    button.textContent = "正在导入…";
    try {
      const { id } = await api(
        mode === "paste" ? "issue" : "import",
        Object.fromEntries(new FormData(form)),
      );
      await refresh();
      modal.close();
      goIssue(id);
      toast("已打开 " + num(id));
    } catch (err) {
      form.querySelector(".error").textContent = err.message;
    } finally {
      button.disabled = false;
      button.textContent = "加入队列";
    }
  };
}
function history() {
  main.innerHTML = `<div class="context between"><div><h1>复核记录</h1><p class="muted">共 ${state.reviews.length} 次操作 · 按本地保存时间倒序</p></div>
    <button data-action="export" ${state.reviews.length ? "" : "disabled"}>${icon("download")}导出 CSV</button></div><section class="card">${
      state.reviews
        .map(
          (r) => `<article class="record">
    <div class="between"><span class="flex"><span class="pill violet">${labels[r.decision]}</span><span class="num">${num(r.id)}</span></span><time class="muted">${esc(new Date(r.at).toLocaleString("zh-CN"))}</time></div>
    <p><button class="link" data-go="${r.id}">${esc(all.get(r.id).title)}</button></p>
    ${r.target ? `<button class="link" data-preview="${r.target}">关联 ${num(r.target)} · ${esc(all.get(r.target).title)}</button>` : ""}
    ${r.run_id ? `<p><button class="link small" data-run="${r.run_id}">查看分诊记录 #${r.run_id} ${icon("arrow")}</button></p>` : ""}
    ${r.note ? `<p>${esc(r.note)}</p>` : ""}${r.draft ? `<details><summary>查看当时的回复草稿</summary><p>${esc(r.draft)}</p></details>` : ""}</article>`,
        )
        .join("") || empty("保存第一条复核结论后，这里会显示操作记录。")
    }</section>`;
}
function download(name, rows) {
  const quote = (v) => {
    let s = String(v ?? "");
    if (typeof v === "string" && /^\s*[=+\-@\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  const url = URL.createObjectURL(
    new Blob(
      ["\ufeff", rows.map((row) => row.map(quote).join(",")).join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    ),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
function replayOutcome(row) {
  if (row.warning) return "异常转人工";
  if (row.target == null) return labels[row.decision] || "未关联";
  return (row.target === row.reference ? "命中 " : "建议关联 ") + num(row.target);
}
function mountReplays(reports, sampleCount) {
  const panel = $("#replays");
  const modes = { model: "模型 · 动态限制工具", baseline: "模型 · 基础流程", local: "本地规则" };
  const cases = new Map();
  for (const mode of Object.keys(modes)) {
    for (const row of reports[mode]?.rows || []) {
      if (!cases.has(row.query)) cases.set(row.query, row);
    }
  }
  if (!cases.size) {
    panel.innerHTML = '<p class="hint">暂无分诊回放报告。</p>';
    return;
  }
  const cards = Object.entries(modes).map(([mode, label]) => {
    const report = reports[mode];
    if (!report?.rows.length)
      return `<article><h3>${label}</h3><p class="muted">暂无运行记录</p></article>`;
    const s = report.summary;
    const model = report.rows[0].model;
    return `<article><div class="between"><h3>${label}</h3><span class="muted">${esc(model || "关键词与规则")}</span></div>
      <div class="replay-score"><strong>${esc(s.matched_reference)} / ${esc(s.completed)}</strong> 与参考旧帖一致</div>
      <p class="muted">建议关联 ${esc(s.suggested)} 条 · 异常转人工 ${esc(s.handoffs)} 条${s.completed < sampleCount ? " · 部分样本" : ""}</p>
      <button class="link" data-replay="${mode}"></button></article>`;
  }).join("");
  panel.innerHTML = `${heading("agent", "Agent 回放")}
    <p class="hint spaced">这组样本包含 ${sampleCount} 对经筛选的已知重复问题。分数表示最终建议命中参考旧帖的条数占已回放条数的比例。下方检索评测单独衡量候选排序。</p>
    <p class="hint spaced">两版模型使用相同的调用预算。新版先检索原帖，按已读记录限制可选编号，最后一次调用只允许提交建议。</p>
    <label class="replay-picker">查看案例<select id="replayCase">${Array.from(cases.values(), (row) =>
      `<option value="${esc(row.query)}">${esc(num(row.query))} · ${esc(row.title)}</option>`).join("")}</select></label>
    <div class="replay-grid">${cards}</div><p class="hint spaced" id="replayReference"></p>`;
  const picker = $("#replayCase");
  function selectCase() {
    const id = Number(picker.value);
    const sample = cases.get(id);
    $("#replayReference").innerHTML = `参考旧帖 ${esc(num(sample.reference))}　${link(sample.discussion, "查看公开讨论")}　回放使用已保存的记录，可离线查看。`;
    for (const button of panel.querySelectorAll("[data-replay]")) {
      const report = reports[button.dataset.replay];
      const row = report.rows.find((item) => item.query === id);
      button.disabled = !row;
      button.onclick = null;
      button.innerHTML = row
        ? `${esc(num(id))} · ${esc(replayOutcome(row))} · 查看过程 ${icon("arrow")}`
        : "该案例暂无记录";
      if (row) button.onclick = () => dialog(
        num(id) + " · " + modes[button.dataset.replay],
        `<p class="spaced">${esc(row.title)}</p>
        <p class="hint spaced">参考旧帖 ${esc(num(row.reference))}　${link(row.discussion, "查看公开讨论")}</p>
        ${runSummary({ ...row, at: report.at }, true, true)}`,
      );
    }
  }
  picker.onchange = selectCase;
  selectCase();
}
async function evaluation() {
  main.innerHTML =
    '<div class="context"><h1>历史评测</h1></div><p>正在逐条回放历史样本…</p>';
  const [result, reports] = await Promise.all([
    evaluated || api("eval"),
    api("replays").catch(() => null),
  ]);
  evaluated = result;
  if (view() !== "eval") return;
  const external = result.rows.filter((r) => r.github);
  const githubHits = external.filter((r) =>
    r.github.ids.includes(r.target),
  ).length;
  const bars = [
    ["hit1", "首位命中率", "Hit@1"],
    ["hit3", "前三命中率", "Hit@3"],
    ["mrr", "平均倒数排名", "MRR@3"],
  ];
  const list = (ids, t) =>
    ids
      .map(
        (id) =>
          `<button class="flat small ${id === t ? "hit" : ""}" data-preview="${id}">${id === t ? "✓ " : ""}${num(id)}</button>`,
      )
      .join(" ") || "无匹配";
  main.innerHTML = `<div class="context between"><div><h1>历史评测</h1><p class="muted">${esc(state.repo)} · 固定快照 · ${result.n} 对有公开关联记录的问题</p></div>
    </div>
    <section class="card pad" id="replays"></section>
    <div class="context between retrieval-title">${heading("match", "候选检索评测")}<button data-action="eval-export">${icon("download")}导出检索结果</button></div>
    <div class="bars">${bars
      .map(
        ([key, label, abbr]) =>
          `<section class="card pad"><div class="between"><h3>${label}</h3><span class="mono muted">${abbr}</span></div>${[
            "baseline",
            "hybrid",
          ]
            .map((method) => {
              const score = result[method][key];
              return `<div class="between spaced"><span>${method === "baseline" ? "关键词交集" : "加权检索"}</span><span class="metric">${key === "mrr" ? score.toFixed(3) : (100 * score).toFixed(1) + "%"}</span></div><div class="track"><i class="${method === "hybrid" ? "hyb" : ""}" style="width:${score * 100}%"></i></div>`;
            })
            .join("")}</section>`,
      )
      .join("")}</div>
    <section class="card pad"><h3>如何读这组结果</h3><p class="hint spaced">对每条样本，仅在快照中比它更早的问题里检索。输入为标题和正文摘录，参考旧帖来自公开讨论。基线按共同关键词数量排序，加权检索使用 BM25、标题权重和标识符拆分。绿色勾号表示命中参考旧帖。MRR@3 对前三名分别计 1、1/2、1/3 分，未命中计 0 分，再取平均。</p>
    <p class="hint">这里评估已知重复样本的排序能力。样本经过筛选，正文可能经过编辑，结果不能代表全仓库准确率。工作台中新导入的问题和人工改判不参与固定评测。</p></section>
    <section class="card spaced"><div class="pad">${heading("eval", "逐条回放")}</div><div class="table-wrap"><table><thead><tr><th>待判断问题</th><th>参考旧帖</th><th>关键词交集</th><th>加权检索</th><th>公开讨论</th></tr></thead><tbody>
    ${result.rows.map((r) => `<tr><td><button class="link" data-go="${r.query}" title="${esc(all.get(r.query).title)}">${num(r.query)}</button></td><td><button class="link" data-preview="${r.target}">${num(r.target)}</button></td><td>${list(r.baseline, r.target)}</td><td>${list(r.hybrid, r.target)}</td><td>${link(r.evidence, "讨论")}</td></tr>`).join("")}</tbody></table></div></section>
    ${
      external.length
        ? `<section class="card spaced"><div class="pad">${heading("github", "GitHub 关键词搜索快照")}<p class="spaced">${external.length} 条查询中，前 3 条结果命中参考旧帖 ${githubHits} 次。</p>
    <p class="hint">取标题中最长的两个有效词，限定同仓库、标题或正文、创建时间早于当前问题，按 GitHub 默认相关性排序。搜索覆盖整个公开仓库，候选范围与本地评测不同。下方保存的是查询时的结果，重新搜索可能变化。</p></div>
    <div class="table-wrap"><table><thead><tr><th>问题</th><th>搜索词</th><th>GitHub 返回的前三项</th><th>采集日期（UTC）</th></tr></thead><tbody>${external.map((r) => `<tr><td>${num(r.query)}</td><td>${link(r.github.url, esc(r.github.terms.join(" ")))}</td><td>${r.github.ids.map((id) => link("https://github.com/" + state.repo + "/issues/" + id, (id === r.target ? "✓ " : "") + num(id))).join("　") || "无结果"}</td><td>${esc(r.github.at.slice(0, 10))}</td></tr>`).join("")}</tbody></table></div></section>`
        : ""
    }`;
  if (reports) mountReplays(reports, result.n);
  else $("#replays").innerHTML = '<p class="hint">分诊回放报告加载失败，请刷新重试。</p>';
}
async function render() {
  ++nextRender;
  const page = view();
  $("#add").hidden = page === "support";
  $("nav").innerHTML = Object.entries(navs)
    .map(
      ([key, title]) =>
        `<a href="#${key}" ${page === key ? 'class="active" aria-current="page"' : ""}>${icon(key)}${title}</a>`,
    )
    .join("");
  document.title = "IssueDesk Agent · " + navs[page];
  try {
    if (page === "support") await supportDesk.open();
    else if (page === "desk") desk();
    else if (page === "history") history();
    else await evaluation();
  } catch (e) {
    main.innerHTML = empty(esc(e.message));
  }
}
document.addEventListener("click", async (e) => {
  const button = e.target.closest("button");
  if (!button) return;
  const d = button.dataset;
  if (d.select) {
    current = Number(d.select);
    renderQueue();
    detail();
    if (matchMedia("(max-width:710px)").matches)
      $("#detail").scrollIntoView({ block: "start" });
    return;
  }
  if (d.go) return goIssue(Number(d.go));
  if (d.tab) {
    tab = d.tab;
    syncSelection();
    return;
  }
  if (d.run) {
    try {
      const run = await api("run?id=" + d.run);
      dialog(num(run.issue_id) + " · 分诊记录", runSummary(run, true));
    } catch (err) {
      toast(err.message);
    }
    return;
  }
  if (d.preview) return preview(Number(d.preview));
  if (d.mode) return add(d.mode);
  if (d.choose) {
    $("#decision").value = "duplicate";
    $("#target").value = d.choose;
    $("#decision").oninput();
    modal.close();
    $("#review").scrollIntoView({ block: "nearest" });
    $("#note").focus();
    return;
  }
  switch (d.action) {
    case "close":
      modal.close();
      break;
    case "expand": {
      const folded = $("#body").classList.toggle("fold");
      button.innerHTML = folded
        ? "展开全文 " + icon("down")
        : "收起全文 " + icon("up");
      break;
    }
    case "copy":
      try {
        await navigator.clipboard.writeText($("#draft").value);
        toast("已复制回复草稿");
      } catch {
        $("#draft").select();
        toast("已选中草稿，请手动复制");
      }
      break;
    case "reopen":
      save(true);
      break;
    case "model-help":
      dialog(
        "启用模型决策",
        `<p class="spaced">选择支持工具调用的 Chat Completions 兼容服务。在启动工作台的终端配置以下环境变量，然后重启服务。</p>
        <p class="spaced"><code>ISSUEDESK_BASE_URL</code>　服务地址，包含 API 版本路径</p>
        <p class="spaced"><code>ISSUEDESK_MODEL</code>　服务提供的模型名称</p>
        <p class="spaced"><code>ISSUEDESK_API_KEY</code>　服务要求身份验证时填写</p>
        <p class="spaced">选择「模型决策」并开始分诊后，服务会向该模型发送当前问题和候选旧帖的摘录。完整示例见项目 README。</p>`,
      );
      break;
    case "about":
      dialog(
        "数据与处理方式",
        `<p class="spaced">演示队列来自 ${esc(state.repo)} 的公开历史问题，使用整理过的标题和正文摘录。这里的待复核、改判和重新打开都是本地状态，与 GitHub 当前状态独立。</p><p class="spaced">相似问题按本地文本检索排序，词条展示共同线索。信息检查和回复草稿由规则生成，可能遗漏上下文，请核对原帖。历史评测可查看 ${state.pairsCount} 对样本和对应讨论。</p><p class="spaced">数据写入本机 SQLite。通过链接导入会访问 GitHub。分诊助手默认使用本地规则，选择模型决策并运行时，会将问题与候选旧帖摘录发送给配置的模型。你可以复制回复或导出复核记录。</p>`,
      );
      break;
    case "export":
      download("reviews.csv", [
        [
          "问题",
          "标题",
          "结论",
          "关联旧帖",
          "备注",
          "草稿",
          "保存时间",
          "参考分诊记录",
        ],
        ...state.reviews.map((r) => [
          r.id,
          all.get(r.id).title,
          labels[r.decision],
          r.target,
          r.note,
          r.draft,
          r.at,
          r.run_id,
        ]),
      ]);
      break;
    case "eval-export":
      download("evaluation.csv", [
        [
          "问题",
          "参考旧帖",
          "关键词前三",
          "加权前三",
          "证据",
          "GitHub 搜索词",
          "GitHub 前三",
        ],
        ...evaluated.rows.map((r) => [
          r.query,
          r.target,
          r.baseline.join(" "),
          r.hybrid.join(" "),
          r.evidence,
          r.github?.terms.join(" "),
          r.github?.ids.join(" "),
        ]),
      ]);
      break;
  }
});
$("#add").innerHTML = icon("add") + "导入 Issue";
$("#add").onclick = () => add();
window.addEventListener("hashchange", () => {
  modal.close();
  render();
  window.scrollTo(0, 0);
});
refresh()
  .then(() => {
    current = queue().find((i) => !done(i.id))?.id;
    render();
  })
  .catch((e) => {
    main.innerHTML = empty("无法读取本地数据。" + esc(e.message));
  });
