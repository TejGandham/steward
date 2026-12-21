// Tests for the steward-pack-gate pi extension. A stand-in `pi` object
// records the handlers the extension registers; the handlers then run against
// the real hooks/pack_gate.py, with HOME, the state dir and pi's config dir
// pointed at a throwaway directory.

import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import packGate, {
	HOOK_SCRIPT,
	PLUGIN_ROOT,
	isGateRetry,
	sessionSource,
} from "../../pi/extensions/steward-pack-gate/index.ts";

const ENV_KEYS = ["HOME", "XDG_STATE_HOME", "PI_CODING_AGENT_DIR", "STEWARD_PACK_GATE", "STEWARD_PACK_GATE_PYTHON", "PI_SUBAGENT_CHILD"];

let tmp;
let savedEnv;

beforeEach(() => {
	savedEnv = Object.fromEntries(ENV_KEYS.map((k) => [k, process.env[k]]));
	tmp = realpathSync(mkdtempSync(join(tmpdir(), "steward-pack-gate-pi-test-")));
	for (const dir of ["home", "state", "config"]) mkdirSync(join(tmp, dir));
	process.env.HOME = join(tmp, "home");
	process.env.XDG_STATE_HOME = join(tmp, "state");
	process.env.PI_CODING_AGENT_DIR = join(tmp, "config");
	for (const k of ["STEWARD_PACK_GATE", "STEWARD_PACK_GATE_PYTHON", "PI_SUBAGENT_CHILD"]) delete process.env[k];
});

afterEach(() => {
	for (const [k, v] of Object.entries(savedEnv)) {
		if (v === undefined) delete process.env[k];
		else process.env[k] = v;
	}
	rmSync(tmp, { recursive: true, force: true });
});

/** A folder gated for *.py, with one Python file, like tests/helpers.py `repo`. */
function repo(mode = "hard") {
	const root = join(tmp, "repo");
	mkdirSync(join(root, ".steward"), { recursive: true });
	writeFileSync(join(root, "app.py"), "a = 1\n");
	const gate = { mode, packs: { "python-stack-pack": { files: ["**/*.py"] } }, before: ["git push"] };
	writeFileSync(join(root, ".steward", "pack-gate.json"), JSON.stringify(gate));
	return root;
}

function load(cwd = "/some/project") {
	const handlers = {};
	const notices = [];
	const pi = {
		on(name, handler) {
			(handlers[name] ??= []).push(handler);
		},
	};
	packGate(pi);
	const ctx = {
		cwd,
		hasUI: true,
		ui: { notify: (msg, level) => notices.push({ msg, level }) },
		sessionManager: { getSessionId: () => "s1" },
	};
	const fire = async (name, event) => {
		let result;
		for (const h of handlers[name] ?? []) result = await h(event, ctx);
		return result;
	};
	return { handlers, fire, notices };
}

let callCounter = 0;
const call = (toolName, input) => ({ type: "tool_call", toolCallId: `c${++callCounter}`, toolName, input });
const start = (reason = "startup") => ({ type: "session_start", reason });
const settle = (contextMessages, outcome = "completed", entries = []) => ({
	type: "agent_before_settle",
	outcome,
	entries,
	continue: false,
	context: { canContinue: false, contextMessages },
});
const user = { role: "user", content: "q" };
const answer = { role: "assistant", content: [{ type: "text", text: "done" }] };
const own = { role: "custom", customType: "steward-pack-gate", content: "review" };
const prose = { role: "custom", customType: "steward-prose-gate", content: "prose" };

test("the hook script resolves inside this plugin", () => {
	const here = dirname(fileURLToPath(import.meta.url));
	assert.equal(PLUGIN_ROOT, resolve(here, "..", ".."));
	assert.equal(HOOK_SCRIPT, join(PLUGIN_ROOT, "hooks", "pack_gate.py"));
});

