// Create backend/.venv and install requirements (+ optional CrewAI).
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const be = path.join(root, "backend");
const win = process.platform === "win32";
const sh = (cmd, args) => { const r = spawnSync(cmd, args, { cwd: be, stdio: "inherit" }); if (r.status) process.exit(r.status); };
if (!existsSync(path.join(be, ".venv"))) sh(win ? "python" : "python3", ["-m", "venv", ".venv"]);
const py = path.join(be, ".venv", win ? "Scripts/python.exe" : "bin/python");
sh(py, ["-m", "pip", "install", "-r", "requirements-dev.txt"]);
const ai = spawnSync(py, ["-m", "pip", "install", "-r", "requirements-ai.txt"], { cwd: be, stdio: "inherit" });
if (ai.status) console.warn("CrewAI could not be installed - the app will run in mock AI mode.");
if (!existsSync(path.join(be, ".env"))) copyFileSync(path.join(be, ".env.example"), path.join(be, ".env"));
const fe = path.join(root, "frontend");
if (!existsSync(path.join(fe, ".env.local"))) copyFileSync(path.join(fe, ".env.example"), path.join(fe, ".env.local"));
console.log("Backend ready.");
