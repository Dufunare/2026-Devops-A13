"""Normal six-product B13 consumer; original frozen input and runtime are distinct.

No SSH/Docker administration, no network in preflight/audit, no fault or C8
replay.  The legacy B13 clients remain unchanged.
"""
import argparse
import difflib
import hashlib
import http.client
import json
import re
import uuid
from pathlib import Path

from b13_wire import (canonical, digest, strict_json, need, pin, json_file,
                      record, save, original_response, read_credential,
                      HASH, COMMIT, IMAGE, JOB, TRACE, CID)
from b13_sync_client import Client, findings, remote_path, ROLES

PROFILE_ID = 'b13-tomlc99-full-preview-v1'
RAW_SHA = '35be047ac40283e82be73db3d0993a1acacca4fd4766afa7e2ac6e7f78e00a72'
CANON_SHA = 'b051e3169de0d482692c18f35204bd54b19ebe32cc9cbfa4e5eef9d4ae5d4368'
CANDIDATE_SHA = '60d85982c0d07649a5506b567680728747cd8c981829c2cfec962fc64ee36340'
PROPOSED_SHA = '594afa399cc6b65332d1af26289645bc150a5d60acb7b654ad36bb60ba49fab4'
BASE = '592fc6f3d2463a58fe7f60b8d255ed242740bec0'
TARGET = 'b2dda5513fe4a7d250493528800fe425cae459a5'
REFERENCE_SOURCE = '01a8f140f00ce1f8564e2fd43dd84b9504bce113'
REFERENCE_BLOB = 'f1cd2e4d7a5fa72486bbe9d2ad901341ae6d4882'
PAIR = {
    'Dockerfile.broken.C1': '8e2d286f4cc0e2d634eb72a3d952712663f44e0acabcaf31134dcdad197bd94a',
    'Dockerfile.broken.proposed': PROPOSED_SHA,
    'Dockerfile.broken.effective': '1e2b1092d5eb3ee36a56e75d072964309865d8a4ba77fc858ff2df4f2c0fc1b7',
}
PRODUCTS = ['toml.o', 'libtoml.a', 'libtoml.so.1.0', 'toml_json', 'toml_cat', 'toml_sample']
FIELDS = ('session', 'manifest', 'profile', 'candidate', 'proposed')
REF = Path(__file__).resolve().parent / 'full_profile_inputs'
# Frozen C0 and C1 share a Makefile with four undeclared toml.h edges.
# C1 adds the include of toml_extra.h in toml.c. Keep all three verdicts
# exact; neither the observed report nor a peer's count sets expectations.
BASE_MISSING = {('MISSING', n, 'toml.h')
                for n in ('toml.o', 'toml_cat', 'toml_json', 'toml_sample')}
MISSING = BASE_MISSING | {('MISSING', 'toml.o', 'toml_extra.h')}
CHECKS = {'patch_applies', 'build', 'test', 'header_change', 'no_missing'}


def reference_manifest():
    raw = (REF/'manifest.json').read_bytes()
    blob = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    need(blob == REFERENCE_BLOB, 'REFERENCE_MANIFEST_GIT_BLOB_MISMATCH')
    return strict_json(raw)


def frozen_inputs(profile, candidate, proposed):
    for raw, size, sha, label in (
            (profile, 835, RAW_SHA, 'FROZEN_PROFILE'),
            (candidate, 649, CANDIDATE_SHA, 'FROZEN_CANDIDATE'),
            (proposed, 196, PROPOSED_SHA, 'FROZEN_PROPOSED_BASELINE')):
        need(len(raw) == size, label+'_SIZE_MISMATCH')
        pin(raw, sha, label)
    p = strict_json(profile)
    pin(canonical(p), CANON_SHA, 'FROZEN_CANONICAL_PROFILE')
    need(p['id'] == PROFILE_ID and p['products'] == PRODUCTS, 'FROZEN_PROFILE_SCOPE')
    expected = {('MISSING', t, d) for t, ds in p['missing_dependencies'].items() for d in ds}
    need(expected == MISSING, 'FROZEN_MISSING_SCOPE')
    effective = candidate.splitlines(keepends=True)[0] + b''.join(proposed.splitlines(keepends=True)[1:])
    pin(effective, PAIR['Dockerfile.broken.effective'], 'EFFECTIVE_BASELINE')
    return p


