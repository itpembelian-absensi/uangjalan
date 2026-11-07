const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const backendDir = path.join(__dirname, "..", "backend");
const isWin = process.platform === "win32";
const venvDir = path.join(backendDir, ".venv");
const python = path.join(venvDir, isWin ? "Scripts/python.exe" : "bin/python");

function run(exe, args, { allowFail = false } = {}) {
  const result = spawnSync(exe, args, {
    cwd: backendDir,
    stdio: allowFail ? "pipe" : "inherit",
    shell: false,
    windowsHide: true,
    encoding: "utf-8",
  });
  if (!allowFail && result.status !== 0) {
    process.exit(result.status ?? 1);
  }
  return result;
}

function versionOf(exe, prefixArgs = []) {
  const result = spawnSync(
    exe,
    [...prefixArgs, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
    { encoding: "utf-8", windowsHide: true, shell: false }
  );
  if (result.status !== 0) return null;
  const match = (result.stdout || "").trim().match(/^(\d+)\.(\d+)/);
  if (!match) return null;
  return { major: Number(match[1]), minor: Number(match[2]) };
}

function isStable(version) {
  return Boolean(version && version.major === 3 && version.minor >= 11 && version.minor < 15);
}

function findBasePython() {
  const candidates = [];
  if (isWin) {
    for (const minor of [13, 12, 11]) {
      candidates.push({ exe: "py", prefixArgs: [`-3.${minor}`] });
    }
  }
  candidates.push({ exe: "python3", prefixArgs: [] }, { exe: "python", prefixArgs: [] });

  for (const candidate of candidates) {
    const version = versionOf(candidate.exe, candidate.prefixArgs);
    if (isStable(version)) {
      return { ...candidate, version };
    }
  }
  return null;
}

function venvUsable() {
  if (!fs.existsSync(python)) return false;
  if (!isStable(versionOf(python))) return false;
  return run(python, ["-c", "import pip"], { allowFail: true }).status === 0;
}

if (!venvUsable()) {
  const base = findBasePython();
  if (!base) {
    console.error(
      "[setup] Python 3.11, 3.12, atau 3.13 tidak ditemukan. Python 3.15 alpha di mesin ini membuat pip gagal."
    );
    process.exit(1);
  }
  if (fs.existsSync(venvDir)) {
    console.log("[setup] Virtual environment tidak cocok. Membuat ulang dengan Python stabil...");
    fs.rmSync(venvDir, { recursive: true, force: true });
  } else {
    console.log("[setup] Membuat virtual environment Python...");
  }
  console.log(`[setup] Memakai Python ${base.version.major}.${base.version.minor}`);
  run(base.exe, [...base.prefixArgs, "-m", "venv", ".venv"]);
}

console.log("[setup] Memastikan dependency backend terpasang...");
run(python, ["-m", "pip", "install", "-q", "-U", "pip"]);
run(python, ["-m", "pip", "install", "-q", "-r", "requirements.txt"]);

const envPath = path.join(backendDir, ".env");
const envExample = path.join(backendDir, ".env.example");
if (!fs.existsSync(envPath) && fs.existsSync(envExample)) {
  fs.copyFileSync(envExample, envPath);
  console.log("[setup] File backend/.env dibuat dari .env.example — sesuaikan DATABASE_URL jika perlu.");
}
