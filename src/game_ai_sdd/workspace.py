"""工作区：SDD 文档目录约定、功能编号、安全写文件、代码文件块协议。

目录约定（<project> 通常就是 Unity 工程根目录）：

    <project>/
    ├── .sdd/
    │   ├── constitution.md      # 项目宪章（技术栈与工程铁律），所有阶段共享
    │   └── checkpoints.sqlite   # LangGraph 断点
    ├── specs/
    │   └── 001-meteor-dodge/
    │       ├── idea.md  clarifications.md  spec.md  plan.md
    │       ├── tasks.md  tasks.json  analysis.md
    │       ├── compile.log  report.md
    │       └── reviews/         # 每次门禁的评审记录
    └── Assets/                  # 生成的 Unity 代码
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ALLOWED_CODE_SUFFIXES = {".cs", ".asmdef", ".json", ".md", ".txt"}
ALLOWED_ROOTS = ("Assets/",)


class UnsafePathError(ValueError):
    pass


def slugify(text: str, max_len: int = 40) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    ascii_part = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (ascii_part[:max_len].strip("-")) or "feature"


@dataclass
class Workspace:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root).expanduser().resolve()

    # ---------- 目录 ----------
    @property
    def sdd_dir(self) -> Path:
        return self.root / ".sdd"

    @property
    def specs_dir(self) -> Path:
        return self.root / "specs"

    @property
    def constitution_path(self) -> Path:
        return self.sdd_dir / "constitution.md"

    @property
    def checkpoint_db(self) -> Path:
        return self.sdd_dir / "checkpoints.sqlite"

    def ensure(self) -> None:
        self.sdd_dir.mkdir(parents=True, exist_ok=True)
        self.specs_dir.mkdir(parents=True, exist_ok=True)

    def new_feature_dir(self, name: str) -> Path:
        self.ensure()
        numbers = [
            int(m.group(1))
            for p in self.specs_dir.iterdir()
            if p.is_dir() and (m := re.match(r"^(\d{3})-", p.name))
        ]
        number = max(numbers, default=0) + 1
        path = self.specs_dir / f"{number:03d}-{slugify(name)}"
        path.mkdir(parents=True, exist_ok=False)
        return path

    def feature_path(self, feature_dir: str) -> Path:
        return self.root / feature_dir

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def find_feature(self, key: str) -> Path:
        """按编号（001）、目录名或路径查找功能目录。"""
        candidate = (self.root / key) if not Path(key).is_absolute() else Path(key)
        if candidate.is_dir():
            return candidate.resolve()
        matches = [p for p in self.specs_dir.glob("*") if p.is_dir() and (p.name == key or p.name.startswith(f"{key}-"))]
        if len(matches) == 1:
            return matches[0].resolve()
        if not matches:
            raise FileNotFoundError(f"找不到功能目录：{key}")
        raise FileNotFoundError(f"{key} 匹配到多个目录：{[m.name for m in matches]}")

    # ---------- 文档读写 ----------
    def write_doc(self, feature_dir: str, name: str, content: str) -> Path:
        path = self.feature_path(feature_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content.rstrip() + "\n", encoding="utf-8")
        return path

    def read_doc(self, feature_dir: str, name: str) -> str | None:
        path = self.feature_path(feature_dir) / name
        return path.read_text(encoding="utf-8") if path.exists() else None

    def write_json(self, feature_dir: str, name: str, data: object) -> Path:
        return self.write_doc(feature_dir, name, json.dumps(data, ensure_ascii=False, indent=2))

    # ---------- 代码写入（防路径穿越） ----------
    def safe_code_path(self, rel_path: str) -> Path:
        cleaned = rel_path.strip().strip("`\"'").replace("\\", "/")
        pure = PurePosixPath(cleaned)
        if pure.is_absolute() or ".." in pure.parts or not cleaned:
            raise UnsafePathError(f"非法路径：{rel_path!r}")
        if not any(cleaned.startswith(r) for r in ALLOWED_ROOTS):
            raise UnsafePathError(f"代码只能写入 {ALLOWED_ROOTS}：{rel_path!r}")
        if pure.suffix.lower() not in ALLOWED_CODE_SUFFIXES:
            raise UnsafePathError(f"不允许的文件类型 {pure.suffix!r}：{rel_path!r}")
        target = (self.root / cleaned).resolve()
        if self.root not in target.parents:
            raise UnsafePathError(f"路径越界：{rel_path!r}")
        return target

    def write_code(self, rel_path: str, content: str) -> str:
        target = self.safe_code_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content.rstrip() + "\n", encoding="utf-8")
        return self.rel(target)

    def read_code(self, rel_path: str) -> str | None:
        try:
            target = self.safe_code_path(rel_path)
        except UnsafePathError:
            return None
        return target.read_text(encoding="utf-8") if target.exists() else None


# ---------- 文件块协议 ----------
# 模型输出示例：
#   ### FILE: Assets/Scripts/Player/PlayerController.cs
#   ```csharp
#   ...代码...
#   ```
_FILE_BLOCK_RE = re.compile(
    r"^#{2,4}\s*FILE:\s*(?P<path>[^\n]+?)\s*\n+```[^\n]*\n(?P<body>.*?)\n```[ \t]*$",
    re.M | re.S,
)


def parse_file_blocks(text: str) -> dict[str, str]:
    blocks: dict[str, str] = {}
    for m in _FILE_BLOCK_RE.finditer(text):
        path = m.group("path").strip().strip("`")
        blocks[path] = m.group("body")
    return blocks


def format_file_block(path: str, body: str) -> str:
    lang = "csharp" if path.endswith(".cs") else ("json" if path.endswith((".json", ".asmdef")) else "")
    return f"### FILE: {path}\n```{lang}\n{body.rstrip()}\n```"