def load_full_inputs(session, manifest, profile, candidate, proposed, session_sha):
    pin(session, session_sha, 'SESSION')
    p = frozen_inputs(profile, candidate, proposed)
    s, m = strict_json(session), strict_json(manifest)
    need(set(s) == {'schema_version','scenario','service_source_sha','service_image_id',
         'job_id','trace_id','run_root','candidate_path','ports','manifest_sha256',
         'profile_raw_sha256','profile_canonical_sha256','candidate_sha256'},
         'SESSION_FIELDS_INVALID')
    need(s['schema_version']=='b13-sync-session-1' and s['scenario']=='normal'
         and COMMIT.fullmatch(s['service_source_sha']) and IMAGE.fullmatch(s['service_image_id'])
         and JOB.fullmatch(s['job_id']) and TRACE.fullmatch(s['trace_id']), 'SESSION_IDENTITY_INVALID')
    remote_path(s['run_root'],'/course/work')
    remote_path(s['candidate_path'],'/course/data')
    ports=s['ports']
    need(isinstance(ports,dict) and set(ports)==set(ROLES) and len(set(ports.values()))==4
         and all(type(v) is int and 1024<=v<=65535 for v in ports.values()), 'PORT_MAPPING_INVALID')
    pin(manifest,s['manifest_sha256'],'MANIFEST')
    need((s['profile_raw_sha256'],s['profile_canonical_sha256'],s['candidate_sha256'])
         ==(RAW_SHA,CANON_SHA,CANDIDATE_SHA),'SESSION_FROZEN_INPUT_MISMATCH')
    ref=reference_manifest()
    # Metadata such as support_status may be updated on deployment. Never
    # synthesize or rewrite the received manifest or the agreed session bytes.
    fixed=('schema_version','base','target','expected_output','build_timeout',
           'source_archive_sha256','base_files','target_files','project_id',
           'profile','profile_sha256','source_archive_project','source_archive',
           'image_files','candidate_sha256','baseline_pair','image_git_blobs')
    need(all(k in m and m[k]==ref[k] for k in fixed),'DEPLOYMENT_MANIFEST_FROZEN_FIELDS_MISMATCH')
    need(m['profile']==p and m['baseline_pair']==PAIR and (m['base'],m['target'])==(BASE,TARGET),
         'PROJECT_MANIFEST_BINDING_INVALID')
    if 'expected_missing' in m:
        need(findings(m['expected_missing'])==MISSING,'EXPECTED_MISSING_MISMATCH')
    # Only an in-memory view for the legacy full() expectation checker.
    # The unmodified received manifest stays in inputs/manifest.
    view=dict(m,expected_missing=[{'type':t,'target':n,'dependency':d} for t,n,d in sorted(MISSING)])
    return s,view


def exact_scope(result):
    rows=result['findings']
    findings(rows)
    need(result.get('whole_project_findings')==rows and result.get('success_scope')==PRODUCTS,
         'FULL_SCOPE_MISMATCH')
    observed=result.get('observed_targets')
    need(isinstance(observed,list) and len(observed)==len(PRODUCTS)
         and set(observed)==set(PRODUCTS),'SIX_OBSERVED_TARGETS_REQUIRED')
    inside=[f for f in rows if f['target'] in PRODUCTS]
    outside=[f for f in rows if f['target'] not in PRODUCTS]
    need(result.get('findings_by_scope')=={
        'in_scope':inside,'out_of_scope':outside,
        'in_scope_missing':sum(f['type']=='MISSING' for f in inside),
        'out_of_scope_missing':sum(f['type']=='MISSING' for f in outside)},
        'FULL_SCOPE_PARTITION_MISMATCH')


