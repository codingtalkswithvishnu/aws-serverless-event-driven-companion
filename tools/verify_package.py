"""Verify source/schema parity and Lambda x86_64 Linux native packaging."""
from pathlib import Path
import json
import os
import platform
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
with zipfile.ZipFile(ROOT / "artifacts/careflow.zip") as archive:
    checked = []
    for source in sorted((ROOT / "careflow").rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            name = source.relative_to(ROOT).as_posix()
            assert archive.read(name) == source.read_bytes(), name
            checked.append(name)
    native = [name for name in archive.namelist() if name.endswith(".so")]
    assert native, "expected the locked schema dependency's native wheel"
    for name in native:
        data = archive.read(name)
        assert data[:4] == b"\x7fELF" and data[4:6] == bytes([2, 1]), name
        assert int.from_bytes(data[18:20], "little") == 62, name
    linux_import = False
    if platform.system() == "Linux" and platform.machine() in {"x86_64", "AMD64"}:
        with tempfile.TemporaryDirectory(prefix="careflow-package-check-") as folder:
            archive.extractall(folder)
            env = dict(os.environ, PYTHONPATH=folder)
            subprocess.run([sys.executable, "-S", "-c", "from careflow.event_contract import validator; import boto3; validator(); import careflow.authorization, careflow.lifecycle, careflow.operations; print('packaged runtime imports passed')"], cwd=folder, env=env, check=True)
        linux_import = True
print(json.dumps({"source_files_match": len(checked), "native_x86_64_elf": native, "isolated_linux_import_executed": linux_import}))
