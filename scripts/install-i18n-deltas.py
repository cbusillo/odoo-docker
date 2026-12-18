import re
import shutil
import sys
from pathlib import Path

import polib

PLACEHOLDER = re.compile(
    r"%(?:%|(?:\([\w. ]+\)|\d+\$)?[#0 +'-]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[diouxXeEfFgGcrsa])"
    r"|\{(?:[\w.]+)?(?:![rsa])?(?::[^{}]+)?\}"
)
MARKUP = re.compile(r"<(?:/?[a-zA-Z]|!)[^<>]*(?:>|$)|&(?:#\w+|[a-zA-Z][\w]+);")


def validate_catalog(catalog: Path) -> None:
    entries = polib.pofile(str(catalog), check_for_duplicates=True)
    for entry in entries:
        if entry.obsolete or not entry.msgstr or entry.msgid == entry.msgstr:
            raise ValueError(f"{catalog}:{entry.linenum}: expected a translated delta")
        for pattern, name in ((PLACEHOLDER, "placeholders"), (MARKUP, "markup")):
            if pattern.findall(entry.msgid) != pattern.findall(entry.msgstr):
                raise ValueError(f"{catalog}:{entry.linenum}: changed {name} in {entry.msgid!r}")


def install_catalog(catalog: Path, roots: list[Path]) -> None:
    modules = [root / catalog.parent.name for root in roots if (root / catalog.parent.name / "__manifest__.py").is_file()]
    if len(modules) != 1:
        raise ValueError(f"{catalog}: expected exactly one owning module, found {modules}")
    destination = modules[0] / "i18n_extra" / catalog.name
    if destination.exists():
        raise ValueError(f"{catalog}: upstream already provides {destination}")
    destination.parent.mkdir(exist_ok=True)
    shutil.copyfile(catalog, destination)


def main() -> None:
    source = Path(sys.argv[1])
    roots = [Path(root) for root in sys.argv[2:]]
    for catalog in sorted(source.glob("*/*.po")):
        validate_catalog(catalog)
        if roots:
            install_catalog(catalog, roots)


if __name__ == "__main__":
    main()
