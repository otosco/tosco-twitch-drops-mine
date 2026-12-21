"""Gera packaging/version_info.txt (metadados do .exe: nome, descrição, versão). Uso: python packaging/make_version.py"""
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
ver = re.search(r'__version__ = "([\d.]+)"', (root / "tosco_drops" / "__init__.py").read_text("utf8")).group(1)
a, b, c = (int(x) for x in ver.split("."))
txt = f'''VSVersionInfo(
  ffi=FixedFileInfo(filevers=({a}, {b}, {c}, 0), prodvers=({a}, {b}, {c}, 0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'Tosco'),
      StringStruct('FileDescription', 'Tosco Twitch Drops Mine - minerador de drops da Twitch'),
      StringStruct('FileVersion', '{ver}'),
      StringStruct('InternalName', 'ToscoTwitchDropsMine'),
      StringStruct('LegalCopyright', 'MIT License - Tosco'),
      StringStruct('OriginalFilename', 'ToscoTwitchDropsMine.exe'),
      StringStruct('ProductName', 'Tosco Twitch Drops Mine'),
      StringStruct('ProductVersion', '{ver}')])]),
    VarFileInfo([VarStruct('Translation', [1046, 1200])])
  ]
)
'''
(root / "packaging" / "version_info.txt").write_text(txt, "utf8")
print("version", ver)
