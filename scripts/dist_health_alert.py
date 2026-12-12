#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dist 池下限检查：不足自动开 issue，恢复自动关闭。不阻断 daily 发布。"""
import json
import os
import urllib.error
import urllib.request

TITLE = "[dist-health] dist 画质池/推荐版低于下限"
DEFAULTS = {"recommended": 3, "p1080": 3, "p720": 3}


def evaluate(counts, mins=None):
    mins = mins or DEFAULTS
    return {k: {"count": counts.get(k, 0), "min": v}
            for k, v in mins.items() if counts.get(k, 0) < v}


def issue_body(bad, counts):
    lines = ["每日构建后检查 `state/quality_pools.json` 产出的池大小，低于下限：", ""]
    for k, v in bad.items():
        lines.append("- **%s**: %d（下限 %d）" % (k, v["count"], v["min"]))
    lines += ["", "当前计数：`%s`" % json.dumps(counts, ensure_ascii=False), "",
              "处理建议：运行 `scripts/quality_audit.py` 重新审计补位，或手工调整 "
              "`state/quality_pools.json`（候选需有实测证据）。"]
    return "\n".join(lines)


def api(method, url, token, payload=None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    if data:
        req.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8")
        return json.loads(body) if body else {}


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    report = json.load(open(os.path.join(root, "state", "dist_build_report.json"),
                            encoding="utf-8"))
    counts = report.get("counts") or {}
    bad = evaluate(counts)
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if os.environ.get("ALERT_DRY") == "1" or not token or not repo:
        print(json.dumps({"bad": bad, "counts": counts}, ensure_ascii=False))
        return

    open_issues = api("GET", "https://api.github.com/repos/%s/issues?state=open&per_page=100"
                      % repo, token)
    issue = next((i for i in open_issues if (i.get("title") or "").startswith("[dist-health]")),
                 None)
    if bad and not issue:
        api("POST", "https://api.github.com/repos/%s/issues" % repo, token,
            {"title": TITLE, "body": issue_body(bad, counts)})
        print("opened issue")
    elif bad:
        print("already open")
    elif issue:
        api("POST", "https://api.github.com/repos/%s/issues/%d/comments" % (repo, issue["number"]),
            token, {"body": "池大小已恢复：`%s`" % json.dumps(counts, ensure_ascii=False)})
        api("PATCH", "https://api.github.com/repos/%s/issues/%d" % (repo, issue["number"]),
            token, {"state": "closed", "state_reason": "completed"})
        print("closed issue")
    else:
        print("ok")


if __name__ == "__main__":
    main()
