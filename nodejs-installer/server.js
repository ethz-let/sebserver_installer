/*
 * Author: Nexterday (https://github.com/Nexterday)
 * Copyright (c) 2026 ETH Zurich
 * License: GNU General Public License v3.0 (GPL-3.0)
 */
const express = require("express");
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");

const HOST = process.env.WIZARD_HOST || "127.0.0.1";
const PORT = Number(process.env.WIZARD_PORT || 8088);
const UI_DIR = process.env.WIZARD_UI_DIR || path.join(__dirname, "../ui");
const SCRIPT = process.env.WIZARD_DEPLOY_SCRIPT || path.join(__dirname, "../bootstrap/deploy.py");
const STAMP_FILE = process.env.STAMP_FILE || "/var/lib/seb-server/.wizard-completed";

if (fs.existsSync(STAMP_FILE)) {
  console.log(`The setup is complete already (${STAMP_FILE}). The wizard does not start.`);
  process.exit(0);
}

const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const randomCode = () =>
  Array.from({ length: 16 }, () => alphabet[crypto.randomInt(32)]).join("").match(/.{4}/g).join("-");
const CODE = process.env.WIZARD_SETUP_CODE || randomCode();
if (process.env.SETUP_CODE_FILE) {
  fs.writeFileSync(process.env.SETUP_CODE_FILE, CODE + "\n", { mode: 0o600 });
}

const digest = (value) => crypto.createHash("sha256").update(value.trim().toUpperCase()).digest();

function checkCode(req, res, next) {
  if (!crypto.timingSafeEqual(digest(req.get("X-Setup-Code") || ""), digest(CODE))) {
    return res.status(401).json({
      ok: false,
      message: "The setup code is wrong. It is shown on the console of the server.",
    });
  }
  return next();
}

// Hands the form to deploy.py and returns its answer.
function runScript(action, body, done) {
  const child = spawn("python3", [SCRIPT, action], { stdio: ["pipe", "pipe", "inherit"] });
  let out = "";
  let finished = false;
  const finish = (status, result) => {
    if (!finished) {
      finished = true;
      done(status, result);
    }
  };
  const failed = { ok: false, message: "The setup script failed. See the log of the wizard." };
  child.stdout.on("data", (chunk) => { out += chunk; });
  child.stdin.on("error", () => {});
  child.on("error", () => finish(500, failed));
  child.on("close", () => {
    try {
      const { ok, message } = JSON.parse(out);
      finish(200, { ok, message });
    } catch {
      finish(500, failed);
    }
  });
  child.stdin.end(body);
}

const app = express();
app.disable("x-powered-by");
app.use(express.static(UI_DIR));

const readBody = express.text({ type: () => true, limit: "64kb" });

app.post("/api/test-lms", checkCode, readBody, (req, res) => {
  runScript("test-lms", String(req.body || ""), (status, result) => res.status(status).json(result));
});

app.post("/api/deploy", checkCode, readBody, (req, res) => {
  runScript("deploy", String(req.body || ""), (status, result) => {
    res.status(status).json(result);
    if (result.ok && process.env.EXIT_ON_DEPLOY === "1") {
      setTimeout(() => process.exit(0), 1500);
    }
  });
});

app.use((err, req, res, next) => {
  if (res.headersSent) {
    return next(err);
  }
  return res.status(err.status || 500).json({ ok: false, message: "The request could not be read." });
});

app.listen(PORT, HOST, () => {
  console.log(`SEB Server 3.0 Setup Wizard: http://${HOST}:${PORT}`);
  console.log(`Setup code: ${CODE}`);
});
