import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const tmp = mkdtempSync(join(tmpdir(), "objectloom-e2e-"));
const runs = join(tmp, "runs");
const state = join(tmp, "state");
mkdirSync(runs, { recursive: true });
const port = process.env.E2E_PORT ?? "8791";

const child = spawn(
  "uv",
  [
    "run",
    "--locked",
    "--no-sync",
    "python",
    "studio/tests/e2e_server.py",
    runs,
    state,
    port,
  ],
  { cwd: root, stdio: "inherit", env: process.env },
);

let stopping = false;
function cleanup() {
  try {
    rmSync(tmp, { recursive: true, force: true });
  } catch {
    // best effort
  }
}
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  try {
    child.kill("SIGTERM");
  } catch {
    // already gone
  }
  const timer = setTimeout(() => {
    try {
      child.kill("SIGKILL");
    } catch {
      // already gone
    }
    cleanup();
    process.exit(code);
  }, 1500);
  timer.unref();
  child.once("exit", () => {
    cleanup();
    process.exit(code);
  });
}

process.on("SIGTERM", () => stop(0));
process.on("SIGINT", () => stop(0));
child.on("exit", (code) => {
  cleanup();
  process.exit(code ?? 0);
});
