#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Independent .bnr decoder / re-encoder / s-expr printer, stdlib only. usage: bnrdec.py f.bnr graph.json inventory.md"""
import sys, json, struct, re, heapq
from collections import Counter
M=0xffffffff
IV=[0x6A09E667,0xBB67AE85,0x3C6EF372,0xA54FF53A,0x510E527F,0x9B05688C,0x1F83D9AB,0x5BE0CD19]
PERM=[2,6,3,10,7,0,4,13,1,11,12,5,9,14,15,8]
def compress(cv,m,ctr,bl,fl):
    v=cv[:8]+IV[:4]+[ctr&M,ctr>>32,bl,fl]
    def g(a,b,c,d,x,y):
        v[a]=(v[a]+v[b]+x)&M; t=v[d]^v[a]; v[d]=(t>>16|t<<16)&M
        v[c]=(v[c]+v[d])&M; t=v[b]^v[c]; v[b]=(t>>12|t<<20)&M
        v[a]=(v[a]+v[b]+y)&M; t=v[d]^v[a]; v[d]=(t>>8|t<<24)&M
        v[c]=(v[c]+v[d])&M; t=v[b]^v[c]; v[b]=(t>>7|t<<25)&M
    for r in range(7):
        g(0,4,8,12,m[0],m[1]);g(1,5,9,13,m[2],m[3]);g(2,6,10,14,m[4],m[5]);g(3,7,11,15,m[6],m[7])
        g(0,5,10,15,m[8],m[9]);g(1,6,11,12,m[10],m[11]);g(2,7,8,13,m[12],m[13]);g(3,4,9,14,m[14],m[15])
        m=[m[i] for i in PERM]
    return [v[i]^v[i+8] for i in range(8)]
def words(b): return list(struct.unpack('<16I',b.ljust(64,b'\0')))
def chunk(b,i,root):
    cv=IV; bs=[b[j:j+64] for j in range(0,len(b),64)] or [b'']
    for k,x in enumerate(bs):
        f=(1 if k==0 else 0)|((2|(8 if root else 0)) if k==len(bs)-1 else 0)
        cv=compress(cv,words(x),i,len(x),f)
    return cv
def tree(b,i,root):
    if len(b)<=1024: return chunk(b,i,root)
    n=(len(b)-1)//1024; p=1
    while p*2<=n: p*=2
    return compress(IV,tree(b[:p*1024],i,False)+tree(b[p*1024:],i+p,False),0,64,4|(8 if root else 0))
def blake3(b): return struct.pack('<8I',*tree(b,0,True))
assert blake3(b'').hex().startswith('af1349b9f5f9a1a6')

class R:
    def __init__(s,b): s.b=b; s.p=0
    def take(s,n):
        assert s.p+n<=len(s.b),'eof'; x=s.b[s.p:s.p+n]; s.p+=n; return x
    def u8(s): return s.take(1)[0]
    def u16(s): return struct.unpack('<H',s.take(2))[0]
    def u32(s): return struct.unpack('<I',s.take(4))[0]
    def u64(s): return struct.unpack('<Q',s.take(8))[0]
    def i64(s): return struct.unpack('<q',s.take(8))[0]
    def lp(s): return s.take(s.u32())
    def end(s): assert s.p==len(s.b),'trailing'
