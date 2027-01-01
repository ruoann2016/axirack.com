#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ci_indexnow_sim.py —— IndexNow 推送口径的「模拟 CI 环境」验收脚本

背景
----
IndexNow 的推送集合如果按**文件 mtime** 判定（``--since-last / --hours``），
在 GitHub Actions 里必然失效：

  * ``actions/checkout`` 会把 checkout 出来的**每一个文件**的 mtime 刷成
    checkout 那一刻；
  * ``ref/seo-geo/.indexnow_state.json`` 是 gitignored 的，CI 每次都是全新
    runner，状态文件永远不存在 → 基准时间回落到 ``now - 24h``；
  * 于是 ``page.mtime > since_ts`` 对**全站 4692 个页面**全部成立。

结果就是：IndexNow 退化成「每天把整个站点重推一遍」的噪音，
既没有增量意义，也让搜索引擎对本站的推送逐渐失去信任。

正确口径是 **git 变更语义**：推送集合 = ``git diff`` 出来的、
**当前仍存在**的 HTML 文件。

本脚本做什么
------------
在一个**临时的合成 git 仓库**里复现 CI 的关键条件，然后对比两种口径：

  1. 历史基线提交（30 天前，模拟仓库已有历史）
  2. ``touch`` 全部文件（模拟 actions/checkout 刷新 mtime）
  3. 只改 1 个 HTML 文件并提交（模拟 CI 重建后真正变化的页面）
  4. 分别用「旧 mtime 口径」和「新 git 口径」测量推送条数

预期结论（实测）：
  旧口径 ``--since-last --hours 24``  → 全站条数（缺陷复现）
  新口径 ``--from-git HEAD~1``         → 1 条（只有真正改过的那一页）

用法
----
    python tools/ci_indexnow_sim.py            # 跑验收
    python tools/ci_indexnow_sim.py --keep     # 保留临时目录，便于人工查看

只读性质：本脚本只在系统临时目录里建仓库，**不触碰 website/site 与 gh-repo**。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
TOOL = SCRIPT_DIR / "seo_geo_automation.py"

# 合成站点：3 个页面，够验证路径 → URL 的映射，不必动真站点
FAKE_PAGES = {
    "index.html": "https://axirack.com/",
    "ru/index.html": "https://axirack.com/ru/",
    "fa/index.html": "https://axirack.com/fa/",
}


def _run(cmd, cwd, env=None):
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
    return proc


def build_fake_repo(root: Path) -> Path:
    """造一个「历史 30 天前 + mtime 全部刷新 + 只改 1 页」的合成仓库。"""
    repo = root / "fake-repo"
    repo.mkdir(parents=True, exist_ok=True)
    _run(["git", "init", "-q"], repo)
    _run(["git", "config", "user.email", "ci-sim@axirack.local"], repo)
    _run(["git", "config", "user.name", "Axirack CI Sim"], repo)

    for rel in FAKE_PAGES:
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("<!doctype html><html><head><title>%s</title></head>"
                     "<body>baseline</body></html>\n" % rel, encoding="utf-8")
    # 工具本身（从仓库外拷贝进来，避免污染 git 历史）
    tools_dir = repo / "tools"
    tools_dir.mkdir(exist_ok=True)
    shutil.copy2(TOOL, tools_dir / TOOL.name)

    _run(["git", "add", "-A"], repo)
    env = dict(os.environ)
    env["GIT_AUTHOR_DATE"] = "2026-12-01T10:00:00"
    env["GIT_COMMITTER_DATE"] = "2026-12-01T10:00:00"
    _run(["git", "commit", "-q", "-m", "Deploy baseline (30 days ago)"], repo, env)

    # ① 模拟 actions/checkout：全部文件 mtime 刷成 checkout 时刻
    for dirpath, dirnames, filenames in os.walk(repo):
        if ".git" in dirnames:
            dirnames.remove(".git")
        for fn in filenames:
            os.utime(os.path.join(dirpath, fn), None)

    # ② 只改 1 个页面（= CI 重建后真正变化的页面）
    (repo / "ru" / "index.html").write_text(
        "<!doctype html><html><head><title>ru/index.html</title></head>"
        "<body>changed</body></html>\n", encoding="utf-8")
    _run(["git", "add", "-A"], repo)
    _run(["git", "commit", "-q", "-m", "ci: rebuild site artifacts [skip ci]"], repo)
    return repo


