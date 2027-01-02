"""Prepare the standard kit image before the local model occupies host RAM."""
from pathlib import Path
from kit import spec,build
import sys
entry=Path(sys.argv[1]).resolve()
sub=spec.load(entry)
assert sub.name=='ple-lab'
build.require_local_daemon()
work=build.work_dir(sub.name,src=entry)
with build.locked(work):
    source=build.stage(entry,work/'source')
    assert spec.load(source.path)==sub
    prep=build.prepare(sub,source,work,rebuild=False)
    other=build.prepare(sub,source,work,rebuild=False)
    assert other.reused
print('Kit build cache verified')
