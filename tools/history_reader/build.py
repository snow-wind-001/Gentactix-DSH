"""Build a standalone, read-only HTML reader from the local sealed history catalog."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]
APP_ID = "gentactix-history-reader"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_link(url):
    if not isinstance(url, str) or not re.match(r"^https?://", url, re.I):
        return ""
    parsed = urlsplit(url)
    if not parsed.hostname or parsed.username or parsed.password:
        return ""
    return url


def load_editions(data):
    frozen = data / "history_replay/frozen"
    registry = read_json(frozen / "index.json")["profiles"]
    catalog = read_json(data / "historical_initial/index.json")["profiles"]
    if not catalog:
        raise ValueError("The archive catalog is empty")
    editions = []
    for row in catalog:
        versions = registry[row["id"]]
        version = max(versions, key=lambda label: tuple(map(int, label.split("."))))
        checksum = versions[version]["pack_hash"]
        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError(f"Invalid archive digest for {row['id']}")
        pack = read_json(frozen / (checksum + ".json"))
        claimed = pack.pop("dataset_hash")
        serialized = json.dumps(pack, ensure_ascii=False, sort_keys=True).encode()
        if (claimed != checksum or hashlib.sha256(serialized).hexdigest() != checksum
                or pack["battle"] != row["battle"] or not pack["events"]):
            raise ValueError(f"Inconsistent archive for {row['id']} {version}")

        entries = []
        for entry in pack["events"]:
            locators = entry.get("source_locator") or {}
            sources = [
                {
                    "title": source["title"],
                    "publisher": source.get("publisher", ""),
                    "url": source_link(source.get("url")),
                    "locator": locators.get(source["id"], ""),
                    "caveat": source.get("caveat", ""),
                }
                for source in entry["sources"]
            ]
            entries.append({
                "date": entry["date_label"],
                "precision": entry["precision"],
                "text": entry["event"],
                "sources": sources,
            })
        editions.append({
            "id": row["id"], "title": row["battle"], "version": version,
            "digest": checksum, "entries": entries,
        })
    return editions


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content.encode("utf-8"))
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def install_launcher(output, xdg_data):
    desktop = xdg_data / "applications" / (APP_ID + ".desktop")
    encoded = output.resolve().as_uri().replace("%", "%%")
    atomic_write(desktop, (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GenTactix 史料阅读\n"
        "Comment=离线查阅固定史料和文献出处\n"
        f'Exec=xdg-open "{encoded}"\n'
        "Icon=accessories-text-editor\n"
        "Terminal=false\n"
        "Categories=Education;History;\n"
    ))
    return desktop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--install-menu", action="store_true")
    args = parser.parse_args()
    if not args.output and not args.install_menu:
        parser.error("use --output or --install-menu")
    xdg_data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    output = args.output or xdg_data / APP_ID / "index.html"
    editions = load_editions(args.data)
    payload = json.dumps(editions, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = Path(__file__).with_name("reader.html").read_text(encoding="utf-8")
    atomic_write(output, template.replace("<!-- ARCHIVE_DATA -->", payload, 1))
    print(f"{len(editions)} archives, {sum(len(edition['entries']) for edition in editions)} entries: {output}")
    if args.install_menu:
        print(install_launcher(output, xdg_data))


if __name__ == "__main__":
    main()