class FullClient(Client):
    def draft(self,response):
        image=super().draft(response)
        need(response['binding'].get('baseline_pair')==PAIR,'DRAFT_BASELINE_PAIR_MISMATCH')
        r=response['result']
        expected=dict(self.m['target_files'])
        expected['Dockerfile.broken']=PROPOSED_SHA
        need(r.get('input_sha256')==expected,'DRAFT_STAGED_SOURCE_MISMATCH')
        a=r['attempts']
        need(len(a)==2 and a[0].get('iteration')==1 and a[0].get('failure_class')=='MISSING_MAKE'
             and type(a[0].get('build_exit_code')) is int and a[0]['build_exit_code']!=0
             and a[1].get('iteration')==2 and a[1].get('build_exit_code')==0,
             'DRAFT_ATTEMPTS_MISMATCH')
        v=r['verification']
        need(v.get('actual_output')=='{}\n' and v.get('expected_output')=='{}'
             and v.get('exit_code')==0 and v.get('output_matches') is True
             and v['command'][-1]==image and not r.get('cleanup_warning'),'DRAFT_VERIFICATION_MISMATCH')
        return image

    def worker(self,response,status,operation,source=None):
        w=super().worker(response,status,operation,source)
        need(w.get('baked_source_sha256')=={n:self.m['target_files'][n] for n in self.m['image_files']}
             and w.get('baked_source_git_blobs')==self.m['image_git_blobs'],
             'WORKER_BAKED_SOURCE_MISMATCH')
        return w

    def full(self,response,side,final=False):
        if side == 'base' and not final:
            # The legacy client assumes a clean C0. Only this frozen six-
            # product profile has a nonempty baseline expectation. Retain
            # the same worker, binding and report checks without changing
            # the legacy client's target or final-recheck gates.
            self.worker(response,'SUCCEEDED','full',self.m['base_files'])
            result=response['result']
            need(result==response['payload'] and result['status']=='SUCCEEDED'
                 and result.get('profile_sha256')==self.m['profile_sha256']
                 and result['whole_project_findings']==result['findings'],
                 'FULL_RESULT_MISMATCH')
            missing={x for x in findings(result['findings']) if x[0]=='MISSING'}
            need(missing==BASE_MISSING,'FULL_MISSING_SET_MISMATCH')
        else:
            result=super().full(response,side,final)
        exact_scope(result)
        return result

    def good_and_final(self,image,refs,counter,children):
        # A normal, frozen six-POST campaign only. Validate the full-product
        # verdict before making the last POST.
        need(counter==5 and not children,'ONLY_NORMAL_FULL_CAMPAIGN')
        good=self.call('05-repair','mdfixer','repair',**refs)
        child=self.worker(good,'SUCCEEDED','validate',self.m['target_files'])['container_id']
        v=good['payload']
        need(v.get('accepted') is True and v.get('profile_sha256')==CANON_SHA
             and v.get('success_scope')==PRODUCTS and set(v.get('checks',{}))==CHECKS
             and all(x is True for x in v['checks'].values()),'SIX_PRODUCT_REPAIR_NOT_ACCEPTED')
        final=self.call('06-final-full','buildchecker','final-full')
        self.full(final,'target',True)
        ids=[original_response(self.out,k)['execution']['container_id']
             for k in ('02-baseline-full','03-target-full')]+[child,final['execution']['container_id']]
        need(len(set(ids))==4,'WORKER_CONTAINER_REUSED')
        result=self.summary('CLIENT_FULL_CHAIN_PASS_AWAITING_ORIGINALS',image,6)
        result.update(remaining_missing=0,visible_worker_ids=ids,
                      incremental_report_sha256=refs['report_sha256'],
                      incremental_payload_sha256=refs['payload_sha256'],
                      final_findings=final['result']['findings'],
                      observed_targets=PRODUCTS,header_probe_originals_verified=False,
                      reference_source=REFERENCE_SOURCE)
        return result


