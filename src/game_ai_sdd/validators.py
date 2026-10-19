"""确定性校验：不依赖 LLM，给门禁提供硬指标。

1. C# 编译校验：用本机 Roslyn csc（或 Mono mcs）+ Unity 引擎 DLL 真编译生成的脚本，
   抓出语法错误、API 拼错、类型不匹配等问题。找不到编译器 / Unity 时如实标记为 skipped。
2. Unity 规则静态检查：MonoBehaviour 类名与文件名一致、UnityEditor 不得进运行时代码等。
3. 任务清单校验：编号唯一、依赖存在且无环、路径合法、验收标准全覆盖。
"""

from __future__ import annotations

import glob
import os
import platform
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Settings

# ============================== C# 编译 ==============================


@dataclass
class CompileError:
    file: str
    line: int
    col: int
    code: str
    message: str
    severity: str = "error"

    def short(self) -> str:
        return f"{self.file}({self.line},{self.col}): {self.severity} {self.code}: {self.message}"


@dataclass
class CompileReport:
    status: str  # passed / failed / skipped
    compiler: str = ""
    unity_dir: str = ""
    files: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    errors: list[CompileError] = field(default_factory=list)
    warnings: list[CompileError] = field(default_factory=list)
    lint: list[CompileError] = field(default_factory=list)
    note: str = ""
    raw_output: str = ""

    @property
    def ok(self) -> bool:
        return self.status in ("passed", "skipped") and not [x for x in self.lint if x.severity == "error"]

    def blocking(self) -> list[CompileError]:
        return self.errors + [x for x in self.lint if x.severity == "error"]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ok"] = self.ok
        d["raw_output"] = self.raw_output[-6000:]
        return d

    def summary(self) -> str:
        lint_err = len([x for x in self.lint if x.severity == "error"])
        return (
            f"{self.status}：{len(self.files)} 个文件，{len(self.errors)} 个编译错误，"
            f"{len(self.warnings)} 个警告，{lint_err} 个 Unity 规则错误"
            + (f"；{self.note}" if self.note else "")
        )


_DIAG_RE = re.compile(
    r"^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\):\s*(?P<sev>error|warning)\s+(?P<code>CS\d+):\s*(?P<msg>.*)$",
    re.M,
)


def find_compiler() -> tuple[str, str] | None:
    """返回 (可执行文件, 种类)。优先 Roslyn csc（支持 C# 9，与 Unity 2021+ 一致）。"""
    for name, kind in (("csc", "roslyn"), ("mcs", "mono")):
        exe = shutil.which(name)
        if exe:
            return exe, kind
    for exe in ("/Library/Frameworks/Mono.framework/Versions/Current/Commands/csc",
                "/Library/Frameworks/Mono.framework/Versions/Current/Commands/mcs"):
        if os.path.exists(exe):
            return exe, "roslyn" if exe.endswith("csc") else "mono"
    return None


def _version_key(path: str) -> tuple:
    m = re.search(r"(\d+)\.(\d+)\.(\d+)[a-z](\d+)", path)
    return tuple(int(x) for x in m.groups()) if m else (0,)


def find_unity_managed_dir(settings: Settings) -> Path | None:
    if settings.unity_managed_dir:
        p = Path(settings.unity_managed_dir).expanduser()
        return p if p.exists() else None
    patterns: list[str] = []
    system = platform.system()
    if system == "Darwin":
        patterns = [
            "/Applications/Unity/Hub/Editor/*/Unity.app/Contents/Managed",
            "/Applications/Unity*/Unity.app/Contents/Managed",
        ]
    elif system == "Windows":
        patterns = [
            r"C:\Program Files\Unity\Hub\Editor\*\Editor\Data\Managed",
            r"C:\Program Files\Unity*\Editor\Data\Managed",
        ]
    else:
        patterns = [os.path.expanduser("~/Unity/Hub/Editor/*/Editor/Data/Managed"), "/opt/unity/Editor/Data/Managed"]
    hits: list[str] = []
    for pat in patterns:
        hits += [h for h in glob.glob(pat) if os.path.isdir(os.path.join(h, "UnityEngine"))]
    if not hits:
        return None
    return Path(sorted(hits, key=_version_key)[-1])


def _engine_refs(managed: Path) -> list[str]:
    engine = managed / "UnityEngine"
    refs = sorted(str(p) for p in engine.glob("UnityEngine*.dll"))
    return refs


def _editor_refs(managed: Path) -> list[str]:
    module_refs = [
        managed / "UnityEditor.CoreModule.dll",
        managed / "UnityEngine" / "UnityEditor.CoreModule.dll",
    ]
    refs = [path for path in module_refs if path.exists()]
    # Unity 2017+ splits editor APIs into modules. Loading the legacy facade
    # beside CoreModule can define MenuItem and other types twice.
    if not refs:
        refs = [managed / "UnityEditor.dll"]
    refs += [
        path
        for path in (managed / "UnityEngine").glob("UnityEditor*.dll")
        if path.name != "UnityEditor.CoreModule.dll"
    ]
    seen, out = set(), []
    for r in refs:
        if r.exists() and r.name not in seen:
            seen.add(r.name)
            out.append(str(r))
    return out