test("registers nothing inside a pi-subagents child", () => {
	process.env.PI_SUBAGENT_CHILD = "1";
	const { handlers } = load();
	assert.deepEqual(handlers, {});
});

test("sessionSource maps pi's start reasons", () => {
	assert.equal(sessionSource("resume"), "resume");
	assert.equal(sessionSource("startup"), "resume");
	assert.equal(sessionSource("reload"), "reload");
	assert.equal(sessionSource("new"), "startup");
	assert.equal(sessionSource("fork"), "startup");
});

test("isGateRetry walks back to the gate's own message", () => {
	assert.equal(isGateRetry([]), false);
	assert.equal(isGateRetry([user, answer]), false);
	assert.equal(isGateRetry([user, answer, own, answer]), true);
	assert.equal(isGateRetry([user, answer, own, answer, prose, answer]), true);
	assert.equal(isGateRetry([own, answer, user, answer]), false);
});

test("git push is denied after a gated file changed", async () => {
	const root = repo();
	const { fire } = load(root);
	await fire("session_start", start());
	assert.equal(await fire("tool_call", call("bash", { command: "git push" })), undefined);
	assert.equal(await fire("tool_call", call("edit", { path: join(root, "app.py") })), undefined);
	writeFileSync(join(root, "app.py"), "a = 2\n");
	const result = await fire("tool_call", call("bash", { command: "git push" }));
	assert.equal(result.block, true);
	assert.match(result.reason, /python-stack-pack/);
	assert.equal(await fire("tool_call", call("bash", { command: "git status" })), undefined);
});

test("other tools never run python", async () => {
	process.env.STEWARD_PACK_GATE_PYTHON = join(tmp, "no-such-python");
	const { fire, notices } = load();
	assert.equal(await fire("tool_call", call("read", { path: "a.py" })), undefined);
	assert.equal(await fire("tool_call", call("grep", { pattern: "x" })), undefined);
	assert.equal(notices.length, 0);
});

test("a changed gated file at settle sends the agent back, keeping earlier entries", async () => {
	const root = repo();
	const { fire } = load(root);
	await fire("session_start", start());
	writeFileSync(join(root, "app.py"), "a = 2\n");
	const earlier = { type: "custom_message", customType: "steward-prose-gate", content: "p", display: true };
	const result = await fire("agent_before_settle", settle([user, answer], "completed", [earlier]));
	assert.equal(result.continue, true);
	assert.deepEqual(result.entries[0], earlier);
	assert.equal(result.entries[1].type, "custom_message");
	assert.equal(result.entries[1].customType, "steward-pack-gate");
	assert.equal(result.entries[1].display, true);
	assert.match(result.entries[1].content, /python-stack-pack/);
	assert.equal(await fire("agent_before_settle", settle([user, answer], "aborted")), undefined);
});

test("a let-through systemMessage goes to notify", async () => {
	const root = repo("soft");
	const { fire, notices } = load(root);
	await fire("session_start", start());
	writeFileSync(join(root, "app.py"), "a = 2\n");
	assert.equal((await fire("agent_before_settle", settle([user, answer]))).continue, true);
	// soft mode asks once; the retry is let through with a notice
	assert.equal(await fire("agent_before_settle", settle([user, answer, own, answer])), undefined);
	assert.equal(notices.length, 1);
	assert.equal(notices[0].level, "warning");
	assert.match(notices[0].msg, /steward-pack-gate/);
});

test("python missing: one notice, then the gate fails open", async () => {
	process.env.STEWARD_PACK_GATE_PYTHON = join(tmp, "no-such-python");
	const { fire, notices } = load(repo());
	assert.equal(await fire("session_start", start()), undefined);
	assert.equal(await fire("tool_call", call("bash", { command: "git push" })), undefined);
	assert.equal(await fire("agent_before_settle", settle([user, answer])), undefined);
	assert.equal(notices.length, 1);
	assert.match(notices[0].msg, /pack gate is off/);
	assert.equal(notices[0].level, "warning");
});
