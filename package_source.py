from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

def package():
    root=Path(__file__).resolve().parent
    dest=root/'dist'/'source.zip'
    with ZipFile(dest,'w',ZIP_DEFLATED) as z:
        for p in sorted(root.rglob('*')):
            name=p.relative_to(root)
            if p.is_file() and p!=dest and not any(x in ('.git','.openai','__pycache__','node_modules') for x in name.parts):
                z.write(p,name.as_posix())
if __name__=='__main__':package()