def _project_package_refs(project_root: Path) -> list[str]:
    """工程在 Unity 里打开过后，Library/ScriptAssemblies 里有 uGUI/TMP 等包的 DLL。"""
    sa = project_root / "Library" / "ScriptAssemblies"
    if not sa.is_dir():
        return []
    return sorted(
        str(p) for p in sa.glob("*.dll")
        if not p.name.startswith("Assembly-CSharp") and "Tests" not in p.name
    )


def _find_nunit(settings: Settings, project_root: Path) -> str | None:
    if settings.nunit_dll and Path(settings.nunit_dll).exists():
        return settings.nunit_dll
    hits = glob.glob(str(project_root / "Library/PackageCache/com.unity.ext.nunit*/net*/unity-custom/nunit.framework.dll"))
    return sorted(hits)[-1] if hits else None


def _is_editor_file(rel: str) -> bool:
    return "/Editor/" in f"/{rel}"


def _is_test_file(rel: str) -> bool:
    return "/Tests/" in f"/{rel}" or rel.endswith("Tests.cs")


# ---------- Unity 规则静态检查 ----------
_CLASS_RE = re.compile(
    r"^\s*(?:public\s+|internal\s+)?(?:sealed\s+|abstract\s+|partial\s+)*class\s+(?P<name>\w+)\s*(?:<[^>]*>)?\s*:\s*(?P<base>[\w.<>, ]+)",
    re.M,
)
_UNITY_BASES = ("MonoBehaviour", "ScriptableObject", "EditorWindow", "Editor", "StateMachineBehaviour")


def unity_lint(project_root: Path, rel_files: list[str]) -> list[CompileError]:
    issues: list[CompileError] = []
    for rel in rel_files:
        if not rel.endswith(".cs"):
            continue
        path = project_root / rel
        try:
            src = path.read_text(encoding="utf-8")
        except OSError:
            continue
        stem = Path(rel).stem
        for m in _CLASS_RE.finditer(src):
            first_base = m.group("base").split(",")[0].strip().split(".")[-1]
            if first_base in _UNITY_BASES and m.group("name") != stem:
                line = src[: m.start()].count("\n") + 1
                issues.append(CompileError(rel, line, 1, "UNITY001",
                    f"{first_base} 子类 `{m.group('name')}` 必须与文件名 `{stem}.cs` 同名，否则无法挂载/序列化"))
        if not _is_editor_file(rel) and re.search(r"^\s*using\s+UnityEditor\b", src, re.M) and "#if UNITY_EDITOR" not in src:
            issues.append(CompileError(rel, 1, 1, "UNITY002",
                "运行时代码引用了 UnityEditor 但没有 #if UNITY_EDITOR 包裹，打包时会编译失败"))
        for m in re.finditer(r"void\s+(?:Fixed|Late)?Update\s*\(\s*\)\s*\{", src):
            body = src[m.end(): m.end() + 1500]
            depth, end = 1, 0
            for i, ch in enumerate(body):
                depth += ch == "{"
                depth -= ch == "}"
                if depth == 0:
                    end = i
                    break
            chunk = body[:end] if end else body
            if re.search(r"\b(GameObject\.Find|FindObjectOfType|FindObjectsOfType|GetComponent\s*<)", chunk):
                line = src[: m.start()].count("\n") + 1
                issues.append(CompileError(rel, line, 1, "UNITY101",
                    "Update 系列方法中调用 Find/GetComponent，应在 Awake/Start 缓存", severity="warning"))
    return issues