SIMPLE="stdout kv secret clock http mono stdin stderr log fs_root file dns net net_scoped conn listener public_rng key_rng nonce_counter ota tls sched tx rx env proc child args keystore window clipboard trust".split()
FAM={2:'pin',3:'pwm',4:'i2c',5:'spi',6:'audio',7:'led',8:'touch',9:'display',10:'dir'}
KEYS='ml_dsa_87 ed25519 aes_256_gcm hmac_sha256 hmac_sha384 hmac_sha512 ml_kem_1024 kdf_secret ecdsa_p384'.split()
PRIMS="add sub mul bitand eq lt str_eq str_concat i64_to_str not and or bytes_len bytes_eq bytes_concat bytes_at bytes_slice bytes_of_u8 str_as_bytes str_from_bytes bitor bitxor bitnot shl shr_u shr_s buf_new buf_of_bytes buf_len buf_get buf_set buf_write buf_read buf_freeze div_s rem_s div_u rem_u lt_u rotl rotr clz ctz popcnt".split()
CH="chan_new_t tx_dup_t rx_dup_t chan_send_t chan_recv_t tx_close_t rx_close_t chan_send_after_t gpio_watch_t touch_watch_t stdin_watch_t tx_close_t/2 rx_close_t/2".split()
EFF="io kv secret clock http fs net crypto hw raw sched proc env ui clipboard trust".split()
KIND="const prim bedrock gamma theta hole call inject match periph seq par spawn chan_typed".split()
def ty(r):
    t=r.u8()
    if t in(0,1,2,4,7): return {0:'i64',1:'bool',2:'str',4:'bytes',7:'buf'}[t]
    if t==3: return ('cap',3,r.u8())
    if t==6: return ('cap',6,r.u8(),r.u16())
    if t==8: return ('cap',8,r.u8(),ty(r))
    assert t==5,t
    return ('sum',[tys(r) for _ in range(r.u32())])
def tys(r): return [ty(r) for _ in range(r.u32())]
def fty(t):
    if isinstance(t,str): return t
    if t[0]=='sum': return '(sum '+' '.join('('+ftys(v)+')' for v in t[1])+')'
    if t[1]==3: return f'(cap {SIMPLE[t[2]]})'
    if t[1]==6 and t[2]==1: return '(cap key:'+KEYS[t[3]]+')'
    if t[1]==6 and t[2] in(11,12): return f"(cap {'tx' if t[2]==11 else 'rx'}:{SIMPLE[t[3]]})"
    if t[1]==6: return f'(cap {FAM[t[2]]}:{t[3]})'
    return f"(cap ({'tx_t' if t[2]==13 else 'rx_t'} {fty(t[3])}))"
def ftys(ts): return ' '.join(map(fty,ts))
def feff(e): return '['+' '.join(n for i,n in enumerate(EFF) if e>>i&1)+']'
class Prog: pass
def region(r,P,parent):
    rid=len(P.regions); g=dict(id=rid,parent=parent); P.regions.append(g)
    g['ao']=r.p; g['args']=tys(r); g['ro']=r.p; g['results']=tys(r); ids=[]
    def edge(kind,idx,port):
        s=(r.u8(),r.u32(),r.u16()); assert (r.u8(),r.u32(),r.u16())==(kind,idx,port),'dst slot'
        if s[0]==0: assert s[1]<len(g['args']) and s[2]==0; return ('a',rid,s[1])
        assert s[0]==1; return ('n',ids[s[1]],s[2])
    for rank in range(r.u32()):
        nid=len(P.nodes); n=dict(id=nid,kids=[]); P.nodes.append(n)
        k=n['k']=KIND[r.u8()]; n['po']=r.p; n['r']=rid; sub=lambda: n['kids'].append(region(r,P,nid))
        if k=='const':
            t=r.u8(); n['lit']=(t,[r.i64,r.u8,r.lp,r.lp][t]())
            if t==2: n['lit'][1].decode()  # the compiler rejects a str that is not UTF-8
        elif k=='prim': n['op']=PRIMS[r.u8()]
        elif k=='bedrock': n['cid']=r.lp().decode()
        elif k=='gamma': n['fwd']=tys(r); n['oto']=r.p; n['out']=tys(r); sub(); sub()
        elif k=='theta': n['oto']=r.p; n['out']=tys(r); sub()
        elif k in('call','spawn'):
            n['target']=r.take(32); n['at']=tys(r)
            if k=='call': n['oto']=r.p; n['out']=tys(r)
            n['eff']=r.u64()
        elif k=='inject': n['sum']=ty(r); n['tag']=r.u16(); n['out']=[n['sum']]
        elif k=='match':
            n['sum']=ty(r); n['fwd']=tys(r); n['oto']=r.p; n['out']=tys(r)
            for _ in n['sum'][1]: sub()
        elif k=='periph': n['cid']=r.lp().decode(); n['param']=r.u16()
        elif k=='seq': n['oto']=r.p; n['out']=tys(r)
        elif k=='par':
            n['br']=[(tys(r),tys(r)) for _ in range(r.u32())]; n['out']=[t for b in n['br'] for t in b[1]]
            for _ in n['br']: sub()
        elif k=='chan_typed':
            n['op']=r.u8(); n['st']=[r.u16() for _ in range({7:1,10:1,8:2,9:2}.get(n['op'],0))]; n['msg']=ty(r)
        else: raise ValueError(k)
        c=r.u32(); n['io']=r.p; n['in']=[edge(0,rank,i) for i in range(c)]
        ids.append(nid)
    g['nodes']=ids; c=r.u32(); assert c==len(g['results']); g['eo']=r.p; g['res']=[edge(1,i,0) for i in range(c)]
    for e in g['res']+[e for i in ids for e in P.nodes[i]['in']]:  # highest port used, for contracts we do not know
        if e[0]=='n': P.nodes[e[1]]['mp']=max(P.nodes[e[1]].get('mp',0),e[2])
    return rid
