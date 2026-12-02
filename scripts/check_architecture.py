"""Kiểm quy tắc import giữa các lớp và module trong src."""

import ast
from pathlib import Path

FRAMEWORKS = {"fastapi", "starlette", "pydantic", "sqlalchemy", "sqlite3"}
DATA_MODULES = {
    "src.common.database",
    "src.common.db_errors",
    "src.common.db_types",
    "src.common.model_registry",
    "src.common.unit_of_work",
}
HTTP_MODULES = {"src.common.dependencies", "src.common.error_handlers", "src.common.schemas"}
BUSINESS_MODULES = {"src.common.enums", "src.common.records", "src.common.ports"}
PUBLIC_MODULE_FILES = {"records", "schemas"}


def imports(tree, module, is_package):
    package = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = package[: len(package) - node.level + 1] if node.level else []
            base = ".".join([*prefix, *node.module.split(".")]) if node.module else ".".join(prefix)
            if feature(base) is None or len(base.split(".")) != 3:
                yield base
            for alias in node.names:
                yield f"{base}.{alias.name}"


def feature(module):
    parts = module.split(".")
    return parts[2] if len(parts) >= 3 and parts[:2] == ["src", "modules"] else None


def violations(root: Path) -> list[str]:
    errors = []
    graph: dict[str, set[str]] = {}
    for path in sorted((root / "src").rglob("*.py")):
        relative = path.relative_to(root)
        parts = relative.with_suffix("").parts
        module = ".".join(parts)
        is_package = path.name == "__init__.py"
        if is_package:
            module = module.removesuffix(".__init__")
        owner = feature(module)
        layer = parts[3] if owner and len(parts) > 3 else None
        if owner:
            graph.setdefault(owner, set())
        business = module in BUSINESS_MODULES or layer in {"services", "rules", "records"}
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for target in set(imports(tree, module, is_package)):
            package = target.split(".")[0]
            data_import = package in {"sqlalchemy", "sqlite3"} or target.startswith(
                tuple(DATA_MODULES)
            )
            if business and (
                package in FRAMEWORKS or target.startswith(tuple(DATA_MODULES | HTTP_MODULES))
            ):
                errors.append(f"{relative}: business layer imports {target}")
            if layer == "routers" and data_import:
                errors.append(f"{relative}: router imports data layer {target}")

            other = feature(target)
            if other is None:
                continue
            tail = target.split(".")[3:]
            target_layer = tail[0] if tail else None
            if owner and target_layer == "models":
                if layer != "repositories":
                    errors.append(f"{relative}: imports ORM model {target}")
                # SQL joins depend on the schema, outside the graph of business modules.
                continue
            if owner and other != owner:
                graph[owner].add(other)
                wires_repository = layer == "dependencies" and target_layer == "repositories"
                if target_layer not in PUBLIC_MODULE_FILES and not wires_repository:
                    errors.append(f"{relative}: imports private module {target}")
            if layer == "routers" and target_layer == "repositories":
                errors.append(f"{relative}: router imports data layer {target}")
            if layer == "repositories" and target_layer in {"services", "routers", "dependencies"}:
                errors.append(f"{relative}: repository imports upper layer {target}")
            if business and target_layer in {"schemas", "routers", "dependencies"}:
                errors.append(f"{relative}: business layer imports upper layer {target}")

    visited = set()
    active = []

    def visit(name):
        if name in active:
            errors.append(
                "Feature dependency cycle: " + " -> ".join(active[active.index(name) :] + [name])
            )
            return
        if name in visited:
            return
        active.append(name)
        for dependency in sorted(graph.get(name, ())):
            visit(dependency)
        active.pop()
        visited.add(name)

    for name in sorted(graph):
        visit(name)
    return sorted(set(errors))


if __name__ == "__main__":
    findings = violations(Path.cwd())
    print("\n".join(findings) if findings else "Architecture boundaries and feature graph passed.")
    raise SystemExit(bool(findings))
