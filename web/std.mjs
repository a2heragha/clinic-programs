/* Python's own library, already compiled: a phone opens the program in a third of the time.
   node web/std.mjs PYODIDE-FOLDER OUT.zip      (the same input gives the same file) */
import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const [, , dir, out] = process.argv, d = path.resolve(dir);
const { loadPyodide } = await import(pathToFileURL(path.join(d, 'pyodide.mjs')).href);
const py = await loadPyodide({ indexURL: d + path.sep });
py.FS.writeFile('/in.zip', fs.readFileSync(path.join(d, 'python_stdlib.zip')));
console.log(py.runPython(`
import zipfile, importlib._bootstrap_external as be
z, o, n = zipfile.ZipFile('/in.zip'), zipfile.ZipFile('/out.zip', 'w', zipfile.ZIP_DEFLATED), 0
name = '/lib/python%d%d.zip/' % __import__('sys').version_info[:2]
for i in sorted(z.infolist(), key=lambda i: i.filename):
    if i.is_dir():
        continue
    d, f = z.read(i), i.filename
    if f.endswith('.py'):
        try:
            d, f = bytes(be._code_to_timestamp_pyc(compile(d, name + f, 'exec', dont_inherit=True), 0, 0)), f + 'c'
            n += 1
        except SyntaxError:
            continue
    o.writestr(zipfile.ZipInfo(f), d, zipfile.ZIP_DEFLATED, 9)
o.close()
n`), 'modules');
fs.writeFileSync(out, py.FS.readFile('/out.zip'));