def peer_read(root,name):
    parts=name.split('/')
    need(all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and p not in ('.','..','.git') for p in parts),
         'PEER_PATH_INVALID')
    p=root.joinpath(*parts)
    need(p.is_file() and p.resolve()==p and not p.is_symlink(),'PEER_ORIGINAL_MISSING_'+name)
    return p.read_bytes()



def verify_rebuild_originals(read,obj,expected_verdict):
    """Require exact command records, stdout/exit, and six advancing mtimes."""
    validation='repair/runtime/output/evidence/'
    v=obj(validation+'validation.json')
    need(v==expected_verdict and v['accepted'] is True and v['profile_sha256']==CANON_SHA
         and v['success_scope']==PRODUCTS and set(v['checks'])==CHECKS
         and all(x is True for x in v['checks'].values()),'VALIDATION_ORIGINAL_MISMATCH')
    def command(label,argv):
        need(obj(validation+label+'.command.json')=={'argv':argv,'stdin_hex':''}
             and read(validation+label+'.exit.txt')==b'0\n','COMMAND_ORIGINAL_MISMATCH_'+label)
        return read(validation+label+'.stdout'),read(validation+label+'.stderr')
    control,_=command('control-build',['make','all'])
    command('control-clean',['make','clean'])
    command('clean',['make','clean'])
    build,_=command('build',['make','all'])
    stdout,stderr=command('empty-stdin',['./toml_json'])
    rebuilt,_=command('header-rebuild',['make','all'])
    probe=obj(validation+'header-probe.json')
    need(stdout==b'{}\n' and stderr==b'' and control==build==rebuilt
         and probe['path']=='toml.h' and probe['argv']==['make','all']
         and probe['commands']==rebuilt.decode().splitlines()
         and set(probe['before_mtime_ns'])==set(PRODUCTS)==set(probe['after_mtime_ns'])
         and all(type(probe['before_mtime_ns'][n]) is int and type(probe['after_mtime_ns'][n]) is int
                 and probe['after_mtime_ns'][n]>probe['before_mtime_ns'][n]>0 for n in PRODUCTS),
         'SIX_PRODUCT_HEADER_REBUILD_MISMATCH')
    return probe


def strict_peer_array(raw, *, singleton=False):
    """Read nonempty original arrays of JSON objects without relaxing HTTP parsing."""
    def pairs(items):
        result={}
        for key,value in items:
            need(key not in result,'DUPLICATE_JSON_KEY')
            result[key]=value
        return result
    def bad_constant(_):
        raise ValueError('NONFINITE_JSON')
    value=json.loads(raw,object_pairs_hook=pairs,parse_constant=bad_constant)
    need(isinstance(value,list) and bool(value)
         and all(isinstance(row,dict) for row in value),
         'JSON_NONEMPTY_OBJECT_ARRAY_REQUIRED')
    if singleton:
        need(len(value)==1,'JSON_SINGLE_INSPECT_OBJECT_REQUIRED')
    return value


def verify_worker_inspect(info,cid,image,owner):
    """Require explicit empty mounts and the original worker identity/isolation."""
    need(info['Id']==cid and info['Image']==image
         and info['Config']['Labels'].get('b13.e14.operation')==owner
         and info.get('Mounts')==[] and info['HostConfig']['NetworkMode']=='none',
         'WORKER_INSPECT_IDENTITY_OR_ISOLATION_MISMATCH')