TAG=b'binaric-rvsdg-v0.13'
def obj(b):
    r=R(b); assert r.take(len(TAG))==TAG; P=Prog(); P.eff=r.u64(); P.regions=[]; P.nodes=[]
    region(r,P,None); r.end(); return P
# ---- re-encoder
def u32(x): return struct.pack('<I',x)
def ety(t):
    if isinstance(t,str): return bytes([{'i64':0,'bool':1,'str':2,'bytes':4,'buf':7}[t]])
    if t[0]=='sum': return b'\5'+u32(len(t[1]))+b''.join(map(etys,t[1]))
    return bytes([t[1],t[2]])+({3:lambda:b'',6:lambda:struct.pack('<H',t[3]),8:lambda:ety(t[3])}[t[1]]())
def etys(ts): return u32(len(ts))+b''.join(map(ety,ts))
def ereg(P,rid):
    g=P.regions[rid]; o=etys(g['args'])+etys(g['results'])+u32(len(g['nodes'])); rank={n:i for i,n in enumerate(g['nodes'])}
    def e(s,k,i,p): return (struct.pack('<BIH',0,s[2],0) if s[0]=='a' else struct.pack('<BIH',1,rank[s[1]],s[2]))+struct.pack('<BIH',k,i,p)
    for i,nid in enumerate(g['nodes']):
        n=P.nodes[nid]; k=n['k']; o+=bytes([KIND.index(k)]); lp=lambda b:u32(len(b))+b
        if k=='const': t,v=n['lit']; o+=bytes([t])+(struct.pack('<q',v) if t==0 else bytes([v]) if t==1 else lp(v))
        elif k=='prim': o+=bytes([PRIMS.index(n['op'])])
        elif k=='bedrock': o+=lp(n['cid'].encode())
        elif k=='periph': o+=lp(n['cid'].encode())+struct.pack('<H',n['param'])
        elif k=='gamma': o+=etys(n['fwd'])+etys(n['out'])
        elif k in('theta','seq'): o+=etys(n['out'])
        elif k=='call': o+=n['target']+etys(n['at'])+etys(n['out'])+struct.pack('<Q',n['eff'])
        elif k=='spawn': o+=n['target']+etys(n['at'])+struct.pack('<Q',n['eff'])
        elif k=='inject': o+=ety(n['sum'])+struct.pack('<H',n['tag'])
        elif k=='match': o+=ety(n['sum'])+etys(n['fwd'])+etys(n['out'])
        elif k=='par': o+=u32(len(n['br']))+b''.join(etys(a)+etys(b) for a,b in n['br'])
        else: o+=bytes([n['op']])+b''.join(struct.pack('<H',w) for w in n['st'])+ety(n['msg'])
        for c in n['kids']: o+=ereg(P,c)
        o+=u32(len(n['in']))+b''.join(e(s,0,i,p) for p,s in enumerate(n['in']))
    return o+u32(len(g['res']))+b''.join(e(s,1,i,0) for i,s in enumerate(g['res']))
# ---- container
def names(b):
    r=R(b); x=[(r.lp().decode(),r.take(32)) for _ in range(r.u32())]; r.end(); return x
