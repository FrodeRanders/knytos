#!/usr/bin/env python3
"""Build and audit the pinned AML core as freestanding ELF64, without executing it.

No native adapter, signed image, callback implementation, kernel dependency or
device access is installed. Imports are an obligation, not granted authority.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "tools/aml-native/imports.json"
spec = importlib.util.spec_from_file_location("probe", ROOT / "scripts/run-aml-probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
TARGETS = {"aarch64": ("aarch64-none-elf", 183, ["-mno-outline-atomics"]),
           "x86_64": ("x86_64-none-elf", 62, ["-mno-red-zone", "-mno-avx"])}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tool(name, directory=None):
    path = directory / name if directory else Path(shutil.which(name) or name)
    if not path.is_file():
        raise RuntimeError(f"missing {name}; supply --llvm-bin for the LLVM object tools")
    return path.resolve()


def linker():
    channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    rustc = Path(subprocess.check_output(["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip())
    host = next(line.split(": ", 1)[1] for line in subprocess.check_output([rustc, "-vV"], text=True).splitlines() if line.startswith("host: "))
    path = rustc.parent.parent / "lib/rustlib" / host / "bin/rust-lld"
    if not path.is_file():
        raise RuntimeError("pinned Rust ELF linker unavailable; supply --lld")
    return path


def inspect(core, readobj, output):
    text = subprocess.check_output([readobj, "--elf-output-style=JSON", "--file-header", "--sections", "--symbols", core], text=True)
    # Store the selected audit facts rather than a multi-megabyte symbol dump.
    obj = json.loads(text)[0]
    symbols = [item["Symbol"] for item in obj["Symbols"]]
    imports = sorted({s["Name"]["Name"] for s in symbols if s["Section"]["Value"] == 0 and s["Name"]["Name"]})
    exports = {s["Name"]["Name"]: s for s in symbols if s["Binding"]["Value"] == 1 and s["Section"]["Value"] != 0}
    sections = [item["Section"] for item in obj["Sections"]]
    result = {"header": obj["ElfHeader"], "imports": imports,
              "import_bindings": {s["Name"]["Name"]: s["Binding"]["Value"] for s in symbols if s["Section"]["Value"] == 0 and s["Name"]["Name"]},
              "sections": [{"index": s["Index"], "name": s["Name"]["Name"], "flags": s["Flags"]["Value"], "size": s["Size"]} for s in sections],
              "exports": {name: {"type": value["Type"]["Value"], "section": value["Section"]["Value"], "size": value["Size"]} for name, value in exports.items()}}
    output.write_text(json.dumps(result, indent=2) + "\n")
    return result


def stack_usage(files):
    result = []
    for path in files:
        for line in path.read_text().splitlines():
            name, size, kind = line.rsplit("\t", 2)
            result.append({"function": name, "bytes": int(size), "kind": kind})
    return result


def dependencies(path, source, engine, compiler_headers):
    text = path.read_text().replace("\\\n", "")
    _, separator, names = text.partition(":")
    if not separator:
        raise RuntimeError(f"missing compiler dependency target in {path}")
    result = []
    for name in shlex.split(names):
        file = Path(name).resolve()
        if file == source.resolve():
            kind = "translation-unit"
        elif file.is_relative_to(engine):
            kind = "pinned-engine"
        elif file == (probe.PROBE / "checkpoint.h").resolve():
            kind = "policy-interface"
        elif file.is_relative_to(compiler_headers):
            kind = "compiler-builtin"
        else:
            kind = "unapproved"
        result.append({"path": str(file), "kind": kind, "sha256": sha(file)})
    return result


def audit(metadata, frames, machine, policy, headers=()):
    header = metadata["header"]
    if header["Ident"]["Class"]["Value"] != 2 or header["Ident"]["DataEncoding"]["Value"] != 1 or header["Machine"]["Value"] != machine or header["Type"] != "Relocatable (0x1)":
        return "target"
    sections = {s["index"]: s for s in metadata["sections"]}
    if any(s["flags"] & 5 == 5 for s in sections.values()):
        return "writable-executable"
    forbidden = {".dynamic", ".dynsym", ".interp", ".init_array", ".fini_array", ".ctors", ".dtors"}
    if any(s["name"] in forbidden or s["name"].startswith((".init_array.", ".fini_array.")) for s in sections.values()):
        return "dynamic-runtime"
    if any(h["kind"] == "unapproved" for h in headers):
        return "unapproved-header"
    required = {name for group in policy["required_imports"].values() for name in group}
    actual = set(metadata["imports"])
    if not required <= actual:
        return "missing-callback-or-hook"
    if any(metadata["import_bindings"].get(name) != 1 for name in required):
        return "weak-callback-or-hook"
    if actual - required - set(policy["optional_compiler_memory"]):
        return "unexpected-import"
    for name in policy["required_exports"]:
        symbol = metadata["exports"].get(name)
        if not symbol or symbol["type"] != 2 or symbol["section"] not in sections:
            return "missing-engine"
        flags = sections[symbol["section"]]["flags"]
        if not flags & 4 or flags & 1:
            return "engine-text"
    if not frames or any(f["kind"] != "static" for f in frames):
        return "dynamic-stack"
    if max(f["bytes"] for f in frames) > policy["max_static_frame_bytes"]:
        return "large-static-frame"
    return None


def profile(engine, directory, arch, tools, policy, *, macros=(), omit_native_mmio=False):
    directory.mkdir()
    target, machine, extra = TARGETS[arch]
    flags = [f"--target={target}", "-std=c17", "-ffreestanding", "-fno-builtin", "-fno-pic", "-fno-pie",
             "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-fdata-sections",
             "-fstack-usage", "-O2", "-Wall", "-Wextra", "-Werror", "-Wdate-time",
             f"-ffile-prefix-map={engine}=uacpi", "-DUACPI_REDUCED_HARDWARE", "-DUACPI_USE_BUILTIN_STRING",
             "-DUACPI_DEFAULT_MAX_CALL_STACK_DEPTH=16", "-DUACPI_DEFAULT_LOOP_TIMEOUT_SECONDS=1",
             "-include", str(probe.PROBE / "checkpoint.h"), "-I", str(engine / "include"), *extra, *macros]
    if not omit_native_mmio:
        flags.append("-DUACPI_NATIVE_MMIO")
    objects, commands, headers = [], [], []
    before = {str(p.relative_to(engine)): sha(p) for p in sorted(engine.rglob("*")) if p.is_file() and p.suffix in (".c", ".h")}
    for source in sorted((engine / "source").glob("*.c")):
        obj = directory / (source.stem + ".o")
        dependency = obj.with_suffix(".d")
        command = [tools["clang"], *flags, "-MD", "-MF", dependency, "-MT", source.stem, "-c", source, "-o", obj]
        commands.append([str(arg) for arg in command])
        probe.run(command, directory / "build.log")
        objects.append(obj)
        headers.extend(dependencies(dependency, source, engine, tools["compiler_headers"]))
    core = directory / "uacpi-core.o"
    probe.run([tools["lld"], "-flavor", "gnu", "-r", *objects, "-o", core], directory / "link.log")
    archive = directory / "candidate.a"
    probe.run([tools["ar"], "rcsD", archive, *objects], directory / "archive.log")
    metadata = inspect(core, tools["readobj"], directory / "object.json")
    frames = stack_usage(sorted(directory.glob("*.su")))
    after = {str(p.relative_to(engine)): sha(p) for p in sorted(engine.rglob("*")) if p.is_file() and p.suffix in (".c", ".h")}
    probe.require(before == after, "engine source/header changed during compilation")
    rejection = audit(metadata, frames, machine, policy, headers)
    published = directory / ("rejected-uacpi.a" if rejection else "libknytos-uacpi.a")
    archive.rename(published)
    result = {"arch": arch, "target": target, "commands": commands,
              "inputs_sha256": before, "headers": headers,
              "objects_sha256": {p.name: sha(p) for p in objects}, "core_sha256": sha(core), "archive_sha256": sha(published), "archive_file": published.name,
              "translation_units": len(objects), "imports": metadata["imports"], "stack_frames": frames,
              "rejection": rejection}
    (directory / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    return result, objects, metadata, frames, flags


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".dependencies/uacpi-evaluation")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--clang", type=Path, default=Path(shutil.which("clang") or "clang"))
    parser.add_argument("--llvm-bin", type=Path)
    parser.add_argument("--lld", type=Path)
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "freestanding compile/link audit only; no native execution, adapter, signed worker or boot admission", "profiles": [], "controls": []}
    try:
        tools = {"clang": args.clang.resolve(), "ar": tool("llvm-ar", args.llvm_bin), "readobj": tool("llvm-readobj", args.llvm_bin), "lld": args.lld or linker()}
        if args.controls:
            tools["objcopy"] = tool("llvm-objcopy", args.llvm_bin)
        result["versions"] = {name: subprocess.check_output([path, *(["-flavor", "gnu"] if name == "lld" else []), "--version"], text=True) for name, path in tools.items()}
        tools["compiler_headers"] = Path(subprocess.check_output([tools["clang"], "-print-resource-dir"], text=True).strip()).resolve()
        result["compiler_headers"] = str(tools["compiler_headers"])
        result["sources_sha256"] = {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__).resolve(), ROOT / "scripts/run-aml-probe.py", POLICY, probe.PROBE / "source.lock", probe.PROBE / "engine.patch", probe.PROBE / "checkpoint.h"]}
        result["pin"] = probe.materialize(args.source, output / "engine")
        engine = output / "engine"
        probe.run(["patch", "--batch", "-p1", "-i", probe.PROBE / "engine.patch"], output / "patch.log", cwd=engine)
        policy = json.loads(POLICY.read_text())
        for arch in TARGETS:
            record, objects, metadata, frames, flags = profile(engine, output / arch, arch, tools, policy)
            result["profiles"].append(record)
            probe.require(record["rejection"] is None, (arch, record["rejection"], record["imports"]))
            if not args.controls:
                continue
            for name, macros, no_mmio in [("barebones", ["-DUACPI_BAREBONES_MODE"], False), ("builtin-mmio", [], True)]:
                control, *_ = profile(engine, output / f"{arch}-{name}", arch, tools, policy, macros=macros, omit_native_mmio=no_mmio)
                control["case"] = name
                result["controls"].append(control)
                probe.require(control["rejection"] == "missing-callback-or-hook", (arch, name, control["rejection"]))
            for name, source, expected in [
                ("host-dependency", "extern void *dlopen(const char*, int); void *dependency_probe(void) { return dlopen(0,0); }", "unexpected-import"),
                ("dynamic-stack", "int stack_probe(unsigned n) { volatile unsigned char bytes[n]; bytes[0]=1; return bytes[n-1]; }", "dynamic-stack"),
                ("host-header", '#include "unapproved.h"\nint header_probe(void) { return HOST_VALUE; }', "unapproved-header"),
            ]:
                directory = output / f"{arch}-{name}"
                directory.mkdir()
                code = directory / "control.c"
                code.write_text(source + "\n")
                if name == "host-header":
                    (directory / "unapproved.h").write_text("#define HOST_VALUE 1\n")
                obj = directory / "control.o"
                dependency = obj.with_suffix(".d")
                probe.run([tools["clang"], *flags, "-MD", "-MF", dependency, "-MT", "control", "-c", code, "-o", obj], directory / "build.log")
                core = directory / "control-core.o"
                probe.run([tools["lld"], "-flavor", "gnu", "-r", *objects, obj, "-o", core], directory / "link.log")
                control_metadata = inspect(core, tools["readobj"], directory / "object.json")
                control_frames = frames + stack_usage(sorted(directory.glob("*.su")))
                control_headers = dependencies(dependency, code, engine, tools["compiler_headers"])
                rejection = audit(control_metadata, control_frames, TARGETS[arch][1], policy, control_headers)
                result["controls"].append({"case": name, "arch": arch, "core_sha256": sha(core), "source_sha256": sha(code), "rejection": rejection})
                probe.require(rejection == expected, (arch, name, rejection))
            eval_section = next(s["name"] for s in metadata["sections"] if s["index"] == metadata["exports"]["uacpi_eval"]["section"])
            for name, options, expected in [
                ("weak-checkpoint", ["--weaken-symbol=knytos_aml_checkpoint"], "weak-callback-or-hook"),
                ("writable-code", [f"--set-section-flags={eval_section}=alloc,load,code,data"], "writable-executable"),
            ]:
                directory = output / f"{arch}-{name}"
                directory.mkdir()
                core = directory / "control-core.o"
                probe.run([tools["objcopy"], *options, output / arch / "uacpi-core.o", core], directory / "mutation.log")
                mutated = inspect(core, tools["readobj"], directory / "object.json")
                rejection = audit(mutated, frames, TARGETS[arch][1], policy)
                result["controls"].append({"case": name, "arch": arch, "core_sha256": sha(core), "rejection": rejection})
                probe.require(rejection == expected, (arch, name, rejection))
        result["passed"] = True
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f'Freestanding AML audit: {len(result["profiles"])} targets and {len(result["controls"])} controls passed; no native execution')


if __name__ == "__main__":
    main()
