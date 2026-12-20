import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");

function workspace(prefix) {
  const tmp = mkdtempSync(join(tmpdir(), prefix));
  const runs = join(tmp, "runs");
  const state = join(tmp, "state");
  mkdirSync(runs, { recursive: true });
  return { tmp, runs, state };
}

const mainWs = workspace("objectloom-e2e-");
const cloudWs = workspace("objectloom-e2e-cloud-");

function startServer(ws, port, env) {
  return spawn(
    "uv",
    [
      "run",
      "--locked",
      "--no-sync",
      "python",
      "studio/tests/e2e_server.py",
      ws.runs,
      ws.state,
      port,
    ],
    { cwd: root, stdio: "inherit", env },
  );
}

const mainPort = process.env.E2E_PORT ?? "8791";
const cloudPort = process.env.E2E_CLOUD_PORT ?? "8792";

const mainChild = startServer(mainWs, mainPort, process.env);
const cloudChild = startServer(cloudWs, cloudPort, {
  ...process.env,
  OBJECTLOOM_STUDIO_ALLOW_CLOUD: "1",
  BFL_API_KEY: "fixture-cloud-test-key",
});
const children = [mainChild, cloudChild];

let stopping = false;
function cleanup() {
  for (const ws of [mainWs, cloudWs]) {
    try {
      rmSync(ws.tmp, { recursive: true, force: true });
    } catch {
      // best effort
    }
  }
}
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    try {
      child.kill("SIGTERM");
    } catch {
      // already gone
    }
  }
  const timer = setTimeout(() => {
    for (const child of children) {
      try {
        child.kill("SIGKILL");
      } catch {
        // already gone
      }
    }
    cleanup();
    process.exit(code);
  }, 1500);
  timer.unref();
  Promise.all(
    children.map(
      (child) =>
        new Promise((resolveExit) => {
          if (child.exitCode !== null) resolveExit(undefined);
          else child.once("exit", () => resolveExit(undefined));
        }),
    ),
  ).then(() => {
    cleanup();
    process.exit(code);
  });
}

process.on("SIGTERM", () => stop(0));
process.on("SIGINT", () => stop(0));
mainChild.on("exit", (code) => {
  cleanup();
  process.exit(code ?? 0);
});
cloudChild.on("exit", () => {
  if (!stopping) {
    // The main server remains the readiness anchor; tests poll cloud readiness.
  }
});
