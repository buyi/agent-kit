"""Install the real upstream tools into an isolated user runtime, never shell profiles."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import urllib.request

REVISION = 'dbec31dbe6de9bc7d2b6dd78c35bb67b9236ebda'
REPOSITORY = 'https://github.com/rojo-rbx/rbx-dom.git'


def run(command, **kwargs):
    subprocess.run(command, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', default=str(Path.home() / '.local/share/roblox-dom-tools'))
    parser.add_argument('--cargo', help='Existing cargo binary, if not on PATH')
    parser.add_argument('--with-reflector', action='store_true', help='Build the Studio database generator too')
    args = parser.parse_args()
    root = Path(args.runtime).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    skill = Path(__file__).resolve().parent.parent
    uv = shutil.which('uv')
    if not uv: raise RuntimeError('uv is required to create the isolated Python runtime')
    if not (root / '.venv/bin/python').exists(): run([uv, 'venv', str(root / '.venv')])
    run([uv, 'pip', 'install', '--python', str(root / '.venv/bin/python'), '-r', str(skill / 'scripts/requirements.txt')])
    source = root / 'upstream'
    if not source.exists():
        source.mkdir()
        run(['git', 'init', '-q'], cwd=source)
        run(['git', 'remote', 'add', 'origin', REPOSITORY], cwd=source)
        run(['git', 'fetch', '--depth', '1', 'origin', REVISION], cwd=source)
        run(['git', 'checkout', '--detach', 'FETCH_HEAD'], cwd=source)
        (source / '.rbx-dom-revision').write_text(REVISION + '\n')
    recorded = source / '.rbx-dom-revision'
    if not recorded.exists() or recorded.read_text().strip() != REVISION:
        raise RuntimeError('Existing upstream source is not the pinned revision; preserve it and choose another runtime')
    link = skill / 'native/upstream'
    if link.is_symlink() and link.resolve() != source:
        raise RuntimeError('native/upstream already points to another runtime')
    if not link.exists(): link.symlink_to(source, target_is_directory=True)
    cargo = args.cargo or shutil.which('cargo')
    env = os.environ.copy()
    env['CARGO_HOME'] = str(root / 'cargo-home')
    if not cargo:
        env['RUSTUP_HOME'] = str(root / 'rustup-home')
        triplets = {('Darwin', 'arm64'): 'aarch64-apple-darwin', ('Darwin', 'x86_64'): 'x86_64-apple-darwin',
                    ('Linux', 'x86_64'): 'x86_64-unknown-linux-gnu', ('Linux', 'aarch64'): 'aarch64-unknown-linux-gnu'}
        triple = triplets.get((platform.system(), platform.machine()))
        if not triple: raise RuntimeError('Install Rust for this platform and pass --cargo')
        init = root / 'rustup-init'
        if not init.exists():
            with urllib.request.urlopen(f'https://static.rust-lang.org/rustup/dist/{triple}/rustup-init', timeout=45) as response:
                init.write_bytes(response.read())
            init.chmod(0o700)
        run([str(init), '-y', '--no-modify-path', '--profile', 'minimal', '--default-toolchain', 'stable'], env=env)
        cargo = str(root / 'cargo-home/bin/cargo')
    env['PATH'] = str(Path(cargo).parent) + os.pathsep + env.get('PATH', '')
    env['CARGO_TARGET_DIR'] = str(root / 'target')
    run([cargo, 'build', '--release', '--locked'], cwd=skill / 'native', env=env)
    packages = ['rbx_util'] + (['rbx_reflector'] if args.with_reflector else [])
    for package in packages:
        run([cargo, 'build', '--release', '-p', package], cwd=source, env=env)
    binary_dir = root / 'bin'
    binary_dir.mkdir(exist_ok=True)
    for name in ['roblox-dom-backend', 'rbx-util'] + (['rbx_reflector'] if args.with_reflector else []):
        shutil.copy2(root / 'target/release' / name, binary_dir / name)
    (root / 'runtime.json').write_text(json.dumps({'repository': REPOSITORY, 'revision': REVISION,
                                                 'runtime': str(root), 'reflectorBuilt': args.with_reflector}, indent=2))
    print(json.dumps({'installed': str(root), 'revision': REVISION}))


if __name__ == '__main__':
    main()
