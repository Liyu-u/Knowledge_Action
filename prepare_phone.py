from pathlib import Path
import zipfile,shutil
out=Path('mobile/build/phone')
if out.exists():shutil.rmtree(out)
out.mkdir(parents=True)
for whl in Path('mobile/wheels').glob('*.whl'):
    with zipfile.ZipFile(whl) as z:z.extractall(out)
for root in ('modules','integration','contracts','demo','phone_src'):
    for f in Path(root).rglob('*'):
        if f.suffix not in ('.py','.json','.md') or not f.is_file():continue
        dst=out/(f.relative_to(root) if root=='phone_src' else f)
        dst.parent.mkdir(parents=True,exist_ok=True)
        data=f.read_text(encoding='utf-8-sig')
        if f.suffix=='.py' and root=='modules':
            data=data.replace('from pydantic import ', 'from phone_models import ').replace('from pydantic_settings import BaseSettings','from phone_models import BaseSettings')
            data=data.replace('    model_config = ', '    model_config: __import__("typing").ClassVar = ')
            data=data.replace('(cls, v, info):','(cls, v, values):').replace('EntityDescriptors.model_fields','EntityDescriptors.__fields__')
        dst.write_text(data,encoding='utf8')
for pkg in ['contracts','demo']:
    (out/pkg/'__init__.py').touch()


