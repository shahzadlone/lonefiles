import autoContinue from "../../../.pi/agent/npm/node_modules/@latent-variable/pi-auto-continue/src/index.ts";
import { registerTasks } from "./task.js";

export function registerContinue(pi, useSettleHook) {
  const tasks = registerTasks(pi, useSettleHook);
  let disableManual;
  autoContinue({
    registerCommand(name, command) {
      if (name === "auto-continue-off") disableManual = command.handler;
      pi.registerCommand(name, {
        ...command,
        async handler(args, ctx) {
          if (name === "auto-continue-off") tasks.select("off");
          if (name === "auto-continue-on" || (name === "auto-continue-set" && args.trim())) tasks.select("manual");
          if (name === "auto-continue-max") {
            const n = Number.parseInt(args.trim(), 10);
            if (Number.isSafeInteger(n) && n > 0) tasks.setLimit(n);
          }
          return command.handler(args, ctx);
        },
      });
    },
    sendUserMessage: (...args) => { if (tasks.isManual()) return pi.sendUserMessage(...args); },
    on(type, handler) {
      if (type !== "agent_end") return pi.on(type, handler);

      return pi.on(type, (event, ctx) => {
        if (!tasks.isManual()) return;
        // Some hosts report the abort on the final message instead of ctx.signal.
        const last = event.messages.at(-1);
        if (last?.role === "assistant" && last.stopReason === "aborted") {
          return handler(event, { ...ctx, signal: AbortSignal.abort() });
        }
        return handler(event, ctx);
      });
    },
  });
  pi.registerCommand("auto-continue-goal", {
    description: "Restore goal-aware continuation for subsequent prompts (the default).",
    async handler(_args, ctx) {
      if (tasks.isManual()) await disableManual("", ctx);
      tasks.select("goal");
      ctx.ui.notify("Goal-aware continuation enabled.", "info");
    },
  });
}

export default function register(pi) {
  registerContinue(pi, false);
}
