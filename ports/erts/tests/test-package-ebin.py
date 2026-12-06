#!/usr/bin/env python3
"""Host file-boundary and real OTP resource/BEAM validation controls."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('package_ebin', ROOT/'ports/erts/package_ebin.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class Capture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        (self.path/'app.app').write_bytes(b'resource')
        (self.path/'app.beam').write_bytes(b'beam')

    def test_capture_is_immutable_after_source_replacement(self):
        name,files = package.capture(self.path)
        (self.path/'app.beam').write_bytes(b'changed')
        self.assertEqual((name,files),('app',{'app.app':b'resource','app.beam':b'beam'}))

    def test_symlink_fifo_directory_and_bad_names_reject(self):
        original=self.path/'app.beam'
        original.unlink()
        for kind in ('symlink','fifo','directory'):
            with self.subTest(kind=kind):
                if kind=='symlink':original.symlink_to(self.path/'app.app')
                elif kind=='fifo':os.mkfifo(original)
                else:original.mkdir()
                with self.assertRaises((OSError,ValueError)):package.capture(self.path)
                if kind=='directory':original.rmdir()
                else:original.unlink()
        original.write_bytes(b'beam')
        for name in ('Bad','knytos_shadow','erts_shadow','prim_shadow'):
            with self.subTest(name=name):
                p=self.path/(name+'.beam')
                p.write_bytes(b'beam')
                with self.assertRaises(ValueError):package.capture(self.path)
                p.unlink()

    def test_missing_duplicate_resource_count_and_byte_limits_reject(self):
        (self.path/'app.app').unlink()
        with self.assertRaises(ValueError):package.capture(self.path)

        (self.path/'app.app').write_bytes(b'app')
        (self.path/'extra.app').write_bytes(b'extra')
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'extra.app').unlink()
        (self.path/'app.app').write_bytes(b'x'*(package.MAX_APP_BYTES+1))
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'app.app').write_bytes(b'app')
        (self.path/'app.beam').write_bytes(b'x'*package.MAX_BYTES)
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'app.beam').write_bytes(b'beam')
        for n in range(47):(self.path/f'extra{n}.beam').write_bytes(b'beam')
        with self.assertRaises(ValueError):package.capture(self.path)

    def test_bundle_limits_and_duplicate_identity_reject(self):
        root, files = package.capture_bundle(self.path, [])
        self.assertEqual(root,'app')
        self.assertEqual(len(files),1)
        with self.assertRaises(ValueError):package.capture_bundle(self.path,[self.path])
        with self.assertRaises(ValueError):package.capture_bundle(self.path,[self.path]*8)
        with tempfile.TemporaryDirectory() as td:
            other=Path(td)
            (other/'other.app').write_bytes(b'app')
            (other/'other.beam').write_bytes(b'x'*(package.MAX_BYTES//2))
            (self.path/'app.beam').write_bytes(b'x'*(package.MAX_BYTES//2))
            with self.assertRaises(ValueError):package.capture_bundle(self.path,[other])
            (other/'other.beam').write_bytes(b'beam')
            (self.path/'app.beam').write_bytes(b'beam')
            for n in range(23):
                (other/f'extra{n}.beam').write_bytes(b'beam')
                (self.path/f'extra{n}.beam').write_bytes(b'beam')
            with self.assertRaises(ValueError):package.capture_bundle(self.path,[other])


class Resource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path=Path(cls.temp.name)
        cls.beams=cls.path/'compiled';cls.beams.mkdir()
        subprocess.run(['erlc','+deterministic','-I',str(ROOT/'.dependencies/otp-29.1.2/lib/sasl/src'),
            '-o',str(cls.beams),
            str(ROOT/'ports/erts/knytos_package.erl'),
            str(ROOT/'.dependencies/otp-29.1.2/lib/sasl/src/systools_make.erl'),
            str(ROOT/'.dependencies/otp-29.1.2/lib/sasl/src/systools_lib.erl'),
            *map(str,sorted((ROOT/'ports/erts/examples/counter/src').glob('*.erl')))],check=True)
        cls.resource=(ROOT/'ports/erts/examples/counter/src/counter_service.app.src').read_text()
        for name in ('root_app','left_app','right_app','leaf_app'):
            source=cls.path/(name+'.erl')
            source.write_text(f'-module({name}).\n-export([start/2,stop/1]).\n'
                'start(_,_) -> error(host_callback_executed).\nstop(_) -> ok.\n')
            subprocess.run(['erlc','+deterministic','-o',str(cls.beams),str(source)],check=True)

    def run_validator(self,path,dependencies=()):
        return subprocess.run(['erl','+S1','+SDcpu1','+SDio1','-noshell','-pa',str(self.beams),
            '-s','knytos_package','validate','-extra',str(path),
            str(ROOT/'.dependencies/otp-29.1.2/lib/kernel/src/kernel.app.src'),
            str(ROOT/'.dependencies/otp-29.1.2/lib/stdlib/src/stdlib.app.src'),str(path/'metadata.json'),
            *map(str,dependencies)],capture_output=True,text=True,timeout=20)

    def validate(self,resource,change=None):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            (path/'counter_service.app').write_text(resource)
            for name in ('counter_service','counter_worker'):
                shutil.copyfile(self.beams/(name+'.beam'),path/(name+'.beam'))
            if change:change(path)
            return self.run_validator(path)

    def graph(self,edges,*,shared_module=False,shared_registration=False,duplicate=False,
              libraries=(),explicit_empty_mod=False,registered_library=False):
        with tempfile.TemporaryDirectory() as td:
            paths=[]
            for name,deps in edges:
                path=Path(td)/name;path.mkdir();paths.append(path)
                module='leaf_app' if shared_module and name=='left_app' else name
                registration='shared' if shared_registration else name
                registered=registration if name not in libraries or registered_library else ''
                mod=(f',{{mod,{{{module},[]}}}}' if name not in libraries else
                     ',{mod,[]}' if explicit_empty_mod else '')
                resource=(f'{{application,{name},[{{vsn,"1"}},{{modules,[{module}]}},'
                    f'{{registered,[{registered}]}},{{applications,[kernel,stdlib'
                    + ''.join(','+d for d in deps)
                    + ']}' + mod + ']}.\n')
                (path/(name+'.app')).write_text(resource)
                shutil.copyfile(self.beams/(module+'.beam'),path/(module+'.beam'))
            dependencies=paths[1:]+([paths[0]] if duplicate else [])
            result=self.run_validator(paths[0],dependencies)
            data=json.loads((paths[0]/'metadata.json').read_text()) if result.returncode==0 else None
            return result,data

    def test_dependency_diamond_order_is_independent_of_directory_order(self):
        edges=[('root_app',['right_app','left_app']),('right_app',['leaf_app']),
               ('leaf_app',[]),('left_app',['leaf_app'])]
        result,data=self.graph(edges)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(data['application'],'root_app')
        self.assertEqual([a['application'] for a in data['applications']],
                         ['leaf_app','left_app','right_app','root_app'])
        result,reversed_data=self.graph([edges[0],*reversed(edges[1:])])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(data,reversed_data)

    def test_missing_cyclic_unused_and_ambiguous_dependencies_reject(self):
        valid=[('root_app',['left_app']),('left_app',['leaf_app']),('leaf_app',[])]
        controls=[([('root_app',['missing_app'])],{}),
                  ([('root_app',['root_app'])],{}),
                  ([('root_app',['left_app']),('left_app',['root_app'])],{}),
                  ([('root_app',[]),('leaf_app',[])],{}),
                  ([('root_app',['leaf_app','leaf_app']),('leaf_app',[])],{}),
                  (valid,{'duplicate':True}),
                  (valid,{'shared_module':True}),
                  (valid,{'shared_registration':True})]
        for edges,options in controls:
            with self.subTest(edges=edges,options=options):
                result,_=self.graph(edges,**options)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)
                self.assertIn('Invalid native application',result.stderr)

    def test_library_dependency_is_explicit_null_and_keeps_dependency_order(self):
        edges=[('root_app',['right_app','leaf_app']),('right_app',['leaf_app']),('leaf_app',[])]
        for explicit in (False,True):
            with self.subTest(explicit_empty_mod=explicit):
                result,data=self.graph(edges,libraries=('leaf_app',),explicit_empty_mod=explicit)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual([a['application'] for a in data['applications']],
                                 ['leaf_app','right_app','root_app'])
                self.assertIsNone(data['applications'][0]['callback'])
                self.assertEqual(data['applications'][-1]['callback'],'root_app')

    def test_library_root_and_registered_library_reject(self):
        edges=[('root_app',['leaf_app']),('leaf_app',[])]
        for options in ({'libraries':('root_app',)},
                        {'libraries':('leaf_app',),'registered_library':True}):
            with self.subTest(options=options):
                result,_=self.graph(edges,**options)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)
                self.assertIn('Invalid native application',result.stderr)

    def test_malformed_callback_never_becomes_a_library(self):
        for mod in ('{mod,undefined}','{mod,{counter_service}}','{mod,{counter_service,bad_args}}',
                    '{mod,[counter_service]}'):
            with self.subTest(mod=mod):
                result=self.validate(self.resource.replace('{mod,{counter_service,[]}}',mod))
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)

    def test_boot_file_is_data_and_uses_validated_startup_order(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            kernel=path/'kernel.app'
            kernel.write_text((ROOT/'.dependencies/otp-29.1.2/lib/kernel/src/kernel.app.src')
                              .read_text().replace('%VSN%','11.0.4'))
            stdlib=path/'stdlib.app'
            stdlib.write_text((ROOT/'.dependencies/otp-29.1.2/lib/stdlib/src/stdlib.app.src')
                              .read_text().replace('%VSN%','8.1.1'))
            inputs=path/'inputs';inputs.mkdir()
            for name,deps in [('leaf_app','kernel,stdlib'),('root_app','kernel,stdlib,leaf_app')]:
                app=inputs/name;app.mkdir()
                (app/(name+'.app')).write_text('{application,'+name+',[{description,"test"},'
                    '{vsn,"1"},{modules,['+name+']},{registered,[]},{applications,['+deps+']},'
                    '{mod,{'+name+',[]}}]}.')
            metadata=path/'applications.json'
            metadata.write_text(json.dumps({'applications':[
                {'application':'leaf_app','version':'1'},
                {'application':'root_app','version':'1'}]}))
            boot=path/'start.boot'
            command=['erl','+S1','+SDcpu1','+SDio1','-noshell','-pa',str(self.beams),
                     '-s','knytos_package','make_boot','-extra',str(kernel),str(stdlib),
                     str(metadata),str(inputs),str(boot)]
            result=subprocess.run(command,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            # Synthetic application callbacks deliberately fail if executed.
            # Neither generation nor inspection starts those applications.
            expression=('[Path]=init:get_plain_arguments(),'
                '{ok,Bin}=file:read_file(Path),'
                '{script,{"Knytos native application","1"},Commands}=binary_to_term(Bin),'
                '[kernel,stdlib,leaf_app,root_app]=[A || {apply,{application,start_boot,[A,_]}} <- Commands],'
                'true=lists:member({path,["$ROOT/lib/kernel-11.0.4/ebin",'
                '"$ROOT/lib/stdlib-8.1.1/ebin","$ROOT/lib/leaf_app-1/ebin",'
                '"$ROOT/lib/root_app-1/ebin"]},Commands),'
                'true=lists:member({kernel_load_completed},Commands),'
                'true=lists:member({kernelProcess,heart,{heart,start,[]}},Commands),'
                '{ok,[Term]}=file:consult(filename:rootname(Path,".boot")++".script"),'
                'Term=binary_to_term(Bin),halt(0).')
            result=subprocess.run(['erl','+S1','+SDcpu1','+SDio1','-noshell','-eval',expression,
                                   '-extra',str(boot)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

            # Release tooling also enforces its standard application metadata.
            # It must reject without producing a boot file or running callbacks.
            resource=inputs/'root_app/root_app.app'
            resource.write_text(resource.read_text().replace('{description,"test"},',''))
            rejected=path/'rejected.boot'
            result=subprocess.run([*command[:-1],str(rejected)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,2,result.stdout+result.stderr)
            self.assertFalse(rejected.exists())

    def test_static_builtin_module_names_reject(self):
        for name in ('erl_init','zlib','erl_tracer','prim_buffer'):
            with self.subTest(module=name):
                def add_module(path):
                    # The input directory is never a host code path. Loading
                    # these counterfeit modules could shadow host builtins.
                    sources=path/'sources';sources.mkdir()
                    source=sources/(name+'.erl')
                    source.write_text('-module('+name+').\n-export([value/0]).\nvalue() -> ok.\n')
                    subprocess.run(['erlc','+deterministic','-o',str(path),str(source)],check=True)
                resource=self.resource.replace('[counter_service,counter_worker]',
                    '[counter_service,counter_worker,'+name+']')
                result=self.validate(resource,add_module)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)

    def test_real_resources_and_module_identity(self):
        self.assertEqual(self.validate(self.resource).returncode,0)
        for text in (self.resource.replace('[kernel,stdlib]','[kernel,crypto]'),
                     self.resource.replace('{mod,{counter_service,[]}}','{mod,{counter_worker,[]}}'),
                     self.resource.replace('{initial,21}','{initial,21},{initial,22}'),
                     self.resource.replace('[counter_service_sup,counter_worker]','[init]'),
                     self.resource.replace('{application,counter_service','{application,other_service')):
            with self.subTest(resource=text):
                result=self.validate(text)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)
                self.assertIn('Invalid native application',result.stderr)
        result=self.validate(self.resource,lambda p:(p/'counter_worker.beam').unlink())
        self.assertEqual(result.returncode,2)
        renamed=self.resource.replace('counter_worker','renamed_worker')
        result=self.validate(renamed,lambda p:(p/'counter_worker.beam').rename(p/'renamed_worker.beam'))
        self.assertEqual(result.returncode,2)  # filename and declared module cannot adopt another BEAM identity


if __name__=='__main__':unittest.main(verbosity=2)
