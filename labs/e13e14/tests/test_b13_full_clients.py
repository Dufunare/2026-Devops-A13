"""Frozen profile regressions and synthetic real loopback six-POST chain."""
import copy
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import b13_full_client as f
import test_b13_clients as legacy
from b13_wire import canonical,digest,strict_json,record

REF=f.REF
P=(REF/'profile.json').read_bytes()
C=(REF/'candidate.Dockerfile').read_bytes()
B=(REF/'Dockerfile.broken.proposed').read_bytes()
M=(REF/'manifest.json').read_bytes()
SOURCE=f.REFERENCE_SOURCE
IMAGE='sha256:'+'2'*64
JOB='job-'+'3'*32
TRACE='trace-'+'4'*32
ROOT='/course/work/full-test/jobs/'+JOB


def session(manifest,ports=None):
    return canonical({'schema_version':'b13-sync-session-1','scenario':'normal',
        'service_source_sha':SOURCE,'service_image_id':'sha256:'+'1'*64,'job_id':JOB,'trace_id':TRACE,
        'run_root':'/course/work/full-test','candidate_path':'/course/data/full-test/candidate.Dockerfile',
        'ports':ports or dict(zip(f.ROLES,(18301,18302,18303,18304))),
        'manifest_sha256':digest(manifest),'profile_raw_sha256':f.RAW_SHA,
        'profile_canonical_sha256':f.CANON_SHA,'candidate_sha256':f.CANDIDATE_SHA})


