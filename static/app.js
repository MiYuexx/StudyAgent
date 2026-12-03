(() => {
  const $ = (sel) => document.querySelector(sel);
  const messagesEl = $("#messages");
  const inputEl = $("#input");
  const formEl = $("#chatForm");
  const sendBtn = $("#sendBtn");
  const traceListEl = $("#traceList");
  const traceCountEl = $("#traceCount");
  const engineLabel = $("#engineLabel");
  const resetBtn = $("#resetBtn");
  const quickRow = $("#quickRow");

  const params = new URLSearchParams(location.search);
  const demoMode = params.get("demo");
  const state = {
    sid: demoMode ? `demo-${Date.now()}` : (sessionStorage.getItem("studyagent_sid") || null),
    trace: [],
    pending: [],
    busy: false,
  };
  if (!demoMode && state.sid) sessionStorage.setItem("studyagent_sid", state.sid);

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function inline(text) {
    return text
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`(.+?)`/g, "<code>$1</code>");
  }

  function renderRich(text) {
    const lines = escapeHtml(text).split("\n");
    const out = [];
    for (const raw of lines) {
      const line = raw.trimEnd();
      if (!line.trim()) {
        out.push('<div style="height:7px"></div>');
        continue;
      }
      if (/^-\s+/.test(line)) {
        out.push(`<div class="bullet"><span>${inline(line.replace(/^-\s+/, ""))}</span></div>`);
      } else if (/^\d+\.\s+/.test(line)) {
        out.push(`<div class="bullet"><span>${inline(line)}</span></div>`);
      } else if (/^>\s+/.test(line)) {
        out.push(`<div class="note">${inline(line.replace(/^>\s+/, ""))}</div>`);
      } else {
        out.push(`<div class="line">${inline(line)}</div>`);
      }
    }
    return out.join("");
  }

  function scrollBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function addUser(text) {
    const wrap = document.createElement("div");
    wrap.className = "msg user";
    wrap.innerHTML = `<div class="avatar">你</div><div class="bubble">${renderRich(text)}</div>`;
    messagesEl.appendChild(wrap);
    scrollBottom();
  }

  function addAgent(text, pending) {
    const wrap = document.createElement("div");
    wrap.className = "msg agent";
    wrap.innerHTML = `<div class="avatar">SA</div><div class="bubble">${renderRich(text)}</div>`;
    const bubble = wrap.querySelector(".bubble");
    if (pending && pending.length) {
      const card = document.createElement("div");
      card.className = "confirm-card";
      card.innerHTML = `<h3>待确认写入 · ${pending.length} 项</h3>` +
        pending.map((p) => `<div class="p-task"><strong>${escapeHtml(p.title)}</strong><br>${escapeHtml(p.course)}｜截止 ${escapeHtml(p.due_at)}｜优先级 ${escapeHtml(p.priority)}</div>`).join("") +
        `<div class="confirm-actions"><button class="btn btn-primary" data-act="yes">确认创建</button><button class="btn btn-secondary" data-act="no">暂不创建</button></div>`;
      card.querySelectorAll("button").forEach((btn) => {
        btn.addEventListener("click", () => confirmDecision(btn.dataset.act === "yes"));
      });
      bubble.appendChild(card);
    }
    messagesEl.appendChild(wrap);
    scrollBottom();
    return wrap;
  }

  function addTyping() {
    const wrap = document.createElement("div");
    wrap.className = "msg agent";
    wrap.id = "typing";
    wrap.innerHTML = `<div class="avatar">SA</div><div class="bubble"><span class="typing"><span></span><span></span><span></span></span></div>`;
    messagesEl.appendChild(wrap);
    scrollBottom();
    return wrap;
  }

  function addWelcome() {
    const text = [
      "你好，我是 **StudyAgent**。",
      "",
      "我会先查真实的作业和待办数据，再给出计划；涉及写库时会先列出清单，等你确认。",
      "",
      "可以先试试：",
      "- 下周有哪些作业到期？",
      "- 查看我的全部待办",
      "- 我每天能学 2 小时，帮我制定下周计划",
    ].join("\n");
    addAgent(text, []);
  }

  function summarizeResult(result) {
    if (!result) return "";
    if (result.ok) {
      const data = result.data || {};
      if (Array.isArray(data.assignments)) return `${data.count} 项作业`;
      if (Array.isArray(data.tasks)) return `${data.count} 条待办`;
      if (data.task_id) return `写入成功，ID ${data.task_id}`;
      return "执行成功";
    }
    return (result.error && result.error.message) || "执行失败";
  }

  function renderTrace(events) {
    const calls = [];
    let lastCall = null;
    for (const ev of events || []) {
      if (ev.event === "tool_call") {
        lastCall = ev;
      } else if (ev.event === "tool_result") {
        calls.push({
          kind: "tool",
          name: ev.tool || (lastCall && lastCall.tool) || "tool",
          args: (lastCall && lastCall.arguments) || {},
          ok: ev.ok,
          message: summarizeResult(ev.result),
          elapsed: (ev.result && ev.result.elapsed_ms) || 0,
        });
        lastCall = null;
      } else if (ev.event === "plan_generated") {
        calls.push({ kind: "plan", name: "plan_generated", args: { hours: ev.hours, blocks: ev.blocks }, ok: true, message: "生成学习计划", label: "完成", tone: "ok" });
      } else if (ev.event === "confirmation_requested") {
        calls.push({ kind: "stage", name: "confirmation_required", args: { count: ev.count, source: ev.source }, ok: false, message: "已暂存，等待用户确认", label: "等待", tone: "stage" });
      } else if (ev.event === "injection_detected") {
        calls.push({ kind: "stage", name: "injection_guard", args: { patterns: ev.patterns }, ok: true, message: "识别到指令性文本，仅作数据", label: "已拦截", tone: "ok" });
      } else if (ev.event === "confirmation") {
        const approved = ev.decision === "approved";
        calls.push({ kind: "stage", name: "confirmation", args: { decision: ev.decision, count: ev.count }, ok: approved, message: approved ? "用户已确认" : "用户已拒绝", label: approved ? "已确认" : "已拒绝", tone: approved ? "ok" : "err" });
      }
    }
    if (!calls.length) return;

    if (traceListEl.querySelector(".trace-empty")) traceListEl.innerHTML = "";
    for (const call of calls) {
      const item = document.createElement("div");
      item.className = "trace-item";
      const stateClass = call.tone === "stage" ? "state-stage" : (call.tone === "err" ? "state-err" : "state-ok");
      const stateText = call.label || (call.kind === "stage" ? "等待" : (call.ok ? "成功" : "失败"));
      item.innerHTML = `
        <div class="trace-item-top">
          <span class="tool-name">${escapeHtml(call.name)}</span>
          <span class="tool-state ${stateClass}">${stateText}</span>
        </div>
        <div class="trace-args">${escapeHtml(JSON.stringify(call.args || {}))}</div>
        <div class="trace-result">${escapeHtml(call.message || "")}${call.elapsed ? ` · ${call.elapsed} ms` : ""}</div>`;
      traceListEl.appendChild(item);
    }
    const total = calls.filter((c) => c.kind === "tool").length;
    traceCountEl.textContent = `${total} 次调用`;
    traceListEl.scrollTop = traceListEl.scrollHeight;
  }

  function updateState(data) {
    state.pending = data.pending || [];
    if (data.session_id) {
      state.sid = data.session_id;
      if (!demoMode) sessionStorage.setItem("studyagent_sid", state.sid);
    }
    if (data.engine) {
      const labels = { llm: "在线 LLM", local: "本地规划器", "local-fallback": "本地兜底", confirmation: "确认流程" };
      engineLabel.textContent = labels[data.engine] || data.engine;
    }
    if (data.trace) {
      state.trace = state.trace.concat(data.trace);
      renderTrace(data.trace);
    }
  }

  async function send(text, options = {}) {
    text = (text || "").trim();
    if (!text || state.busy) return;
    state.busy = true;
    sendBtn.disabled = true;
    quickRow.querySelectorAll("button").forEach((b) => (b.disabled = true));
    addUser(text);
    const typing = addTyping();
    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.sid, message: text }),
      });
      const data = await resp.json();
      typing.remove();
      if (!data.ok) {
        addAgent(`请求失败：${escapeHtml(data.error || "未知错误")}`, []);
        return;
      }
      addAgent(data.reply, data.pending);
      updateState(data);
    } catch (err) {
      typing.remove();
      addAgent(`网络请求失败：${escapeHtml(err.message)}。请确认 Flask 服务仍在运行。`, []);
    } finally {
      state.busy = false;
      sendBtn.disabled = false;
      quickRow.querySelectorAll("button").forEach((b) => (b.disabled = false));
      inputEl.focus();
      if (!options.silent) scrollBottom();
    }
  }

  function markPendingCards(label) {
    document.querySelectorAll(".confirm-card").forEach((card) => {
      card.classList.add("done");
      const title = card.querySelector("h3");
      if (title) title.textContent = label;
      const actions = card.querySelector(".confirm-actions");
      if (actions) actions.remove();
    });
  }

  async function confirmDecision(yes) {
    if (!state.sid || state.busy) return;
    state.busy = true;
    document.querySelectorAll(".confirm-actions button").forEach((b) => (b.disabled = true));
    addUser(yes ? "确认创建" : "拒绝创建");
    const typing = addTyping();
    try {
      const resp = await fetch("/api/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.sid, decision: yes ? "yes" : "no" }),
      });
      const data = await resp.json();
      typing.remove();
      if (!data.ok) {
        addAgent(`确认失败：${escapeHtml(data.error || "未知错误")}`, []);
        return;
      }
      markPendingCards(yes ? "已确认提交" : "已取消，未写入");
      addAgent(data.reply, data.pending);
      updateState(data);
    } catch (err) {
      typing.remove();
      addAgent(`网络请求失败：${escapeHtml(err.message)}`, []);
    } finally {
      state.busy = false;
      scrollBottom();
    }
  }

  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = inputEl.value;
    inputEl.value = "";
    inputEl.style.height = "auto";
    send(text);
  });

  inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formEl.requestSubmit();
    }
  });

  inputEl.addEventListener("input", () => {
    inputEl.style.height = "auto";
    inputEl.style.height = Math.min(inputEl.scrollHeight, 110) + "px";
  });

  quickRow.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      const text = btn.textContent.trim();
      if (text.includes("制定下周计划")) {
        send("我下周有三门课的作业，帮我查看截止日期，结合我每天能学习 2 小时的时间制定计划。");
      } else {
        send(text);
      }
    });
  });

  resetBtn.addEventListener("click", () => {
    sessionStorage.removeItem("studyagent_sid");
    state.sid = null;
    state.trace = [];
    state.pending = [];
    messagesEl.innerHTML = "";
    traceListEl.innerHTML = '<div class="trace-empty">对话开始后，这里会显示每一次真实工具调用的参数、状态与耗时。</div>';
    traceCountEl.textContent = "0 次调用";
    addWelcome();
    inputEl.focus();
  });

  addWelcome();

  if (demoMode) {
    const planQuery = "我下周有三门课的作业，帮我查看截止日期，结合我每天能学习 2 小时的时间制定计划；经我确认后加入待办。";
    (async () => {
      await send(planQuery, { silent: true });
      await new Promise((r) => setTimeout(r, 400));
      messagesEl.scrollTop = messagesEl.scrollHeight;
      if (demoMode === "confirm") {
        await confirmDecision(true);
        await new Promise((r) => setTimeout(r, 400));
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    })();
  }
})();
