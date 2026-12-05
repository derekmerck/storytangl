"""Regenerate the demo-world inventory in worlds/README.md."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parents[1]
BEGIN = "<!-- BEGIN GENERATED WORLD CATALOG -->"
END = "<!-- END GENERATED WORLD CATALOG -->"
CATEGORIES = ("Start Here", "Small Pieces", "Game Recipes", "Advanced")


def mapping(value: object, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a mapping")
    return value


def cell(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text")
    return " ".join(value.split()).replace("|", r"\|")


def inventory(root: Path) -> str:
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "worlds"], cwd=root)
    files = set(tracked.decode().rstrip("\0").split("\0"))
    manifests = sorted(
        Path(name) for name in files
        if len(Path(name).parts) == 3 and Path(name).name == "world.yaml"
    )
    if not manifests:
        raise ValueError("no tracked worlds/*/world.yaml manifests found")
    groups = {category: [] for category in CATEGORIES}
    labels: set[str] = set()
    for path in manifests:
        try:
            manifest = mapping(yaml.safe_load((root / path).read_text(encoding="utf-8")), "manifest")
            label = manifest.get("label", path.parent.name)
            cell(label, "label")
            if label in labels:
                raise ValueError(f"duplicate world label {label!r}")
            if label != path.parent.name:
                raise ValueError("label must match the bundle directory")
            labels.add(label)
            meta = mapping(manifest.get("metadata"), "metadata")
            catalog = mapping(meta.get("catalog"), "metadata.catalog")
            category = catalog.get("category")
            if category not in CATEGORIES:
                raise ValueError(f"metadata.catalog.category must be one of {', '.join(CATEGORIES)}")
            title = cell(catalog.get("title", meta.get("title")), "title")
            intent = cell(catalog.get("intent", meta.get("description")), "intent")
            readme = path.parent / "README.md"
            target = readme if readme.as_posix() in files else path.parent
            if not (root / target).exists() or not (root / target).resolve().is_relative_to(root):
                raise ValueError(f"broken local catalog link {target}")
            link = quote(target.relative_to("worlds").as_posix())
            if target == path.parent:
                link += "/"
            highlights = []
            if "highlight" in catalog:
                highlights.append(cell(catalog["highlight"], "metadata.catalog.highlight"))
            if "image" in catalog:
                image_name = catalog["image"]
                if not isinstance(image_name, str) or not image_name.strip():
                    raise ValueError("metadata.catalog.image must be a bundle-relative path")
                asset = Path(image_name)
                image = path.parent / asset
                if (
                    asset.is_absolute() or ".." in asset.parts
                    or image.as_posix() not in files or not (root / image).is_file()
                    or not (root / image).resolve().is_relative_to((root / path.parent).resolve())
                ):
                    raise ValueError(f"catalog image must be a tracked file in the bundle: {image}")
                highlights.append(f"![{title}]({quote(image.relative_to('worlds').as_posix())})")
            if not highlights:
                raise ValueError("metadata.catalog requires a highlight or representative image")
            proof = cell(meta.get("proof_class", "—"), "metadata.proof_class")
            groups[category].append(
                f"| [{title}]({link}) (`{label}`) | {intent} | {' '.join(highlights)} | {proof} |"
            )
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise ValueError(f"{path}: {exc}") from exc

    lines = [BEGIN, ""]
    for category, rows in groups.items():
        if rows:
            lines.extend([
                f"### {category}", "",
                "| World | Intent | Highlight | Proof class |",
                "| --- | --- | --- | --- |",
                *rows, "",
            ])
    return "\n".join([*lines, END])


def update(root: Path, *, check: bool) -> None:
    readme = root / "worlds/README.md"
    with readme.open(encoding="utf-8", newline="") as stream:
        original = stream.read()
    if (
        original.count(BEGIN) != 1
        or original.count(END) != 1
        or original.index(BEGIN) > original.index(END)
    ):
        raise ValueError("worlds/README.md must contain one ordered pair of catalog markers")
    start, end = original.index(BEGIN), original.index(END) + len(END)
    replacement = original[:start] + inventory(root) + original[end:]
    if original != replacement:
        if check:
            raise ValueError("worlds/README.md catalog is stale. Run python scripts/world_catalog.py.")
        with readme.open("w", encoding="utf-8", newline="") as stream:
            stream.write(replacement)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="validate without writing")
    args = parser.parse_args()
    try:
        update(ROOT, check=args.check)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