class FrozenInputs(unittest.TestCase):
    def inputs(self,raw=M,profile=P,candidate=C,proposed=B,s=None):
        s=s or session(raw)
        return f.load_full_inputs(s,raw,profile,candidate,proposed,digest(s))

    def test_originals_and_legacy_missing_field(self):
        self.assertNotIn('expected_missing',strict_json(M))
        s,m=self.inputs()
        self.assertEqual(f.MISSING,f.findings(m['expected_missing']))
        self.assertEqual(f.PRODUCTS,m['profile']['products'])
        self.assertEqual(digest(M),s['manifest_sha256'])

    def test_reject_original_byte_changes_even_with_same_json(self):
        for kwargs in ({'profile':P+b'\n'},{'candidate':C+b'\n'},{'proposed':B+b'\n'}):
            with self.subTest(kwargs=list(kwargs)):
                with self.assertRaises(ValueError):self.inputs(**kwargs)

    def test_reject_frozen_manifest_changes_even_with_new_digest(self):
        for key,value in [('base','0'*40),('target_files',{}),('baseline_pair',{}),('image_git_blobs',{})]:
            m=strict_json(M);m[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.inputs(canonical(m))

    def test_metadata_may_be_updated_but_not_expected_missing(self):
        m=strict_json(M);m['support_status']='FROZEN'
        self.inputs(canonical(m))
        m['expected_missing']=[]
        with self.assertRaises(ValueError):self.inputs(canonical(m))

    def test_normal_only_and_session_sha(self):
        s=strict_json(session(M));s['scenario']='C4'
        with self.assertRaises(ValueError):self.inputs(s=canonical(s))
        with self.assertRaises(ValueError):f.load_full_inputs(session(M),M,P,C,B,'0'*64)

    def test_full_scope_preserves_redundant(self):
        red={'type':'REDUNDANT','target':'toml_json','dependency':'.EXTRA_PREREQS'}
        r={'findings':[red],'whole_project_findings':[red],'success_scope':f.PRODUCTS,
           'observed_targets':f.PRODUCTS,'findings_by_scope':{
               'in_scope':[red],'out_of_scope':[],'in_scope_missing':0,'out_of_scope_missing':0}}
        f.exact_scope(r)
        for change in ({'observed_targets':f.PRODUCTS[:-1]},{'whole_project_findings':[]},
                       {'findings_by_scope':{}},{'success_scope':['toml.o']}):
            with self.subTest(change=change),self.assertRaises(ValueError):f.exact_scope(dict(r,**change))


class FullLoopback(unittest.TestCase):
    listener=legacy.Loopback.listener
    setUp=legacy.Loopback.setUp
    assert_no_credential=legacy.Loopback.assert_no_credential

    def fixture(self,wrong=None):
        m=strict_json(M)
        rows=[{'type':k,'target':n,'dependency':d} for k,n,d in sorted(f.MISSING)]
        # Independent expectation: four inherited MD edges in the frozen C0.
        base_rows=[{'type':'MISSING','target':n,'dependency':'toml.h'}
                   for n in ('toml.o','toml_cat','toml_json','toml_sample')]
        red={'type':'REDUNDANT','target':'toml_json','dependency':'='}
        def full_value(items):
            return {'status':'SUCCEEDED','findings':items,'whole_project_findings':items,
                    'profile_sha256':f.CANON_SHA,'success_scope':f.PRODUCTS,'observed_targets':f.PRODUCTS,
                    'findings_by_scope':{'in_scope':items,'out_of_scope':[],
                                         'in_scope_missing':sum(x['type']=='MISSING' for x in items),
                                         'out_of_scope_missing':0}}
        base=full_value({
            'base-zero':[],
            'base-fewer':base_rows[:-1],
            'base-extra':rows,
            'base-wrong-edge':base_rows[:-1]+[
                {'type':'MISSING','target':'toml.o','dependency':'toml_extra.h'}],
        }.get(wrong,base_rows))
        target=full_value(base_rows if wrong=='target-missing' else rows)
        final=full_value([red,rows[0]] if wrong=='final-missing' else [red])
        target_raw=canonical(target)+b'\n'
        graph=canonical([{'target':n,'dependency':'toml.c'} for n in f.PRODUCTS])+b'\n'
        common={k:m[k] for k in ('project_id','base','target','profile','profile_sha256','candidate_sha256')}
        common.update(protocol='member2-e14-1',job_id=JOB,trace_id=TRACE)
        def backend(role):
            def call(method,path,data,headers):
                if method=='GET':
                    return 200,{'status':'ok','role':role,'protocol':'member2-e14-1'},{}
                self.assertEqual(path,'/v1/run')
                self.assertEqual(headers.get('X-E14-Token'),self.credential.decode())
                self.assertTrue(all(data[k]==v for k,v in common.items()))
                name=data['out'].removeprefix(ROOT+'/')
                self.posts.append(name)
                if role=='draft':
                    staged=dict(m['target_files'],**{'Dockerfile.broken':f.PROPOSED_SHA})
                    binding=dict(common,image_id=IMAGE,files={x:m[x+'_files'] for x in ('base','target')},
                                 baseline_pair={} if wrong=='pair' else f.PAIR)
                    return 200,{'status':'SUCCEEDED','image_id':IMAGE,'binding':binding,
                        'result':{'status':'SUCCEEDED','candidate_sha256':f.CANDIDATE_SHA,
                                  'input_sha256':staged,
                                  'attempts':[{'iteration':1,'failure_class':'MISSING_MAKE','build_exit_code':1},
                                              {'iteration':2,'build_exit_code':0,'image_id':IMAGE}],
                                  'verification':{'actual_output':'{}\n','expected_output':'{}','exit_code':0,
                                                  'output_matches':True,'command':['docker','run',IMAGE]}}},{}
                self.assertEqual(data['image_id'],IMAGE)
                if role=='echecker':
                    self.assertEqual(data['baseline_graph_sha256'],digest(graph))
                    self.assertEqual(data['target_findings_sha256'],digest(target_raw))
                    return 200,dict(status='SUCCEEDED',job_id=JOB,trace_id=TRACE,
                        report=ROOT+'/incremental/incremental-check.json',report_sha256='a'*64,
                        payload=ROOT+'/incremental/incremental-report.json',payload_sha256='b'*64),{}
                self.serial+=1
                src=dict(m['base_files' if name=='baseline-full' else 'target_files'])
                if name=='final-full':src['Makefile']='9'*64
                witness={'operation':'validate' if role=='mdfixer' else 'full','image_id':IMAGE,
                    'actual_container_image':IMAGE,'container_id':'%064x'%self.serial,
                    'container_exit_code':0,'profile_sha256':f.CANON_SHA,
                    'input_source_sha256':src,'baked_source_sha256':{n:m['target_files'][n] for n in m['image_files']},
                    'baked_source_git_blobs':{} if wrong=='baked' else m['image_git_blobs']}
                r=dict(status='SUCCEEDED',job_id=JOB,trace_id=TRACE,image_id=IMAGE,
                       profile_sha256=f.CANON_SHA,cleanup_verified=True,source_unchanged=True,execution=witness)
                if role=='mdfixer':
                    r['payload']={'accepted':True,'checks':{k:True for k in f.CHECKS},
                                  'profile_sha256':f.CANON_SHA,
                                  'success_scope':['toml.o'] if wrong=='verdict' else f.PRODUCTS}
                else:
                    r['result']=r['payload']={
                        'baseline-full':base,'target-full':target,'final-full':final}[name]
                return 200,r,{}
            return call
        ports={r:self.listener(backend(r)) for r in f.ROLES}
        raw=session(M,ports);s,view=f.load_full_inputs(raw,M,P,C,B,digest(raw))
        return f.FullClient(self.root,s,view,self.credential,10),graph,target_raw

    def test_six_posts_and_redundant_retained(self):
        c,g,t=self.fixture()
        self.assertEqual(c.start()['status'],'WAITING_FOR_FULL_ORIGINALS')
        result=c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full','incremental','repair','final-full'])
        self.assertEqual(result['status'],'CLIENT_FULL_CHAIN_PASS_AWAITING_ORIGINALS')
        self.assertEqual(result['remaining_missing'],0)
        self.assertEqual(len(result['final_findings']),1)
        self.assertFalse(result['formal_pair_acceptance'])
        self.assertFalse(result['header_probe_originals_verified'])
        self.assert_no_credential()
        with self.assertRaises(ValueError):c.finish(g,digest(g),t,digest(t))
        self.assertEqual(len(self.posts),6)

    def test_wrong_baseline_stops_after_draft(self):
        c,_,_=self.fixture('pair')
        with self.assertRaises(ValueError):c.start()
        self.assertEqual(self.posts,['draft'])

    def test_wrong_baked_blob_stops_first_full(self):
        c,_,_=self.fixture('baked')
        with self.assertRaises(ValueError):c.start()
        self.assertEqual(self.posts,['draft','baseline-full'])

    def assert_bad_base_rejected(self,wrong):
        c,_,_=self.fixture(wrong)
        with self.assertRaisesRegex(ValueError,'^FULL_MISSING_SET_MISMATCH
        c,g,t=self.fixture('verdict');c.start()
        with self.assertRaises(ValueError):c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full','incremental','repair'])

    def test_peer_audit_rejects_unfinished_campaign(self):
        c,g,t=self.fixture()
        record(self.root/'start.json',c.start())
        raw=session(M,c.s['ports'])
        for n,value in zip(f.FIELDS,(raw,M,P,C,B)):
            path=self.root/'inputs'/n
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(value)
        record(self.root/'inputs/pin.json',{'session_sha256':digest(raw)})
        with self.assertRaises(FileNotFoundError):
            f.verify_peer(self.root,self.root/'peer',self.root.parent/'receipt.json')


class RebuildOriginals(unittest.TestCase):
    def fixture(self):
        prefix='repair/runtime/output/evidence/'
        raw={}
        def put(n,b):
            raw[prefix+n]=b
        verdict={'accepted':True,'profile_sha256':f.CANON_SHA,'success_scope':f.PRODUCTS,
                 'checks':{k:True for k in f.CHECKS}}
        put('validation.json',canonical(verdict))
        log=b'cc compile and link\nar create library\n'
        for name,argv,stdout in (
            ('control-build',['make','all'],log),('control-clean',['make','clean'],b''),
            ('clean',['make','clean'],b''),('build',['make','all'],log),
            ('empty-stdin',['./toml_json'],b'{}\n'),('header-rebuild',['make','all'],log)):
            put(name+'.command.json',canonical({'argv':argv,'stdin_hex':''}))
            put(name+'.exit.txt',b'0\n')
            put(name+'.stdout',stdout)
            put(name+'.stderr',b'')
        probe={'path':'toml.h','argv':['make','all'],'commands':log.decode().splitlines(),
               'before_mtime_ns':{n:1 for n in f.PRODUCTS},'after_mtime_ns':{n:2 for n in f.PRODUCTS}}
        put('header-probe.json',canonical(probe))
        return prefix,raw,verdict,probe

    def test_originals_match_and_timestamps_advance(self):
        _,raw,v,probe=self.fixture()
        self.assertEqual(f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v),probe)

    def test_reject_one_unchanged_product(self):
        prefix,raw,v,probe=self.fixture()
        probe['after_mtime_ns']['libtoml.a']=1
        raw[prefix+'header-probe.json']=canonical(probe)
        with self.assertRaises(ValueError):
            f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)

    def test_reject_wrong_stdout_or_command(self):
        for name,value in (
            ('empty-stdin.stdout',b'{}'),('empty-stdin.stderr',b'error'),
            ('header-rebuild.stdout',b'no rebuild\n'),
            ('header-rebuild.command.json',canonical({'argv':['make','clean','all'],'stdin_hex':''}))):
            prefix,raw,v,_=self.fixture()
            raw[prefix+name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):
                f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)
):
            c.start()
        self.assertEqual(self.posts,['draft','baseline-full'])

    def test_zero_baseline_rejected(self):
        self.assert_bad_base_rejected('base-zero')

    def test_baseline_missing_edge_rejected(self):
        self.assert_bad_base_rejected('base-fewer')

    def test_baseline_extra_edge_rejected(self):
        self.assert_bad_base_rejected('base-extra')

    def test_baseline_wrong_edge_same_count_rejected(self):
        self.assert_bad_base_rejected('base-wrong-edge')

    def test_target_missing_edge_rejected(self):
        c,_,_=self.fixture('target-missing')
        with self.assertRaisesRegex(ValueError,'^FULL_MISSING_SET_MISMATCH
        c,g,t=self.fixture('verdict');c.start()
        with self.assertRaises(ValueError):c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full','incremental','repair'])

    def test_peer_audit_rejects_unfinished_campaign(self):
        c,g,t=self.fixture()
        record(self.root/'start.json',c.start())
        raw=session(M,c.s['ports'])
        for n,value in zip(f.FIELDS,(raw,M,P,C,B)):
            path=self.root/'inputs'/n
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(value)
        record(self.root/'inputs/pin.json',{'session_sha256':digest(raw)})
        with self.assertRaises(FileNotFoundError):
            f.verify_peer(self.root,self.root/'peer',self.root.parent/'receipt.json')


class RebuildOriginals(unittest.TestCase):
    def fixture(self):
        prefix='repair/runtime/output/evidence/'
        raw={}
        def put(n,b):
            raw[prefix+n]=b
        verdict={'accepted':True,'profile_sha256':f.CANON_SHA,'success_scope':f.PRODUCTS,
                 'checks':{k:True for k in f.CHECKS}}
        put('validation.json',canonical(verdict))
        log=b'cc compile and link\nar create library\n'
        for name,argv,stdout in (
            ('control-build',['make','all'],log),('control-clean',['make','clean'],b''),
            ('clean',['make','clean'],b''),('build',['make','all'],log),
            ('empty-stdin',['./toml_json'],b'{}\n'),('header-rebuild',['make','all'],log)):
            put(name+'.command.json',canonical({'argv':argv,'stdin_hex':''}))
            put(name+'.exit.txt',b'0\n')
            put(name+'.stdout',stdout)
            put(name+'.stderr',b'')
        probe={'path':'toml.h','argv':['make','all'],'commands':log.decode().splitlines(),
               'before_mtime_ns':{n:1 for n in f.PRODUCTS},'after_mtime_ns':{n:2 for n in f.PRODUCTS}}
        put('header-probe.json',canonical(probe))
        return prefix,raw,verdict,probe

    def test_originals_match_and_timestamps_advance(self):
        _,raw,v,probe=self.fixture()
        self.assertEqual(f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v),probe)

    def test_reject_one_unchanged_product(self):
        prefix,raw,v,probe=self.fixture()
        probe['after_mtime_ns']['libtoml.a']=1
        raw[prefix+'header-probe.json']=canonical(probe)
        with self.assertRaises(ValueError):
            f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)

    def test_reject_wrong_stdout_or_command(self):
        for name,value in (
            ('empty-stdin.stdout',b'{}'),('empty-stdin.stderr',b'error'),
            ('header-rebuild.stdout',b'no rebuild\n'),
            ('header-rebuild.command.json',canonical({'argv':['make','clean','all'],'stdin_hex':''}))):
            prefix,raw,v,_=self.fixture()
            raw[prefix+name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):
                f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)
):
            c.start()
        self.assertEqual(self.posts,['draft','baseline-full','target-full'])

    def test_final_missing_edge_rejected(self):
        c,g,t=self.fixture('final-missing')
        c.start()
        with self.assertRaisesRegex(ValueError,'^FULL_MISSING_SET_MISMATCH
        c,g,t=self.fixture('verdict');c.start()
        with self.assertRaises(ValueError):c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full','incremental','repair'])

    def test_peer_audit_rejects_unfinished_campaign(self):
        c,g,t=self.fixture()
        record(self.root/'start.json',c.start())
        raw=session(M,c.s['ports'])
        for n,value in zip(f.FIELDS,(raw,M,P,C,B)):
            path=self.root/'inputs'/n
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(value)
        record(self.root/'inputs/pin.json',{'session_sha256':digest(raw)})
        with self.assertRaises(FileNotFoundError):
            f.verify_peer(self.root,self.root/'peer',self.root.parent/'receipt.json')


class RebuildOriginals(unittest.TestCase):
    def fixture(self):
        prefix='repair/runtime/output/evidence/'
        raw={}
        def put(n,b):
            raw[prefix+n]=b
        verdict={'accepted':True,'profile_sha256':f.CANON_SHA,'success_scope':f.PRODUCTS,
                 'checks':{k:True for k in f.CHECKS}}
        put('validation.json',canonical(verdict))
        log=b'cc compile and link\nar create library\n'
        for name,argv,stdout in (
            ('control-build',['make','all'],log),('control-clean',['make','clean'],b''),
            ('clean',['make','clean'],b''),('build',['make','all'],log),
            ('empty-stdin',['./toml_json'],b'{}\n'),('header-rebuild',['make','all'],log)):
            put(name+'.command.json',canonical({'argv':argv,'stdin_hex':''}))
            put(name+'.exit.txt',b'0\n')
            put(name+'.stdout',stdout)
            put(name+'.stderr',b'')
        probe={'path':'toml.h','argv':['make','all'],'commands':log.decode().splitlines(),
               'before_mtime_ns':{n:1 for n in f.PRODUCTS},'after_mtime_ns':{n:2 for n in f.PRODUCTS}}
        put('header-probe.json',canonical(probe))
        return prefix,raw,verdict,probe

    def test_originals_match_and_timestamps_advance(self):
        _,raw,v,probe=self.fixture()
        self.assertEqual(f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v),probe)

    def test_reject_one_unchanged_product(self):
        prefix,raw,v,probe=self.fixture()
        probe['after_mtime_ns']['libtoml.a']=1
        raw[prefix+'header-probe.json']=canonical(probe)
        with self.assertRaises(ValueError):
            f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)

    def test_reject_wrong_stdout_or_command(self):
        for name,value in (
            ('empty-stdin.stdout',b'{}'),('empty-stdin.stderr',b'error'),
            ('header-rebuild.stdout',b'no rebuild\n'),
            ('header-rebuild.command.json',canonical({'argv':['make','clean','all'],'stdin_hex':''}))):
            prefix,raw,v,_=self.fixture()
            raw[prefix+name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):
                f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)
):
            c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full',
                                     'incremental','repair','final-full'])

    def test_wrong_validation_scope_stops_before_final(self):
        c,g,t=self.fixture('verdict');c.start()
        with self.assertRaises(ValueError):c.finish(g,digest(g),t,digest(t))
        self.assertEqual(self.posts,['draft','baseline-full','target-full','incremental','repair'])

    def test_peer_audit_rejects_unfinished_campaign(self):
        c,g,t=self.fixture()
        record(self.root/'start.json',c.start())
        raw=session(M,c.s['ports'])
        for n,value in zip(f.FIELDS,(raw,M,P,C,B)):
            path=self.root/'inputs'/n
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(value)
        record(self.root/'inputs/pin.json',{'session_sha256':digest(raw)})
        with self.assertRaises(FileNotFoundError):
            f.verify_peer(self.root,self.root/'peer',self.root.parent/'receipt.json')


