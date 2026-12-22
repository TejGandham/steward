// Tests for the steward pi extension. A stand-in `pi` object records the
// handlers the extension registers; the handlers then run against the real
// hooks/delegation_hook.py, with HOME, the state dir and pi's config dir pointed
// at a throwaway directory. The real pi runtime is exercised by the smoke run
// described in README.md, not here.

import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import steward, { launchesWork } from "../../pi/extensions/steward-delegation/index.ts";

const ENV_KEYS = ["HOME", "XDG_STATE_HOME", "PI_CODING_AGENT_DIR", "STEWARD_DELEGATION_GATE", "STEWARD_DELEGATION_PYTHON", "PI_SUBAGENT_CHILD"];

let tmp;
let savedEnv;
let sessionCounter = 0;

beforeEach(() => {
	savedEnv = Object.fromEntries(ENV_KEYS.map((k) => [k, process.env[k]]));
	tmp = mkdtempSync(join(tmpdir(), "steward-pi-test-"));
	for (const dir of ["home", "state", "config"]) mkdirSync(join(tmp, dir));
	process.env.HOME = join(tmp, "home");
	process.env.XDG_STATE_HOME = join(tmp, "state");
	process.env.PI_CODING_AGENT_DIR = join(tmp, "config");
	for (const k of ["STEWARD_DELEGATION_GATE", "STEWARD_DELEGATION_PYTHON", "PI_SUBAGENT_CHILD"]) delete process.env[k];
});

afterEach(() => {
	for (const [k, v] of Object.entries(savedEnv)) {
		if (v === undefined) delete process.env[k];
		else process.env[k] = v;
	}
	rmSync(tmp, { recursive: true, force: true });
});

// `active`: the names getActiveTools returns (default: every registered tool), a function to run
// instead, or null for a host without getActiveTools.
function load({ tools = ["read", "bash", "edit", "write", "subagent"], active = tools } = {}) {
	const handlers = {};
	const notices = [];
	const pi = {
		on(name, handler) {
			(handlers[name] ??= []).push(handler);
		},
		getAllTools: () => tools.map((name) => ({ name })),
	};
	if (typeof active === "function") pi.getActiveTools = active;
	else if (active !== null) pi.getActiveTools = () => [...active];
	steward(pi);
	const id = `t${++sessionCounter}`;
	const ctx = {
		cwd: "/some/project",
		hasUI: true,
		ui: { notify: (msg, level) => notices.push({ msg, level }) },
		sessionManager: { getSessionId: () => id },
	};
	const fire = async (name, event) => {
		let result;
		for (const h of handlers[name] ?? []) result = await h(event, ctx);
		return result;
	};
	return { handlers, fire, notices, id };
}

// Sets a session's direct-edit counter as if `count` direct edits (default: the gate's limit
// of 10) had just run, so the next counted edit is #count+1. The extension's session id is
// `pi-<id>`, and the hook keeps one counter file per session under XDG_STATE_HOME.
function prime(id, count = 10) {
	const dir = join(tmp, "state", "steward-delegation");
	mkdirSync(dir, { recursive: true });
	writeFileSync(join(dir, `pi-${id}.json`), JSON.stringify({ count, last: Date.now() / 1000 }));
}

function hardGate() {
	process.env.STEWARD_DELEGATION_GATE = "hard";
}

let callCounter = 0;
const call = (toolName, input) => ({ type: "tool_call", toolCallId: `c${++callCounter}`, toolName, input });
const write = (path = "/some/project/src/a.txt") => call("write", { path, content: "x" });
const subagentResult = (input, isError = false, toolName = "subagent") => ({
	type: "tool_result",
	toolCallId: `c${++callCounter}`,
	toolName,
	input,
	content: [{ type: "text", text: "ok" }],
	isError,
});

function promptEvent(force) {
	return {
		type: "before_agent_start",
		prompt: "hi",
		systemPrompt: force ?? "base prompt",
		systemPromptOptions: { sections: {}, forceSystemPrompt: force },
	};
}

test("registers nothing inside a pi-subagents child", () => {
	process.env.PI_SUBAGENT_CHILD = "1";
	const { handlers } = load();
	assert.deepEqual(handlers, {});
});

test("injects the pi edict as the steward section", async () => {
	const { fire } = load();
	await fire("session_start", { type: "session_start", reason: "startup" });
	const event = promptEvent();
	assert.equal(await fire("before_agent_start", event), undefined);
	const text = event.systemPromptOptions.sections.steward;
	assert.match(text, /steward-delegating/);
	assert.match(text, /steward\.coder(?![\w-])/);
	assert.doesNotMatch(text, /STEWARD WARNING: the pi-subagents extension is not loaded/);
	assert.doesNotMatch(text, /<STEWARD>/);
});