def measure(repo: Path, args_list, env) -> int:
    """跑一次 indexnow --dry-run，返回「URL 数量」。"""
    cmd = [sys.executable, str(repo / "tools" / TOOL.name),
           "--site-dir", str(repo), "indexnow"] + args_list + ["--dry-run"]
    proc = _run(cmd, repo, env)
    out = proc.stdout or ""
    for line in out.splitlines():
        if line.strip().startswith("URL 数量"):
            return int(line.split(":", 1)[1].strip())
    print(out[-800:])
    print(proc.stderr[-400:])
    return -1


def main() -> int:
    ap = argparse.ArgumentParser(description="IndexNow 推送口径的模拟 CI 验收")
    ap.add_argument("--keep", action="store_true", help="保留临时目录")
    args = ap.parse_args()

    if not TOOL.is_file():
        print("[FATAL] 找不到 %s" % TOOL)
        return 2

    root = Path(tempfile.mkdtemp(prefix="axirack-indexnow-sim-"))
    print("=" * 74)
    print("IndexNow 推送口径 · 模拟 CI 环境验收")
    print("=" * 74)
    print("临时仓库：%s" % root)
    print("模拟条件：历史基线 30 天前 → touch 全部文件刷新 mtime → 只改 1 个 HTML → 提交")
    print()

    try:
        repo = build_fake_repo(root)

        # key 文件：让工具走「已配置 key」的分支，但 --dry-run 保证不发请求
        key = "01999dcebdb745b3"
        (repo / (key + ".txt")).write_text(key, encoding="utf-8")
        env = dict(os.environ)
        env["INDEXNOW_KEY_FILE"] = str(repo / (key + ".txt"))
        env["PYTHONIOENCODING"] = "utf-8"

        changed = _run(["git", "diff", "--name-only", "HEAD~1", "HEAD", "--", "*.html"], repo)
        changed_files = [l for l in (changed.stdout or "").splitlines() if l.strip()]
        print("本次真实改动的 HTML：%s" % (", ".join(changed_files) or "(无)"))
        print()

        old = measure(repo, ["--since-last", "--hours", "24"], env)
        new = measure(repo, ["--from-git", "HEAD~1", "--git-root", str(repo)], env)

        # 空变更集：再造一个「只改非 HTML 文件」的提交 → HEAD~1..HEAD 没有 HTML 变化
        (repo / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
        _run(["git", "add", "-A"], repo)
        _run(["git", "commit", "-q", "-m", "chore: touch robots.txt only"], repo)
        empty = _run([sys.executable, str(repo / "tools" / TOOL.name),
                      "--site-dir", str(repo), "indexnow",
                      "--from-git", "HEAD~1", "--git-root", str(repo), "--dry-run"],
                     repo, env)
        skip_ok = "[SKIP]" in (empty.stdout or "")
        empty_n = -1
        for line in (empty.stdout or "").splitlines():
            if line.strip().startswith("URL 数量"):
                empty_n = int(line.split(":", 1)[1].strip())

        print("-" * 74)
        print("实测结论")
        print("-" * 74)
        print("  旧口径  --since-last --hours 24 （mtime 语义） → %s 条" % old)
        print("  新口径  --from-git HEAD~1          （git 语义）  → %s 条" % new)
        print("  空变更集 → %s 条，%s"
              % (empty_n, "[SKIP] 不发任何请求 ✅" if skip_ok else "（未验证）"))
        print()

        total = len(FAKE_PAGES)
        ok = True
        if old == total and new == 1 and skip_ok and empty_n == 0:
            print("  ✅ 验收通过：旧口径退化成全站（%d 条），新口径只推真正变更的 1 条，"
                  "空变更集不发请求。" % old)
        else:
            ok = False
            print("  ❌ 验收未通过：期望 old=%d / new=1 / empty=0+SKIP，实际 old=%s / new=%s / empty=%s+SKIP=%s"
                  % (total, old, new, empty_n, skip_ok))
        print("-" * 74)
        return 0 if ok else 1
    finally:
        if args.keep:
            print("（临时目录已保留：%s）" % root)
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