class RebuildOriginals(unittest.TestCase):
    def fixture(self):
        prefix='repair/runtime/output/evidence/'
        raw={}
        def put(n,b):
            raw[prefix+n]=b
        verdict={'accepted':True,'profile_sha256':f.CANON_SHA,'success_scope':f.PRODUCTS,
                 'checks':{k:True for k in f.CHECKS}}
        put('validation.json',canonical(verdict))
        log=b'cc compile and link\nar create library\n'
        for name,argv,stdout in (
            ('control-build',['make','all'],log),('control-clean',['make','clean'],b''),
            ('clean',['make','clean'],b''),('build',['make','all'],log),
            ('empty-stdin',['./toml_json'],b'{}\n'),('header-rebuild',['make','all'],log)):
            put(name+'.command.json',canonical({'argv':argv,'stdin_hex':''}))
            put(name+'.exit.txt',b'0\n')
            put(name+'.stdout',stdout)
            put(name+'.stderr',b'')
        probe={'path':'toml.h','argv':['make','all'],'commands':log.decode().splitlines(),
               'before_mtime_ns':{n:1 for n in f.PRODUCTS},'after_mtime_ns':{n:2 for n in f.PRODUCTS}}
        put('header-probe.json',canonical(probe))
        return prefix,raw,verdict,probe

    def test_originals_match_and_timestamps_advance(self):
        _,raw,v,probe=self.fixture()
        self.assertEqual(f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v),probe)

    def test_reject_one_unchanged_product(self):
        prefix,raw,v,probe=self.fixture()
        probe['after_mtime_ns']['libtoml.a']=1
        raw[prefix+'header-probe.json']=canonical(probe)
        with self.assertRaises(ValueError):
            f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)

    def test_reject_wrong_stdout_or_command(self):
        for name,value in (
            ('empty-stdin.stdout',b'{}'),('empty-stdin.stderr',b'error'),
            ('header-rebuild.stdout',b'no rebuild\n'),
            ('header-rebuild.command.json',canonical({'argv':['make','clean','all'],'stdin_hex':''}))):
            prefix,raw,v,_=self.fixture()
            raw[prefix+name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):
                f.verify_rebuild_originals(raw.__getitem__,lambda n:strict_json(raw[n]),v)
