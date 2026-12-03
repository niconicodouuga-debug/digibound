"""Rebuild an APK with a replaced manifest, keeping uncompressed entries aligned like zipalign."""
import struct
import zipfile

from utils import noprogress

SIGNATURE_SUFFIXES = (".SF", ".RSA", ".DSA", ".EC", ".MF")


def _aligned_info(zout, info):
    zinfo = zipfile.ZipInfo(info.filename, info.date_time)
    zinfo.compress_type = zipfile.ZIP_STORED
    zinfo.external_attr = info.external_attr
    zinfo.file_size = info.file_size
    align = 4096 if info.filename.endswith(".so") else 4
    data_offset = zout.fp.tell() + 30 + len(info.filename.encode("utf-8"))
    pad = (-data_offset) % align
    if pad:
        if pad < 4:
            pad += align
        zinfo.extra = struct.pack("<HH", 0xD935, pad - 4) + b"\x00" * (pad - 4)
    return zinfo


def repack_with_manifest(src, dst, manifest_bytes, progress=noprogress, cancel=None):
    """Copy src to dst without old signatures, replacing AndroidManifest.xml."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(
            dst, "w", zipfile.ZIP_DEFLATED, allowZip64=True, compresslevel=1) as zout:
        entries = [i for i in zin.infolist() if not i.is_dir()]
        for index, info in enumerate(entries):
            if cancel:
                cancel.check()
            name = info.filename
            if name.startswith("META-INF/") and name.upper().endswith(SIGNATURE_SUFFIXES):
                continue
            if name == "AndroidManifest.xml":
                zinfo = zipfile.ZipInfo(name, info.date_time)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zinfo, manifest_bytes)
                continue
            if info.compress_type == zipfile.ZIP_STORED:
                zinfo = _aligned_info(zout, info)
            else:
                zinfo = zipfile.ZipInfo(name, info.date_time)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                zinfo.external_attr = info.external_attr
                zinfo.file_size = info.file_size
            with zin.open(info) as reader, zout.open(zinfo, "w", force_zip64=info.file_size > 0x7FFFFFFF) as writer:
                while True:
                    block = reader.read(1024 * 1024)
                    if not block:
                        break
                    writer.write(block)
            if index % 50 == 0:
                progress(index / max(len(entries), 1), "Rebuilding package contents...")
