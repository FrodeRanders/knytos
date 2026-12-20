#!/usr/bin/env python3
"""Build and run the bounded Darwin wait probe without changing installed tools."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[3]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timer-policy', action='store_true',
                        help='compare default/critical absolute Mach timers with GLib')
    args = parser.parse_args()
    assert platform.system() == 'Darwin', 'this profile requires Darwin'
    assert not any(k.startswith('DYLD_') for k in os.environ), 'unqualified dynamic loader override'
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = ROOT / ('ports/erts/qemu-probe/host-timer-policy.c' if args.timer_policy
                     else 'ports/erts/qemu-probe/host-poll.c')
    env = dict(os.environ, PKG_CONFIG_LIBDIR='/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig',
               PKG_CONFIG_PATH='/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig')
    flags = shlex.split(subprocess.check_output(
        ['/opt/local/bin/pkg-config', '--cflags', '--libs', 'glib-2.0'], env=env, text=True))
    libdir = subprocess.check_output(['/opt/local/bin/pkg-config', '--variable=libdir', 'glib-2.0'],
                                    env=env, text=True).strip()
    library = Path(libdir) / 'libglib-2.0.0.dylib'
    analyzer = Path(__file__).with_name('check-host-timer-policy.py' if args.timer_policy else 'check-host-poll.py')
    spec = importlib.util.spec_from_file_location('host_poll', analyzer)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    schema = 'knytos.host-timer-policy-capture.v1' if args.timer_policy else 'knytos.host-poll-capture.v1'
    record = dict(schema=schema, outcome='running',
        raw_file='observations.jsonl', source_sha256=digest(source),
        runner_sha256=digest(__file__), analyzer_sha256=digest(analyzer),
        glib_library=dict(path=str(library.resolve()), sha256=digest(library)),
        os=platform.platform(), kernel=platform.version(),
        compiler=subprocess.check_output(['/usr/bin/clang', '--version'], text=True),
        sdk='/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk',
        deployment_target='26.0', pkg_config_flags=flags, commands=[])

    def save():
        (out/'result.json').write_text(json.dumps(record, indent=2)+'\n')

    def run(argv, filename, seconds):
        record['commands'].append(dict(argv=list(map(str, argv)), log=filename, timeout_seconds=seconds))
        save()
        with (out/filename).open('wb') as log:
            subprocess.run(list(map(str, argv)), stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=seconds, env=env)

    try:
        for name, extra in [('controls', ['-O1', '-g', '-fsanitize=undefined', '-fno-sanitize-recover=all']),
                            ('timed', ['-O2'])]:
            binary = out / name
            run(['/usr/bin/clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-UNDEBUG',
                 '-pthread', '-isysroot', record['sdk'], '-mmacosx-version-min=26.0',
                 *extra, source, *flags, '-o', binary], name+'-build.txt', 60)
            record[name+'_binary_sha256'] = digest(binary)
            if name == 'controls':
                run([binary, '--controls-only'], 'controls.jsonl', 30)
                record['hosted_controls'] = checker.analyze((out/'controls.jsonl').read_bytes(), True)
            else:
                run(['otool', '-L', binary], 'libraries.txt', 10)
                run(['xcrun', 'llvm-objdump', '--macho', '--disassemble', '--symbolize-operands', binary],
                    'probe-disassembly.txt', 10)
                run([binary], record['raw_file'], 30)
                raw = (out/record['raw_file']).read_bytes()
                record['raw_sha256'] = hashlib.sha256(raw).hexdigest()
                record['analysis'] = checker.analyze(raw)
        record['outcome'] = 'passed'
    except BaseException as error:
        record.update(outcome='failed', error=repr(error))
        raise
    finally:
        save()
    print('Hosted wait probe completed with', record['analysis']['samples'], 'observations')


if __name__ == '__main__':
    main()
