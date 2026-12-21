/**
 * steward-pack-gate inside a pi-subagents child session. index.ts registers this file with
 * pi-subagents, which then loads it in every local child of the main session. It is not in the
 * package's extension list, so it never loads in a main session.
 *
 * It handles tool calls only. hooks/pack_gate.py checks each one under the main session's id, so a
 * `before` command is held back by the main session's open files, and a folder the child works in
 * is checked when the main session finishes its turn. The child's own finish is not checked.
 *
 * It fails open: with no main session found, or on any error, the tool call goes through.
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { closeSync, existsSync, openSync, readSync } from "node:fs";
import { dirname } from "node:path";

import { runHook, toolCallFields, toolCallResult } from "./index.ts";

/** Read size for a session file's first line, the header. */
const HEADER_BYTES = 8192;

/**
 * The id of the main session a child belongs to: the outermost session whose folder holds the
 * child's session file. pi-subagents keeps a child's file under its parent's file name without
 * `.jsonl`, so the folders above a child name each parent and, last, the main session. The header's
 * `parentSession` is not followed: a forked main session has one too, and it names another session.
 */
export function mainSessionId(sessionFile: string | undefined): string | undefined {
	if (!sessionFile) return undefined;
	let main: string | undefined;
	for (let dir = dirname(sessionFile); dir !== dirname(dir); dir = dirname(dir)) {
		if (existsSync(`${dir}.jsonl`)) main = `${dir}.jsonl`;
	}
	if (!main) return undefined;
	const fd = openSync(main, "r");
	try {
		const buffer = Buffer.alloc(HEADER_BYTES);
		const header = JSON.parse(buffer.toString("utf8", 0, readSync(fd, buffer, 0, HEADER_BYTES, 0)).split("\n", 1)[0]);
		return header?.type === "session" && typeof header.id === "string" && header.id ? header.id : undefined;
	} finally {
		closeSync(fd);
	}
}

export default function packGateChild(pi: ExtensionAPI): void {
	pi.on("tool_call", async (event, ctx) => {
		try {
			const fields = toolCallFields(event);
			const main = fields && mainSessionId(ctx.sessionManager.getSessionFile());
			if (!main) return undefined;
			const { output } = await runHook("pre-tool", { session_id: `pi-${main}`, cwd: ctx.cwd, ...fields });
			return toolCallResult(output);
		} catch {
			return undefined; // fail open: pi blocks a tool when its handler throws
		}
	});
}
