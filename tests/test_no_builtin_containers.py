import ast
import unittest
from pathlib import Path


class NoBuiltinContainersTests(unittest.TestCase):
    def test_src_does_not_use_builtin_dict_set_or_hash(self):
        source_root = Path(__file__).resolve().parents[1] / "src"
        forbidden_names = {"dict", "set", "hash"}
        forbidden_nodes = (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)
        violations = []

        for source_path in sorted(source_root.rglob("*.py")):
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, forbidden_nodes):
                    violations.append(
                        f"{source_path.relative_to(source_root)}:"
                        f"{node.lineno}: {type(node).__name__}"
                    )
                elif isinstance(node, ast.Name) and node.id in forbidden_names:
                    violations.append(
                        f"{source_path.relative_to(source_root)}:"
                        f"{node.lineno}: name {node.id}"
                    )

        self.assertEqual(
            violations,
            [],
            "Found forbidden built-in container or hash usage:\n"
            + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
