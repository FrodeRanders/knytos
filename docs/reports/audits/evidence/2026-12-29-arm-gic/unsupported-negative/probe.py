import hashlib, json, shutil, subprocess, tempfile, time
from pathlib import Path
root=Path.cwd()
manifest=json.loads((root/'target/boot-diagnostics/aarch64-5wz45_36/manifest.json').read_text())
output=root/'target/gic-native-rejection'
output.mkdir(exist_ok=False)
table=bytearray(44)
table[:4]=b'APIC'
table[4:8]=(44).to_bytes(4,'little')
table[8]=5
table[10:16]=b'KNYTOS'
table[16:24]=b'GIC-TEST'
table[9]=(-sum(table))&255
(output/'extra-madt.bin').write_bytes(table)
with tempfile.TemporaryDirectory(prefix='knytos-gic-reject-') as temporary:
    directory=Path(temporary)
    original=manifest['qemu_arguments']
    args=[]
    inputs={}
    i=0
    while i<len(original):
        flag=original[i]; value=original[i+1]; i+=2
        if flag in ('-qmp','-gdb','-serial','-monitor'):
            continue
        if flag=='-drive':
            fields=value.split(',')
            for index, field in enumerate(fields):
                if field.startswith('file='):
                    source=Path(field[5:]); source=source if source.is_absolute() else root/source
                    target=directory/f'disk-{len(inputs)}.img'
                    shutil.copyfile(source,target)
                    inputs[str(source)]=hashlib.sha256(target.read_bytes()).hexdigest()
                    fields[index]=f'file={target}'
            value=','.join(fields)
        args.extend([flag,value])
    args.extend(['-acpitable',f"file={output/'extra-madt.bin'}",'-serial',f"file:{output/'serial.log'}"])
    command=['qemu-system-aarch64',*args]
    result={'deadline_seconds':45,'command':command,'input_sha256':inputs,
            'kernel_sha256':manifest['kernel_sha256']}
    with (output/'qemu.log').open('wb') as log:
        process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+45
        observed=False
        try:
            while time.monotonic()<deadline and process.poll() is None:
                serial=(output/'serial.log').read_bytes() if (output/'serial.log').exists() else b''
                if b'required ACPI GIC profile rejected' in serial:
                    observed=True; break
                time.sleep(0.1)
        finally:
            if process.poll() is None: process.terminate()
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
        result.update(observed=observed,qemu_exit=process.returncode,reaped=process.poll() is not None)
    serial=(output/'serial.log').read_bytes() if (output/'serial.log').exists() else b''
    result['no_gic_capture_or_per_lp_start']=b'[acpi-gic]' not in serial
    result['duplicate_error']=b'Duplicate' in serial
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:result[key] for key in ('observed','qemu_exit','reaped','no_gic_capture_or_per_lp_start','duplicate_error')}))
    assert observed and result['no_gic_capture_or_per_lp_start'] and result['duplicate_error']