def bundle(b):
    assert b[:8]==b'BINARIC\0'; bv,hv,sc=struct.unpack_from('<HIH',b,8); S={}; pos=16+18*sc
    for i in range(sc):
        k,o,l=struct.unpack_from('<HQQ',b,16+18*i); assert o==pos; S[k]=b[o:o+l]; pos+=l
    assert pos==len(b); r=R(S[2]); idx=[(r.take(32),r.u64(),r.u32()) for _ in range(r.u32())]; r.end()
    r=R(S[4]); imp=[([r.lp().decode() for _ in range(r.u32())],[r.lp().decode() for _ in range(r.u32())],r.u64()) for _ in range(r.u32())]; r.end()
    return bv,hv,S,idx,names(S[1]),names(S.get(0x8001,b'\0'*4)),imp
# ---- printer (needs output arity + surface name of ops: table read from inventory.md)
def load_ops(path):
    ops={}
    def arity(s):
        d=n=0; tok=False
        for c in s:
            if c=='(':
                if d==0: n+=1
                d+=1; tok=False
            elif c==')': d-=1
            elif c==' ': tok=False
            elif d==0 and not tok: n+=1; tok=True
        return n
    for l in open(path):
        c=[x.strip().strip('`') for x in re.split(r'(?<!\\)\|',l)[1:-1]]
        if len(c)==4 and c[0] in PRIMS: ops[c[0]]=(c[0],arity(c[2]))
        elif len(c)==7 and c[0].startswith('binaric.hw'): ops[c[0]]=(c[1],arity(c[4]))
        elif len(c)==6 and c[0].startswith('binaric.'): ops[c[0]]=(c[1],arity(c[3]))
    return ops
CHAR={0:2,1:2,2:2,5:1,6:1,7:2,8:2,9:2,10:2,11:2,12:2}
def linear(t): return t=='buf' or (not isinstance(t,str) and (t[0]=='cap' or any(linear(f) for v in t[1] for f in v)))
def nout(n,ops):
    if 'out' in n: return len(n['out'])
    if n['k']=='const': return 1
    if n['k']=='spawn': return 2
    if n['k']=='chan_typed': return CHAR.get(n['op']) or {3:3,4:4}[n['op']]-(linear(n['msg']) and {3:1,4:2}[n['op']])
    return ops.get(n.get('op') or n['cid'],(0,n.get('mp',0)+1))[1]
def esc(b):
    o='"'
    for c in b.decode():
        o+={'\\':'\\\\','"':'\\"','\n':'\\n','\r':'\\r','\t':'\\t'}.get(c) or (f'\\u{{{ord(c):x}}}' if ord(c)<32 or 127<=ord(c)<160 else c)
    return o+'"'
