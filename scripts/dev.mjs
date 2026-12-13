#!/usr/bin/env node
/**
 * One command to run everything locally (no Docker):
 *   npm run dev
 * Starts MongoDB (system `mongod` or the portable one in .local/), seeds demo data,
 * then runs the FastAPI backend (port 8000) and the Next.js frontend (port 3000).
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const win = process.platform === "win32";
const venvPy = path.join(root, "backend", ".venv", win ? "Scripts/python.exe" : "bin/python");
const py = existsSync(venvPy) ? venvPy : win ? "python" : "python3";
const children = [];

const color = { mongo: "\x1b[32m", api: "\x1b[36m", web: "\x1b[35m" };
function run(name, cmd, args, opts = {}) {
  const p = spawn(cmd, args, { cwd: root, shell: win && cmd === "npm", ...opts });
  const tag = `${color[name] ?? ""}[${name}]\x1b[0m `;
  p.stdout?.on("data", (d) => process.stdout.write(d.toString().replace(/^(?=.)/gm, tag)));
  p.stderr?.on("data", (d) => process.stderr.write(d.toString().replace(/^(?=.)/gm, tag)));
  p.on("exit", (code) => console.log(`${tag}exited with code ${code}`));
  children.push(p);
  return p;
}

function portOpen(port) {
  return new Promise((resolve) => {
    const s = net.connect(port, "127.0.0.1");
    s.on("connect", () => { s.end(); resolve(true); });
    s.on("error", () => resolve(false));
  });
}

function findMongod() {
  const which = spawnSync(win ? "where" : "which", ["mongod"], { encoding: "utf8" });
  if (which.status === 0) return which.stdout.split(/\r?\n/)[0].trim();
  const local = path.join(root, ".local");
  if (existsSync(local)) {
    for (const d of readdirSync(local)) {
      const bin = path.join(local, d, "bin", win ? "mongod.exe" : "mongod");
      if (existsSync(bin)) return bin;
    }
  }
  return null;
}

async function main() {
  if (!(await portOpen(27017))) {
    const mongod = findMongod();
    if (!mongod) {
      console.error("MongoDB is not running and no mongod binary was found.\nStart MongoDB (e.g. `docker compose up -d mongo`) or install it, then retry.");
      process.exit(1);
    }
    const dbPath = path.join(root, ".local", "mongo-data");
    mkdirSync(dbPath, { recursive: true });
    run("mongo", mongod, ["--dbpath", dbPath, "--port", "27017", "--bind_ip", "127.0.0.1", "--quiet"]);
    for (let i = 0; i < 40 && !(await portOpen(27017)); i++) await new Promise((r) => setTimeout(r, 500));
  }
  console.log("MongoDB is up. Seeding demo data…");
  spawnSync(py, ["seed.py"], { cwd: path.join(root, "backend"), stdio: "inherit" });

  run("api", py, ["-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"], { cwd: path.join(root, "backend") });
  run("web", "npm", ["run", "dev"], { cwd: path.join(root, "frontend") });
  console.log("\n  Frontend: http://localhost:3000\n  API docs: http://localhost:8000/docs\n");
}

function shutdown() {
  for (const c of children) { try { win ? spawnSync("taskkill", ["/pid", String(c.pid), "/T", "/F"]) : c.kill("SIGTERM"); } catch { /* ignore */ } }
  process.exit(0);
}
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
main();
