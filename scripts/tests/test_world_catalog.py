"""World catalog generation and validation without loading demo worlds."""
from pathlib import Path
import subprocess

import pytest

from world_catalog import BEGIN, END, inventory, update


def track(root: Path, *paths: Path) -> None:
    subprocess.run(["git", "add", "--", *paths], cwd=root, check=True)


def manifest(root: Path, name: str, *, label: str | None = None) -> Path:
    path = root / "worlds" / name / "world.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"label: {label or name}\n"
        "metadata:\n"
        "  title: Example\n"
        "  description: What it teaches\n"
        "  catalog:\n"
        "    category: Small Pieces\n"
        "    highlight: One compact witness\n"
    )
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "worlds").mkdir()
    (tmp_path / "worlds/README.md").write_text(f"Editorial intro\n{BEGIN}\n{END}\nLoading instructions\n")
    return tmp_path


def test_check_and_generate_preserve_editorial_copy(repo: Path) -> None:
    z = manifest(repo, "z")
    a = manifest(repo, "a")
    manifest(repo, "local_only")
    track(repo, z, a)
    readme = repo / "worlds/README.md"
    original = readme.read_text()
    with pytest.raises(ValueError, match="catalog is stale"):
        update(repo, check=True)
    assert readme.read_text() == original
    update(repo, check=False)
    update(repo, check=True)
    result = readme.read_text()
    assert result.startswith("Editorial intro\n") and result.endswith("Loading instructions\n")
    assert result.count("(`a`)") == result.count("(`z`)") == 1
    assert result.index("(`a`)") < result.index("(`z`)")
    assert "local_only" not in result
    row = next(line for line in result.splitlines() if "(`a`)" in line)
    readme.write_text(result.replace(row, f"{row}\n{row}"))
    with pytest.raises(ValueError, match="catalog is stale"):
        update(repo, check=True)
    update(repo, check=False)
    track(repo, manifest(repo, "new_world"))
    with pytest.raises(ValueError, match="catalog is stale"):
        update(repo, check=True)


def test_duplicate_world_labels(repo: Path) -> None:
    track(repo, manifest(repo, "a"), manifest(repo, "b", label="a"))
    with pytest.raises(ValueError, match="duplicate world label"):
        inventory(repo)


def test_missing_required_metadata(repo: Path) -> None:
    path = manifest(repo, "a")
    path.write_text(path.read_text().split("    highlight:")[0])
    track(repo, path)
    with pytest.raises(ValueError, match=r"worlds/a/world.yaml: .*highlight"):
        inventory(repo)


def test_catalog_links_and_optional_image(repo: Path) -> None:
    path = manifest(repo, "a")
    readme = path.with_name("README.md")
    image = path.with_name("cover art.png")
    readme.touch()
    image.write_text("version https://git-lfs.github.com/spec/v1\n")
    path.write_text(path.read_text().replace("    highlight: One compact witness", "    image: cover art.png"))
    track(repo, path, readme)
    with pytest.raises(ValueError, match="catalog image must be a tracked file"):
        inventory(repo)
    track(repo, image)
    result = inventory(repo)
    assert "[Example](a/README.md)" in result
    assert "![Example](a/cover%20art.png)" in result
    readme.unlink()
    with pytest.raises(ValueError, match="broken local catalog link"):
        inventory(repo)
