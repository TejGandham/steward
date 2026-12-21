// Tests for the steward-pack-gate pi extension. A stand-in `pi` object
// records the handlers the extension registers; the handlers then run against
// the real hooks/pack_gate.py, with HOME, the state dir and pi's config dir
// pointed at a throwaway directory.

import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { chmodSync, existsSync, mkdtempSync, mkdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import packGate, {
	CHILD_EXTENSION,
	HOOK_SCRIPT,
	PLUGIN_ROOT,
	isGateRetry,
	sessionSource,
} from "../../pi/extensions/steward-pack-gate/index.ts";
import packGateChild, { mainSessionId } from "../../pi/extensions/steward-pack-gate/child.ts";

/** The table steward plugins share to register child extensions: see index.ts. */
const CHILD_SLOTS = Symbol.for("steward.pi.child-extensions.v1");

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
	delete globalThis[CHILD_SLOTS];
	delete globalThis.__packGateTestRegistrations;
});

/** A folder gated for *.py, with one Python file, like tests/helpers.py `repo`. */
function repo(mode = "hard", name = "repo") {
	const root = join(tmp, name);
	mkdirSync(join(root, ".steward"), { recursive: true });
	writeFileSync(join(root, "app.py"), "a = 1\n");
	const gate = { mode, packs: { "python-stack-pack": { files: ["**/*.py"] } }, before: ["git push"] };
	writeFileSync(join(root, ".steward", "pack-gate.json"), JSON.stringify(gate));
	return root;
}

