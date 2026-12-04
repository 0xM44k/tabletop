"""Rebuild src/tabletop/attack.json from MITRE's published data.

    python tools/refresh_attack.py enterprise-attack-<version>.json

Download the file from https://github.com/mitre-attack/attack-stix-data. The
script keeps only the techniques the catalog refers to, and stops if one of them
is missing, revoked or deprecated in that release.
"""
import json
import os
import re
import sys

HERE = os.path.join(os.path.dirname(__file__), "..", "src", "tabletop")
NOTICE = "© {year} The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation."


def main(path):
    with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as fh:
        wanted = sorted({t for s in json.load(fh)["scenarios"] for i in s["injects"] for t in i.get("attack", [])})
    with open(path, encoding="utf-8") as fh:
        bundle = json.load(fh)["objects"]
    release = next(o for o in bundle if o["type"] == "x-mitre-collection")
    found = {}
    for obj in bundle:
        if obj["type"] != "attack-pattern":
            continue
        for ref in obj.get("external_references", []):
            if ref.get("source_name") == "mitre-attack" and ref["external_id"] in wanted:
                if obj.get("revoked") or obj.get("x_mitre_deprecated"):
                    sys.exit(f"{ref['external_id']} is revoked or deprecated in this release: update the catalog")
                found[ref["external_id"]] = obj["name"]
    missing = [t for t in wanted if t not in found]
    if missing:
        sys.exit("not in this release: " + ", ".join(missing))
    out = {"source": f"MITRE ATT&CK Enterprise v{release['x_mitre_version']}",
           "notice": NOTICE.format(year=re.match(r"\d{4}", release["modified"]).group(0)),
           "techniques": {t: found[t] for t in wanted}}
    with open(os.path.join(HERE, "attack.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"{len(found)} techniques from {out['source']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