def compile_csharp(project_root: Path, rel_files: list[str], settings: Settings) -> CompileReport:
    cs_files = sorted({f for f in rel_files if f.endswith(".cs") and (project_root / f).exists()})
    report = CompileReport(status="skipped", files=cs_files)
    if not cs_files:
        report.note = "没有 C# 文件"
        return report
    report.lint = unity_lint(project_root, cs_files)

    compiler = find_compiler()
    managed = find_unity_managed_dir(settings)
    if not compiler:
        report.note = "未找到 csc/mcs 编译器（安装 Mono 或 .NET SDK 后可启用编译校验）"
        return report
    if not managed:
        report.note = "未找到 Unity 安装目录，请设置 UNITY_MANAGED_DIR 指向 <Unity>/Contents/Managed（mac）或 Editor/Data/Managed（Windows）"
        return report
    exe, kind = compiler
    report.compiler = f"{kind}:{exe}"
    report.unity_dir = str(managed)

    refs = _engine_refs(managed) + _project_package_refs(project_root) + list(settings.extra_refs)
    included = list(cs_files)
    editor = _editor_refs(managed)
    defines = "UNITY_2021_3_OR_NEWER"
    if editor:
        # 与 Unity 编辑器内编译一致：定义 UNITY_EDITOR 并引用 UnityEditor，#if UNITY_EDITOR 分支也会被检查
        refs += editor
        defines += ";UNITY_EDITOR"
    else:
        report.skipped_files += [f for f in included if _is_editor_file(f)]
    if any(_is_test_file(f) for f in included):
        nunit = _find_nunit(settings, project_root)
        if nunit:
            refs.append(nunit)
        else:
            report.skipped_files += [f for f in included if _is_test_file(f)]
    included = [f for f in included if f not in report.skipped_files]
    if report.skipped_files:
        report.note = f"{len(report.skipped_files)} 个 Editor/测试脚本因缺少 UnityEditor/NUnit 引用未参与编译（设置 SDD_NUNIT_DLL 可启用）"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "SddCheck.dll"
        rsp = Path(tmp) / "args.rsp"
        args = ["-nologo", "-target:library", "-nowarn:1701,1702", f"-out:{out}", f"-define:{defines}"]
        if kind == "roslyn":
            args.append(f"-langversion:{settings.csharp_langversion}")
        args += [f'-r:"{r}"' for r in dict.fromkeys(refs)]
        args += [f'"{project_root / f}"' for f in included]
        rsp.write_text("\n".join(args), encoding="utf-8")
        try:
            proc = subprocess.run([exe, f"@{rsp}"], capture_output=True, text=True, timeout=300, cwd=project_root)
        except (OSError, subprocess.TimeoutExpired) as exc:
            report.status = "skipped"
            report.note = f"编译器调用失败：{exc}"
            return report

    output = (proc.stdout or "") + (proc.stderr or "")
    report.raw_output = output
    root_str = str(project_root) + os.sep
    for m in _DIAG_RE.finditer(output):
        file = m.group("file").strip().replace(root_str, "").replace("\\", "/")
        diag = CompileError(file, int(m.group("line")), int(m.group("col")), m.group("code"), m.group("msg").strip(), m.group("sev"))
        (report.errors if diag.severity == "error" else report.warnings).append(diag)
    if proc.returncode == 0 and not report.errors:
        report.status = "passed"
    else:
        report.status = "failed"
        if not report.errors:  # 有非标准格式的致命错误
            report.errors.append(CompileError("<compiler>", 0, 0, "CSXXXX", output.strip()[-800:] or f"exit {proc.returncode}"))
    return report


# ============================== 任务清单校验 ==============================

AC_RE = re.compile(r"\bAC-\d+\.\d+\b")
US_RE = re.compile(r"\bUS\d+\b")


def validate_tasks(tasks: list[dict], spec_text: str) -> list[str]:
    """返回问题列表；空列表表示通过。"""
    problems: list[str] = []
    ids = [t["id"] for t in tasks]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        problems.append(f"任务编号重复：{sorted(dup)}")
    id_set = set(ids)
    for t in tasks:
        for d in t.get("depends_on", []):
            if d not in id_set:
                problems.append(f"{t['id']} 依赖不存在的任务 {d}")
        for f in t.get("files", []):
            if not f.startswith("Assets/") or ".." in f:
                problems.append(f"{t['id']} 的文件路径非法：{f}（必须在 Assets/ 下）")

    # 依赖环检测（Kahn）
    graph = {t["id"]: [d for d in t.get("depends_on", []) if d in id_set] for t in tasks}
    indeg = {k: len(v) for k, v in graph.items()}
    users: dict[str, list[str]] = {k: [] for k in graph}
    for k, deps in graph.items():
        for d in deps:
            users[d].append(k)
    queue = [k for k, n in indeg.items() if n == 0]
    seen = 0
    while queue:
        k = queue.pop()
        seen += 1
        for u in users[k]:
            indeg[u] -= 1
            if indeg[u] == 0:
                queue.append(u)
    if seen != len(graph):
        problems.append("任务依赖存在环：" + ", ".join(k for k, n in indeg.items() if n > 0))

    # 验收标准覆盖
    spec_acs = set(AC_RE.findall(spec_text))
    covered = {ac for t in tasks for ac in t.get("covers", [])}
    missing = sorted(spec_acs - covered, key=lambda s: [int(x) for x in s[3:].split(".")])
    if missing:
        problems.append(f"以下验收标准没有任何任务覆盖：{missing}")
    unknown = sorted(covered - spec_acs)
    if spec_acs and unknown:
        problems.append(f"任务引用了 spec 中不存在的验收标准：{unknown}")
    spec_us = set(US_RE.findall(spec_text))
    task_us = {t.get("story") for t in tasks if t.get("story")}
    if spec_us - task_us:
        problems.append(f"以下用户故事没有对应任务：{sorted(spec_us - task_us)}")
    return problems


def topo_order(tasks: list[dict]) -> list[dict]:
    """按依赖拓扑排序，同层保持原顺序。"""
    by_id = {t["id"]: t for t in tasks}
    done: set[str] = set()
    ordered: list[dict] = []
    remaining = list(tasks)
    while remaining:
        ready = [
            task
            for task in remaining
            if all(
                dependency in done or dependency not in by_id
                for dependency in task.get("depends_on", [])
            )
        ]
        if not ready:  # 有环时退化为原顺序，避免死循环
            ordered += remaining
            break
        ordered.extend(ready)
        done.update(task["id"] for task in ready)
        ready_ids = {task["id"] for task in ready}
        remaining = [task for task in remaining if task["id"] not in ready_ids]
    return ordered