function load(cwd = "/some/project", tools = []) {
	const handlers = {};
	const notices = [];
	const pi = {
		on(name, handler) {
			(handlers[name] ??= []).push(handler);
		},
		getAllTools: () => tools,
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

// ---------------------------------------------------------------------------
// pi-subagents children
// ---------------------------------------------------------------------------

/** A stand-in pi-subagents package: one registration per session, like the real one. */
function subagents() {
	const baseDir = join(tmp, "pi-subagents");
	mkdirSync(baseDir);
	const exports = { "./required-child-extensions": "./required-child-extensions.js" };
	writeFileSync(join(baseDir, "package.json"), JSON.stringify({ name: "pi-subagents", type: "module", exports }));
	writeFileSync(
		join(baseDir, "required-child-extensions.js"),
		`export function registerRequiredChildExtensions({ sessionId, extensions }) {
	const live = globalThis.__packGateTestRegistrations;
	if (live.has(sessionId)) throw new Error("already registered for this session");
	live.set(sessionId, extensions);
	return { dispose: () => live.get(sessionId) === extensions && live.delete(sessionId) };
}
`,
	);
	const live = (globalThis.__packGateTestRegistrations = new Map());
	return { live, tools: [{ name: "subagent", sourceInfo: { baseDir } }] };
}

/** Session files laid out as pi-subagents does: a main session (id s1), its child, and that child's child. */
function sessionFiles(mainHeader = {}) {
	const main = join(tmp, "sessions", "2026-12-21T00-00-00-000Z_s1.jsonl");
	const child = join(tmp, "sessions", "2026-12-21T00-00-00-000Z_s1", "call-1", "run-0", "session.jsonl");
	const nested = join(dirname(child), "session", "call-2", "run-0", "session.jsonl");
	const write = (file, header) => {
		mkdirSync(dirname(file), { recursive: true });
		writeFileSync(file, `${JSON.stringify({ type: "session", version: 3, ...header })}\n{"type":"model_change"}\n`);
	};
	write(main, { id: "s1", ...mainHeader });
	write(child, { id: "c1", parentSession: main });
	write(nested, { id: "c2", parentSession: child });
	return { main, child, nested };
}

function loadChild(cwd, sessionFile) {
	const handlers = {};
	packGateChild({
		on(name, handler) {
			(handlers[name] ??= []).push(handler);
		},
	});
	const ctx = { cwd, hasUI: false, sessionManager: { getSessionId: () => "c1", getSessionFile: () => sessionFile } };
	return { handlers, toolCall: (toolName, input) => handlers.tool_call[0](call(toolName, input), ctx) };
}

/** Puts a script that only leaves a mark in python's place. Returns a check for the mark. */
function pythonSpy() {
	const mark = join(tmp, "python-ran");
	const script = join(tmp, "spy-python");
	writeFileSync(script, `#!/bin/sh\ntouch "${mark}"\n`);
	chmodSync(script, 0o755);
	process.env.STEWARD_PACK_GATE_PYTHON = script;
	return () => existsSync(mark);
}

test("the child extension sits beside the main one", () => {
	assert.equal(CHILD_EXTENSION, join(PLUGIN_ROOT, "pi", "extensions", "steward-pack-gate", "child.ts"));
	assert.equal(existsSync(CHILD_EXTENSION), true);
});

test("mainSessionId: the session whose folder holds the child's file", () => {
	assert.equal(mainSessionId(sessionFiles().child), "s1");
});

test("mainSessionId: a child of a child names the main session", () => {
	assert.equal(mainSessionId(sessionFiles().nested), "s1");
});

test("mainSessionId: a forked main session is not traced back to its origin", () => {
	const origin = join(tmp, "sessions", "origin.jsonl");
	const { child } = sessionFiles({ parentSession: origin });
	writeFileSync(origin, `${JSON.stringify({ type: "session", id: "origin" })}\n`);
	assert.equal(mainSessionId(child), "s1");
});

test("mainSessionId: nothing without a session file around the child's", () => {
	const lone = join(tmp, "lone", "session.jsonl");
	mkdirSync(dirname(lone));
	writeFileSync(lone, `${JSON.stringify({ type: "session", id: "c1" })}\n`);
	assert.equal(mainSessionId(lone), undefined);
	assert.equal(mainSessionId(undefined), undefined);
});

test("the child handles tool calls only", () => {
	assert.deepEqual(Object.keys(loadChild("/some/project", undefined).handlers), ["tool_call"]);
});

test("a child's git push is held back by the main session's open file", async () => {
	const root = repo();
	const { fire } = load(root);
	await fire("session_start", start());
	writeFileSync(join(root, "app.py"), "a = 2\n");
	const result = await loadChild(root, sessionFiles().child).toolCall("bash", { command: "git push" });
	assert.equal(result.block, true);
	assert.match(result.reason, /python-stack-pack/);
});

test("a child's folder is checked when the main session finishes", async () => {
	const other = repo("hard", "other");
	const { fire } = load(repo());
	await fire("session_start", start());
	assert.equal(await loadChild(other, sessionFiles().child).toolCall("write", { path: "app.py" }), undefined);
	writeFileSync(join(other, "app.py"), "a = 2\n");
	const result = await fire("agent_before_settle", settle([user, answer]));
	assert.equal(result.continue, true);
	assert.ok(result.entries[0].content.includes(join(other, "app.py")));
});

test("a child's other tools never run python", async () => {
	const ran = pythonSpy();
	assert.equal(await loadChild(repo(), sessionFiles().child).toolCall("read", { path: "app.py" }), undefined);
	assert.equal(ran(), false);
});

test("a child with no main session lets the call through without python", async () => {
	const ran = pythonSpy();
	assert.equal(await loadChild(repo(), undefined).toolCall("bash", { command: "git push" }), undefined);
	assert.equal(ran(), false);
});

test("a child whose main session file is broken lets the call through", async () => {
	const ran = pythonSpy();
	const { main, child } = sessionFiles();
	writeFileSync(main, "not json\n");
	assert.equal(await loadChild(repo(), child).toolCall("bash", { command: "git push" }), undefined);
	assert.equal(ran(), false);
});

test("session start has pi-subagents load the child file for this session", async () => {
	const { live, tools } = subagents();
	const { fire, notices } = load(repo(), tools);
	await fire("session_start", start());
	assert.deepEqual(live.get("s1"), [{ id: "steward-pack-gate", path: CHILD_EXTENSION }]);
	assert.equal(notices.length, 0);
});

test("a second session start registers again without a clash", async () => {
	const { live, tools } = subagents();
	const { fire, notices } = load(repo(), tools);
	await fire("session_start", start());
	await fire("session_start", start("reload"));
	assert.equal(live.get("s1").length, 1);
	assert.equal(notices.length, 0);
});

test("another steward plugin's child file stays registered", async () => {
	const { live, tools } = subagents();
	globalThis[CHILD_SLOTS] = new Map([["s1", { files: new Map([["steward-prose-gate", "/prose/child.ts"]]) }]]);
	await load(repo(), tools).fire("session_start", start());
	assert.deepEqual(live.get("s1"), [
		{ id: "steward-prose-gate", path: "/prose/child.ts" },
		{ id: "steward-pack-gate", path: CHILD_EXTENSION },
	]);
});

test("session shutdown removes the registration", async () => {
	const { live, tools } = subagents();
	const { fire } = load(repo(), tools);
	await fire("session_start", start());
	assert.equal(live.size, 1);
	await fire("session_shutdown", { type: "session_shutdown", reason: "quit" });
	assert.equal(live.size, 0);
});

test("without pi-subagents nothing is registered and nobody is told", async () => {
	const { fire, notices } = load(repo());
	await fire("session_start", start());
	assert.equal(notices.length, 0);
	assert.equal(globalThis[CHILD_SLOTS], undefined);
});

test("a failed registration gives one notice and blocks nothing", async () => {
	const { live, tools } = subagents();
	live.set("s1", [{ id: "someone-else", path: "/x.ts" }]);
	const { fire, notices } = load(repo(), tools);
	await fire("session_start", start());
	await fire("session_start", start("reload"));
	assert.equal(notices.length, 1);
	assert.equal(notices[0].level, "warning");
	assert.match(notices[0].msg, /subagents are not checked/);
	assert.equal(await fire("tool_call", call("subagent", { agent: "worker", task: "t" })), undefined);
});
