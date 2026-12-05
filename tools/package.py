"""Package runtime dependencies and application code; no credentials needed."""
from pathlib import Path
import hashlib, shutil, subprocess, sys, zipfile
root=Path(__file__).resolve().parents[1]
dest=root/"artifacts"; dest.mkdir(exist_ok=True)
stage=dest/"package"
if stage.exists(): shutil.rmtree(stage)
stage.mkdir()
subprocess.run(["uv","export","--frozen","--no-dev","--no-emit-project","--output-file",str(dest/"requirements.txt")],cwd=root,check=True)
subprocess.run(["uv","pip","install","--python",sys.executable,"--target",str(stage),"--python-platform","x86_64-manylinux2014","--only-binary",":all:","--requirements",str(dest/"requirements.txt")],check=True)
shutil.copytree(root/"careflow",stage/"careflow",ignore=shutil.ignore_patterns("__pycache__"))
out=dest/"careflow.zip"
with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as archive:
    for p in sorted(stage.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc":
            info=zipfile.ZipInfo(p.relative_to(stage).as_posix(),date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,p.read_bytes())
sha=hashlib.sha256(out.read_bytes()).hexdigest()
(dest/"code-sha256.txt").write_text(sha+"\n")
print("CodeKey: careflow/"+sha+".zip")
