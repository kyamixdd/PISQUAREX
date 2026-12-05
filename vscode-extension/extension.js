const crypto = require("node:crypto");
const fs = require("node:fs/promises");
const http = require("node:http");
const path = require("node:path");
const vscode = require("vscode");

const MAX_BODY_BYTES = 8 * 1024 * 1024;
const CONFIG_PATH = process.env.APPDATA
  ? path.join(process.env.APPDATA, "PI2X", "vscode-model-bridge.json")
  : path.join(require("node:os").homedir(), ".pi2x", "vscode-model-bridge.json");

let server;
let activeToken;
let output;

function sendJson(response, status, value) {
  const body = Buffer.from(JSON.stringify(value));
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": body.length,
    "Cache-Control": "no-store",
  });
  response.end(body);
}

async function readJson(request) {
  const chunks = [];
  let length = 0;
  for await (const chunk of request) {
    length += chunk.length;
    if (length > MAX_BODY_BYTES) {
      throw new Error("Request body too large");
    }
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function authorized(request) {
  const value = request.headers.authorization || "";
  const expected = Buffer.from(`Bearer ${activeToken}`);
  const supplied = Buffer.from(value);
  return supplied.length === expected.length && crypto.timingSafeEqual(supplied, expected);
}

function toInputMessages(messages) {
  if (!Array.isArray(messages)) {
    throw new Error("messages must be an array");
  }
  const systemText = messages
    .filter((message) => message && message.role === "system")
    .map((message) => String(message.content || ""))
    .join("\n\n");
  const result = [];
  let systemAttached = false;

  for (const message of messages) {
    if (!message || typeof message.role !== "string" || message.role === "system") {
      continue;
    }
    if (message.role === "tool") {
      const callId = String(message.tool_call_id || "");
      if (!callId) throw new Error("tool result is missing tool_call_id");
      result.push(vscode.LanguageModelChatMessage.User([
        new vscode.LanguageModelToolResultPart(callId, [
          new vscode.LanguageModelTextPart(String(message.content || "")),
        ]),
      ]));
      continue;
    }
    if (message.role === "assistant" && Array.isArray(message.tool_calls)) {
      const parts = [];
      if (message.content) parts.push(new vscode.LanguageModelTextPart(String(message.content)));
      for (const call of message.tool_calls) {
        const fn = call && call.function;
        if (!fn || typeof fn.name !== "string") throw new Error("invalid assistant tool call");
        let input = {};
        try {
          input = JSON.parse(fn.arguments || "{}");
        } catch {
          throw new Error("assistant tool arguments are invalid JSON");
        }
        parts.push(new vscode.LanguageModelToolCallPart(String(call.id), fn.name, input));
      }
      result.push(vscode.LanguageModelChatMessage.Assistant(parts));
      continue;
    }
    const text = typeof message.content === "string" ? message.content : JSON.stringify(message.content ?? "");
    const withSystem = !systemAttached && systemText ? `${systemText}\n\n${text}` : text;
    systemAttached = systemAttached || Boolean(systemText);
    if (message.role === "assistant") {
      result.push(vscode.LanguageModelChatMessage.Assistant(withSystem));
    } else {
      result.push(vscode.LanguageModelChatMessage.User(withSystem));
    }
  }
  if (!result.length) {
    result.push(vscode.LanguageModelChatMessage.User(systemText || "Continue."));
  }
  return result;
}

function toLanguageModelTools(tools) {
  if (!tools) return undefined;
  if (!Array.isArray(tools)) throw new Error("tools must be an array");
  return tools.map((tool) => {
    const fn = tool && tool.function;
    if (!fn || typeof fn.name !== "string") throw new Error("invalid tool schema");
    return {
      name: fn.name,
      description: String(fn.description || ""),
      inputSchema: fn.parameters && typeof fn.parameters === "object" ? fn.parameters : { type: "object", properties: {} },
    };
  });
}

async function modelList() {
  const models = await vscode.lm.selectChatModels();
  return models.map((model) => ({
    id: model.id,
    object: "model",
    owned_by: model.vendor,
    name: model.name,
    vendor: model.vendor,
    family: model.family,
    max_input_tokens: model.maxInputTokens,
  }));
}

async function complete(body) {
  if (!body || typeof body.model !== "string") {
    throw new Error("A model ID is required");
  }
  const models = await vscode.lm.selectChatModels({ id: body.model });
  const model = models.find((item) => item.id === body.model);
  if (!model) {
    const error = new Error("The selected IDE model is no longer available");
    error.status = 404;
    throw error;
  }
  const tools = toLanguageModelTools(body.tools);
  const response = await model.sendRequest(
    toInputMessages(body.messages),
    { tools },
  );
  const text = [];
  const toolCalls = [];
  for await (const part of response.stream) {
    if (part instanceof vscode.LanguageModelTextPart) {
      text.push(part.value);
    } else if (part instanceof vscode.LanguageModelToolCallPart) {
      toolCalls.push({
        id: part.callId,
        type: "function",
        function: { name: part.name, arguments: JSON.stringify(part.input ?? {}) },
      });
    }
  }
  return {
    id: `pi2x-${crypto.randomUUID()}`,
    object: "chat.completion",
    model: model.id,
    choices: [{
      index: 0,
      message: { role: "assistant", content: text.join("") || null, tool_calls: toolCalls },
      finish_reason: toolCalls.length ? "tool_calls" : "stop",
    }],
  };
}

async function persistConfig(port, token, model) {
  await fs.mkdir(path.dirname(CONFIG_PATH), { recursive: true });
  const data = JSON.stringify({ host: "127.0.0.1", port, token, model: model || null }, null, 2);
  const temporary = `${CONFIG_PATH}.tmp`;
  await fs.writeFile(temporary, data, { encoding: "utf8", mode: 0o600 });
  await fs.rename(temporary, CONFIG_PATH);
}

async function startBridge(context) {
  if (server) return;
  activeToken = crypto.randomBytes(32).toString("hex");
  server = http.createServer(async (request, response) => {
    if (!authorized(request)) return sendJson(response, 401, { error: { message: "Unauthorized" } });
    try {
      const url = new URL(request.url, "http://127.0.0.1");
      if (request.method === "GET" && url.pathname === "/v1/models") {
        return sendJson(response, 200, { object: "list", data: await modelList() });
      }
      if (request.method === "POST" && url.pathname === "/v1/chat/completions") {
        const body = await readJson(request);
        return sendJson(response, 200, await complete(body));
      }
      return sendJson(response, 404, { error: { message: "Not found" } });
    } catch (error) {
      const status = error.status || (error.message === "Request body too large" ? 413 : 400);
      const reason = typeof error.message === "string" ? error.message.slice(0, 500) : "Unknown model request error";
      const name = typeof error.name === "string" ? error.name : "LanguageModelError";
      if (output) output.appendLine(`IDE model request failed (${status}) ${name}: ${reason}`);
      return sendJson(response, status, {
        error: { message: `IDE model request failed: ${reason}. Check model availability and VS Code consent.` },
      });
    }
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  await persistConfig(address.port, activeToken, undefined);
  context.subscriptions.push({ dispose: () => stopBridge() });
  if (output) output.appendLine(`IDE model bridge listening on 127.0.0.1:${address.port}.`);
}

async function stopBridge() {
  if (!server) return;
  const currentServer = server;
  const currentToken = activeToken;
  server = undefined;
  activeToken = undefined;
  await new Promise((resolve) => currentServer.close(resolve));
  try {
    const config = JSON.parse(await fs.readFile(CONFIG_PATH, "utf8"));
    if (config.token === currentToken) await fs.rm(CONFIG_PATH, { force: true });
  } catch {
    // The configuration may already have been replaced or removed.
  }
  if (output) output.appendLine("IDE model bridge stopped.");
}

async function connectModel(context) {
  await startBridge(context);
  const models = await vscode.lm.selectChatModels();
  if (!models.length) {
    return vscode.window.showWarningMessage("No language models are currently available to VS Code extensions.");
  }
  const choice = await vscode.window.showQuickPick(
    models.map((model) => ({
      label: model.name || model.id,
      description: `${model.vendor} / ${model.family}`,
      detail: model.id,
      id: model.id,
    })),
    { placeHolder: "Choose a model exposed by your VS Code provider" },
  );
  if (!choice) return;
  const permission = await vscode.window.showWarningMessage(
    "PI²: X will send a short connection check to this IDE model. Continue?",
    { modal: true },
    "Connect",
  );
  if (permission !== "Connect") return;
  try {
    const selected = (await vscode.lm.selectChatModels({ id: choice.id })).find((item) => item.id === choice.id);
    if (!selected) throw new Error("The model is no longer available.");
    const response = await selected.sendRequest([
      vscode.LanguageModelChatMessage.User("Reply with the single word OK to confirm the PI²: X model connection."),
    ]);
    for await (const _part of response.stream) { /* Drain the user-authorized connection check. */ }
    const current = JSON.parse(await fs.readFile(CONFIG_PATH, "utf8"));
    await persistConfig(current.port, current.token, choice.id);
    await vscode.window.showInformationMessage(`PI²: X is connected to ${choice.label}. Run: pi2x provider status`);
  } catch (error) {
    const detail = String(error && error.message ? error.message : error || "Unknown error")
      .replace(/[\r\n\t]+/g, " ")
      .slice(0, 300);
    if (output) output.appendLine(`Model connection failed (${choice.id}): ${detail}`);
    await vscode.window.showErrorMessage(
      `Could not connect to ${choice.label}: ${detail || "Unknown model error"}`,
      "Show Output",
    ).then((action) => {
      if (action === "Show Output" && output) output.show(true);
    });
  }
}

function activate(context) {
  output = vscode.window.createOutputChannel("PI²: X IDE Model Bridge");
  context.subscriptions.push(output);
  context.subscriptions.push(vscode.commands.registerCommand("pi2x.startIdeModelBridge", async () => {
    try {
      await startBridge(context);
      vscode.window.showInformationMessage("PI²: X IDE model bridge is ready. Use 'pi2x provider list' in the terminal.");
    } catch {
      vscode.window.showErrorMessage("Could not start the PI²: X IDE model bridge.");
    }
  }));
  context.subscriptions.push(vscode.commands.registerCommand("pi2x.connectIdeModel", () => connectModel(context)));
  context.subscriptions.push(vscode.commands.registerCommand("pi2x.stopIdeModelBridge", stopBridge));
  void startBridge(context).catch(() => {
    if (output) output.appendLine("Could not start automatically. Run 'PI²: X: Start IDE Model Bridge'.");
  });
}

module.exports = { activate, deactivate: stopBridge };
