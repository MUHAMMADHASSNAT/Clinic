// Run a Python command inside backend/ using the backend virtualenv if it exists.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const win = process.platform === "win32";
const venv = path.join(root, "backend", ".venv", win ? "Scripts/python.exe" : "bin/python");
const py = existsSync(venv) ? venv : win ? "python" : "python3";
const r = spawnSync(py, process.argv.slice(2), { cwd: path.join(root, "backend"), stdio: "inherit" });
process.exit(r.status ?? 1);
