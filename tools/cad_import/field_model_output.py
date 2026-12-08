"""Stage a complete field model before replacing a previous conversion."""
from contextlib import contextmanager
from pathlib import Path
import shutil


@contextmanager
def staged_model(out):
    """Serialize writes to one destination and keep the old model until publishing."""
    out = Path(out).absolute()
    if out.is_symlink():
        raise ValueError(f'输出目录不能是符号链接：{out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    work = out.with_name(f'.{out.name}.conversion')
    try:
        work.mkdir()
    except FileExistsError as error:
        raise FileExistsError(f'输出目录已有转换任务或待恢复的备份：{work}') from error

    staged = work / 'staged'
    previous = work / 'previous'
    published = False
    try:
        if out.exists():
            shutil.copytree(out, staged)
        else:
            staged.mkdir()
        yield staged
        try:
            if out.exists():
                out.rename(previous)
            staged.rename(out)
        except BaseException:
            if previous.exists() and not out.exists():
                previous.rename(out)
            raise
        published = True
    finally:
        if published or not previous.exists():
            shutil.rmtree(work)