SAFE=lambda s: s.startswith('%') and len(s)>1 and not re.search(r'[\s()\[\]";]',s)
def show(P,known,dbg,ops):
    A={};O={}; ra=dbg.get('region_args',{}); no=dbg.get('node_outputs',{})
    def claim(used,pref,fb):
        if pref and SAFE(pref) and pref not in used: used.add(pref); return pref
        c=fb;k=0
        while c in used: c=f'{fb}_{k}';k+=1
        used.add(c); return c
    for g in P.regions:
        used=set()
        for i in range(len(g['args'])): A[g['id'],i]=claim(used,ra.get(f"{g['id']}:{i}"),f"%r{g['id']}_a{i}")
        for nid in g['nodes']:
            c=nout(P.nodes[nid],ops)
            for p in range(c): O[nid,p]=claim(used,no.get(f'{nid}:{p}'),f'%n{nid}' if c==1 else f'%n{nid}_{p}')
    v=lambda s: (A if s[0]=='a' else O)[s[1],s[2]]
    bind=lambda rid: ' '.join(f'({A[rid,i]} {fty(t)})' for i,t in enumerate(P.regions[rid]['args']))
    def body(rid,ind): return ''.join(stmt(P.nodes[n],ind)+'\n' for n in P.regions[rid]['nodes'])+' '*ind+'(results'+''.join(' '+v(s) for s in P.regions[rid]['res'])+')'
    def tgt(h): return '@'+known[h] if h in known else '#'+h.hex()
    def stmt(n,ind):
        c=nout(n,ops); l=O[n['id'],0] if c==1 else '('+' '.join(O[n['id'],p] for p in range(c))+')'
        a=' '.join(map(v,n['in'])); k=n['k']; sp=' '*ind; sa=' '+a if a else ''
        if k=='const':
            t,x=n['lit']; s=[f'i64 {x}',f"bool {'true' if x else 'false'}"][t] if t<2 else 'str '+esc(x) if t==2 else f'bytes #x"{x.hex()}"'
            e=f'(const {s})'
        elif k=='prim': e=f"(prim {n['op']} {a})"
        elif k=='bedrock': e=f"(bedrock {ops.get(n['cid'],(n['cid'],))[0]}{sa})"
        elif k=='periph': e=f"(periph {ops.get(n['cid'],(n['cid'],))[0]} {n['param']} {a})"
        elif k=='seq': e=f'(seq {a})'
        elif k=='inject': e=f"(inject {fty(n['sum'])} {n['tag']}{sa})"
        elif k=='call': e=f"(call {tgt(n['target'])} {feff(n['eff'])} ({ftys(n['at'])}) -> ({ftys(n['out'])}){sa})"
        elif k=='spawn': e=f"(spawn {tgt(n['target'])} {feff(n['eff'])} ({ftys(n['at'])}) {a})"
        elif k=='chan_typed': e=f"(typed {CH[n['op']]} {fty(n['msg'])}{''.join(f' {w}' for w in n['st'])} {a})"
        elif k in('gamma','match'):
            pre='%g' if k=='gamma' else '%m'
            cb=' '.join(f"({pre}{n['id']}_a{i} {fty(t)} {v(n['in'][1+i])})" for i,t in enumerate(n['fwd']))
            arms=[]
            for i,rid in enumerate(n['kids']):
                lab=f"branch {['false','true'][i]}" if k=='gamma' else f'arm {i}'
                arms.append(f"{sp}    ({lab} ({bind(rid)}) -> ({ftys(P.regions[rid]['results'])}) ; r{rid}\n{body(rid,ind+6)})")
            return f"{sp}({l}\n{sp}  ({k} {v(n['in'][0])} ({cb}) -> ({ftys(n['out'])})\n"+'\n'.join(arms)+'))'
        elif k=='theta':
            rid=n['kids'][0]; cb=' '.join(f"({A[rid,i]} {fty(t)} {v(n['in'][i])})" for i,t in enumerate(n['out']))
            return f"{sp}({l}\n{sp}  (theta ({cb}) ; r{rid}\n{body(rid,ind+4)}))"
        elif k=='par':
            o=f"{sp}({l}\n{sp}  (par"; off=0
            for rid,(ins,outs) in zip(n['kids'],n['br']):
                cb=' '.join(f"({A[rid,i]} {fty(t)} {v(n['in'][off+i])})" for i,t in enumerate(ins)); off+=len(ins)
                o+=f"\n{sp}    (branch ({cb}) -> ({ftys(outs)}) ; r{rid}\n{body(rid,ind+6)})"
            return o+'))'
        else: raise NotImplementedError(k)
        return f'{sp}({l} {e})'
    return f"(program {feff(P.eff)} ({bind(0)}) -> ({ftys(P.regions[0]['results'])}) ; r0\n{body(0,2)})"

