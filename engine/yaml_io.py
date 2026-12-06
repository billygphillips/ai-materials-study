"""Reading YAML safely: plain data only, and a repeated key is an error.

Shared by the config and materials loaders. Each caller wraps OSError and yaml.YAMLError
in its own error type, so messages name the right kind of file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects a repeated key (plain safe_load silently keeps the last)."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            try:
                is_duplicate = key in seen
            except TypeError:  # unhashable key, e.g. a list used as a key
                raise yaml.constructor.ConstructorError(
                    None, None, "mapping keys must be plain scalars", key_node.start_mark
                ) from None
            if is_duplicate:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key '{key}'", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def parse_yaml(text: str) -> Any:
    """Parse YAML text into plain data. Raises yaml.YAMLError."""
    return yaml.load(text, Loader=UniqueKeyLoader)  # a SafeLoader subclass: plain data only


def load_yaml(path: str | Path) -> Any:
    """Parse a YAML file into plain data. Raises OSError or yaml.YAMLError."""
    return parse_yaml(Path(path).read_text(encoding="utf-8"))