def verify_peer(out,peer,receipt):
    """Check required originals under the exact server job root (no networking).

    The outer archive SHA/manifest and server role logs still need bilateral
    verification. This function does not claim live daemon access.
    """
    out,peer=Path(out).resolve(),Path(peer).resolve()
    receipt=Path(receipt).resolve()
    need(not receipt.is_relative_to(out) and not receipt.is_relative_to(peer)
         and not receipt.exists(),'RECEIPT_MUST_BE_NEW_AND_OUTSIDE_ORIGINALS')
    raw=[(out/'inputs'/k).read_bytes() for k in FIELDS]
    s,m=load_full_inputs(*raw,json_file(out/'inputs/pin.json')['session_sha256'])
    done=json_file(out/'finish.json')
    need(done['status']=='CLIENT_FULL_CHAIN_PASS_AWAITING_ORIGINALS'
         and done['job_id']==s['job_id'] and done['trace_id']==s['trace_id'],'NO_COMPLETED_CLIENT')
    c=FullClient(out,s,m,None)
    read=lambda n:peer_read(peer,n)
    obj=lambda n:strict_json(read(n))
    arr=lambda n:strict_peer_array(read(n))
    inspect=lambda n:strict_peer_array(read(n),singleton=True)[0]
    draft=original_response(out,'01-draft')
    image=c.draft(draft)
    need(obj('draft/binding.json')==draft['binding'] and obj('draft/result.json')==draft['result'],
         'DRAFT_ORIGINAL_MISMATCH')
    need(obj('draft/baseline-pair.json')==dict(PAIR,candidate_sha256=CANDIDATE_SHA),
         'BASELINE_PAIR_ORIGINAL_MISMATCH')
    pin(read('draft/project/Dockerfile.broken'),PROPOSED_SHA,'STAGED_BASELINE')
    pin(read('draft/iter-01/Dockerfile'),PAIR['Dockerfile.broken.effective'],'EFFECTIVE_BASELINE')
    pin(read('draft/iter-02/Dockerfile'),CANDIDATE_SHA,'CANDIDATE_ORIGINAL')
    need(inspect('draft/iter-02/image-inspect.json')['Id']==image
         and read('draft/verify.log')==b'{}\n' and read('draft/verify-stderr.log')==b'',
         'DRAFT_ORIGINAL_VERIFICATION_MISMATCH')
    # Recompute all original POST request hashes and compare the exact body
    # to the independently pinned session, input and preceding report refs.
    common={k:m[k] for k in ('project_id','base','target','profile','profile_sha256','candidate_sha256')}
    common.update(protocol='member2-e14-1',job_id=s['job_id'],trace_id=s['trace_id'])
    root=s['run_root']+'/jobs/'+s['job_id']
    def request(label,role,name,side='target',use_image=True,**extra):
        folder=out/'wire'/label
        raw=(folder/'request.body').read_bytes()
        meta=json_file(folder/'request.json')
        need(meta.get('method')=='POST' and meta.get('path')=='/v1/run'
             and meta.get('loopback_port')==s['ports'][role]
             and meta.get('body_sha256')==digest(raw),'CLIENT_REQUEST_ORIGINAL_MISMATCH')
        body=dict(common,project=root+'/'+side,out=root+'/'+name,**extra)
        if use_image:
            body['image_id']=image
        need(strict_json(raw)==body,'CLIENT_REQUEST_BINDING_MISMATCH_'+label)
    handoff=json_file(out/'handoff/hashes.json')
    graph_sha=digest((out/'handoff/actual-graph.json').read_bytes())
    finding_sha=digest((out/'handoff/findings.json').read_bytes())
    need(handoff=={'baseline_graph_sha256':graph_sha,'target_findings_sha256':finding_sha},
         'HANDOFF_HASH_MISMATCH')
    inc_refs=c.incremental_refs(original_response(out,'04-incremental'))
    request('01-draft','draft','draft',use_image=False,candidate=s['candidate_path'],build_timeout=m['build_timeout'])
    request('02-baseline-full','buildchecker','baseline-full','base')
    request('03-target-full','buildchecker','target-full')
    request('04-incremental','echecker','incremental',base_project=root+'/base',
            baseline_graph=root+'/baseline-full/actual-graph.json',baseline_graph_sha256=graph_sha,
            target_findings=root+'/target-full/findings.json',target_findings_sha256=finding_sha)
    request('05-repair','mdfixer','repair',**inc_refs)
    request('06-final-full','buildchecker','final-full')
    # Verify the actual server-side original graph/findings bytes used in POST4.
    for n,local in [('baseline-full/actual-graph.json','actual-graph.json'),
                    ('target-full/findings.json','findings.json')]:
        need(read(n)==(out/'handoff'/local).read_bytes(),'FULL_HANDOFF_ORIGINAL_MISMATCH')
    responses={n:original_response(out,label) for n,label in (
        ('baseline-full','02-baseline-full'),('target-full','03-target-full'),
        ('repair','05-repair'),('final-full','06-final-full'))}
    base=c.full(responses['baseline-full'],'base')
    target=c.full(responses['target-full'],'target')
    final=c.full(responses['final-full'],'target',True)
    for n,v in responses.items():
        need(obj(n+'/role-result.json')==v,'ROLE_ORIGINAL_MISMATCH_'+n)
        if n!='repair':
            need(obj(n+'/findings.json')==v['result'],'FULL_ORIGINAL_MISMATCH_'+n)
    refs=c.incremental_refs(original_response(out,'04-incremental'))
    envraw=pin(read('incremental/incremental-check.json'),refs['report_sha256'],'INCREMENTAL_REPORT')
    praw=pin(read('incremental/incremental-report.json'),refs['payload_sha256'],'INCREMENTAL_PAYLOAD')
    env,payload=strict_json(envraw),strict_json(praw)
    need(all(env.get(k)==v for k,v in {'schema_version':'e11e12-1','kind':'incremental-check',
         'status':'SUCCEEDED','commit':TARGET,'job_id':s['job_id'],'trace_id':s['trace_id'],
         'profile_sha256':CANON_SHA,'image_id':image,'execution_environment':'draft-image'}.items())
         and env['data']==payload and env['artifacts']==[{
             'uri':'artifact://'+s['job_id']+'/incremental-report.json','sha256':digest(praw),'bytes':len(praw)}],
         'INCREMENTAL_ENVELOPE_MISMATCH')
    need(payload['commit']==TARGET and payload['profile']==PROFILE_ID and payload['profile_sha256']==CANON_SHA
         and set(payload['actual'])==set(PRODUCTS) and set(payload['declared'])==set(PRODUCTS)
         and findings(payload['findings'])==findings(target['findings']),'INCREMENTAL_FULL_MISMATCH')
    cache=obj('incremental/baseline-cache.json')
    graph=arr('baseline-full/actual-graph.json')
    projected={t:sorted({e['dependency'] for e in graph if e['target']==t}) for t in PRODUCTS}
    need(cache['commit']==BASE and cache['profile_sha256']==CANON_SHA and cache['actual']==projected
         and findings(cache['findings'])==findings(base['findings']),'BASELINE_CACHE_MISMATCH')

    # Original six real worker records, rather than merely four visible IDs.
    paths=[('baseline-full/runtime','full',m['base_files'],responses['baseline-full']),
           ('target-full/runtime','full',m['target_files'],responses['target-full']),
           ('incremental/baseline-runtime','scan',m['base_files'],None),
           ('incremental/target-runtime','scan',m['target_files'],None),
           ('repair/runtime','validate',m['target_files'],responses['repair']),
           ('final-full/runtime','full',responses['final-full']['execution']['input_source_sha256'],responses['final-full'])]
    ids=[]
    for prefix,operation,src,reply in paths:
        w=obj(prefix+'/execution.json')
        worker=obj(prefix+'/output/response.json')
        need(w['operation']==operation and w['profile_sha256']==CANON_SHA
             and w['image_id']==image==w['actual_container_image'] and w['container_exit_code']==0
             and w['input_source_sha256']==src
             and w['baked_source_sha256']=={n:m['target_files'][n] for n in m['image_files']}
             and w['baked_source_git_blobs']==m['image_git_blobs']
             and CID.fullmatch(w['container_id']),'WORKER_ORIGINAL_MISMATCH_'+prefix)
        if reply is not None:
            need(w==reply['execution'] and worker['payload']==reply['payload'],'WORKER_HTTP_MISMATCH_'+prefix)
        else:
            need(worker['payload']==(cache if prefix.endswith('baseline-runtime') else payload),
                 'SCAN_PAYLOAD_ORIGINAL_MISMATCH')
        need(worker['status']=='SUCCEEDED' and worker['profile_sha256']==CANON_SHA
             and worker['operation']==operation and worker['input_source_sha256']==src
             and worker['baked_source_sha256']==w['baked_source_sha256']
             and worker['baked_source_git_blobs']==w['baked_source_git_blobs'],'WORKER_OUTPUT_MISMATCH')
        cleanup=obj(prefix+'/cleanup.json')
        cid=w['container_id']; owner=w['ownership_label']
        need(re.fullmatch(r'[0-9a-f]{32}',owner) and cleanup['ownership_label']==owner
             and cleanup['removed']==[cid] and cleanup['verified_no_owned_containers'] is True
             and not cleanup.get('error'),'WORKER_CLEANUP_MISMATCH')
        # Raw two Docker inspect observations: never trust only the witness.
        entries=sorted((peer/prefix).glob('*-inspect.command.json'))
        matching=[]
        for cmd in entries:
            name=cmd.name.removesuffix('.command.json')
            if obj(prefix+'/'+cmd.name)['argv']==['docker','inspect',cid]:
                need(obj(prefix+'/'+name+'.exit.json')['exit_code']==0,'INSPECT_COMMAND_FAILED')
                matching.append(inspect(prefix+'/'+name+'.stdout.log'))
        # A third inspect may be from the cleanup loop; first two are
        # create/pre-start and exited/post-start observations.
        need(len(matching)>=2,'WORKER_INSPECT_ORIGINALS_MISSING')
        for info in matching:
            verify_worker_inspect(info,cid,image,owner)
        need(matching[0]['State']['Status']=='created' and matching[1]['State']['Status']=='exited'
             and matching[1]['State']['ExitCode']==0,'WORKER_INSPECT_STATE_MISMATCH')
        commands=[]
        for cmd in sorted((peer/prefix).glob('*.command.json')):
            name=cmd.name.removesuffix('.command.json')
            argv=obj(prefix+'/'+cmd.name)['argv']
            if argv in (['docker','start','--attach',cid],['docker','rm','-f',cid]):
                need(obj(prefix+'/'+name+'.exit.json')['exit_code']==0,'WORKER_COMMAND_FAILED')
                commands.append(argv[1])
        need(commands==['start','rm'],'WORKER_START_REMOVE_ORIGINAL_MISSING')
        ids.append(cid)
    need(len(set(ids))==6,'WORKER_CONTAINER_REUSED')

    validation='repair/runtime/output/evidence/'
    verify_rebuild_originals(read,obj,responses['repair']['payload'])
    # Verify exact permitted Makefile byte delta and accepted writeback.
    before=pin(read('target-full/project/Makefile'),m['target_files']['Makefile'],'BEFORE_MAKEFILE')
    after=read('repair/runtime/output/accepted.Makefile')
    expected=before
    for old,new in ((b'\ntoml.o: toml.c\n',b'\ntoml.o: toml.c toml.h toml_extra.h\n'),
                    (b'\n$(EXEC): $(LIB)\n',b'\n$(EXEC): $(LIB)\n$(EXEC): .EXTRA_PREREQS = toml.h\n')):
        need(expected.count(old)==1,'FROZEN_MAKEFILE_RULE_MISMATCH')
        expected=expected.replace(old,new)
    patch=''.join(difflib.unified_diff(before.decode().splitlines(True),expected.decode().splitlines(True),
                'a/Makefile','b/Makefile')).encode()
    need(after==expected and read('repair/candidate.patch')==patch
         and responses['final-full']['execution']['input_source_sha256']['Makefile']==digest(after)
         and read('target/Makefile')==after,'PATCH_OR_WRITEBACK_MISMATCH')
    full_recheck=obj(validation+'recheck.json')
    need(full_recheck['status']=='SUCCEEDED' and set(full_recheck['observed_targets'])==set(PRODUCTS)
         and not any(f[0]=='MISSING' for f in findings(full_recheck['findings'])),
         'VALIDATION_FULL_RECHECK_MISMATCH')
    result={'status':'FULL_PEER_REQUIRED_ORIGINALS_PASS','job_id':s['job_id'],'trace_id':s['trace_id'],
            'profile_sha256':CANON_SHA,'draft_image_id':image,'workers_verified':ids,
            'remaining_missing':0,'rebuilt_products':PRODUCTS,'full_final_findings':final['findings'],
            'formal_pair_acceptance':False,'outer_archive_and_bilateral_review_required':True,
            'scope':'offline required-original checks; not an independent live daemon observation'}
    record(receipt,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='phase',required=True)
    for phase in ('preflight','start'):
        q=sub.add_parser(phase)
        for n in FIELDS:
            q.add_argument('--'+n,type=Path,required=True)
        q.add_argument('--session-sha256',required=True)
        if phase=='start':
            q.add_argument('--out',type=Path,required=True)
            q.add_argument('--http-timeout',type=int,default=2000)
    q=sub.add_parser('finish')
    for n in ('graph','findings'):
        q.add_argument('--'+n,type=Path,required=True)
        q.add_argument('--'+n+'-sha256',required=True)
    q.add_argument('--out',type=Path,required=True)
    q.add_argument('--http-timeout',type=int,default=2000)
    q=sub.add_parser('audit')
    q.add_argument('--out',type=Path,required=True)
    q.add_argument('--peer-job',type=Path,required=True)
    q.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    if a.phase=='audit':
        print(canonical(verify_peer(a.out,a.peer_job,a.receipt)).decode())
        return
    if a.phase in ('preflight','start'):
        raw=[getattr(a,n).read_bytes() for n in FIELDS]
        s,m=load_full_inputs(*raw,a.session_sha256)
        if a.phase=='preflight':
            print(canonical({'status':'FULL_INPUT_PREFLIGHT_PASS','job_id':s['job_id'],
                  'trace_id':s['trace_id'],'profile_sha256':CANON_SHA,
                  'network_used':False,'formal_pair_acceptance':False}).decode())
            return
        a.out.mkdir(parents=True,exist_ok=False)
        for n,v in zip(FIELDS,raw):
            save(a.out/'inputs'/n,v)
        record(a.out/'inputs/pin.json',{'session_sha256':a.session_sha256})
    else:
        raw=[(a.out/'inputs'/n).read_bytes() for n in FIELDS]
        s,m=load_full_inputs(*raw,json_file(a.out/'inputs/pin.json')['session_sha256'])
        prior=json_file(a.out/'start.json')
        need(prior['status']=='WAITING_FOR_FULL_ORIGINALS' and prior['job_id']==s['job_id']
             and prior['trace_id']==s['trace_id'] and not (a.out/'finish.json').exists()
             and not (a.out/'wire/04-incremental').exists(),'FINISH_NOT_READY_OR_ALREADY_ATTEMPTED')
    client=FullClient(a.out,s,m,read_credential(),a.http_timeout)
    try:
        if a.phase=='start':
            result=client.start()
        else:
            result=client.finish(a.graph.read_bytes(),a.graph_sha256,a.findings.read_bytes(),a.findings_sha256)
        record(a.out/(a.phase+'.json'),result)
        print(canonical(result).decode())
    except (ValueError,KeyError,TypeError,OSError,http.client.HTTPException) as exc:
        # Do not put peer-provided strings or authentication material in error records.
        record(a.out/('failure-'+uuid.uuid4().hex+'.json'),{'status':'FAIL','phase':a.phase,
               'error_type':type(exc).__name__,'note':'Preserve wire originals; reconcile before any retry'})
        raise SystemExit('B13_FULL_CLIENT_FAILED: '+type(exc).__name__)


if __name__=='__main__':
    main()