def main(f,jf,inv):
    raw=open(f,'rb').read(); J=json.load(open(jf)); ops=load_ops(inv); ok=Counter(); bad=Counter()
    def ck(w,c,why=None):
        (ok if c else bad)[w]+=1
        if not c and bad[w]<3: print('  MISMATCH',w,why)
    bv,hv,S,idx,roots,nms,imp=bundle(raw); B=J['bundle']
    print('sections',{hex(k):len(v) for k,v in S.items()},'hash_version',hv,'objects',len(idx))
    ck('bundle_id',blake3(b'binaric-bundle-v1'+S[1]).hex()==B['bundle_id']); ck('hash_version',hv==B['hash_version'])
    ck('roots',[(n,h.hex()) for n,h in roots]==[(r['name'],r['hash']) for r in B['roots']])
    ck('names',[(n,h.hex()) for n,h in nms]==[(r['name'],r['hash']) for r in B['names']])
    ck('imports',[list(i) for i in imp]==[[r['imports'][k] for k in('contracts','entry_caps','effects')] for r in B['roots']])
    known={h:n for n,h in reversed(nms)}; known.update({h:n for n,h in reversed(roots)})
    dbg=json.loads(S[0x8006]) if 0x8006 in S else {}
    sg={s['hash']:s for s in J['subgraphs']}; ck('object set',{h.hex() for h,_,_ in idx}==set(sg))
    hist=Counter(); mx=Counter(); progs={}
    for h,o,l in idx:
        b=S[3][o:o+l]; s=sg[h.hex()]; ck('blake3',blake3(b)==h); P=progs[h]=obj(b); ck('re-encode == bytes',TAG+struct.pack('<Q',P.eff)+ereg(P,0)==b)
        ck('name',known.get(h)==s['name'],(known.get(h),s['name'])); ck('declared_effects',P.eff==s['declared_effects'])
        JR={r['id']:r for r in s['regions']}; ck('region ids+parents',{g['id']:g['parent'] for g in P.regions}=={i:r['parent_node'] for i,r in JR.items()})
        jn={n['id']:n for r in s['regions'] for n in r['nodes']}; ck('node ids',set(jn)==set(range(len(P.nodes))))
        for g in P.regions:
            r=JR[g['id']]; ck('region arg/result types',[fty(t) for t in g['args']]==[p['type'] for p in r['args']] and [fty(t) for t in g['results']]==[p['type'] for p in r['results']],(ftys(g['args']),[p['type'] for p in r['args']]))
            ck('region node order',g['nodes']==[n['id'] for n in r['nodes']])
            fe=lambda s: {'kind':'region_arg','region':s[1],'port':s[2]} if s[0]=='a' else {'kind':'node_out','node':s[1],'port':s[2]}
            mine=[(fe(s),{'kind':'node_in','node':n,'port':i}) for n in g['nodes'] for i,s in enumerate(P.nodes[n]['in'])]+[(fe(s),{'kind':'region_result','region':g['id'],'port':i}) for i,s in enumerate(g['res'])]
            key=lambda e: json.dumps(e,sort_keys=True); ck('edges',sorted(map(key,mine))==sorted(key((e['from'],e['to'])) for e in r['edges']))
            mx['nodes/region']=max(mx['nodes/region'],len(g['nodes']))
        for n in P.nodes:
            j=jn[n['id']]; k={'periph':'bedrock','chan_typed':'bedrock'}.get(n['k'],n['k']); hist[n['k']]+=1; ck('node kind',k==j['kind'],(k,j['kind']))
            ck('child regions',n['kids']==j.get('child_regions',[])); ck('output arity',nout(n,ops)==len(j['outputs']),(n['k'],n.get('cid')))
            if k=='prim': ck('prim name',n['op']==j['prim'])
            if n['k']=='bedrock': ck('contract id',n['cid']==j['contract_id'])
            if k in('call','spawn'): ck('call target',n['target'].hex()==j['call_target'])
            if k=='const' and n['lit'][0]==0: ck('i64 literal',str(n['lit'][1])==str(j['lit_value']),(n['lit'],j['lit_value']))
        ck('call_targets',{n['target'].hex() for n in P.nodes if 'target' in n}==set(s['call_targets']))
        t=show(P,known,dbg.get(h.hex(),{}),ops); ck('sexpr text',t==s['sexpr'],next(((i,t[max(0,i-60):i+60],s['sexpr'][max(0,i-60):i+60]) for i in range(min(len(t),len(s['sexpr']))) if t[i]!=s['sexpr'][i]),(len(t),len(s['sexpr']))))
        def dep(rid): return 1+max([dep(c) for n in P.regions[rid]['nodes'] for c in P.nodes[n]['kids']]or[0])
        for a,x in (('object bytes',l),('nodes/object',len(P.nodes)),('regions/object',len(P.regions)),('region depth',dep(0)),('sexpr bytes',len(t.encode()))): mx[a]=max(mx[a],x)
    print('kinds',dict(hist),'total nodes',sum(hist.values()),'edges',sum(len(n['in']) for P in progs.values() for n in P.nodes)+sum(len(g['res']) for P in progs.values() for g in P.regions)); print('max',dict(mx)); print('OK',dict(ok)); print('BAD',dict(bad))
if __name__=='__main__': main(*sys.argv[1:4])
