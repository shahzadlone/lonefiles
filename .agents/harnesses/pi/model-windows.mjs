// Read the installed Pi catalog locally. No inference calls or credential exports.
import { realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

const cli = pathToFileURL(realpathSync(process.argv[2]));
const { ModelRuntime } = await import(new URL("../index.js", cli));
const runtime = await ModelRuntime.create({ allowModelNetwork: false, refreshOnCreate: false });
const providers = new Set(["anthropic", "openai", "openai-codex", "kimi-coding", ...process.argv.slice(3)]);
for (const { providerId } of await runtime.listCredentials()) providers.add(providerId);
const windows = {};
for (const model of runtime.getModels()) {
  if (providers.has(model.provider) && Number.isSafeInteger(model.contextWindow)) {
    windows[`${model.provider}/${model.id}`] = model.contextWindow;
  }
}
process.stdout.write(JSON.stringify(windows));
