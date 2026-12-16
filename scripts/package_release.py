"""Build a clean, checksummed Windows-ready archive from the verified workspace."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ('backend', 'docs', 'evidence', 'examples', 'frontend', 'mac_sim', 'scripts', 'tests')
ROOT_FILES = ('.gitignore', 'AUDIT_REPORT.md', 'PROGRESS.md', 'README.md', 'pyproject.toml',
              'requirements.txt', 'requirements-dev.txt', 'requirements-browser.txt',
              'run_lab.cmd', 'setup_lab.cmd', 'verify_lab.cmd')
EXCLUDED = {'node_modules', '.test-build', '.venv', '__pycache__', '.git', 'output', 'data', 'backups'}
EXCLUDED_SUFFIXES = ('.pyc', '.pyo', '.db', '.db-wal', '.db-shm', '.db-journal',
                     '.sqlite', '.sqlite-wal', '.sqlite-shm', '.sqlite-journal',
                     '.sqlite3', '.sqlite3-wal', '.sqlite3-shm', '.sqlite3-journal')


def files():
    selected = [ROOT / name for name in ROOT_FILES]
    for folder in DIRECTORIES:
        selected.extend(path for path in (ROOT / folder).rglob('*') if path.is_file()
                        and not EXCLUDED.intersection(path.relative_to(ROOT).parts)
                        and not path.name.lower().endswith(EXCLUDED_SUFFIXES))
    return sorted(selected, key=lambda path: path.relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    renderer = ROOT / 'frontend/dist/assets/renderer-config.js'
    if not renderer.is_file() or 'threeAvailable = true' not in renderer.read_text(encoding='utf-8'):
        raise SystemExit('Build the frontend with its pinned Three.js dependency before packaging.')
    archive = args.output.resolve()
    archive.parent.mkdir(parents=True, exist_ok=True)
    if any((ROOT / name) in archive.parents for name in DIRECTORIES):
        raise SystemExit('Write the ZIP outside the packaged project directories.')
    manifest = {}
    with ZipFile(archive, 'w', ZIP_DEFLATED, compresslevel=7) as package:
        for path in files():
            contents = path.read_bytes()
            name = path.relative_to(ROOT).as_posix()
            manifest[name] = hashlib.sha256(contents).hexdigest()
            package.writestr(name, contents)
        checksums = ''.join(f'{digest}  {name}\n' for name, digest in manifest.items())
        package.writestr('RELEASE_SHA256.txt', checksums)
    with ZipFile(archive) as package:
        assert package.testzip() is None
        for name, digest in manifest.items():
            assert hashlib.sha256(package.read(name)).hexdigest() == digest, name
    (ROOT / 'RELEASE_SHA256.txt').write_text(checksums, encoding='utf-8', newline='\n')
    archive.with_suffix('.zip.sha256').write_text(
        f'{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n', encoding='utf-8')
    print(f'{archive} · {len(manifest)} verified files plus manifest · {archive.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
