#!/usr/bin/env python3
"""根据续约脚本输出的下次续约日期，更新 renewal workflow 的 cron。"""
import base64
import json
import os
import re
import sys
import urllib.request

WORKFLOW_PATH = ".github/workflows/renewal.yml"


def main() -> int:
    token = os.environ.get("PAT", "")
    outcome = os.environ.get("OUTCOME", "")
    next_cron = os.environ.get("NEXT_CRON", "").strip()
    next_date = os.environ.get("NEXT_DATE", "").strip()

    if outcome == "success" and next_cron:
        cron = next_cron
        reason = f"下次续约日期 {next_date or cron}"
    else:
        # 失败或没拿到下次续约日期时，临时切到每日重试，成功后再切回下次续约日期
        cron = "30 2 * * *"
        reason = (
            "续约失败，临时每日重试"
            if outcome != "success"
            else "未获取下次续约日期，临时每日重试"
        )

    if not token:
        print("缺少 PAT_WITH_WORKFLOW_SCOPE，无法更新 cron", file=sys.stderr)
        return 1

    repo = os.environ["GITHUB_REPOSITORY"]
    api = f"https://api.github.com/repos/{repo}/contents/{WORKFLOW_PATH}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    req = urllib.request.Request(f"{api}?ref=main", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)

    content = base64.b64decode(data["content"]).decode("utf-8")
    updated, count = re.subn(
        r"(?m)^(\s*-\s*cron:\s*).*$", r"\g<1>" + cron, content, count=1
    )
    if count != 1:
        print("未找到 workflow 中的 cron 行", file=sys.stderr)
        return 1
    if updated == content:
        print(f"cron 未变化（{cron}），跳过更新")
        return 0

    body = {
        "message": f"ci(renewal): {reason}（cron: {cron}）",
        "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
        "sha": data["sha"],
        "branch": "main",
    }
    put = urllib.request.Request(
        api,
        data=json.dumps(body).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(put, timeout=30) as resp:
        print(f"已更新 cron 为 {cron}（HTTP {resp.status}）")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"更新 cron 失败: {exc}", file=sys.stderr)
        raise SystemExit(1)
