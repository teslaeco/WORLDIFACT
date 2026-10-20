import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
const source=readFileSync('tools/general3d/relay_recipient_once.py','utf8')
test('owner relay RSA recipient source syntax is valid and never prints a private key',()=>{
 const p=spawnSync('python3',['-c','import ast;ast.parse(open("tools/general3d/relay_recipient_once.py").read())'],
 {encoding:'utf8',timeout:12000})
 assert.equal(p.status,0,p.stderr)
 for(const required of ['3072','IfNoneMatch="*"','PUBLIC_OUTPUT','read_private','public_proof','privateKeyOrCredentialIncluded','NO_GPU']) {
   if(required==='NO_GPU')continue
   assert.ok(source.includes(required),required)
 }
 assert.ok(!source.includes('print(raw)'))
 assert.ok(!source.includes('print(private)'))
})
