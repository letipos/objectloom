import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";

const schema = execFileSync(
  "uv",
  [
    "run",
    "--project",
    "../..",
    "--no-sync",
    "python",
    "-c",
    "import json; from objectloom.studio.api import app; print(json.dumps(app.openapi()))",
  ],
  { encoding: "utf8" },
);
writeFileSync(
  "src/api.generated.ts",
  "// Generated from the local FastAPI schema.\n" +
    astToString(await openapiTS(JSON.parse(schema))),
);
