"""Architecture boundary tests for the pure domain layer."""

import ast
import sys
from pathlib import Path

DOMAIN_DIR = Path(__file__).resolve().parents[2] / "src" / "domain"

FORBIDDEN_MODULES = frozenset(
    {
        "alembic",
        "arq",
        "asyncpg",
        "fastapi",
        "psutil",
        "pydantic_settings",
        "redis",
        "sqlalchemy",
        "sse_starlette",
        "starlette",
        "structlog",
        "subprocess",
        "uvicorn",
        "yaml",
    }
)

ALLOWED_THIRD_PARTY_MODULES = frozenset({"pydantic"})


def _domain_files() -> list[Path]:
    return sorted(
        path for path in DOMAIN_DIR.rglob("*.py") if "__pycache__" not in path.parts
    )


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def test_domain_does_not_import_frameworks_infrastructure_or_yaml() -> None:
    files = _domain_files()
    assert files

    violations: list[str] = []
    for path in files:
        for module in sorted(_imported_modules(path)):
            root = module.split(".", 1)[0]
            imports_outside_domain = module == "src" or (
                module.startswith("src.") and not module.startswith("src.domain")
            )
            if root in FORBIDDEN_MODULES or imports_outside_domain:
                violations.append(f"{path.relative_to(DOMAIN_DIR)} imports {module}")

    assert violations == []


def test_domain_third_party_imports_are_limited_to_pydantic() -> None:
    violations: list[str] = []
    for path in _domain_files():
        for module in sorted(_imported_modules(path)):
            root = module.split(".", 1)[0]
            if root == "src" or root in sys.stdlib_module_names:
                continue
            if root not in ALLOWED_THIRD_PARTY_MODULES:
                violations.append(f"{path.relative_to(DOMAIN_DIR)} imports {module}")

    assert violations == []
