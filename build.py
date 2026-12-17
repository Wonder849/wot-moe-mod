# -*- coding: utf-8 -*-
"""Збірка .wotmod. Запускати Python 2.7: гра виконує лише його байткод."""
import os
import py_compile
import re
import sys
import zipfile

if sys.version_info[:2] != (2, 7):
    sys.exit('Python 2.7 required')
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, 'src')
with open(os.path.join(src, 'meta.xml')) as fh:
    version = re.search('<version>(.+?)</version>', fh.read()).group(1)
out = os.path.join(here, 'ua.moe_battle_%s.wotmod' % version)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:    # гра не читає стиснені пакети
    z.write(os.path.join(src, 'meta.xml'), 'meta.xml')
    for root, dirs, files in os.walk(os.path.join(src, 'res')):
        dirs.sort()
        rel = os.path.relpath(root, src).replace(os.sep, '/')
        z.writestr(zipfile.ZipInfo(rel + '/'), '')
        for name in sorted(files):
            if name.endswith('.py'):
                path = os.path.join(root, name)
                py_compile.compile(path, path + 'c', rel + '/' + name, doraise=True)
                z.write(path + 'c', rel + '/' + name + 'c')
                os.remove(path + 'c')
print(out)
