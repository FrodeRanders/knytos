"""Qualify the real common utility/bignum objects and native formatting boundary."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TARGET = "aarch64-unknown-knytos"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_utils(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "common-utils"
    work.mkdir()
    objects = tree / f"erts/emulator/obj/{TARGET}/opt/emu"
    archive = work / "libknytos_erts_common_utils.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "utils.o", objects / "big.o"], check=True)
    partial = work / "utils-only.a"
    subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / "utils.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_utils.h"
#include <stddef.h>
struct old_vector { char *base; size_t length; };
_Static_assert(__builtin_types_compatible_p(__typeof__(((SysIOVec *)0)->iov_base), void *), "opaque base");
_Static_assert(__builtin_types_compatible_p(__typeof__(((SysIOVec *)0)->iov_len), size_t), "span length");
_Static_assert(sizeof(SysIOVec) == sizeof(struct old_vector), "size");
_Static_assert(_Alignof(SysIOVec) == _Alignof(struct old_vector), "alignment");
_Static_assert(offsetof(SysIOVec, iov_base) == offsetof(struct old_vector, base), "base offset");
_Static_assert(offsetof(SysIOVec, iov_len) == offsetof(struct old_vector, length), "length offset");
static int (*volatile print)(fmtfn_t,void *,const char *,...) = erts_print;
static Eterm (*volatile integer)(Uint **,Uint *,Uint) = erts_bld_uint;
static Eterm (*volatile signed_integer)(Uint **,Uint *,Sint64) = erts_bld_sint64;
static Eterm (*volatile cons)(Uint **,Uint *,Eterm,Eterm) = erts_bld_cons;
static Eterm (*volatile list)(Uint **,Uint *,Sint,Eterm *) = erts_bld_list;
static Eterm (*volatile string)(Uint **,Uint *,const char *,Sint) = erts_bld_string_n;
static Sint (*volatile inspect)(Eterm) = is_string;
int main(void) {
    SysAllocStat stats;
    erts_init_utils_mem(); sys_alloc_stat(&stats);
    return !print || !integer || !signed_integer || !cons || !list || !string || !inspect
        || !erts_isfinite(1.0) || sys_alloc_opt(-1, 0) || stats.top_pad != -1;
}
''')
    checker_spec = importlib.util.spec_from_file_location("utils_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(checker_spec)
    checker_spec.loader.exec_module(checker)
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    variants = {}
    for name, internal in platform["native_internal"]["archives"].items():
        library = Path(internal["path"])
        controls = {}
        for label, selected, missing in (("consumer", [archive, library], None),
                ("common", [library], "erts_bld_uint"),
                ("big", [partial, library], "uint_to_big"),
                ("internal", [archive], "erts_vprintf")):
            elf = work / f"{name}-{label}.elf"
            command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                       *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]), "-o", elf]
            with (work / f"{name}-{label}.txt").open("w") as log:
                status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
            if missing is not None:
                diagnostic = "undefined symbol: " + missing
                if not status or diagnostic not in (work / f"{name}-{label}.txt").read_text():
                    raise SystemExit("Common utility omission failed: " + name + "/" + label)
                controls[label] = dict(status=status, diagnostic=diagnostic)
            else:
                if status: raise SystemExit("Common utility link failed: " + name)
                checker.check_elf(elf)
                undefined = subprocess.check_output([nm, "-u", elf], text=True)
                imports = [line.split() for line in undefined.splitlines() if line.strip()]
                if any(parts != ["w", "getentropy"] for parts in imports):
                    raise SystemExit("Common utility consumer retained unsupported imports")
                (work / f"{name}-undefined.txt").write_text(undefined)
                consumer_hash = digest(elf)
        dependencies = [archive, library, sdk / "libknytos_ethread.a"]
        variants[name] = dict(dependencies_sha256={str(p):digest(p) for p in dependencies},
                              negative_controls=controls, sdk_weak_imports=imports,
                              consumer_elf_sha256=consumer_hash)
    provenance = {}
    for name in ("utils.c", "big.c", "erl_drv_nif.h"):
        relative = "erts/emulator/beam/" + name
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        if name == "big.c" and base != (tree / relative).read_bytes():
            raise SystemExit("Common bignum source changed from its pin")
        normalized = []
        for source in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=source, stdout=subprocess.PIPE)
            if result.returncode not in (0, 1): raise SystemExit("Cannot verify utility source")
            # unifdef rewrites a retained #elif as '#if   ...'. Normalize
            # only directive spacing; preserve string-literal whitespace.
            normalized.append(b"\n".join(re.sub(rb"^(#if)\s+", rb"\1 ", line.strip())
                                          for line in result.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]: raise SystemExit("Native utility changed nonnative source: " + name)
        entry = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(tree / relative),
                     nonnative_preserved=True, byte_identical=base == (tree / relative).read_bytes())
        if name.endswith(".c"):
            with (work / (name + "-strict.txt")).open("w") as log:
                subprocess.run([*flags, "-c", tree / relative, "-o", work / (name + ".o")], cwd=out / "build",
                               stdout=log, stderr=subprocess.STDOUT, check=True)
            entry["object_sha256"] = digest(objects / Path(name).with_suffix(".o"))
        provenance[relative] = entry
    result = dict(archive_path=str(archive), archive_sha256=digest(archive), variants=variants,
                  source_provenance=provenance, full_allocator_executed=False,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      Path(__file__).resolve(), ROOT / "ports/erts/tests/common-utils.c",
                      ROOT / "ports/erts/otp-29.1.2-common-utils.patch", ROOT / "ports/erts/erl_knytos_sys.h")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
