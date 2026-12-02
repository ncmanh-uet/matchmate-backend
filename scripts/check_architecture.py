"""Check business layers, private imports and cycles between feature modules."""

import ast
from pathlib import Path

FRAMEWORKS = {"fastapi", "starlette", "pydantic", "sqlalchemy", "sqlite3"}
MODULE_PREFIXES = (("app", "features"), ("src", "modules"))
PUBLIC_MODULE_FILES = {"contracts", "schemas", "records"}
INFRASTRUCTURE = (
    "app.db",
    "app.api",
    "src.common.database",
    "src.common.db_errors",
    "src.common.db_types",
    "src.common.model_registry",
    "src.common.unit_of_work",
    "src.common.dependencies",
    "src.common.error_handlers",
    "src.common.schemas",
)


def imports(tree, module, is_package):
    package = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = package[: len(package) - node.level + 1] if node.level else []
            base = ".".join([*prefix, *node.module.split(".")]) if node.module else ".".join(prefix)
            if not (feature(base) is not None and len(base.split(".")) == 3):
                yield base
            for alias in node.names:
                yield f"{base}.{alias.name}"


def feature(module):
    parts = module.split(".")
    return parts[2] if len(parts) >= 3 and tuple(parts[:2]) in MODULE_PREFIXES else None


def violations(root: Path) -> list[str]:
    errors = []
    graph: dict[str, set[str]] = {}
    paths = sorted([*(root / "app").rglob("*.py"), *(root / "src").rglob("*.py")])
    for path in paths:
        parts = path.relative_to(root).with_suffix("").parts
        module = ".".join(parts)
        is_package = path.name == "__init__.py"
        if is_package:
            module = module.removesuffix(".__init__")
        owner = feature(module)
        layered = parts[:2] == ("src", "modules")
        layer = parts[3] if layered and len(parts) > 3 else None
        if owner:
            graph.setdefault(owner, set())
        business = (
            module.startswith("app.domain.")
            or module in {"src.common.enums", "src.common.records", "src.common.ports"}
            or path.name.endswith(("service.py", "contracts.py", "strategy.py"))
            or (owner is not None and any(p in ("domain", "application") for p in path.parts))
            or layer in {"services", "rules", "records"}
        )
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for target in set(imports(tree, module, is_package)):
            if business and (
                target.split(".")[0] in FRAMEWORKS or target.startswith(INFRASTRUCTURE)
            ):
                errors.append(f"{path.relative_to(root)}: business layer imports {target}")
            other = feature(target)
            if other is None:
                continue
            tail = target.split(".")[3:]
            if owner and tail and tail[0] == "models":
                data_layer = layer == "repositories" or (
                    not layered and path.stem.endswith(("repository", "reader", "writer"))
                )
                if not data_layer:
                    errors.append(f"{path.relative_to(root)}: imports ORM model {target}")
                # Table ownership does not create a dependency on another module's services.
                continue
            if owner and other != owner:
                graph[owner].add(other)
                wires_repository = (
                    layer == "dependencies"
                    and tail
                    and tail[0] in {"repositories", "venue_reader", "matching_request_writer"}
                )
                if not tail or (tail[0] not in PUBLIC_MODULE_FILES and not wires_repository):
                    errors.append(
                        f"{path.relative_to(root)}: imports private adapter/module {target}"
                    )
            if owner == other and tail and layered:
                if layer == "routers" and tail[0] in {"repositories", "models"}:
                    errors.append(f"{path.relative_to(root)}: router imports data layer {target}")
                if layer == "repositories" and tail[0] in {"services", "routers", "dependencies"}:
                    errors.append(
                        f"{path.relative_to(root)}: repository imports upper layer {target}"
                    )
            if (
                business
                and tail
                and (
                    tail[0] in {"infrastructure", "schemas", "router", "routers", "dependencies"}
                    or tail[0].endswith(
                        ("repository", "router", "dependencies", "schemas", "reader", "writer")
                    )
                )
            ):
                errors.append(
                    f"{path.relative_to(root)}: business layer imports implementation {target}"
                )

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
