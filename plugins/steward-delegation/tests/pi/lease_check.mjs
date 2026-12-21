// Helper for ../test_pi_model_plan_apply_final.py. Drives the installed
// pi-subagents settings lease (src/shared/file-lease.js, withFileLease) against
// a file the caller names; it never touches the real ~/.pi/agent.
//
// usage: node lease_check.mjs <pi-subagents dir> <action> <file>
//   try  -> one attempt (waitMs 0); prints {"took": true} or {"took": false, "error": "<class>"}
//   hold -> takes the lease, prints {"held": true, "owner": {...}}, holds it until
//           stdin closes, then releases it
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [dir, action, file] = process.argv.slice(2);
const out = (value) => process.stdout.write(`${JSON.stringify(value)}\n`);
const lease = await import(pathToFileURL(join(dir, "src/shared/file-lease.js")).href);

if (action === "try") {
	try {
		lease.withFileLease(file, () => undefined, 0);
		out({ took: true });
	} catch (err) {
		out({ took: false, error: err?.constructor?.name ?? String(err) });
	}
} else if (action === "hold") {
	lease.withFileLease(file, () => {
		out({ held: true, owner: JSON.parse(readFileSync(`${file}.write-lock/owner.json`, "utf8")) });
		readFileSync(0);
	}, 0);
} else {
	out({ error: `unknown action ${action}` });
	process.exit(2);
}
