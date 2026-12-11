"use strict";

// Fault support and GitHub triage have separate queues and review histories.
const supportDesk = (() => {
  const statuses = {
    open: "待处理",
    needs_info: "待补充",
    escalated: "已转交",
    resolved: "已解决",
  };
  const kinds = {
    doc: "技术文档",
    code: "项目代码",
    log: "运行日志",
    case: "已解决案例",
  };
  const symbols = { doc: "file", code: "code", log: "terminal", case: "ok" };
  const fields = {
    cause: "确认原因",
    fix: "处理方法",
    verification: "验证结果",
    note: "处理备注",
  };
  const remembered = new Map(),
    writing = new Map(),
    answers = new Map(),
    diagnosisErrors = new Map(),
    selectedModes = new Map(),
    running = new Set();
  let store,
    projectId,
    ticketId,
    details,
    runId,
    request = 0;
  let filter = "all",
    query = "",
    libFilter = "all",
    libQuery = "",
    mode = "local";
  const project = () => store.projects.find((p) => p.id === projectId);
  const tickets = () => store.tickets.filter((t) => t.project === projectId);
  const sources = () => store.sources.filter((s) => s.project === projectId);
  const ticket = () => tickets().find((t) => t.id === ticketId);
  const selectedRun = () => details?.runs.find((r) => r.id === runId);
  const stamp = (s) =>
    s ? new Date(s).toLocaleString("zh-CN", { hour12: false }) : "";
  const when = (s) => esc(stamp(s));
  const badge = (s) =>
    `<span class="pill dot ${{ resolved: "green", needs_info: "amber", escalated: "violet", open: "sd-open" }[s] || ""}">${esc(statuses[s] || s)}</span>`;
  const sim = (item) =>
    item.simulated ? '<span class="pill sd-sim">模拟数据</span>' : "";
  const btn = (action, title, i = "", cls = "", extra = "") =>
    `<button type="button" data-sd="${action}" class="${cls}" ${extra}>${i ? icon(i) : ""}${title}</button>`;
  const option = (value, label, active) =>
    `<option value="${esc(value)}" ${active === value ? "selected" : ""}>${esc(label)}</option>`;
  const pill = (kind) =>
    `<span class="pill">${icon(symbols[kind] || "file")}${esc(kinds[kind] || kind)}</span>`;
  const searchInput = (id, value, label) =>
    `<div class="search">${icon("search")}<input type="search" id="${id}" aria-label="${label}" placeholder="${label}" value="${esc(value)}"></div>`;
  const textArea = (
    name,
    value,
    limit,
    rows,
    placeholder = "",
    required = false,
  ) =>
    `<textarea name="${name}" maxlength="${limit}" rows="${rows}" placeholder="${esc(placeholder)}" ${required ? "required" : ""}>${esc(value)}</textarea>`;
  const resultText = (r) =>
    Object.entries(fields)
      .filter(([key]) => r?.[key])
      .map(([key, label]) => `${label}\n${r[key]}`)
      .join("\n\n");
  const safeUrl = (url) =>
    /^https:\/\/github\.com\/[^\s]+$/i.test(url || "") ? url : "";
  const sourceLink = (url) => (safeUrl(url) ? link(url, "在 GitHub 查看") : "");
  const currentKey = () => ticketId + "/" + ticket()?.revision;
  const active = () => view() === "support";
  const activeRequest = (n) => active() && n === request;
  const visible = () =>
    tickets().filter(
      (t) =>
        (filter === "all" || t.status === filter) &&
        ("#" + t.id + " " + t.title + " " + t.body + " " + t.logs)
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    );

  function chooseTicket() {
    const rows = tickets();
    if (!rows.some((t) => t.id === ticketId)) {
      ticketId = remembered.get(projectId);
      if (!rows.some((t) => t.id === ticketId)) {
        ticketId =
          rows.filter((t) => t.status === "open").sort((a, b) => a.id - b.id)[0]
            ?.id ?? rows[0]?.id;
      }
    }
    remembered.set(projectId, ticketId);
  }
  async function open(preferred = {}) {
    const serial = ++request;
    const data = await api("support");
    if (!activeRequest(serial)) return;
    store = data;
    projectId = preferred.project ?? projectId;
    if (!project()) projectId = store.projects[0]?.id;
    if (preferred.ticket != null) ticketId = preferred.ticket;
    chooseTicket();
    main.innerHTML = `<div id="support">
     <div class="sd-toolbar between">
       <div class="sd-project flex">${icon("folder")}
         <select aria-label="当前项目" id="projectSelect">${store.projects.map((p) => option(p.id, p.name, projectId)).join("")}</select>
         ${btn("project", "新建项目", "add", "flat small")}
       </div>
       <div class="flex">${btn("library", "知识库", "book", "", "id=knowledgeBase")}${btn("ticket", "新建工单", "add", "primary", "id=newTicket")}</div>
     </div>
     <div class="sd-grid">
       <section class="card sd-queue"><div class="queue-head"><div class="between">${heading("inbox", "支持工单")}<span class="pill violet">${tickets().length}</span></div>
       ${searchInput("ticketSearch", query, "搜索工单、现象或日志")}
       <select id="statusFilter" aria-label="按处理状态筛选">${Object.entries({
         all: "全部状态",
         ...statuses,
       })
         .map(([k, v]) => option(k, v, filter))
         .join("")}</select></div>
       <div class="queue" id="ticketQueue"></div></section>
       <div class="col" id="ticketDetail"></div><aside class="col" id="ticketAside"></aside>
     </div></div>`;
    $("#projectSelect").onchange = (e) => {
      projectId = Number(e.target.value);
      ticketId = undefined;
      query = libQuery = "";
      filter = libFilter = "all";
      refreshPage();
    };
    $("#ticketSearch").oninput = (e) => {
      query = e.target.value;
      paintQueue();
    };
    $("#statusFilter").onchange = (e) => {
      filter = e.target.value;
      paintQueue();
    };
    await showTicket(preferred.run);
  }
  async function refreshPage(preferred) {
    try {
      await open(preferred);
    } catch (e) {
      toast(e.message);
    }
  }
  function paintQueue() {
    $("#ticketQueue").innerHTML =
      visible()
        .map(
          (
            t,
          ) => `<button class="item ${t.id === ticketId ? "active" : ""}" data-sd="select" data-ticket="${t.id}" aria-pressed="${t.id === ticketId}">
       <span class="meta"><span class="num">#${t.id}</span>${badge(t.status)}</span>
       <span class="name">${esc(t.title)}</span>
       <span class="sd-item-detail">${t.simulated ? "模拟工单 · " : ""}${t.logs ? "含运行日志" : "未附日志"}</span></button>`,
        )
        .join("") || empty("没有匹配的工单");
  }
  function libraryItems() {
    return [
      ...sources(),
      ...tickets()
        .filter((t) => t.status === "resolved" && t.resolution)
        .map((t) => ({
          ...t,
          kind: "case",
          text: [t.body, resultText(t.resolution)].join("\n\n"),
          builtin: true,
        })),
    ];
  }
  function resourcePanel() {
    const items = libraryItems();
    return `<section class="card pad sd-resources"><div class="between">${heading("book", "项目知识库")}${btn("library", "查看全部", "", "link small")}</div>
    ${project()?.repo ? `<p class="hint spaced">${icon("github")} ${esc(project().repo)}</p>` : ""}
    <div class="sd-counts">${["doc", "code", "case"].map((k) => btn("library", `<b>${items.filter((i) => i.kind === k).length}</b>${kinds[k]}`, "", "", "data-kind=" + k)).join("")}</div>
    ${btn("source", "添加文档或代码", "add", "full small")}</section>`;
  }
  async function showTicket(preferredRun) {
    const serial = ++request,
      t = ticket();
    details = null;
    runId = null;
    paintQueue();
    $("#ticketAside").innerHTML = resourcePanel();
    if (!t) {
      $("#ticketDetail").innerHTML =
        `<section class="card pad">${empty("这个项目还没有工单。")}${btn("ticket", "记录第一个问题", "add", "full")}</section>`;
      return;
    }
    $("#ticketDetail").innerHTML = `<article class="card pad sd-ticket">
      <div class="between"><div class="meta"><span class="num">#${t.id}</span>${badge(t.status)}${sim(t)}</div><span class="hint">${when(t.at)}</span></div>
      <h1>${esc(t.title)}</h1><p class="hint">用户陈述</p><p class="sd-text">${esc(t.body || "暂无现象描述")}</p>
      <div id="ticketTurns"></div>
      <div class="between sd-log-header">${heading("terminal", "运行日志")}<div class="flex">
        ${btn("tail", "查看实时日志", "", "link small")}
        ${btn("logs", t.logs ? "查看或更新" : "添加日志", "", "link small", "id=editLogs")}</div>
      </div>
      ${t.logs ? `<pre class="sd-log" tabindex="0" aria-label="日志末尾片段">${esc(t.logs.slice(-3500).split("\n").slice(-12).join("\n"))}</pre>` : '<p class="hint">没有日志也可以开始诊断。先描述现象，再按提示补充信息。若有报错原文，可在这里添加脱敏日志。</p>'}
      ${t.resolution && t.status === "resolved" ? `<details class="sd-resolved" open><summary>已验证的解决方案</summary><p class="sd-text">${esc(resultText(t.resolution))}</p></details>` : ""}
    </article><section class="card pad sd-agent" id="diagnosis"><p role="status">读取诊断记录…</p></section>`;
    const log = $(".sd-log");
    if (log) log.scrollTop = log.scrollHeight;
    const response = await api("support/detail?id=" + t.id);
    if (!activeRequest(serial)) return;
    details = response;
    $("#ticketTurns").innerHTML = turnHistory(details.turns, "工单问答");
    runId =
      details.runs.find((r) => r.id === preferredRun)?.id ??
      details.runs[0]?.id;
    mode = store.model.available
      ? (selectedModes.get(t.id) ?? details.runs[0]?.mode ?? (store.local_model ? "model" : "local"))
      : "local";
    paintReport();
    $("#ticketAside").insertAdjacentHTML("beforeend", reviewPanel());
    connectReview();
  }
  function citedText(text, report) {
    const ids = new Set(report.evidence.map((e) => e.id));
    return esc(text).replace(/\[([A-Z]\d+(?:\.\d+)?)\]/g, (tag, id) =>
      ids.has(id)
        ? btn(
            "citation",
            tag,
            "",
            "link sd-cite",
            `data-ref="${id}" aria-label="查看证据 ${id}"`,
          )
        : tag,
    );
  }
  function pointList(lines, report) {
    return `<ol>${lines.map((x) => `<li>${citedText(x, report)}</li>`).join("")}</ol>`;
  }
  function turnHistory(turns, title) {
    if (!turns?.length) return "";
    return `<details class="sd-turns"><summary>${title} · ${turns.length} 轮
      <span class="sd-last-answer">最近补充 · ${esc(turns[turns.length - 1].answer)}</span></summary>
      ${turns.map((t, i) => `<article>
        <div class="meta">第 ${i + 1} 轮 · ${when(t.at)} · 记录 #${esc(t.run_id)}</div>
        <p class="sd-text"><b>助手追问</b> ${esc(t.question)}</p>
        <p class="sd-text"><b>用户补充</b> ${esc(t.answer)}</p>
      </article>`).join("")}</details>`;
  }
  function basisLabel(r) {
    const hasLog = r.evidence.some((e) => e.kind === "log");
    const hasRef = r.evidence.some((e) => e.kind !== "log");
    const basis = r.basis || (hasLog ? (hasRef ? "mixed" : "log") : (hasRef ? "reference" : "statement"));
    return {
      statement: "仅有用户陈述",
      reference: "用户陈述与项目资料",
      log: "用户陈述与运行日志",
      mixed: "用户陈述、日志与项目资料",
    }[basis] || "待核对";
  }
  function followupPanel(r) {
    const question = r.questions?.[0];
    if (!question) return "";
    const draft = answers.get(r.id) || "";
    if (!Array.isArray(details.turns) || r.revision !== ticket().revision)
      return `<h3>当时的追问</h3>${pointList(r.questions, r)}
        ${draft ? `<p class="hint">该版本有未提交的回答，可复制到最新报告继续补充。</p>
          <p class="sd-text">${esc(draft)}</p>` : ""}`;
    const busy = running.has(ticketId);
    return `<form class="sd-followup" id="followupForm">
      <h3>继续排查 · 第 ${(details.turns.length + 1)} 轮</h3>
      <label for="followupAnswer" class="sd-text">${esc(question)}</label>
      ${r.questions.length > 1 ? `<details><summary>其他可补充的信息</summary>${pointList(r.questions.slice(1), r)}</details>` : ""}
      <textarea id="followupAnswer" name="answer" aria-describedby="followupHint" maxlength="4000" rows="3" required ${busy ? "disabled" : ""}
        placeholder="描述你实际看到的现象或已尝试的操作。不确定的部分可以留空。">${esc(draft)}</textarea>
      <p class="hint" id="followupHint">回答会作为用户陈述保存。助手将结合前面的问答再次检索本项目。请勿填写密钥或个人信息。</p>
      <div class="buttons"><button id="sendFollowup" class="primary" ${busy ? "disabled" : ""}>${icon("arrow")}提交并继续诊断</button></div>
    </form>`;
  }
  function reportHtml(r) {
    return `<div class="sd-report">
      <div class="meta">${r.mode === "model" ? esc(r.model) : "本地规则"} · ${when(r.at)} · 记录 #${r.id}</div>
      ${r.revision !== ticket().revision ? '<p class="sd-note">这是早期工单版本的记录。如需继续回答，请选择当前版本的报告或重新诊断。</p>' : ""}
      ${r.warning ? `<p class="sd-note" role="alert">${esc(r.warning)}</p>` : ""}
      <div class="sd-basis"><span class="pill violet">${basisLabel(r)}</span><span class="hint">本次分析供排查，原因待人工核实</span></div>
      ${r.revision !== ticket().revision ? turnHistory(r.turns, "生成本报告时的问答") : ""}
      ${r.hypothesis
        ? `<h3>初步推测（待验证）</h3><p class="sd-text">${esc(r.hypothesis)}</p>`
        : `<h3>诊断摘要</h3><p class="sd-text">${citedText(r.summary, r)}</p>
           <h3>排查方向</h3><p class="sd-text">${citedText(r.cause || "待进一步核查", r)}</p>`}
      ${r.actions?.length ? "<h3>先检查这一步</h3>" + pointList(r.actions.slice(0, 1), r) : ""}
      ${followupPanel(r)}
      ${r.actions?.length > 1 ? "<h3>其他排查建议</h3>" + pointList(r.actions.slice(1), r) : ""}
      <h3>可核对的材料 · ${r.evidence.length}</h3>
      ${
        r.evidence
          .map(
            (
              e,
            ) => `<details class="sd-proof" data-proof="${esc(e.id)}" ${r.citations.includes(e.id) ? "open" : ""}>
       <summary><span class="mono">${esc(e.id)}</span> ${esc(kinds[e.kind] || e.kind)} · ${esc(e.title)} ${sim(e)}
       ${r.citations.includes(e.id) ? '<span class="pill violet">已引用</span>' : ""}</summary>
       <pre>${esc(e.quote)}</pre>${sourceLink(e.url)}</details>`,
          )
          .join("") || '<p class="hint">暂未找到相关日志、文档、源码或历史案例。可以继续回答追问，或添加资料后重新诊断。</p>'
      }
      <details class="sd-trace"><summary>执行记录 · ${r.steps.length} 步</summary>
        <ol>${r.steps.map((s) => `<li><code>${esc(s.tool)}</code> ${esc(s.summary)}</li>`).join("")}</ol>
      </details>
      ${r.reply ? `<div class="between sd-reply"><h3>建议回复</h3>${btn("copy", "复制回复", "copy", "link small")}</div><p class="sd-text" id="replyText">${esc(r.reply)}</p>` : ""}
      <div class="buttons">${btn("export", "导出报告", "download", "", "id=exportReport")}
      ${r.revision === ticket().revision ? btn("adopt", r.evidence.length ? "填入处理表" : "填入处理备注", "arrow", "primary", "id=adoptDiagnosis") : ""}</div>
    </div>`;
  }
  function paintReport() {
    const r = selectedRun(),
      busy = running.has(ticketId);
    $("#diagnosis").innerHTML =
      `<div class="between sd-head">${heading("agent", "故障诊断助手")}
      <div class="flex"><select id="diagnosisMode" aria-label="诊断方式" ${busy ? "disabled" : ""}>
       ${option("local", "本地规则", mode)}<option value="model" ${mode === "model" ? "selected" : ""} ${store.model.available ? "" : "disabled"}>${store.model.available ? "模型诊断" : "模型未配置"}</option></select>
       ${btn("diagnose", busy ? "诊断中…" : r ? "重新诊断" : "开始诊断", "play", "primary", "id=runDiagnosis " + (busy ? "disabled" : ""))}
      </div></div>
      <p class="hint spaced" id="diagHint"></p>
      ${!Array.isArray(details.turns) ? '<p class="sd-note" role="alert">当前服务尚未支持多轮问答。请关闭旧工作台服务，重新运行 start-model.bat 或 start.bat，再刷新页面。</p>' : ""}
      ${diagnosisErrors.has(ticketId) ? `<p class="error" role="alert">${esc(diagnosisErrors.get(ticketId))}</p>` : ""}
      ${busy ? '<p class="spaced" role="status">正在分析工单并核对项目资料，完成后将在此显示报告。</p>' : ""}
      ${details.runs.length > 1 ? `<select class="spaced" id="runHistory" aria-label="选择历史报告">${details.runs.map((x) => option(x.id, "记录 #" + x.id + " · " + when(x.at) + " · " + (x.mode === "model" ? x.model : "本地规则"), runId)).join("")}</select>` : ""}
      ${r ? reportHtml(r) : ""}`;
    function hint() {
      $("#diagHint").textContent =
        mode === "model"
          ? "使用 " +
            store.model.model +
            (store.local_model ? "。在本机分析工单、问答和相关资料。" :
              "。工单、问答和相关资料会发送给配置的模型服务，请先核对内容。")
          : "在本机检索日志、技术文档、代码和已解决案例，按规则生成诊断建议。";
    }
    hint();
    const form = $("#followupForm");
    if (form) {
      const input = form.elements.answer;
      input.oninput = () => {
        input.setCustomValidity("");
        answers.set(r.id, input.value);
      };
      form.onsubmit = (e) => {
        e.preventDefault();
        if (!input.value.trim()) {
          input.setCustomValidity("请先填写需要补充的信息。");
          input.reportValidity();
          return;
        }
        diagnose({ run_id: r.id, answer: input.value.trim() });
      };
    }
    $("#diagnosisMode").onchange = (e) => {
      mode = e.target.value;
      selectedModes.set(ticketId, mode);
      hint();
    };
    if ($("#runHistory"))
      $("#runHistory").onchange = (e) => {
        runId = Number(e.target.value);
        paintReport();
      };
  }

  function reviewPanel() {
    const t = ticket(),
      prev = details.reviews[0];
    const draft = writing.get(currentKey()) || {
      status: t.status,
      ...(t.resolution || prev || {}),
      run_id: null,
    };
    const selected = writing.has(currentKey()) ? draft.status : t.status;
    return `<section class="card pad"><div class="between">${heading("save", "人工处理")}
      ${btn("reviews", "记录 " + details.reviews.length, "history", "link small")}</div>
      <form id="supportReview">
        ${field(
          "处理状态",
          `<select name="status">${Object.entries(statuses)
            .map(([k, v]) => option(k, v, selected))
            .join("")}</select>`,
        )}
        ${Object.entries(fields)
          .map(([key, label]) =>
            field(
              label,
              textArea(
                key,
                draft[key],
                4000,
                2,
                {
                  cause: "核实后填写具体原因",
                  fix: "记录实际执行的操作",
                  verification: "填写复测方法和结果",
                  note: "补充信息或交接给研发",
                }[key],
              ),
            ),
          )
          .join("")}
        <input type="hidden" name="run_id" value="${draft.run_id || ""}">
        <p class="hint spaced" id="resolutionHint"></p>
        <p class="error" role="alert"></p>
        <button class="primary full spaced" id="saveResolution">${icon("check")}保存处理结果</button>
      </form></section>`;
  }
  function reviewData() {
    const data = Object.fromEntries(new FormData($("#supportReview")));
    data.run_id = Number(data.run_id) || null;
    return data;
  }
  function reviewHint() {
    const data = reviewData();
    const resolved = data.status === "resolved";
    for (const key of ["cause", "fix", "verification"])
      $("#supportReview").elements[key].required = resolved;
    $("#resolutionHint").textContent =
      (data.run_id ? "已关联诊断 #" + data.run_id + "。" : "") +
      (resolved
        ? "请核实原因、处理方法和验证结果。保存后，其他工单可检索本案例。"
        : ticket().status === "resolved"
          ? "更改为未解决状态后，案例将退出知识库，历史记录可查。"
          : "问题解决后，填写原因、处理方法和验证结果，即可加入知识库。");
  }
  function connectReview() {
    const form = $("#supportReview"),
      t = ticket(),
      key = currentKey();
    reviewHint();
    form.oninput = () => {
      writing.set(key, reviewData());
      reviewHint();
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      const data = reviewData();
      const submit = form.querySelector("button");
      submit.disabled = true;
      try {
        await api("support/review", {
          id: t.id,
          revision: t.revision,
          ...data,
        });
        writing.delete(key);
        if (active() && ticketId === t.id) {
          filter = "all";
          await refreshPage();
        }
        toast(
          data.status === "resolved"
            ? "已保存，其他工单可检索此案例。"
            : "已保存处理记录。",
        );
      } catch (err) {
        form.querySelector(".error").textContent = err.message;
      } finally {
        submit.disabled = false;
      }
    };
  }
  function adopt() {
    const r = selectedRun(),
      form = $("#supportReview");
    if (!r || r.revision !== ticket().revision) return;
    if (!r.evidence.length) {
      const note = ["初步判断（待核实）", r.hypothesis || r.cause, ...r.actions, ...r.questions].join("\n");
      const previous = form.elements.note.value.trim();
      const next = previous.includes(note) ? previous : [previous, note].filter(Boolean).join("\n\n");
      if (next.length > 4000) return toast("备注超过 4000 字，请手动摘录需要保留的内容。");
      form.elements.note.value = next;
      form.elements.run_id.value = r.id;
      form.dispatchEvent(new Event("input"));
      form.elements.note.focus();
      toast("初步建议已填入处理备注。确认原因和处理方法请在核实后填写。");
      return;
    }
    if (
      (form.elements.cause.value || form.elements.fix.value) &&
      !confirm("使用诊断建议替换表中的原因和处理方法？请根据实际结果修订。")
    )
      return;
    form.elements.cause.value = (r.cause || "").slice(0, 4000);
    form.elements.fix.value = r.actions.join("\n").slice(0, 4000);
    form.elements.run_id.value = r.id;
    form.dispatchEvent(new Event("input"));
    form.elements.cause.focus();
    toast("请核对建议，填写实际处理方法和验证结果后保存。");
  }
  function exportReport() {
    const r = selectedRun(),
      t = ticket();
    const lines = [
      "# " + t.title,
      project().name + " · 工单 #" + t.id + (t.simulated ? " · 模拟工单" : ""),
      "## 用户陈述",
      t.body,
      ...(r.turns || []).flatMap((turn, i) => [
        "### 第 " + (i + 1) + " 轮 · " + stamp(turn.at) + " · 记录 #" + turn.run_id,
        "助手追问\n\n" + turn.question,
        "用户补充\n\n" + turn.answer,
      ]),
      "## 诊断记录 #" + r.id,
      stamp(r.at) +
        " · " +
        (r.mode === "model" ? r.model : "本地规则") +
        " · 工单版本 " +
        r.revision,
      r.warning || "",
      "分析依据 · " + basisLabel(r) + "。故障原因待人工核实。",
      r.summary,
      ...(r.hypothesis ? ["## 模型推测（待验证）", r.hypothesis] : []),
      "## 排查方向",
      r.cause,
      "## 排查建议",
      ...r.actions.map((x) => "- " + x),
      "## 待补充",
      ...r.questions.map((x) => "- " + x),
      "## 可核对的材料",
      r.evidence.length ? "" : "本次仅依据用户陈述。",
      ...r.evidence.map((e) =>
        [
          e.id +
            " · " +
            e.title +
            (e.simulated ? "（模拟）" : "") +
            (r.citations.includes(e.id) ? "（引用）" : ""),
          e.quote,
          safeUrl(e.url),
        ]
          .filter(Boolean)
          .join("\n"),
      ),
      "## 执行记录",
      ...r.steps.map((s) => "- " + s.tool + " · " + s.summary),
      "## 建议回复",
      r.reply,
      "## 当前人工处理状态",
      statuses[t.status],
      resultText(t.resolution),
      ...details.reviews.map((v) =>
        [
          "### " +
            stamp(v.at) +
            " · " +
            statuses[v.status] +
            (v.run_id ? " · 关联诊断 #" + v.run_id : ""),
          resultText(v),
        ].join("\n"),
      ),
    ];
    const url = URL.createObjectURL(
      new Blob([lines.filter(Boolean).join("\n\n")], {
        type: "text/markdown;charset=utf-8",
      }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "IssueDesk-" + t.id + "-run-" + r.id + ".md";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  function showReviews() {
    dialog(
      "人工处理记录",
      details.reviews
        .map(
          (v) => `<article class="sd-record">
      <div class="meta">${badge(v.status)}${when(v.at)}${v.run_id ? btn("pastRun", "诊断 #" + v.run_id, "", "link small", "data-id=" + v.run_id) : ""}</div>
      <p class="sd-text">${esc(resultText(v))}</p></article>`,
        )
        .join("") || empty("尚未保存人工处理记录"),
    );
  }
  function library() {
    dialog(
      "项目知识库",
      `<div class="sd-library">
      <div class="between spaced"><span>${esc(project().name)}</span>${btn("source", "添加资料", "add", "primary")}</div>
      ${searchInput("librarySearch", libQuery, "搜索标题、内容或已验证的处理方法")}
      <select id="libraryFilter" aria-label="资料类型">${Object.entries({
        all: "全部资料",
        doc: kinds.doc,
        code: kinds.code,
        case: kinds.case,
      })
        .map(([k, v]) => option(k, v, libFilter))
        .join("")}</select>
      <div id="sourceList"></div></div>`,
    );
    function paint() {
      $("#sourceList").innerHTML =
        libraryItems()
          .filter(
            (i) =>
              (libFilter === "all" || i.kind === libFilter) &&
              (i.title + " " + i.text)
                .toLowerCase()
                .includes(libQuery.trim().toLowerCase()),
          )
          .map(
            (i) =>
              `<details class="sd-resource"><summary>${pill(i.kind)} ${esc(i.title)} ${sim(i)}</summary>
        <pre>${esc(i.text)}</pre><div class="between">${sourceLink(i.url)}
        ${i.kind === "case" ? btn("select", "打开工单 #" + i.id, "arrow", "link", "data-ticket=" + i.id) : i.builtin ? "" : btn("remove", "移除资料", "", "flat small", "data-id=" + i.id)}</div></details>`,
          )
          .join("") || empty("当前筛选下没有资料");
    }
    $("#librarySearch").oninput = (e) => {
      libQuery = e.target.value;
      paint();
    };
    $("#libraryFilter").onchange = (e) => {
      libFilter = e.target.value;
      paint();
    };
    paint();
  }
  const uploader = (name) =>
    `<label class="field sd-uploader">从本机读取 UTF-8 文本文件<input type="file" data-upload="${name}"></label>`;
  function edit(kind) {
    const t = ticket(),
      pid = projectId;
    const title = field(
      "标题",
      '<input name="title" required maxlength="180">',
    );
    const forms = {
      project: [
        "新建项目",
        field("项目名称", '<input name="name" required maxlength="80">') +
          field(
            "GitHub 仓库（可选）",
            '<input name="repo" placeholder="owner/repo">',
          ),
      ],
      ticket: [
        "新建支持工单",
        title +
          field(
            "故障现象（可选）",
            textArea(
              "body",
              "",
              20000,
              5,
              "描述环境、发生时间、预期和实际表现",
            ),
          ) +
          field(
            "运行日志（可选）",
            textArea("logs", "", 64000, 5, "粘贴出错前后的日志片段"),
          ) +
          '<p class="hint spaced">没有日志也可以开始诊断，后续可直接回答助手的追问。请先移除密钥和个人信息。</p>' +
          uploader("logs"),
      ],
      logs: [
        "查看或更新日志",
        field(
          "当前日志",
          textArea("logs", t?.logs, 64000, 14, "可补充现象、报错和时间信息"),
        ) +
          uploader("logs") +
          '<p class="hint spaced">选择文件会替换输入框中的文本。保存后请重新诊断。</p>',
      ],
      source: [
        "添加项目资料",
        field(
          "资料种类",
          '<select name="kind"><option value="doc">技术文档</option><option value="code">项目代码</option></select>',
        ) +
          field(
            "导入方式",
            '<select id="sourceMethod"><option value="text">粘贴内容或选择文件</option><option value="github">GitHub 公开文件链接</option></select>',
          ) +
          `<fieldset id="sourceText">${title}${field("正文", textArea("text", "", 200000, 9, "粘贴操作手册、排查说明或代码片段", true))}${uploader("text")}</fieldset>
        <fieldset id="sourceGithub" hidden disabled>${field("GitHub 文件链接", '<input type="url" name="url" required placeholder="https://github.com/owner/repo/blob/main/file.py">')}<p class="hint spaced">填写公开仓库中的文本文件链接，可在末尾添加 #L12-L34 选取行。已绑定仓库的项目只接收本仓库文件。</p></fieldset>`,
      ],
    };
    const [label, content] = forms[kind];
    dialog(
      label,
      `<form id="supportEdit">${content}<p class="error spaced" role="alert"></p><div class="buttons">${btn("closeForm", "取消")}<button class="primary" id="saveEntry">保存</button></div></form>`,
    );
    const form = $("#supportEdit"),
      error = form.querySelector(".error"),
      method = $("#sourceMethod");
    if (method)
      method.onchange = () => {
        for (const [id, active] of [
          ["sourceText", "text"],
          ["sourceGithub", "github"],
        ]) {
          const box = $("#" + id);
          box.hidden = box.disabled = method.value !== active;
        }
      };
    const upload = form.querySelector("[data-upload]");
    if (upload)
      upload.onchange = async () => {
        const file = upload.files[0];
        if (!file) return;
        const target = form.elements[upload.dataset.upload];
        error.textContent = "";
        const submit = form.querySelector("#saveEntry");
        submit.disabled = true;
        try {
          if (file.size > target.maxLength * 4)
            throw Error("文件过大，请选择较短的片段。");
          const text = new TextDecoder("utf-8", { fatal: true }).decode(
            await file.arrayBuffer(),
          );
          if (text.includes("\0") || text.length > target.maxLength)
            throw Error(
              "请使用不超过 " + target.maxLength + " 字符的文本文件。",
            );
          target.value = text;
          if (kind === "source" && !form.elements.title.value)
            form.elements.title.value = file.name.slice(0, 180);
        } catch (e) {
          error.textContent =
            e instanceof TypeError
              ? "请使用 UTF-8 编码的文本文件。"
              : e.message;
        } finally {
          submit.disabled = false;
          upload.value = "";
        }
      };
    form.onsubmit = async (e) => {
      e.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      const submit = form.querySelector("#saveEntry");
      submit.disabled = true;
      error.textContent = "";
      try {
        if (kind === "logs") {
          if (!(await saveLogs(t, data.logs))) return;
          modal.close();
          return;
        }
        const saved = await api(
          "support/" + kind,
          kind === "project" ? data : { ...data, project: pid },
        );
        modal.close();
        if (!active()) return;
        query = libQuery = "";
        filter = libFilter = "all";
        await refreshPage({
          project: kind === "project" ? saved.id : pid,
          ticket: kind === "ticket" ? saved.id : undefined,
        });
        if (kind === "source" && active()) library();
        toast("已保存");
      } catch (err) {
        error.textContent = err.message;
      } finally {
        submit.disabled = false;
      }
    };
  }
  async function saveLogs(t, logs) {
    if (
      logs !== t.logs &&
      (t.status === "resolved" || writing.has(t.id + "/" + t.revision)) &&
      !confirm(
        "更新日志会使已有诊断成为历史版本，清除未保存的处理草稿，并重新打开已解决工单。继续保存？",
      )
    )
      return false;
    await api("support/logs", { id: t.id, revision: t.revision, logs });
    if (logs !== t.logs) writing.delete(t.id + "/" + t.revision);
    if (active()) {
      filter = "all";
      await refreshPage();
    }
    toast("已保存日志，可重新诊断。");
    return true;
  }
  async function localTail(handle) {
    const file = await handle.getFile();
    const start = Math.max(0, file.size - 65536);
    const bytes = new Uint8Array(await file.slice(start).arrayBuffer());
    // Discard an incomplete leading line so a cut-off credential has no raw suffix.
    const first = start ? bytes.indexOf(10) + 1 : 0;
    if (start && !first)
      throw Error("末尾 64 KiB 中没有完整日志行，请手动导入所需片段。");
    const logs = new TextDecoder("utf-8", { fatal: true }).decode(
      bytes.subarray(first),
    );
    if (logs.includes("\0")) throw Error("请使用 UTF-8 文本日志。");
    return { logs, at: new Date().toISOString() };
  }

  function liveTail() {
    const t = ticket();
    const canPick = typeof window.showOpenFilePicker === "function";
    dialog(
      "查看实时日志",
      `<p class="hint spaced">窗口打开时每 5 秒刷新文件末尾。浏览器选择的文件在本机预览，点击保存才会将当前片段发给工作台并替换工单日志。</p>
      <div class="buttons">${canPick ? '<button id="pickLog">选择本机日志文件</button>' : '<span class="hint">浏览器不支持持续读取，可手动导入。</span>'}
      ${store.tail ? '<button id="serverLog">使用服务端配置文件</button>' : ""}
      ${btn("logs", "手动导入", "", "link small")}</div>
      <p class="hint spaced" id="tailTime"></p><pre id="tailPreview" class="sd-log">请选择日志来源。</pre><p id="tailError" class="error" role="alert"></p>
      <div class="buttons"><button class="primary" id="saveTail" disabled>将当前片段保存至工单</button></div>`,
    );
    const preview = $("#tailPreview"),
      submit = $("#saveTail"),
      error = $("#tailError"),
      time = $("#tailTime");
    const visible = () => modal.open && preview.isConnected;
    let latestText = "",
      saving = false,
      generation = 0,
      timer;
    function watch(handle) {
      const serial = ++generation;
      clearTimeout(timer);
      submit.disabled = true;
      time.textContent = handle?.name || "服务端配置文件";
      preview.textContent = "正在读取…";
      async function poll() {
        if (!visible() || serial !== generation) return;
        try {
          const response = handle
            ? await localTail(handle)
            : await api("support/tail");
          if (!visible() || serial !== generation) return;
          if (!saving) {
            latestText = response.logs;
            preview.textContent = latestText || "暂无日志";
            preview.scrollTop = preview.scrollHeight;
            time.textContent =
              (handle?.name || "服务端配置文件") +
              " · 最近读取 " +
              stamp(response.at);
            submit.disabled = !latestText.trim();
            error.textContent = "";
          }
        } catch (err) {
          if (!visible() || serial !== generation) return;
          latestText = "";
          submit.disabled = true;
          error.textContent =
            err instanceof TypeError
              ? "请使用 UTF-8 编码的文本日志。"
              : err.message;
        }
        if (visible() && serial === generation) timer = setTimeout(poll, 5000);
      }
      poll();
    }
    modal.addEventListener(
      "close",
      () => {
        generation++;
        clearTimeout(timer);
      },
      { once: true },
    );
    if (canPick)
      $("#pickLog").onclick = async () => {
        try {
          const [handle] = await window.showOpenFilePicker({ multiple: false });
          if (visible()) watch(handle);
        } catch (err) {
          if (err.name !== "AbortError")
            error.textContent = "无法读取此文件，请检查权限或手动导入。";
        }
      };
    if (store.tail) {
      $("#serverLog").onclick = () => watch(null);
      watch(null);
    }
    submit.onclick = async () => {
      saving = submit.disabled = true;
      try {
        if ((await saveLogs(t, latestText)) && visible()) modal.close();
      } catch (err) {
        error.textContent = err.message;
      } finally {
        saving = false;
        submit.disabled = !latestText.trim();
      }
    };
  }
  async function diagnose(followup = null) {
    const t = ticket(), id = t.id, selectedMode = mode, key = currentKey();
    if (running.has(id)) return;
    if (followup && t.status === "resolved" &&
        !confirm("补充回答会重新打开这条已解决工单，旧结论将退出案例检索。继续提交？"))
      return;
    const visible = () => active() && ticketId === id;
    let revision = t.revision, saved = false, completed = false;
    diagnosisErrors.delete(id);
    running.add(id);
    paintReport();
    try {
      if (followup) {
        const result = await api("support/followup", { id, revision, ...followup });
        revision = result.revision;
        saved = true;
        answers.delete(followup.run_id);
        // Preserve edits but detach the superseded report before a human review.
        if (writing.has(key)) {
          const draft = writing.get(key);
          writing.set(id + "/" + revision, {
            ...draft, run_id: null, status: draft.status === "resolved" ? "open" : draft.status,
          });
          writing.delete(key);
        }
        if (visible()) {
          filter = "all";
          await refreshPage();
        }
      }
      const r = await api("support/diagnose", {
        id,
        mode: selectedMode,
        revision,
      });
      completed = true;
      if (visible()) await open({ run: r.id });
      toast(
        r.warning
          ? "诊断需要人工核查。"
          : "工单 #" + id + " 的诊断报告已生成。",
      );
    } catch (err) {
      const msg = (completed ? "报告已生成，请刷新查看。" :
        saved ? "回答已保存，请重新诊断，无需再次提交。" : "") + err.message;
      diagnosisErrors.set(id, msg);
      toast(msg);
      // A concurrent edit or lost response may have advanced the ticket revision.
      if (visible()) await refreshPage();
    } finally {
      running.delete(id);
      if (visible() && details) {
        paintReport();
        if (followup) $("#diagnosis").scrollIntoView({ block: "start" });
      }
    }
  }
  async function handle(button) {
    const d = button.dataset;
    switch (d.sd) {
      case "project":
      case "ticket":
      case "logs":
      case "source":
        edit(d.sd);
        break;
      case "select":
        modal.close();
        ticketId = Number(d.ticket);
        await showTicket();
        if (matchMedia("(max-width:710px)").matches)
          $("#ticketDetail").scrollIntoView({ block: "start" });
        break;
      case "diagnose":
        return diagnose();
      case "citation": {
        const proof = $(`#diagnosis [data-proof="${CSS.escape(d.ref)}"]`);
        if (proof) {
          proof.open = true;
          proof.querySelector("summary").focus({ preventScroll: true });
          proof.scrollIntoView({ block: "center" });
        }
        break;
      }
      case "library":
        libFilter = d.kind || "all";
        libQuery = "";
        library();
        break;
      case "reviews":
        showReviews();
        break;
      case "pastRun":
        modal.close();
        runId = Number(d.id);
        paintReport();
        $("#diagnosis").scrollIntoView();
        break;
      case "adopt":
        adopt();
        break;
      case "export":
        exportReport();
        break;
      case "tail":
        liveTail();
        break;
      case "closeForm":
        modal.close();
        break;
      case "remove":
        if (confirm("移除这份资料？后续诊断将不再检索它。")) {
          await api("support/source/remove", { id: Number(d.id) });
          await refreshPage();
          if (active()) library();
        }
        break;
      case "copy":
        try {
          await navigator.clipboard.writeText(selectedRun().reply);
          toast("已复制建议回复。");
        } catch {
          const selection = getSelection(),
            range = document.createRange();
          range.selectNodeContents($("#replyText"));
          selection.removeAllRanges();
          selection.addRange(range);
          toast("已选中回复，请手动复制。");
        }
        break;
    }
  }
  document.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-sd]");
    if (button)
      handle(button).catch((err) => {
        if (modal.open) {
          let el = modal.querySelector(".error");
          if (!el) {
            el = document.createElement("p");
            el.className = "error pad";
            modal.append(el);
          }
          el.textContent = err.message;
        } else toast(err.message);
      });
  });
  return { open };
})();
