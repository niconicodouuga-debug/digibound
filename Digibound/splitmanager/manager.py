"""Split APK analysis and packaging (.apks bundles)."""
import json
import os
import re
import zipfile
from dataclasses import dataclass, field

from utils import Cancelled, noprogress

BUNDLE_EXTENSIONS = (".apks", ".xapk", ".apkm")
DENSITIES = {"ldpi", "mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi", "tvdpi", "nodpi", "anydpi"}
ABIS = {"arm64_v8a", "armeabi_v7a", "armeabi", "x86", "x86_64", "mips", "mips64"}
LANGUAGE = re.compile(r"^[a-z]{2,3}(_r?[A-Za-z]{2,4})?$")


@dataclass
class Split:
    path: str
    name: str
    kind: str  # base, abi, density, language, feature


@dataclass
class SplitSet:
    base: str
    splits: list = field(default_factory=list)

    @property
    def is_split(self):
        return bool(self.splits)

    @property
    def all_paths(self):
        return [self.base] + [s.path for s in self.splits]

    def summary(self):
        kinds = {}
        for split in self.splits:
            kinds[split.kind] = kinds.get(split.kind, 0) + 1
        if not kinds:
            return "Single APK"
        return "Split APK: base + " + ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))


def _split_name(path):
    name = os.path.basename(path)[:-4] if path.lower().endswith(".apk") else os.path.basename(path)
    return re.sub(r"^(split_|config\.)", "", name.replace("split_config.", "config."))


def classify_name(name):
    token = re.sub(r"^config\.", "", name)
    if token in ABIS:
        return "abi"
    if token in DENSITIES:
        return "density"
    if name.startswith("config.") and LANGUAGE.match(token):
        return "language"
    return "feature"


def classify(paths):
    """Group APK paths into a base and its splits. The base is the file named base.apk or the first one."""
    paths = list(paths)
    if not paths:
        raise ValueError("No APK files were given.")
    base = next((p for p in paths if os.path.basename(p).lower() == "base.apk"), paths[0])
    splits = []
    for path in paths:
        if path == base:
            continue
        raw = os.path.basename(path)[:-4]
        raw = raw.replace("split_config.", "config.").replace("split_", "")
        splits.append(Split(path=path, name=raw, kind=classify_name(raw)))
    return SplitSet(base=base, splits=splits)


def universal_possible(split_set):
    """Honest answer to 'can this become one standalone APK?'.

    A single APK is already universal. Merging splits needs a resource table merger (arsc) and manifest
    rebuild that cannot be done reliably on a phone, so Digibound refuses instead of producing a broken file.
    """
    if not split_set.is_split:
        return True, "The package is already a single standalone APK."
    return False, ("This application uses split APKs. Merging them into one APK requires rebuilding the "
                   "resource table and manifest, which cannot be done safely on the device. Export the "
                   "Original Split Package instead; it installs with the Digibound installer or any split installer.")


def bundle_apks(split_set, destination, meta=None, progress=noprogress, cancel=None):
    """Write base + splits into one .apks archive (a zip of APK files plus a metadata file)."""
    total = sum(os.path.getsize(p) for p in split_set.all_paths) or 1
    done = 0
    try:
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_STORED, allowZip64=True) as archive:
            for path in split_set.all_paths:
                name = "base.apk" if path == split_set.base else os.path.basename(path)
                with open(path, "rb") as src, archive.open(name, "w", force_zip64=True) as out:
                    while True:
                        if cancel:
                            cancel.check()
                        block = src.read(1024 * 1024)
                        if not block:
                            break
                        out.write(block)
                        done += len(block)
                        progress(done / total, f"Packing {name}...")
            archive.writestr("digibound.json", json.dumps(meta or {}, indent=2))
    except Cancelled:
        if os.path.exists(destination):
            os.remove(destination)
        raise
    return destination


def extract_bundle(bundle_path, dest_dir, progress=noprogress, cancel=None):
    """Extract every .apk inside a bundle (.apks, .xapk, .apkm). Returns the extracted paths."""
    os.makedirs(dest_dir, exist_ok=True)
    out = []
    with zipfile.ZipFile(bundle_path) as archive:
        members = [m for m in archive.infolist() if m.filename.lower().endswith(".apk")]
        if not members:
            raise ValueError("The bundle does not contain any APK file.")
        for index, member in enumerate(members):
            if cancel:
                cancel.check()
            target = os.path.join(dest_dir, os.path.basename(member.filename))
            with archive.open(member) as src, open(target, "wb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
            out.append(target)
            progress((index + 1) / len(members), f"Extracting {os.path.basename(target)}...")
    return out