test("warns when pi-subagents is not loaded", async () => {
	const { fire } = load({ tools: ["read", "bash", "edit", "write"] });
	await fire("session_start", { type: "session_start", reason: "startup" });
	const event = promptEvent();
	await fire("before_agent_start", event);
	assert.match(event.systemPromptOptions.sections.steward, /STEWARD WARNING: the pi-subagents extension is not loaded/);
	// With `pi --tools read,bash`, pi 1.10.0 registers no pi-subagents tool at all.
	assert.match(event.systemPromptOptions.sections.steward, /tool allowlist \(`pi --tools`\)/);
});

test("appends to a prompt another extension already replaced", async () => {
	const { fire } = load();
	await fire("session_start", { type: "session_start", reason: "startup" });
	const result = await fire("before_agent_start", promptEvent("forced prompt"));
	assert.match(result.systemPrompt, /^forced prompt\n\n<steward>\n/);
	assert.match(result.systemPrompt, /<\/steward>$/);
	assert.equal(await fire("before_agent_start", promptEvent(result.systemPrompt)), undefined);
});

test("hard mode: a direct write past the limit is blocked until a subagent launch", async () => {
	hardGate();
	const { fire, id } = load();
	prime(id, 9);
	assert.equal(await fire("tool_call", write()), undefined);
	const blocked = await fire("tool_call", write());
	assert.equal(blocked.block, true);
	assert.match(blocked.reason, /direct edit #11/);
	assert.match(blocked.reason, /steward\.coder(?![\w-])/);

	// a management call is not a delegation, and neither is a workflow that is only validated
	await fire("tool_result", subagentResult({}, false, "subagent_agents"));
	assert.equal((await fire("tool_call", write())).block, true);
	await fire("tool_result", subagentResult({ file: "/w.js", validate: true }, false, "subagent_workflow"));
	assert.equal((await fire("tool_call", write())).block, true);

	// a launch pi-subagents rejected is not a delegation either
	await fire("tool_result", subagentResult({ agent: "steward.no-such-profile", task: "x" }, true));
	assert.equal((await fire("tool_call", write())).block, true);

	await fire("tool_result", subagentResult({ agent: "steward.mechanic", task: "x" }));
	assert.equal(await fire("tool_call", write()), undefined);
	prime(id);
	assert.equal((await fire("tool_call", write())).block, true);

});

test("hard mode: a parallel launch, a workflow and a continued run each clear the block", async () => {
	hardGate();
	const { fire, id } = load();
	for (const [toolName, input] of [
		["subagent", { tasks: [{ agent: "steward.mechanic", task: "x" }] }],
		["subagent_workflow", { file: "/w.js" }],
		["subagent_resume", { id: "r1", message: "go on" }],
	]) {
		prime(id);
		assert.equal((await fire("tool_call", write())).block, true, toolName);
		await fire("tool_result", subagentResult(input, true, toolName));
		assert.equal((await fire("tool_call", write())).block, true, `${toolName} refused`);
		await fire("tool_result", subagentResult(input, false, toolName));
		assert.equal(await fire("tool_call", write()), undefined, toolName);
	}
});

test("without pi-subagents the delegation gate only reminds", async () => {
	hardGate();
	const { fire, id } = load({ tools: ["read", "bash", "edit", "write"] });
	prime(id);
	const second = write();
	assert.equal(await fire("tool_call", second), undefined);
	const result = await fire("tool_result", {
		type: "tool_result",
		toolCallId: second.toolCallId,
		toolName: "write",
		input: second.input,
		content: [{ type: "text", text: "wrote it" }],
		isError: false,
	});
	assert.match(result.content[1].text, /direct edit #11/);
	assert.doesNotMatch(result.content[1].text, /was not run/);
	assert.match(result.content[1].text, /STEWARD WARNING: the pi-subagents extension is not loaded/);
});

const NOT_AVAILABLE_NOTE = /subagent tool is not available in this session/;

async function pastLimitWriteNote(fire, id) {
	prime(id);
	const second = write();
	assert.equal(await fire("tool_call", second), undefined);
	const result = await fire("tool_result", {
		type: "tool_result",
		toolCallId: second.toolCallId,
		toolName: "write",
		input: second.input,
		content: [{ type: "text", text: "wrote it" }],
		isError: false,
	});
	return result.content[1].text;
}

test("subagent registered but not active: the delegation gate only reminds", async () => {
	hardGate();
	const { fire, id } = load({ active: ["read", "bash", "edit", "write"] });
	const note = await pastLimitWriteNote(fire, id);
	assert.match(note, /direct edit #11/);
	assert.doesNotMatch(note, /was not run/);
	assert.match(note, NOT_AVAILABLE_NOTE);
	// pi-subagents 0.91.0 refuses to load a config that holds the removed `toolActivation` key.
	assert.doesNotMatch(note, /toolActivation/);
	assert.doesNotMatch(note, /STEWARD WARNING: the pi-subagents extension is not loaded/);
});

test("subagent registered but not active: no missing-extension warning in the edict", async () => {
	const { fire } = load({ active: ["read", "bash", "edit", "write"] });
	await fire("session_start", { type: "session_start", reason: "startup" });
	const event = promptEvent();
	await fire("before_agent_start", event);
	assert.doesNotMatch(event.systemPromptOptions.sections.steward, /STEWARD WARNING: the pi-subagents extension is not loaded/);
});

test("other subagent tools without `subagent` cannot delegate: the gate only reminds", async () => {
	hardGate();
	const { fire, id } = load({ active: ["read", "bash", "edit", "write", "subagent_wait", "subagents_enable"] });
	assert.match(await pastLimitWriteNote(fire, id), NOT_AVAILABLE_NOTE);
});

test("subagent active: a write past the limit is blocked", async () => {
	hardGate();
	const { fire, id } = load({ active: ["read", "write", "subagent"] });
	prime(id);
	assert.equal((await fire("tool_call", write())).block, true);
});

test("host without getActiveTools falls back to the registered tools", async () => {
	hardGate();
	const blocking = load({ active: null });
	prime(blocking.id);
	assert.equal((await blocking.fire("tool_call", write())).block, true);

	const missing = load({ tools: ["read", "bash", "edit", "write"], active: null });
	const note = await pastLimitWriteNote(missing.fire, missing.id);
	assert.match(note, /STEWARD WARNING: the pi-subagents extension is not loaded/);
});

test("getActiveTools throwing makes the delegation gate remind, not block", async () => {
	hardGate();
	const { fire, id } = load({
		active: () => {
			throw new Error("boom");
		},
	});
	const note = await pastLimitWriteNote(fire, id);
	assert.match(note, /direct edit #11/);
	assert.match(note, NOT_AVAILABLE_NOTE);
});

test("soft mode adds the not-available note when no delegation tool is active", async () => {
	mkdirSync(join(tmp, "config", "steward-delegation"));
	writeFileSync(join(tmp, "config", "steward-delegation", "gate"), "soft\n");
	const { fire, id } = load({ active: ["read", "bash", "edit", "write"] });
	const note = await pastLimitWriteNote(fire, id);
	assert.match(note, /direct edit #11/);
	assert.match(note, NOT_AVAILABLE_NOTE);
});

test("runs that skip before_agent_start get the edict in their messages", async () => {
	const { fire } = load();
	await fire("session_start", { type: "session_start", reason: "startup" });
	const messages = [{ role: "custom", customType: "subagent-done", content: "child finished", display: true }];

	// a run started by a notice, with no user prompt
	const result = await fire("context", { type: "context", messages });
	assert.equal(result.messages.length, 2);
	assert.equal(result.messages[1].role, "custom");
	assert.match(result.messages[1].content, /steward\.coder(?![\w-])/);
	assert.equal(messages.length, 1);

	// a prompted run already has it in the system prompt
	await fire("before_agent_start", promptEvent());
	assert.equal(await fire("context", { type: "context", messages }), undefined);

	// after that run settles, the next unprompted run needs it again
	await fire("agent_settled", { type: "agent_settled" });
	assert.equal((await fire("context", { type: "context", messages })).messages.length, 2);
});

// pi 1.2.0 (dist/core/extensions/types.d.ts: BeforeAgentStartEvent = BeforeAgentStartUserEvent |
// BeforeAgentStartCustomEvent) also fires before_agent_start for an idle
// sendMessage({ triggerTurn: true }) run, with messageType "custom", a `message` and no `prompt`.
function customRunEvent() {
	const { prompt, ...rest } = promptEvent();
	return { ...rest, messageType: "custom", message: { role: "custom", customType: "subagent-done", content: "child finished", display: true } };
}

test("pi 1.2.0 user run: the edict section is injected as before", async () => {
	const { fire } = load();
	await fire("session_start", { type: "session_start", reason: "startup" });
	const event = { ...promptEvent(), messageType: "user" };
	assert.equal(await fire("before_agent_start", event), undefined);
	assert.match(event.systemPromptOptions.sections.steward, /steward\.coder(?![\w-])/);
	assert.equal(await fire("context", { type: "context", messages: [] }), undefined);
});

test("pi 1.2.0 triggerTurn run: the edict goes in the system prompt once, not also in the messages", async () => {
	const { fire } = load();
	await fire("session_start", { type: "session_start", reason: "startup" });
	const user = { ...promptEvent(), messageType: "user" };
	await fire("before_agent_start", user);
	await fire("agent_settled", { type: "agent_settled" });

	const event = customRunEvent();
	assert.equal(await fire("before_agent_start", event), undefined);
	// the same section text as a user run, so the system prompt (and its cache) is unchanged
	assert.equal(event.systemPromptOptions.sections.steward, user.systemPromptOptions.sections.steward);
	assert.deepEqual(Object.keys(event.systemPromptOptions.sections), ["steward"]);
	const messages = [event.message];
	assert.equal(await fire("context", { type: "context", messages }), undefined);
	assert.equal(await fire("context", { type: "context", messages }), undefined);

	// a forced prompt on a custom run gets the section appended once
	await fire("agent_settled", { type: "agent_settled" });
	const forced = { ...customRunEvent(), systemPrompt: "forced", systemPromptOptions: { sections: {}, forceSystemPrompt: "forced" } };
	const result = await fire("before_agent_start", forced);
	assert.equal(result.systemPrompt.match(/<steward>/g).length, 1);
});

test("read-only bash and allowlisted paths pass", async () => {
	hardGate();
	const { fire, id } = load();
	prime(id);
	for (let i = 0; i < 3; i++) {
		assert.equal(await fire("tool_call", call("bash", { command: "git status && ls -la" })), undefined);
		assert.equal(await fire("tool_call", write("/tmp/scratch.txt")), undefined);
		assert.equal(await fire("tool_call", call("edit", { path: "AGENTS.md", edits: [] })), undefined);
	}
});

test("soft mode lets the edit run and appends the reminder to its result", async () => {
	mkdirSync(join(tmp, "config", "steward-delegation"));
	writeFileSync(join(tmp, "config", "steward-delegation", "gate"), "soft\n");
	const { fire, id } = load();
	prime(id);
	const second = write();
	assert.equal(await fire("tool_call", second), undefined);
	const result = await fire("tool_result", {
		type: "tool_result",
		toolCallId: second.toolCallId,
		toolName: "write",
		input: second.input,
		content: [{ type: "text", text: "wrote it" }],
		isError: false,
	});
	assert.equal(result.content.length, 2);
	assert.match(result.content[1].text, /direct edit #11/);
});

test("fails open when python cannot start", async () => {
	process.env.STEWARD_DELEGATION_PYTHON = join(tmp, "no-such-python");
	hardGate();
	const { fire, notices, id } = load();
	prime(id);
	await fire("session_start", { type: "session_start", reason: "startup" });
	assert.match(notices[0].msg, /python3 was not found/);
	const event = promptEvent();
	await fire("before_agent_start", event);
	assert.equal(event.systemPromptOptions.sections.steward, undefined);
	assert.equal(await fire("tool_call", write()), undefined);
	assert.equal(await fire("tool_call", write()), undefined);
});

test("launchesWork", () => {
	assert.equal(launchesWork("subagent", { agent: "steward.coder", task: "x" }), true);
	assert.equal(launchesWork("subagent", { tasks: [{ agent: "steward.coder", task: "x" }] }), true);
	assert.equal(launchesWork("subagent", { tasks: [] }), false);
	assert.equal(launchesWork("subagent", {}), false);
	assert.equal(launchesWork("subagent", undefined), false);
	// With workflow scripts disabled, steps in order go in `options.chain` (pi-subagents 0.91.0
	// docs/tool-reference.md, launch options).
	assert.equal(launchesWork("subagent", { options: { chain: [{ agent: "steward.coder", task: "x" }] } }), true);
	assert.equal(launchesWork("subagent_workflow", { file: "/w.js" }), true);
	assert.equal(launchesWork("subagent_workflow", {}), true);
	assert.equal(launchesWork("subagent_workflow", { file: "/w.js", validate: true }), false);
	assert.equal(launchesWork("subagent_resume", { id: "r1", message: "go on" }), true);
	for (const tool of ["subagent_agents", "subagent_status", "subagent_wait", "subagent_stop", "subagent_launch", "write"]) {
		assert.equal(launchesWork(tool, { agent: "steward.coder", task: "x" }), false, tool);
	}
});
