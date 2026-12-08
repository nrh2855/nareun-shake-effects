import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLERS = (ROOT / "install.command", ROOT / "pkg/postinstall")


def function_source(source: str, name: str) -> str:
    start = source.index(f"{name}() {{")
    end = source.index("\n}", start) + 2
    return source[start:end]


class InstallerCleanupTests(unittest.TestCase):
    def test_cleanup_is_bounded_and_does_not_follow_symlinks(self):
        for installer in INSTALLERS:
            with self.subTest(installer=installer.name):
                source = installer.read_text()
                functions = "\n\n".join(
                    function_source(source, name)
                    for name in ("cleanup_product_copies", "cleanup_effect_target")
                )
                with tempfile.TemporaryDirectory(dir="/private/tmp") as temp:
                    root = Path(temp) / "Effects"
                    root.mkdir()
                    removed = (
                        "Wave copy",
                        "Wave copy 2",
                        "Wave copy 10",
                        "Stop Motion",
                    )
                    retained = (
                        "Wave copyX",
                        "Wave copyright",
                        "Wave copy 2 custom",
                        "Wave copy custom",
                    )
                    for name in removed + retained:
                        (root / name).mkdir()
                    link_target = root / "symlink target"
                    link_target.mkdir()
                    (root / "Wave copy 3").symlink_to(link_target, target_is_directory=True)

                    script = (
                        functions
                        + '\ncleanup_effect_target "$1" Wave\n'
                        + 'cleanup_product_copies "$1" "Character Pop"\n'
                    )
                    subprocess.run(
                        ["zsh", "-c", script, "installer-cleanup-test", str(root)],
                        check=True,
                    )

                    for name in removed:
                        self.assertFalse((root / name).exists(), name)
                    for name in retained:
                        self.assertTrue((root / name).is_dir(), name)
                    self.assertTrue((root / "Wave copy 3").is_symlink())
                    self.assertTrue(link_target.is_dir())

    def test_character_pop_copy_patterns(self):
        for installer in INSTALLERS:
            with self.subTest(installer=installer.name):
                source = installer.read_text()
                function = function_source(source, "cleanup_product_copies")
                with tempfile.TemporaryDirectory(dir="/private/tmp") as temp:
                    root = Path(temp) / "Titles"
                    root.mkdir()
                    for name in (
                        "Character Pop copy",
                        "Character Pop copy 2",
                        "Character Pop copy 10",
                        "Character Pop copyX",
                        "Character Pop copyright",
                        "Character Pop copy 2 custom",
                    ):
                        (root / name).mkdir()
                    subprocess.run(
                        [
                            "zsh",
                            "-c",
                            function + '\ncleanup_product_copies "$1" "Character Pop"',
                            "installer-cleanup-test",
                            str(root),
                        ],
                        check=True,
                    )
                    for name in (
                        "Character Pop copy",
                        "Character Pop copy 2",
                        "Character Pop copy 10",
                    ):
                        self.assertFalse((root / name).exists(), name)
                    for name in (
                        "Character Pop copyX",
                        "Character Pop copyright",
                        "Character Pop copy 2 custom",
                    ):
                        self.assertTrue((root / name).is_dir(), name)

    def test_package_preflights_sources_before_mutating_targets(self):
        source = (ROOT / "pkg/postinstall").read_text()
        mkdir = source.index('/bin/mkdir -p "${effect_target_dir:h}"')
        cleanup = source.index("cleanup_effect_target \"$effect_target_dir\"")
        self.assertLess(source.index('for relative_path in "${expected_effects[@]}"; do'), mkdir)
        self.assertLess(source.index('for relative_path in "${expected_titles[@]}"; do'), mkdir)
        self.assertLess(mkdir, cleanup)


if __name__ == "__main__":
    unittest.main()
