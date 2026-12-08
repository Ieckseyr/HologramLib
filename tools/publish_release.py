"""用仓库里缓存的 GitHub 凭据发布 Release（不打印 token）。

资产：
  LeviLamina-HologramLib-<v>.zip
  Endstone-HologramLib-<v>-py3-none-win_amd64.whl
  HologramLib-pdb.zip
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from check_tooth import check, check_asset

ROOT = pathlib.Path(__file__).resolve().parent.parent
RELEASE = ROOT / "release"
OWNER, REPO = "Ieckseyr", "HologramLib"


def release_assets(version: str) -> list[str]:
    return [
        f"LeviLamina-HologramLib-{version}.zip",
        f"Endstone-HologramLib-{version}-py3-none-win_amd64.whl",
        "HologramLib-pdb.zip",
    ]


def validate_release(tag: str, version: str, assets: list[str]) -> str:
    if check(tag) != 0:
        raise SystemExit(1)
    for name in (*assets, "RELEASE_NOTES.md"):
        if not (RELEASE / name).is_file():
            raise SystemExit(f"[release] 缺文件 {name}")
    if check_asset(RELEASE / assets[0], version) != 0:
        raise SystemExit(1)
    ref = f"refs/tags/{tag}"
    for name in ("manifest.json", "tooth.json"):
        result = subprocess.run(["git", "show", f"{ref}:{name}"], cwd=ROOT, capture_output=True)
        if result.returncode != 0 or json.loads(result.stdout) != json.loads((ROOT / name).read_bytes()):
            raise SystemExit(f"[release] {tag} 中的 {name} 缺失或与工作区不一致")
    return subprocess.check_output(["git", "rev-parse", f"{ref}^{{commit}}"], cwd=ROOT, text=True).strip()


def token() -> str:
    """从 git 凭据助手取 token；不同机器装的后端不一样（manager / wincred）。"""
    for helper in ("manager", "manager-core", "wincred", None):
        cmd = ["git"]
        if helper:
            cmd += ["-c", f"credential.helper={helper}"]
        cmd += ["credential", "fill"]
        proc = subprocess.run(
            cmd,
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            continue
        for line in proc.stdout.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1]
    raise SystemExit("no credential")


def api(method: str, url: str, tok: str, data: bytes | None = None, ctype: str = "application/json"):
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Accept", "application/vnd.github+json")
    if data is not None:
        req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
        return json.loads(body) if body else {}


def remote_tag_commit(tag: str, tok: str) -> str:
    base = f"https://api.github.com/repos/{OWNER}/{REPO}/git"
    obj = api("GET", f"{base}/ref/tags/{tag}", tok)["object"]
    while obj["type"] == "tag":
        obj = api("GET", f"{base}/tags/{obj['sha']}", tok)["object"]
    if obj["type"] != "commit":
        raise SystemExit(f"[release] 远端 {tag} 没有指向提交")
    return obj["sha"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只做本地预检，不读取凭据、不联网")
    args = parser.parse_args()
    version = json.loads((ROOT / "manifest.json").read_bytes())["version"]
    tag = f"v{version}"
    assets = release_assets(version)
    commit = validate_release(tag, version, assets)
    if args.check:
        print(f"[release] 本地预检通过：{tag} → {commit}")
        return 0

    tok = token()
    try:
        remote_commit = remote_tag_commit(tag, tok)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"[release] 无法核对远端 {tag}：HTTP {exc.code}") from exc
    if remote_commit != commit:
        raise SystemExit(f"[release] 远端 {tag} 指向 {remote_commit}，本地是 {commit}；拒绝发布")
    body = (RELEASE / "RELEASE_NOTES.md").read_text(encoding="utf-8")

    payload = json.dumps({"tag_name": tag, "name": version, "body": body, "draft": False}).encode()
    existing = None
    try:
        existing = api("GET", f"https://api.github.com/repos/{OWNER}/{REPO}/releases/tags/{tag}", tok)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            print(f"[release] 查询失败 HTTP {exc.code}")
            return 1
    if existing:
        rel = api("PATCH", f"https://api.github.com/repos/{OWNER}/{REPO}/releases/{existing['id']}",
                  tok, json.dumps({"name": version, "body": body, "draft": False}).encode())
        for asset in rel.get("assets", []):
            api("DELETE", f"https://api.github.com/repos/{OWNER}/{REPO}/releases/assets/{asset['id']}", tok)
        print(f"[release] 已更新既有 Release {rel['html_url']}")
    else:
        try:
            rel = api("POST", f"https://api.github.com/repos/{OWNER}/{REPO}/releases", tok, payload)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            print(f"[release] 创建失败 HTTP {exc.code}: {detail}")
            return 1
        print(f"[release] 已创建 {rel['html_url']}")

    upload_url = rel["upload_url"].split("{")[0]

    for name in ASSETS:
        path = RELEASE / name
        if not path.is_file():
            print(f"[release] 缺文件 {name}")
            continue
        data = path.read_bytes()
        try:
            info = api("POST", f"{upload_url}?name={urllib.parse.quote(name)}", tok, data,
                       "application/octet-stream")
        except urllib.error.HTTPError as exc:
            print(f"[release] 上传 {name} 失败 HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}")
            continue
        print(f"[release] 上传 {name} -> {info.get('size', 0)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
