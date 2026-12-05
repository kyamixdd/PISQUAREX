"""Read-only project inventory from common manifest and layout files."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

_FRAMEWORKS = {
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI",
    "starlette": "Starlette", "textual": "Textual", "react": "React",
    "next": "Next.js", "vue": "Vue", "svelte": "Svelte",
    "express": "Express", "pytest": "pytest", "playwright": "Playwright",
}
_IMPORTANT_FILES = {
    "README.md", "pyproject.toml", "package.json", "requirements.txt",
    "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "Makefile",
    "Dockerfile", "docker-compose.yml", "compose.yml",
}


def project_profile_signature(workspace) -> str:
    root = Path(workspace.root)
    entries = [(".", root.stat().st_mtime_ns)]
    for name in sorted(_IMPORTANT_FILES):
        path = root / name
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        if path.is_file():
            entries.append((name, stat.st_mtime_ns, stat.st_size))
    return json.dumps(entries, separators=(",", ":"))


def discover_project_profile(workspace) -> dict:
    files = workspace.list_files(limit=1000)
    file_set = set(files)
    top_level = sorted({Path(path).parts[0] for path in files if Path(path).parts})
    dependencies: set[str] = set()
    frameworks: set[str] = set()
    commands: set[str] = set()
    conventions: set[str] = set()
    project_name = Path(workspace.root).name

    def read_manifest(name: str) -> str | None:
        if name not in file_set:
            return None
        try:
            return workspace.read_file(name, max_chars=100_000)
        except (OSError, ValueError):
            return None

    pyproject_text = read_manifest("pyproject.toml")
    if pyproject_text:
        try:
            data = tomllib.loads(pyproject_text)
        except tomllib.TOMLDecodeError:
            data = {}
        project = data.get("project", {})
        project_name = str(project.get("name") or project_name)
        requirements = list(project.get("dependencies", []))
        requirements.extend(
            requirement
            for group in project.get("optional-dependencies", {}).values()
            for requirement in group
        )
        dependencies.update(_dependency_name(item) for item in requirements)
        if "pytest" in dependencies or any(path.startswith("tests/") for path in files):
            commands.add("python -m pytest")
        if data.get("build-system"):
            commands.add("python -m build")
        if data.get("tool", {}).get("ruff"):
            conventions.add("ruff configuration")
            commands.add("ruff check .")
        if data.get("tool", {}).get("mypy"):
            conventions.add("mypy configuration")

    requirements_text = read_manifest("requirements.txt")
    if requirements_text:
        dependencies.update(
            match.group(1).lower()
            for line in requirements_text.splitlines()
            if (match := re.match(r"\s*([A-Za-z0-9_.-]+)", line))
            and not line.lstrip().startswith(("#", "-"))
        )
        if "pytest" in dependencies:
            commands.add("python -m pytest")

    package_text = read_manifest("package.json")
    if package_text:
        try:
            package = json.loads(package_text)
        except (json.JSONDecodeError, TypeError):
            package = {}
        project_name = str(package.get("name") or project_name)
        dependencies.update(
            str(name).lower()
            for group in (package.get("dependencies", {}), package.get("devDependencies", {}))
            for name in group
        )
        scripts = package.get("scripts", {})
        for script in ("test", "build", "lint", "typecheck"):
            if script in scripts:
                commands.add(f"npm run {script}")

    if "Cargo.toml" in file_set:
        commands.update({"cargo test", "cargo build"})
    if "go.mod" in file_set:
        commands.update({"go test ./...", "go build ./..."})
    for dependency, display_name in _FRAMEWORKS.items():
        if dependency in dependencies:
            frameworks.add(display_name)

    return {
        "project": project_name,
        "workspace": str(Path(workspace.root)),
        "top_level_layout": top_level,
        "important_files": sorted(_IMPORTANT_FILES.intersection(file_set)),
        "frameworks": sorted(frameworks),
        "dependencies": sorted(dependencies)[:100],
        "build_and_test_commands": sorted(commands),
        "coding_conventions": sorted(conventions),
    }


def _dependency_name(requirement: str) -> str:
    return re.split(r"[<>=!~;\s@]", str(requirement), maxsplit=1)[0].strip().lower()