import autoContinue from "../../../.pi/agent/npm/node_modules/@latent-variable/pi-auto-continue/src/index.ts";

export default function register(pi) {
  autoContinue({
    registerCommand: (...args) => pi.registerCommand(...args),
    sendUserMessage: (...args) => pi.sendUserMessage(...args),
    on(type, handler) {
      if (type !== "agent_end") return pi.on(type, handler);

      return pi.on(type, (event, ctx) => {
        // Some hosts report the abort on the final message instead of ctx.signal.
        const last = event.messages.at(-1);
        if (last?.role === "assistant" && last.stopReason === "aborted") {
          return handler(event, { ...ctx, signal: AbortSignal.abort() });
        }
        return handler(event, ctx);
      });
    },
  });
}
