#!/usr/bin/env python3
"""Local visual dashboard for managing the Hugo SEO blog."""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from openai_compatible import APIConfig, describe_http_error, endpoint_url, request_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 8787
SITE_URL = "http://127.0.0.1:1313"
TMP_DIR = PROJECT_ROOT / "tmp"
HUGO_LOG = TMP_DIR / "hugo-dashboard.log"
DASHBOARD_LOG = TMP_DIR / "dashboard.log"
HUGO_PROCESS: subprocess.Popen[str] | None = None
HUGO_PATH_CACHE: str | None = None
DEFAULT_GITHUB_USERNAME = "zseer001"
DEFAULT_GITHUB_EMAIL = "zwjwyzq@gmail.com"
DEFAULT_GITHUB_REPOSITORY = "best-product-blog"
TASK_LOCK = threading.Lock()
ACTIVE_TASK: dict[str, Any] = {
    "id": "",
    "kind": "",
    "status": "idle",
    "step": "",
    "message": "",
    "output": "",
    "error": "",
    "startedAt": "",
    "finishedAt": "",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the visual blog dashboard.")
    parser.add_argument("--host", default=DASHBOARD_HOST)
    parser.add_argument("--port", type=int, default=DASHBOARD_PORT)
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the default browser.")
    args = parser.parse_args()

    TMP_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)

    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{args.host}:{args.port}/")).start()

    log(f"Dashboard running at http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_hugo()
        server.server_close()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "BlogDashboard/1.0"

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/?"):
            self.send_html(render_dashboard())
            return
        if self.path == "/api/status":
            self.send_json(get_status())
            return
        if self.path == "/api/task" or self.path.startswith("/api/task?"):
            self.send_json(get_task())
            return
        self.send_error(404)

    def do_POST(self) -> None:
        try:
            payload = self.read_json()
            if self.path == "/api/env":
                self.send_json(save_env(payload))
            elif self.path == "/api/test-openai":
                self.send_json(test_openai(payload))
            elif self.path == "/api/keywords":
                self.send_json(save_keywords(payload))
            elif self.path == "/api/generate":
                self.send_json(generate_articles(payload))
            elif self.path == "/api/build":
                self.send_json(build_site())
            elif self.path == "/api/start-site":
                self.send_json(start_site(restart=bool(payload.get("restart"))))
            elif self.path == "/api/stop-site":
                self.send_json(stop_site())
            elif self.path == "/api/git":
                self.send_json(save_git_settings(payload))
            elif self.path == "/api/publish":
                self.send_json(start_publish_task(payload), status=202)
            elif self.path == "/api/stop-dashboard":
                self.send_json({"ok": True, "message": "Dashboard stopped."})
                threading.Timer(0.5, shutdown_process).start()
            else:
                self.send_error(404)
        except Exception as error:  # noqa: BLE001 - return friendly dashboard errors.
            log(f"ERROR {self.path}: {error}")
            self.send_json({"ok": False, "message": str(error)}, status=500)

    def log_message(self, format: str, *args: Any) -> None:
        log(format % args)

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if not length:
            return {}
        data = self.rfile.read(length).decode("utf-8")
        return json.loads(data)

    def send_html(self, body: str, status: int = 200) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def render_dashboard() -> str:
    return r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>博客控制台</title>
  <link rel="icon" href="data:,">
  <style>
    :root {
      --bg: #f7f7f4;
      --panel: #ffffff;
      --ink: #1f2723;
      --muted: #68716c;
      --line: #dde3df;
      --green: #147a55;
      --green-soft: #e4f3ec;
      --amber: #ad6a00;
      --red: #b3261e;
      --blue: #245b9a;
      --shadow: 0 12px 28px rgba(31, 39, 35, 0.08);
      font-family: "Segoe UI", Arial, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      background: var(--bg);
    }
    header {
      display: flex;
      justify-content: space-between;
      gap: 24px;
      align-items: center;
      padding: 24px 32px 18px;
      border-bottom: 1px solid var(--line);
      background: #fbfbf8;
      position: sticky;
      top: 0;
      z-index: 10;
    }
    h1 { margin: 0; font-size: 24px; letter-spacing: 0; }
    h2 { margin: 0 0 14px; font-size: 17px; letter-spacing: 0; }
    .subtitle { margin: 6px 0 0; color: var(--muted); font-size: 14px; }
    .header-actions { display: flex; flex-wrap: wrap; gap: 10px; justify-content: flex-end; }
    main {
      width: min(1180px, calc(100vw - 32px));
      margin: 24px auto 40px;
      display: grid;
      grid-template-columns: minmax(0, 1.05fr) minmax(320px, 0.95fr);
      gap: 18px;
    }
    section, .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      padding: 18px;
    }
    .stack { display: grid; gap: 18px; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    label { display: grid; gap: 6px; color: var(--muted); font-size: 13px; }
    input, textarea, select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px 11px;
      font: inherit;
      color: var(--ink);
      background: #fff;
    }
    input.invalid {
      border-color: var(--red);
      background: #fff7f6;
      outline: 2px solid rgba(179, 38, 30, 0.12);
    }
    textarea {
      min-height: 210px;
      resize: vertical;
      line-height: 1.5;
      font-family: Consolas, "Cascadia Mono", monospace;
    }
    button, .button {
      border: 1px solid transparent;
      border-radius: 6px;
      padding: 10px 13px;
      background: var(--green);
      color: white;
      font: inherit;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      min-height: 40px;
      white-space: nowrap;
    }
    button.secondary, .button.secondary {
      background: #fff;
      color: var(--ink);
      border-color: var(--line);
    }
    button.warn { background: var(--amber); }
    button.danger { background: var(--red); }
    button.blue { background: var(--blue); }
    button:disabled { opacity: .55; cursor: wait; }
    .row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .between { justify-content: space-between; }
    .status {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    .pill {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 9px 10px;
      background: #fcfcfa;
      font-size: 13px;
      color: var(--muted);
    }
    .pill strong { display: block; color: var(--ink); font-size: 14px; margin-bottom: 3px; }
    .ok strong { color: var(--green); }
    .bad strong { color: var(--red); }
    .muted { color: var(--muted); font-size: 13px; }
    .notice {
      display: none;
      width: min(1180px, calc(100vw - 32px));
      margin: 16px auto -8px;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px 14px;
      background: #fff;
      box-shadow: var(--shadow);
      font-size: 14px;
    }
    .notice.show { display: block; }
    .notice.info { border-color: #8eb5df; background: #f3f8fe; color: #174b80; }
    .notice.success { border-color: #91c9ad; background: var(--green-soft); color: #0e6545; }
    .notice.error { border-color: #df9d98; background: #fff3f2; color: var(--red); }
    .task-progress {
      display: none;
      border: 1px solid #8eb5df;
      border-radius: 8px;
      padding: 12px 14px;
      background: #f3f8fe;
      color: #174b80;
    }
    .task-progress.show { display: grid; gap: 8px; }
    .task-progress strong { color: var(--ink); }
    .progress-track {
      height: 6px;
      overflow: hidden;
      border-radius: 6px;
      background: #d9e6f4;
    }
    .progress-bar {
      width: 35%;
      height: 100%;
      border-radius: 6px;
      background: var(--blue);
      animation: progress 1.1s ease-in-out infinite alternate;
    }
    @keyframes progress {
      from { transform: translateX(-55%); }
      to { transform: translateX(240%); }
    }
    .posts { display: grid; gap: 10px; }
    .post {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 11px;
      display: grid;
      gap: 5px;
      background: #fcfcfa;
    }
    .post a { color: var(--blue); font-weight: 600; text-decoration: none; }
    .log {
      min-height: 160px;
      max-height: 340px;
      overflow: auto;
      background: #101513;
      color: #e3eee8;
      border-radius: 6px;
      padding: 12px;
      font-family: Consolas, "Cascadia Mono", monospace;
      font-size: 12px;
      white-space: pre-wrap;
    }
    .checkline { display: flex; align-items: center; gap: 8px; color: var(--muted); font-size: 13px; }
    @media (max-width: 880px) {
      header { align-items: flex-start; flex-direction: column; padding: 20px 16px 16px; }
      main { grid-template-columns: 1fr; width: min(100vw - 20px, 720px); margin-top: 14px; }
      .status, .grid-2 { grid-template-columns: 1fr; }
      .header-actions { justify-content: flex-start; }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>博客控制台</h1>
      <p class="subtitle">关键词、文章生成、预览和发布</p>
    </div>
    <div class="header-actions">
      <button class="secondary" onclick="refreshStatus()">刷新状态</button>
      <button class="blue" onclick="startSite(true)">打开预览</button>
      <button class="publish-button" onclick="publish(true, false, this)">生成并发布到 GitHub</button>
    </div>
  </header>

  <div class="notice" id="notice" role="status" aria-live="polite"></div>

  <main>
    <div class="stack">
      <section>
        <div class="row between">
          <h2>关键词库</h2>
          <button class="secondary" onclick="saveKeywords()">保存关键词</button>
        </div>
        <textarea id="keywords" spellcheck="false" placeholder="keyword&#10;best jewelry organizer&#10;best makeup organizer"></textarea>
        <div class="row" style="margin-top:12px">
          <button onclick="generateArticles(1, false, this)">仅生成新文章</button>
          <button onclick="generateArticles(0, false)">生成全部新文章</button>
          <button class="warn" onclick="generateArticles(0, true)">重写全部</button>
        </div>
      </section>

      <section>
        <h2>AI API 设置</h2>
        <div class="grid-2">
          <label>服务商预设
            <select id="provider" onchange="applyProviderPreset()">
              <option value="openai">OpenAI 官方</option>
              <option value="rightcodes">Right Code</option>
              <option value="custom">自定义中转站</option>
            </select>
          </label>
          <label>API Base URL
            <input id="baseUrl" placeholder="https://api.example.com/v1">
          </label>
          <label>API Key
            <input id="apiKey" type="password" placeholder="sk-...">
          </label>
          <label>模型
            <input id="model" value="gpt-5.5">
          </label>
          <label>接口格式
            <select id="apiMode">
              <option value="responses">Responses API</option>
              <option value="chat_completions">Chat Completions</option>
            </select>
          </label>
          <label>鉴权方式
            <select id="authType">
              <option value="bearer">Authorization: Bearer</option>
              <option value="x-api-key">x-api-key</option>
              <option value="api-key">api-key</option>
            </select>
          </label>
        </div>
        <div class="row" style="margin-top:12px">
          <button class="secondary" onclick="saveEnv()">保存设置</button>
          <button class="secondary" onclick="testOpenAI(this)">测试 API 连接</button>
          <span class="muted" id="envHint"></span>
        </div>
      </section>

      <section>
        <h2>发布设置</h2>
        <div class="grid-2">
          <label>GitHub 仓库地址
            <input id="remoteUrl" placeholder="https://github.com/you/best-product-blog.git">
          </label>
          <label>Git 用户名
            <input id="gitName" placeholder="Your Name">
          </label>
        </div>
        <div class="grid-2" style="margin-top:12px">
          <label>Git 邮箱
            <input id="gitEmail" placeholder="you@example.com">
          </label>
          <label>每次自动发布篇数
            <select id="publishLimit">
              <option value="1">1 篇</option>
              <option value="2">2 篇</option>
              <option value="3">3 篇</option>
              <option value="0">全部新文章</option>
            </select>
          </label>
        </div>
        <div class="row" style="margin-top:12px">
          <button class="secondary" onclick="saveGit()">保存发布设置</button>
          <button class="publish-button" onclick="publish(true, false, this)">生成新文章并发布</button>
          <button class="warn publish-button" onclick="publish(true, true, this)">重写当前关键词并发布</button>
          <button class="secondary publish-button" onclick="publish(false, false, this)">仅发布当前修改</button>
        </div>
      </section>
    </div>

    <div class="stack">
      <section>
        <h2>状态</h2>
        <div class="task-progress" id="taskProgress">
          <strong id="taskStep">准备中</strong>
          <span id="taskMessage">正在处理，请稍候。</span>
          <div class="progress-track"><div class="progress-bar"></div></div>
        </div>
        <div class="status" id="status"></div>
        <div class="row" style="margin-top:12px">
          <button class="secondary" onclick="startSite(false)">启动预览</button>
          <button class="secondary" onclick="buildSite()">构建检查</button>
          <button class="danger" onclick="stopSite()">停止预览</button>
        </div>
      </section>

      <section>
        <h2>最近文章</h2>
        <div class="posts" id="posts"></div>
      </section>

      <section>
        <h2>自动化</h2>
        <div class="checkline"><input type="checkbox" checked disabled> GitHub Actions 每天北京时间 08:00 自动生成</div>
        <div class="checkline"><input type="checkbox" checked disabled> 已跳过重复关键词</div>
        <div class="checkline"><input type="checkbox" checked disabled> 自动构建后再提交</div>
      </section>

      <section>
        <div class="row between">
          <h2>运行记录</h2>
          <button class="secondary" onclick="clearLog()">清空</button>
        </div>
        <div class="log" id="log">准备就绪。</div>
      </section>
    </div>
  </main>

  <script>
    const logBox = document.querySelector("#log");
    const buttons = () => Array.from(document.querySelectorAll("button"));
    let statusSnapshot = {};
    let taskPollTimer = null;
    let lastTaskStep = "";

    function log(message) {
      const time = new Date().toLocaleTimeString();
      logBox.textContent += `\n[${time}] ${message}`;
      logBox.scrollTop = logBox.scrollHeight;
    }

    function clearLog() {
      logBox.textContent = "准备就绪。";
    }

    function showNotice(type, message) {
      const notice = document.querySelector("#notice");
      notice.className = `notice show ${type}`;
      notice.textContent = message;
      notice.scrollIntoView({behavior: "smooth", block: "nearest"});
    }

    function hideNotice() {
      const notice = document.querySelector("#notice");
      notice.className = "notice";
      notice.textContent = "";
    }

    function setTaskProgress(show, step = "", message = "") {
      const panel = document.querySelector("#taskProgress");
      panel.classList.toggle("show", show);
      document.querySelector("#taskStep").textContent = step || "处理中";
      document.querySelector("#taskMessage").textContent = message || "正在处理，请稍候。";
    }

    function setPublishButtonsBusy(busy, text = "处理中...") {
      document.querySelectorAll(".publish-button").forEach(button => {
        if (!button.dataset.originalText) {
          button.dataset.originalText = button.textContent;
        }
        button.disabled = busy;
        button.textContent = busy ? text : button.dataset.originalText;
      });
    }

    async function api(path, data = null) {
      try {
        const options = data === null ? {} : {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(data)
        };
        const response = await fetch(path, options);
        let payload;
        try {
          payload = await response.json();
        } catch {
          throw new Error(`服务器返回了无法识别的内容（HTTP ${response.status}）。`);
        }
        if (!response.ok || !payload.ok) {
          throw new Error(payload.message || `操作失败（HTTP ${response.status}）。`);
        }
        return payload;
      } catch (error) {
        const message = error?.message || String(error);
        showNotice("error", message);
        log(`错误：${message}`);
        throw error;
      }
    }

    async function refreshStatus() {
      const data = await api("/api/status");
      statusSnapshot = data;
      renderStatus(data);
      renderPosts(data.posts || []);
      document.querySelector("#keywords").value = data.keywordsText || "keyword\n";
      document.querySelector("#model").value = data.env?.model || "gpt-5.5";
      document.querySelector("#baseUrl").value = data.env?.baseUrl || "https://api.openai.com/v1";
      document.querySelector("#apiMode").value = data.env?.mode || "responses";
      document.querySelector("#authType").value = data.env?.authType || "bearer";
      document.querySelector("#provider").value = providerFromBaseUrl(data.env?.baseUrl || "");
      document.querySelector("#envHint").textContent = data.env?.hasKey ? "已保存 API Key" : "未保存 API Key";
      document.querySelector("#remoteUrl").value = data.git?.remote || data.git?.suggestedRemote || "";
      document.querySelector("#gitName").value = data.git?.name || data.git?.suggestedName || "";
      document.querySelector("#gitEmail").value = data.git?.email || data.git?.suggestedEmail || "";
    }

    function renderStatus(data) {
      const items = [
        ["预览网站", data.site?.running ? "运行中" : "未运行", data.site?.running],
        ["Hugo", data.hugo?.found ? "已安装" : "未找到", data.hugo?.found],
        ["AI API", data.env?.hasKey ? "已配置" : "未配置", data.env?.hasKey],
        ["GitHub", data.git?.remote ? "已连接" : "未连接", !!data.git?.remote],
        ["待生成关键词", `${data.pendingKeywordCount || 0} 个`, true],
        ["文章", `${data.postCount || 0} 篇`, true]
      ];
      document.querySelector("#status").innerHTML = items.map(([label, value, ok]) => `
        <div class="pill ${ok ? "ok" : "bad"}"><strong>${escapeHtml(value)}</strong>${escapeHtml(label)}</div>
      `).join("");
    }

    function renderPosts(posts) {
      const target = document.querySelector("#posts");
      if (!posts.length) {
        target.innerHTML = `<div class="muted">还没有文章。</div>`;
        return;
      }
      target.innerHTML = posts.map(post => `
        <div class="post">
          <a href="${SITE_URL}/posts/${post.slug}/" target="_blank">${escapeHtml(post.title)}</a>
          <span class="muted">${escapeHtml(post.date || "")} · ${escapeHtml(post.category || "")}</span>
        </div>
      `).join("");
    }

    async function saveKeywords() {
      const text = document.querySelector("#keywords").value;
      const data = await api("/api/keywords", {text});
      log(data.message);
      showNotice("success", data.message);
      return data;
    }

    function providerFromBaseUrl(baseUrl) {
      if (baseUrl.includes("right.codes")) {
        return "rightcodes";
      }
      if (baseUrl.includes("api.openai.com")) {
        return "openai";
      }
      return "custom";
    }

    function applyProviderPreset() {
      const provider = document.querySelector("#provider").value;
      if (provider === "rightcodes") {
        document.querySelector("#baseUrl").value = "https://www.right.codes/codex/v1";
        document.querySelector("#apiMode").value = "responses";
        document.querySelector("#authType").value = "bearer";
      } else if (provider === "openai") {
        document.querySelector("#baseUrl").value = "https://api.openai.com/v1";
        document.querySelector("#apiMode").value = "responses";
        document.querySelector("#authType").value = "bearer";
      }
    }

    function getAPISettings() {
      return {
        apiKey: document.querySelector("#apiKey").value,
        model: document.querySelector("#model").value.trim(),
        baseUrl: document.querySelector("#baseUrl").value.trim(),
        mode: document.querySelector("#apiMode").value,
        authType: document.querySelector("#authType").value
      };
    }

    async function saveEnv() {
      const data = await api("/api/env", getAPISettings());
      document.querySelector("#apiKey").value = "";
      log(data.message);
      showNotice("success", data.message);
      await refreshStatus();
    }

    async function testOpenAI(button) {
      const original = button.textContent;
      button.disabled = true;
      button.textContent = "正在测试...";
      showNotice("info", "正在验证 API Key 和模型，请稍候。");
      try {
        const data = await api("/api/test-openai", getAPISettings());
        document.querySelector("#apiKey").value = "";
        log(data.message);
        showNotice("success", data.message);
        await refreshStatus();
      } finally {
        button.disabled = false;
        button.textContent = original;
      }
    }

    function clearInvalidFields() {
      ["remoteUrl", "gitName", "gitEmail"].forEach(id => {
        document.querySelector(`#${id}`).classList.remove("invalid");
      });
    }

    function getGitSettings(validate = false) {
      clearInvalidFields();
      const settings = {
        remote: document.querySelector("#remoteUrl").value.trim(),
        name: document.querySelector("#gitName").value.trim(),
        email: document.querySelector("#gitEmail").value.trim()
      };
      if (!validate) {
        return settings;
      }

      const errors = [];
      if (!settings.remote || !/^(https:\/\/github\.com\/|git@github\.com:).+/.test(settings.remote)) {
        document.querySelector("#remoteUrl").classList.add("invalid");
        errors.push("请填写真实的 GitHub 仓库地址");
      }
      if (!settings.name) {
        document.querySelector("#gitName").classList.add("invalid");
        errors.push("请填写 Git 用户名");
      }
      if (!settings.email || !settings.email.includes("@")) {
        document.querySelector("#gitEmail").classList.add("invalid");
        errors.push("请填写有效的 Git 邮箱");
      }
      if (errors.length) {
        throw new Error(errors.join("；") + "。");
      }
      return settings;
    }

    async function saveGit() {
      const settings = getGitSettings(true);
      const data = await api("/api/git", settings);
      log(data.message);
      showNotice("success", data.message);
      await refreshStatus();
    }

    async function generateArticles(limit, overwrite, button = null) {
      const original = button?.textContent;
      if (button) {
        button.disabled = true;
        button.textContent = "正在生成...";
      }
      showNotice("info", "正在生成文章并执行 Hugo 构建，完成后会显示结果。");
      try {
        await saveKeywords();
        const data = await api("/api/generate", {limit, overwrite});
        log(data.output || data.message);
        showNotice("success", data.message);
        await refreshStatus();
      } finally {
        if (button) {
          button.disabled = false;
          button.textContent = original;
        }
      }
    }

    async function buildSite() {
      showNotice("info", "正在执行 Hugo 构建检查。");
      const data = await api("/api/build", {});
      log(data.output || data.message);
      showNotice("success", data.message);
      await refreshStatus();
    }

    async function startSite(openAfter) {
      const data = await api("/api/start-site", {restart: true});
      log(data.message);
      showNotice("success", data.message);
      if (openAfter) {
        window.open(SITE_URL, "_blank");
      }
      await refreshStatus();
    }

    async function stopSite() {
      const data = await api("/api/stop-site", {});
      log(data.message);
      showNotice("success", data.message);
      await refreshStatus();
    }

    async function publish(generateFirst, overwrite, button) {
      hideNotice();
      let settings;
      try {
        settings = getGitSettings(true);
      } catch (error) {
        showNotice("error", error.message);
        log(`错误：${error.message}`);
        return;
      }

      setPublishButtonsBusy(true, "正在启动...");
      setTaskProgress(true, "准备发布", "正在保存设置并检查环境。");
      showNotice("info", "发布任务已开始，请不要关闭控制台。");
      try {
        const limit = Number(document.querySelector("#publishLimit").value || "1");
        const data = await api("/api/publish", {
          generate: generateFirst,
          overwrite,
          limit,
          keywordsText: document.querySelector("#keywords").value,
          ...settings
        });
        log(data.message);
        pollTask(data.task.id);
      } catch {
        setPublishButtonsBusy(false);
        setTaskProgress(false);
      }
    }

    function pollTask(taskId) {
      if (taskPollTimer) {
        clearTimeout(taskPollTimer);
      }
      const tick = async () => {
        try {
          const data = await api(`/api/task?id=${encodeURIComponent(taskId)}`);
          const task = data.task || {};
          if (task.step && task.step !== lastTaskStep) {
            lastTaskStep = task.step;
            log(`${task.step}：${task.message || "处理中"}`);
          }
          setTaskProgress(task.status === "running", task.step, task.message);
          setPublishButtonsBusy(task.status === "running", task.step || "处理中...");
          if (task.status === "running") {
            taskPollTimer = setTimeout(tick, 900);
            return;
          }

          if (task.output) {
            log(task.output);
          }
          if (task.status === "completed") {
            showNotice("success", task.message || "发布完成。");
            log(task.message || "发布完成。");
          } else {
            const message = task.error || task.message || "发布失败。";
            showNotice("error", message);
            log(`错误：${message}`);
          }
          setTaskProgress(false);
          setPublishButtonsBusy(false);
          lastTaskStep = "";
          await refreshStatus();
        } catch {
          setTaskProgress(false);
          setPublishButtonsBusy(false);
          lastTaskStep = "";
        }
      };
      tick();
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
      })[character]);
    }

    const SITE_URL = "http://127.0.0.1:1313";
    refreshStatus().catch(() => {});
  </script>
</body>
</html>"""


def get_status() -> dict[str, Any]:
    env = read_env()
    keywords = read_keywords()
    pending_keywords = get_pending_keywords(keywords)
    posts = list_posts()
    hugo_path = find_hugo(raise_on_missing=False)
    remote = run_git_text(["remote", "get-url", "origin"])
    name = run_git_text(["config", "user.name"])
    email = run_git_text(["config", "user.email"])
    return {
        "ok": True,
        "projectRoot": str(PROJECT_ROOT),
        "keywordsText": read_keywords_text(),
        "keywordCount": len(keywords),
        "pendingKeywordCount": len(pending_keywords),
        "postCount": len(posts),
        "posts": posts[:8],
        "env": {
            "hasKey": bool(env.get("OPENAI_API_KEY")),
            "model": env.get("OPENAI_MODEL") or "gpt-5.5",
            "baseUrl": env.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
            "mode": env.get("OPENAI_API_MODE") or "responses",
            "authType": env.get("OPENAI_AUTH_TYPE") or "bearer",
        },
        "hugo": {
            "found": bool(hugo_path),
            "path": hugo_path or "",
        },
        "site": {
            "running": site_is_running(),
            "url": SITE_URL,
        },
        "git": {
            "remote": remote,
            "name": name,
            "email": email,
            "suggestedRemote": (
                f"https://github.com/{DEFAULT_GITHUB_USERNAME}/{DEFAULT_GITHUB_REPOSITORY}.git"
            ),
            "suggestedName": DEFAULT_GITHUB_USERNAME,
            "suggestedEmail": DEFAULT_GITHUB_EMAIL,
            "dirty": bool(run_git_text(["status", "--short"])),
        },
    }


def get_task() -> dict[str, Any]:
    with TASK_LOCK:
        return {"ok": True, "task": dict(ACTIVE_TASK)}


def start_publish_task(payload: dict[str, Any]) -> dict[str, Any]:
    with TASK_LOCK:
        if ACTIVE_TASK["status"] == "running":
            raise RuntimeError(f"已有发布任务正在执行：{ACTIVE_TASK['step'] or '处理中'}。")

    save_keywords({"text": str(payload.get("keywordsText") or read_keywords_text())})
    validate_and_save_publish_settings(payload)

    generate = bool(payload.get("generate"))
    overwrite = bool(payload.get("overwrite"))
    pending_keywords = get_pending_keywords(read_keywords())
    if generate and (pending_keywords or overwrite):
        env = read_env()
        if not env.get("OPENAI_API_KEY"):
            raise RuntimeError("请先保存 OpenAI API Key。")
        if not env.get("OPENAI_MODEL"):
            raise RuntimeError("请先填写 OpenAI 模型。")

    task_id = uuid.uuid4().hex
    task = {
        "id": task_id,
        "kind": "publish",
        "status": "running",
        "step": "准备发布",
        "message": "设置已保存，正在启动后台任务。",
        "output": "",
        "error": "",
        "startedAt": datetime_stamp(),
        "finishedAt": "",
    }
    with TASK_LOCK:
        ACTIVE_TASK.update(task)

    raw_limit = payload.get("limit", 1)
    limit = int(raw_limit) if raw_limit is not None else 1
    worker = threading.Thread(
        target=run_publish_task,
        args=(task_id, generate, overwrite, limit),
        daemon=True,
    )
    worker.start()
    return {"ok": True, "message": "发布任务已启动，页面会持续显示进度。", "task": task}


def run_publish_task(task_id: str, generate: bool, overwrite: bool, limit: int) -> None:
    output_parts: list[str] = []
    try:
        pending_keywords = get_pending_keywords(read_keywords())
        if generate and (pending_keywords or overwrite):
            update_task(task_id, step="检查 OpenAI API", message="正在验证 API Key 和模型是否可用。")
            test_openai_connection()
            output_parts.append("OpenAI API Key 和模型验证成功。")

            source_count = len(read_keywords()) if overwrite else len(pending_keywords)
            article_count = source_count if limit <= 0 else min(limit, source_count)
            update_task(
                task_id,
                step="生成文章",
                message=(
                    f"正在重写 {article_count} 篇已有文章。"
                    if overwrite
                    else f"发现 {len(pending_keywords)} 个待生成关键词，正在生成 {article_count} 篇文章。"
                ),
            )
            command = [sys.executable, "scripts/generate_articles.py"]
            if limit > 0:
                command += ["--limit", str(limit)]
            if overwrite:
                command.append("--overwrite")
            output_parts.append(run_command(command, timeout=900))
        elif generate:
            output_parts.append("所有关键词均已生成，本次继续发布当前已有修改。")

        update_task(task_id, step="构建网站", message="正在执行 Hugo 构建检查。")
        output_parts.append(run_hugo(["--gc", "--minify"], timeout=300))

        update_task(task_id, step="准备提交", message="正在整理需要发布的文件。")
        run_command(["git", "add", "."])
        diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PROJECT_ROOT)
        if diff_check.returncode == 0:
            message = "所有关键词均已生成，且没有需要发布的修改。" if not pending_keywords else "没有需要发布的修改。"
            output_parts.append(message)
            finish_task(task_id, message=message, output="\n\n".join(output_parts))
            return

        update_task(task_id, step="提交修改", message="正在创建 Git commit。")
        commit_message = "Update SEO articles " + datetime_stamp()
        output_parts.append(run_command(["git", "commit", "-m", commit_message], timeout=120))

        update_task(task_id, step="推送到 GitHub", message="正在通过 Git Credential Manager 推送。")
        branch = run_git_text(["branch", "--show-current"]) or "main"
        upstream = run_git_text(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
        if upstream:
            output_parts.append(run_command(["git", "push"], timeout=300))
        else:
            output_parts.append(run_command(["git", "push", "-u", "origin", branch], timeout=300))

        finish_task(task_id, message="文章已成功发布到 GitHub。", output="\n\n".join(output_parts))
    except Exception as error:  # noqa: BLE001 - surface actionable task errors in the dashboard.
        message = friendly_error(error)
        log(f"PUBLISH ERROR: {message}")
        finish_task(task_id, message="发布失败。", output="\n\n".join(output_parts), error=message)


def update_task(task_id: str, *, step: str, message: str) -> None:
    with TASK_LOCK:
        if ACTIVE_TASK["id"] != task_id:
            return
        ACTIVE_TASK["step"] = step
        ACTIVE_TASK["message"] = message


def finish_task(task_id: str, *, message: str, output: str, error: str = "") -> None:
    with TASK_LOCK:
        if ACTIVE_TASK["id"] != task_id:
            return
        ACTIVE_TASK["status"] = "failed" if error else "completed"
        ACTIVE_TASK["step"] = ""
        ACTIVE_TASK["message"] = message
        ACTIVE_TASK["output"] = output
        ACTIVE_TASK["error"] = error
        ACTIVE_TASK["finishedAt"] = datetime_stamp()


def save_env(payload: dict[str, Any]) -> dict[str, Any]:
    current = read_env()
    api_key = str(payload.get("apiKey") or "").strip()
    model = str(payload.get("model") or current.get("OPENAI_MODEL") or "gpt-5.5").strip()
    base_url = str(
        payload.get("baseUrl") or current.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    ).strip()
    mode = str(payload.get("mode") or current.get("OPENAI_API_MODE") or "responses").strip()
    auth_type = str(payload.get("authType") or current.get("OPENAI_AUTH_TYPE") or "bearer").strip()
    APIConfig(
        api_key=api_key or current.get("OPENAI_API_KEY") or "validation-placeholder",
        model=model,
        base_url=base_url,
        mode=mode,
        auth_type=auth_type,
    ).validated()
    if api_key:
        current["OPENAI_API_KEY"] = api_key
    current["OPENAI_MODEL"] = model
    current["OPENAI_BASE_URL"] = base_url.rstrip("/")
    current["OPENAI_API_MODE"] = mode
    current["OPENAI_AUTH_TYPE"] = auth_type
    write_env(current)
    return {"ok": True, "message": "AI API 设置已保存。"}


def test_openai(payload: dict[str, Any]) -> dict[str, Any]:
    current = read_env()
    api_key = str(payload.get("apiKey") or current.get("OPENAI_API_KEY") or "").strip()
    model = str(payload.get("model") or current.get("OPENAI_MODEL") or "gpt-5.5").strip()
    base_url = str(
        payload.get("baseUrl") or current.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    ).strip()
    mode = str(payload.get("mode") or current.get("OPENAI_API_MODE") or "responses").strip()
    auth_type = str(payload.get("authType") or current.get("OPENAI_AUTH_TYPE") or "bearer").strip()
    test_openai_connection(
        api_key=api_key,
        model=model,
        base_url=base_url,
        mode=mode,
        auth_type=auth_type,
    )
    current["OPENAI_API_KEY"] = api_key
    current["OPENAI_MODEL"] = model
    current["OPENAI_BASE_URL"] = base_url.rstrip("/")
    current["OPENAI_API_MODE"] = mode
    current["OPENAI_AUTH_TYPE"] = auth_type
    write_env(current)
    return {"ok": True, "message": f"API 连接成功，模型 {model} 可以正常调用。"}


def test_openai_connection(
    *,
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    mode: str | None = None,
    auth_type: str | None = None,
) -> None:
    env = read_env()
    api_key = (api_key or env.get("OPENAI_API_KEY", "")).strip()
    model = (model or env.get("OPENAI_MODEL", "gpt-5.5")).strip()
    base_url = (base_url or env.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).strip()
    mode = (mode or env.get("OPENAI_API_MODE", "responses")).strip()
    auth_type = (auth_type or env.get("OPENAI_AUTH_TYPE", "bearer")).strip()
    config = APIConfig(
        api_key=api_key,
        model=model,
        base_url=base_url,
        mode=mode,
        auth_type=auth_type,
    )
    try:
        request_text(
            config,
            system_prompt="You are a connection test.",
            user_prompt="Reply with OK only.",
            max_tokens=16,
            timeout=60,
        )
    except urllib.error.HTTPError as error:
        normalized = config.validated()
        raise RuntimeError(
            describe_http_error(error, model=normalized.model, endpoint=endpoint_url(normalized))
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"无法连接 API 服务：{error.reason}") from error
    except ValueError as error:
        raise RuntimeError(str(error)) from error


def save_keywords(payload: dict[str, Any]) -> dict[str, Any]:
    text = str(payload.get("text") or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        lines = ["keyword"]
    if lines[0].lower() != "keyword":
        lines.insert(0, "keyword")

    seen: set[str] = set()
    cleaned = ["keyword"]
    for line in lines[1:]:
        keyword = line.split(",", 1)[0].strip()
        key = keyword.lower()
        if keyword and key not in seen:
            seen.add(key)
            cleaned.append(keyword)

    (PROJECT_ROOT / "keywords.csv").write_text("\n".join(cleaned) + "\n", encoding="utf-8", newline="\n")
    return {"ok": True, "message": f"关键词已保存，共 {len(cleaned) - 1} 个。"}


def generate_articles(payload: dict[str, Any]) -> dict[str, Any]:
    limit = int(payload.get("limit") or 0)
    overwrite = bool(payload.get("overwrite"))
    command = [sys.executable, "scripts/generate_articles.py"]
    if limit > 0:
        command += ["--limit", str(limit)]
    if overwrite:
        command.append("--overwrite")

    output = run_command(command, timeout=900)
    build_output = run_hugo(["--gc", "--minify"], timeout=300)
    return {"ok": True, "message": "文章已生成并完成构建。", "output": output + "\n\n" + build_output}


def build_site() -> dict[str, Any]:
    output = run_hugo(["--gc", "--minify"], timeout=300)
    return {"ok": True, "message": "构建完成。", "output": output}


def start_site(restart: bool = False) -> dict[str, Any]:
    if restart:
        stop_hugo_port()

    if site_is_running():
        return {"ok": True, "message": f"预览网站已运行：{SITE_URL}"}

    hugo = find_hugo()
    TMP_DIR.mkdir(exist_ok=True)
    log_file = HUGO_LOG.open("a", encoding="utf-8")
    global HUGO_PROCESS
    HUGO_PROCESS = subprocess.Popen(
        [
            hugo,
            "server",
            "--bind",
            "127.0.0.1",
            "--port",
            "1313",
            "--baseURL",
            f"{SITE_URL}/",
            "--disableFastRender",
        ],
        cwd=PROJECT_ROOT,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )

    for _ in range(30):
        if site_is_running():
            return {"ok": True, "message": f"预览网站已启动：{SITE_URL}"}
        time.sleep(0.3)

    return {"ok": False, "message": "预览网站启动超时，请查看 tmp/hugo-dashboard.log。"}


def stop_site() -> dict[str, Any]:
    stop_hugo()
    stop_hugo_port()
    return {"ok": True, "message": "预览网站已停止。"}


def save_git_settings(payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    email = str(payload.get("email") or "").strip()
    remote = str(payload.get("remote") or "").strip()

    messages: list[str] = []
    if name:
        run_command(["git", "config", "user.name", name])
        messages.append("Git 用户名已保存")
    if email:
        run_command(["git", "config", "user.email", email])
        messages.append("Git 邮箱已保存")
    if remote:
        existing = run_git_text(["remote", "get-url", "origin"])
        if existing:
            run_command(["git", "remote", "set-url", "origin", remote])
        else:
            run_command(["git", "remote", "add", "origin", remote])
        messages.append("GitHub 仓库已保存")

    return {"ok": True, "message": "；".join(messages) if messages else "没有需要保存的 Git 设置。"}


def validate_and_save_publish_settings(payload: dict[str, Any]) -> None:
    name = str(payload.get("name") or "").strip()
    email = str(payload.get("email") or "").strip()
    remote = str(payload.get("remote") or "").strip()
    errors: list[str] = []

    if not remote or not re.match(r"^(https://github\.com/|git@github\.com:).+", remote):
        errors.append("请填写真实的 GitHub 仓库地址")
    if not name:
        errors.append("请填写 Git 用户名")
    if not email or "@" not in email:
        errors.append("请填写有效的 Git 邮箱")
    if errors:
        raise RuntimeError("；".join(errors) + "。")

    save_git_settings({"remote": remote, "name": name, "email": email})


def read_env() -> dict[str, str]:
    path = PROJECT_ROOT / ".env"
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_env(values: dict[str, str]) -> None:
    lines = [
        f"OPENAI_API_KEY={values.get('OPENAI_API_KEY', '')}",
        f"OPENAI_MODEL={values.get('OPENAI_MODEL', 'gpt-5.5')}",
        f"OPENAI_BASE_URL={values.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')}",
        f"OPENAI_API_MODE={values.get('OPENAI_API_MODE', 'responses')}",
        f"OPENAI_AUTH_TYPE={values.get('OPENAI_AUTH_TYPE', 'bearer')}",
    ]
    (PROJECT_ROOT / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def read_keywords_text() -> str:
    path = PROJECT_ROOT / "keywords.csv"
    if not path.exists():
        return "keyword\n"
    return path.read_text(encoding="utf-8-sig")


def read_keywords() -> list[str]:
    path = PROJECT_ROOT / "keywords.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "keyword" not in (reader.fieldnames or []):
            return []
        return [row["keyword"].strip() for row in reader if row.get("keyword", "").strip()]


def get_pending_keywords(keywords: list[str] | None = None) -> list[str]:
    source = keywords if keywords is not None else read_keywords()
    posts_dir = PROJECT_ROOT / "content" / "posts"
    return [keyword for keyword in source if not (posts_dir / f"{slugify(keyword)}.md").exists()]


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\s-]", "", value).strip().lower()
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "generated-article"


def list_posts() -> list[dict[str, str]]:
    posts_dir = PROJECT_ROOT / "content" / "posts"
    posts: list[dict[str, str]] = []
    for path in posts_dir.glob("*.md"):
        if path.name == "_index.md":
            continue
        text = path.read_text(encoding="utf-8")
        front = parse_front_matter(text)
        slug = front.get("slug") or path.stem
        posts.append(
            {
                "title": front.get("title") or path.stem.replace("-", " ").title(),
                "slug": slug,
                "date": front.get("date") or "",
                "category": first_yaml_list_value(front.get("categories") or ""),
                "mtime": str(path.stat().st_mtime),
            }
        )
    posts.sort(key=lambda item: float(item["mtime"]), reverse=True)
    return posts


def parse_front_matter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    match = re.match(r"---\s*(.*?)\s*---", text, re.S)
    if not match:
        return {}
    front: dict[str, str] = {}
    current_key = ""
    for raw_line in match.group(1).splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        if line.startswith("  - ") and current_key:
            front[current_key] = (front.get(current_key, "") + "\n" + line[4:].strip().strip('"')).strip()
            continue
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            current_key = key.strip()
            front[current_key] = value.strip().strip('"')
    return front


def first_yaml_list_value(value: str) -> str:
    return value.splitlines()[0] if value else ""


def find_hugo(raise_on_missing: bool = True) -> str | None:
    global HUGO_PATH_CACHE
    if HUGO_PATH_CACHE and Path(HUGO_PATH_CACHE).exists():
        return HUGO_PATH_CACHE

    direct = shutil.which("hugo")
    if direct:
        HUGO_PATH_CACHE = direct
        return direct

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if package_root.exists():
            candidates = sorted(
                package_root.glob("Hugo.Hugo.Extended*/hugo.exe"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
            if candidates:
                HUGO_PATH_CACHE = str(candidates[0])
                return HUGO_PATH_CACHE

    if raise_on_missing:
        raise RuntimeError("没有找到 Hugo Extended。")
    return None


def run_hugo(arguments: list[str], timeout: int = 300) -> str:
    hugo = find_hugo()
    return run_command([hugo, *arguments], timeout=timeout)


def run_command(command: list[str], timeout: int = 300) -> str:
    try:
        completed = subprocess.run(
            command,
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        command_name = Path(command[0]).name
        raise RuntimeError(f"{command_name} 操作超时，请检查网络、GitHub 登录窗口或稍后重试。") from error
    output = (completed.stdout or "") + (completed.stderr or "")
    if completed.returncode != 0:
        raise RuntimeError(output.strip() or f"Command failed: {' '.join(command)}")
    return output.strip()


def extract_api_error(detail: str) -> str:
    try:
        payload = json.loads(detail)
        message = payload.get("error", {}).get("message")
        if message:
            return str(message)
    except (json.JSONDecodeError, AttributeError):
        pass
    return detail.strip()[:300] or "未知错误"


def friendly_error(error: Exception) -> str:
    message = str(error).strip() or error.__class__.__name__
    lower = message.lower()
    if "authentication failed" in lower or "could not read username" in lower:
        return "GitHub 登录失败。请完成 Windows Git Credential Manager 登录后重试。"
    if "repository not found" in lower:
        return "找不到 GitHub 仓库，请检查仓库地址以及当前账号权限。"
    if "rejected" in lower and "fetch first" in lower:
        return "GitHub 仓库已有其他提交，当前推送被拒绝。请先同步远程仓库再发布。"
    if "permission denied" in lower or "403" in lower and "github" in lower:
        return "当前 GitHub 账号没有该仓库的写入权限。"
    if "could not resolve host" in lower or "failed to connect" in lower:
        return "网络无法连接 GitHub，请检查网络后重试。"
    return message


def run_git_text(arguments: list[str]) -> str:
    try:
        return run_command(["git", *arguments], timeout=30).strip()
    except Exception:
        return ""


def site_is_running() -> bool:
    try:
        with urllib.request.urlopen(SITE_URL, timeout=1.5) as response:
            return 200 <= response.status < 500
    except (urllib.error.URLError, TimeoutError):
        return False


def stop_hugo() -> None:
    global HUGO_PROCESS
    if HUGO_PROCESS and HUGO_PROCESS.poll() is None:
        HUGO_PROCESS.terminate()
        try:
            HUGO_PROCESS.wait(timeout=5)
        except subprocess.TimeoutExpired:
            HUGO_PROCESS.kill()
    HUGO_PROCESS = None


def stop_hugo_port() -> None:
    command = (
        "$connections = Get-NetTCPConnection -LocalPort 1313 -State Listen -ErrorAction SilentlyContinue; "
        "foreach ($connection in $connections) { "
        "$process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue; "
        "if ($process -and $process.ProcessName -eq 'hugo') { Stop-Process -Id $process.Id -Force } "
        "}"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", command], cwd=PROJECT_ROOT, capture_output=True, text=True)


def shutdown_process() -> None:
    stop_hugo()
    os._exit(0)


def datetime_stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def log(message: str) -> None:
    TMP_DIR.mkdir(exist_ok=True)
    with DASHBOARD_LOG.open("a", encoding="utf-8") as file:
        file.write(f"[{datetime_stamp()}] {message}\n")


if __name__ == "__main__":
    main()
