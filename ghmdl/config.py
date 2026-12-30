"""配置读写：镜像列表与用户偏好的持久化。"""
from __future__ import annotations

import copy
import json
import os
import sys

from . import APP_NAME
from .mirrors import DEFAULT_MIRRORS


def config_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, APP_NAME)
    return os.path.join(os.path.expanduser("~"), ".config", "ghmdl")


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


def default_download_dir() -> str:
    for name in ("Downloads", "下载"):
        p = os.path.join(os.path.expanduser("~"), name)
        if os.path.isdir(p):
            return p
    return os.path.expanduser("~")


def default_config() -> dict:
    return {
        "mirrors": copy.deepcopy(DEFAULT_MIRRORS),
        "auto_threads": True,
        "threads": 0,
        "auto_chunk": True,
        "chunk_mb": 0,
        "save_dir": default_download_dir(),
        "last_url": "",
        "github_token": "",
        "mirror_version": 2,
    }


def load_config() -> dict:
    cfg = default_config()
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            mirrors = data.get("mirrors")
            if isinstance(mirrors, list) and mirrors:
                cleaned = []
                for m in mirrors:
                    if isinstance(m, dict) and m.get("template"):
                        cleaned.append({
                            "name": str(m.get("name") or m["template"]),
                            "template": str(m["template"]),
                            "enabled": bool(m.get("enabled", True)),
                        })
                if cleaned:
                    # 合并新版本新增的默认镜像节点（不覆盖用户已有开关）
                    have = {(m.get("template") or "").strip() for m in cleaned}
                    for dm in DEFAULT_MIRRORS:
                        tpl = (dm.get("template") or "").strip()
                        if tpl and tpl not in have:
                            cleaned.append({"name": dm.get("name") or tpl, "template": tpl,
                                            "enabled": bool(dm.get("enabled", True))})
                    cfg["mirrors"] = cleaned
            for k in ("auto_threads", "auto_chunk"):
                if isinstance(data.get(k), bool):
                    cfg[k] = data[k]
            for k in ("threads", "chunk_mb"):
                if isinstance(data.get(k), (int, float)):
                    cfg[k] = data[k]
            for k in ("save_dir", "last_url", "github_token"):
                if isinstance(data.get(k), str) and data[k]:
                    cfg[k] = data[k]
    except Exception:
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        os.makedirs(config_dir(), exist_ok=True)
        tmp = config_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path())
    except Exception:
        pass
