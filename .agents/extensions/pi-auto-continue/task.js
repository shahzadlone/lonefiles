import { Type } from "@sinclair/typebox";

const TOOL = "report_task_outcome";
const DEFAULT_LIMIT = 3;
const CONTROL_COMMAND = /^\/(?:goal|loop|plan|auto-continue-(?:on|off|set|max|goal))(?:\s|$)/;
const CHECK = "Check the user's current request against the work already done. Carry out remaining authorized work. If finished, blocked, or waiting for input, report the task outcome and answer the user.";

export function registerTasks(pi, useSettleHook) {
  let mode = "goal";
  let limit = DEFAULT_LIMIT;
  let serial = 0;
  let task;
  let started;
  let eligible;
  let firstPrompt;
  let hasStopHook = false;
  let timer;

  function clear() {
    clearTimeout(timer);
    task = undefined;
    started = undefined;
    eligible = undefined;
  }

  function select(next) {
    clear();
    mode = next;
  }

  function available(ctx) {
    const modes = ctx.sessionModes?.getState();
    const tools = pi.getActiveTools();
    return ctx.agent?.kind !== "sub" && tools.includes(TOOL) && !tools.includes("goal") &&
      ![modes?.goal, modes?.loop, modes?.plan].some(m => m && m.status !== "inactive");
  }

  function start(prompt, ctx) {
    if (mode === "goal" && !CONTROL_COMMAND.test(prompt.trimStart()) && available(ctx)) {
      task = { id: ++serial, checks: 0 };
    }
  }

  pi.on("session_start", () => {
    select("goal");
    limit = DEFAULT_LIMIT;
    firstPrompt = true;
  });
  pi.on("session_shutdown", clear);
  pi.on("mode_changed", clear);

  pi.on("input", (event, ctx) => {
    firstPrompt = false;
    if (event.source === "interactive" || event.source === "rpc") {
      clear();
      start(event.text, ctx);
    }
    return { action: "continue" };
  });

  pi.on("before_agent_start", (event, ctx) => {
    // OMP can deliver its initial positional prompt without an input event.
    if (firstPrompt && event.reason === "prompt" && event.prompt?.trim()) {
      start(event.prompt, ctx);
    }
    firstPrompt = false;
    if (!task || !available(ctx)) return;
    started = task;
    const instruction = [
      `Treat the user's current request as task ${task.id}. Follow its scope and all later user directions.`,
      `Before the final answer, call ${TOOL} once with task_id ${task.id}, after all other tool results are in.`,
      "For a question, answering it fulfills the objective. For action requests, verify every requested deliverable.",
      "Report complete only for the full request. Use needs_input for a missing decision, information, or approval, and blocked for a genuine impediment.",
      "Otherwise take the next authorized step. An automatic continuation grants no new permission.",
      "After recording an outcome, give the user your answer without repeating the tool call.",
    ];
    return { systemPrompt: event.systemPrompt + "\n\n" + instruction.join(" ") };
  });

  pi.registerTool({
    name: TOOL,
    label: "Report task outcome",
    description: "Close the current task before answering. Give the result or verification for complete, or the specific impediment for needs_input or blocked.",
    approval: "read",
    loadMode: "essential",
    parameters: Type.Object({
      task_id: Type.Integer(),
      status: Type.Union([Type.Literal("complete"), Type.Literal("needs_input"), Type.Literal("blocked")]),
      evidence: Type.String({ minLength: 1 }),
    }),
    async execute(_callId, args) {
      if (!task || task.id !== args.task_id || !args.evidence.trim()) {
        throw new Error("No matching active task with supporting evidence.");
      }
      clear();
      return {
        content: [{ type: "text", text: "Outcome recorded. Give the user the result or the question you need answered." }],
        details: { status: args.status },
      };
    },
  });

  function nextCheck(ctx) {
    if (!eligible || eligible !== task || ctx.signal?.aborted || ctx.hasPendingMessages() || !available(ctx)) return;
    eligible = undefined;
    if (task.checks >= limit) {
      clear();
      ctx.ui.notify(`Goal check stopped after ${limit} follow-ups without a recorded outcome.`, "warning");
      return;
    }
    task.checks++;
    return { customType: "task-continuation", content: CHECK, display: false };
  }

  function prepareCheck(last, ctx) {
    if (!task || task !== started) return;
    if (ctx.signal?.aborted || last?.role !== "assistant" || !["stop", "length"].includes(last.stopReason)) {
      clear();
      return;
    }
    const reply = last.content.filter(part => part.type === "text").map(part => part.text).join("\n").trim();
    // Avoid re-asking a question or repeating the same final reply.
    if (last.stopReason === "stop" && reply &&
        (reply.endsWith("?") || reply.endsWith("\uFF1F") || reply === task.previousReply)) {
      clear();
      return;
    }
    task.previousReply = reply;
    eligible = task;
    return true;
  }

  // OMP runs session_stop before agent_end, even for one-shot prompts.
  // Legacy Pi only supplies agent_end.
  if (!useSettleHook) {
    pi.on("session_stop", (event, ctx) => {
      hasStopHook = true;
      if (!prepareCheck(event.last_assistant_message, ctx)) return;
      const message = nextCheck(ctx);
      if (message) return { continue: true, additionalContext: message.content };
    });
  }
  pi.on("agent_end", (event, ctx) => {
    if (hasStopHook || event.willContinue) return;
    const ready = prepareCheck(event.messages.at(-1), ctx);
    if (!ready || useSettleHook) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      try {
        const message = nextCheck(ctx);
        if (message) pi.sendMessage(message, { triggerTurn: true, deliverAs: "followUp" });
      } catch {
        clear();
        ctx.ui.notify("Could not schedule the next task check.", "warning");
      }
    }, 0);
  });

  if (useSettleHook) {
    pi.on("agent_before_settle", (event, ctx) => {
      const message = nextCheck(ctx);
      if (message) return { entries: [...event.entries, { type: "custom_message", ...message }], continue: true };
    });
  }
  return {
    isManual: () => mode === "manual",
    select,
    setLimit: n => { limit = n; },
  };
}
