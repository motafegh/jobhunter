// Portable retained-evidence verification only; no A2 or external services.
import { readFileSync, readdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

function utf8(s){const out=[];for(const c of s){const n=c.codePointAt(0);if(n<128)out.push(n);else if(n<2048)out.push(192|(n>>6),128|(n&63));else if(n<65536)out.push(224|(n>>12),128|((n>>6)&63),128|(n&63));else out.push(240|(n>>18),128|((n>>12)&63),128|((n>>6)&63),128|(n&63))}return Uint8Array.from(out)}

function canonical(value){if(value===null||typeof value!=="object")return JSON.stringify(value);if(Array.isArray(value))return "["+value.map(canonical).join(",")+"]";return "{"+Object.keys(value).sort().map(k=>JSON.stringify(k)+":"+canonical(value[k])).join(",")+"}"}

function check(condition,message){if(!condition)throw Error(message)}

function derive(fixtureText,replayText,receiptText,hash){
 const data=JSON.parse(fixtureText),observed=JSON.parse(replayText),receipt=JSON.parse(receiptText);
 check(hash(fixtureText)==="a22e46115fc18f4d7c26b5b726863fbe1e5902dbc9373830e136356104dc4f7b","source seal mismatch");
 check(hash(replayText)==="110dd18eae6b9b7286350b8d3f2a313e2e971bfc63fd4473dc5404b97441a669","observed replay mismatch");
 check(receipt.tested_commit==="16f2b82d57c05aec1e231bc3c34650752e0c43ec"&&receipt.actual_a2_executed===true&&receipt.substituted_upstream_verifier===false,"CI provenance mismatch");
 check(receipt.verification.runs.some(x=>x.run_id===47232282137&&x.conclusion==="success"),"green run missing");
 check(receipt.replay.sha256===hash(replayText)&&canonical(receipt.replay.cases)===canonical(observed),"receipt/replay mismatch");
 check(data.cases.length===9&&observed.length===9&&new Set(observed.map(x=>x.case)).size===9,"case inventory mismatch");
 const families={};const traces=[];let claims=0,relations=0,claimsKeep=0,relationsKeep=0,oldReject=0;
 for(const [idx,s] of data.cases.entries()){
  const b=data[s.base],o=observed[idx];check(o.case===s.id,"case order mismatch");
  const unit={};for(const [id,value] of Object.entries(b.original))unit[id]={surface:"original_description",value,utf8_bytes:utf8(value).length,quote_sha256:hash(value)};
  if("projection" in b)unit.translation={surface:"english_projection_whole_field_unaligned",value:b.projection,utf8_bytes:utf8(b.projection).length,quote_sha256:hash(b.projection)};
  for(const [id,value] of Object.entries(b.board||{}))unit[id]={surface:"board_field",value,quote_sha256:hash(value)};
  families[s.base]={units:unit,rationale:b.rationale};
  const expected=["keep","hold","relations_keep","relations_hold"].map(k=>[...s[k]].sort());
  check(canonical(o.after)===canonical(expected),"sealed expectations disagree: "+s.id);
  const cids=Object.keys(b.claim_meanings),rids=Object.keys(b.relations||{});
  function partition(left,right,ids){return new Set([...left,...right]).size===left.length+right.length&&canonical([...left,...right].sort())===canonical([...ids].sort())}
  check(partition(o.after[0],o.after[1],cids)&&partition(o.after[2],o.after[3],rids),"disposition partition mismatch");
  for(const key of ["packet_sha256","raw_sha256","record_sha256","review_sha256"])check(/^[0-9a-f]{64}$/.test(o[key]),"fingerprint missing");
  const outScope=s.change==="omit_k_from_scope"?["k"]:[];
  function locate(keys){check(keys.every(k=>Object.hasOwn(unit,k)),"unknown source key");return keys.map(k=>({key:k,surface:unit[k].surface,in_request_scope:!outScope.includes(k)}))}
  const cs=cids.map(id=>{
   const note=b.review?.[id]||{},authored=b.direct[id],actual=id==="b"&&s.change==="b_cites_a"?["a"]:authored;
   const hold=o.after[1].includes(id),quarantined=actual.some(k=>outScope.includes(k));
   check(!quarantined||hold,"quarantined mock unexpectedly retained");
   return {id,meaning:b.claim_meanings[id],mock_direct:locate(actual),authored_required_direct:locate(authored),review_context:locate(note.context||[]),review_counterevidence:locate(note.counter||[]),authored_stance:note.stance||"candidate_consistent",review_depends_on:id==="p"?["o"]:[],old_visibility:o.before.rejected?"review_rejected":o.before.keep.includes(id)?"visible":"not_visible",observed_disposition:quarantined?"quarantined_out_of_scope":hold?"held_for_review":"candidate_only"};
  });
  const rs=rids.map(id=>{const rel=b.relations[id];const actualType=id==="i"&&s.change==="inner_operator_all_of"?"all_of":rel.type;return {id,mock_type:actualType,authored_type:rel.type,members:rel.members,mock_direct:locate(rel.direct),authored_review_present:!(id==="i"&&s.change==="omit_inner_review"),old_visibility:o.before.rejected?"review_rejected":o.before.relations_hold.includes(id)?"held":"not_listed_held",observed_disposition:o.after[2].includes(id)?"candidate_only":"held_for_review"}});
  claims+=cs.length;relations+=rs.length;claimsKeep+=o.after[0].length;relationsKeep+=o.after[2].length;oldReject+=Number(Boolean(o.before.rejected));
  traces.push({id:s.id,family:s.base,change:s.change,out_of_scope_source_keys:outScope,claims:cs,relations:rs,fingerprints:Object.fromEntries(["packet_sha256","raw_sha256","record_sha256","review_sha256"].map(k=>[k,o[k]]))});
 }
 return {authority:"exposed_mechanics_only",actual_a2_rerun:false,independent_review_performed:false,source_to_output_binding:"symbolic fixture keys resolved by exact integration test; retained actual packet/raw/record/review hashes; no full A2 objects reconstructed",source_families:families,cases:traces,summary:{cases:traces.length,source_families:Object.keys(families).length,claim_occurrences:claims,relation_occurrences:relations,candidate_only_claims:claimsKeep,held_or_quarantined_claims:claims-claimsKeep,candidate_only_relations:relationsKeep,held_relations:relations-relationsKeep,old_review_rejections:oldReject,all_sealed_dispositions_match:true}};
}

function traceMarkdown(t){
 const out=["# Exposed source-to-output trace — not an independent review","","All source keys are fixture-local labels, not actual A2 handles. The prior exact CI test resolved them against actual packets by matching original text/field/representation, checked original character and UTF-8 coordinates, and retained the packet/response/record/review hashes. This trace only joins the sealed source expectations and actual retained outputs. It does not reconstruct A2 objects or run the candidate.","","**Evidence roles:** mock direct citation is what the mocked response cited; required direct is what the authored review required; context and counterevidence are separate review channels. The original source remains visible even when outside the logical request scope.",""];
 const fmt=a=>a.length?a.map(x=>x.key+(x.in_request_scope?"":" [outside scope]")).join(", "):"—";
 for(const [name,f] of Object.entries(t.source_families)){
  out.push("## Source family: "+name,"","| Key | Surface | Exact source text |","| --- | --- | --- |");
  for(const [k,u] of Object.entries(f.units))out.push("| "+k+" | "+u.surface+" | "+String(u.value).replace(/\|/g,"\\|").replace(/\n/g," ")+" |");
  out.push("","Authored rationale (exposed): "+f.rationale,"");
  for(const c of t.cases.filter(x=>x.family===name)){
   out.push("### "+c.id,"","Mutation: `"+c.change+"`. Outside request scope: "+(c.out_of_scope_source_keys.join(", ")||"none")+".","","| Claim | Proposed meaning | Mock direct | Required direct | Context | Counterevidence | Review dependency | Before | Observed after |","| --- | --- | --- | --- | --- | --- | --- | --- | --- |");
   for(const a of c.claims)out.push("| "+[a.id,a.meaning,fmt(a.mock_direct),fmt(a.authored_required_direct),fmt(a.review_context),fmt(a.review_counterevidence),a.review_depends_on.join(", ")||"—",a.old_visibility,a.observed_disposition].join(" | ")+" |");
   if(c.relations.length){out.push("","| Relation | Actual operator | Reviewed operator | Members | Direct | Review present | Before | After |","| --- | --- | --- | --- | --- | --- | --- | --- |");for(const a of c.relations)out.push("| "+[a.id,a.mock_type,a.authored_type,a.members.join(", "),fmt(a.mock_direct),String(a.authored_review_present),a.old_visibility,a.observed_disposition].join(" | ")+" |")}
   out.push("","Actual CI fingerprints (not regenerated by this package):");for(const [k,v] of Object.entries(c.fingerprints))out.push("- "+k+": `"+v+"`");out.push("");
  }
 }
 return out.join("\n")+"\n";
}

function verifyPackage(files,hash){
 const manifest=JSON.parse(files["MANIFEST.json"]);
 check(manifest.contract==="composition-review-package-v1"&&manifest.authority==="exposed_mechanics_only","invalid package authority");
 check(canonical(Object.keys(files).sort())===canonical([...Object.keys(manifest.files),"MANIFEST.json"].sort()),"file inventory mismatch");
 for(const [k,h] of Object.entries(manifest.files))check(typeof files[k]==="string"&&hash(files[k])===h,"file hash mismatch: "+k);
 const t=derive(files["expectations.json"],files["OBSERVED_REPLAY.json"],files["CI_RECEIPT.json"],hash);
 check(traceMarkdown(t)===files["TRACE.md"],"trace differs");
 check(files["REVIEW_REPORT.md"].includes("Blank template. No review result."),"review form not blank");
 return {status:"PASS_EXPOSED_MECHANICS_ONLY",...t.summary,actual_a2_rerun:false,independent_review_performed:false,adoption_authorized:false};
}

function negativeControls(files,hash){
 const tests=[
 ["changed_source","expectations.json",s=>s.replace("Knowledge of Linux.","Knowledge of Unix.")],
 ["changed_output","OBSERVED_REPLAY.json",s=>s.replace('"a","b","c","d","p"','"a","b","d","p"')],
 ["missing_trace","TRACE.md",()=>null],
 ["changed_trace_rehashed","TRACE.md",s=>s.replace("Maintain API services.","Altered evidence.")],
 ];
 const results=[];
 for(const [name,key,alter] of tests){
  const copy={...files};const replacement=alter(copy[key]);check(replacement!==copy[key],"ineffective control "+name);
  if(replacement===null)delete copy[key];else copy[key]=replacement;
  if(name==="changed_trace_rehashed"){const m=JSON.parse(copy["MANIFEST.json"]);m.files[key]=hash(copy[key]);copy["MANIFEST.json"]=JSON.stringify(m,null,2)+"\n"}
  try{verifyPackage(copy,hash)}catch(e){results.push({control:name,rejected:true,reason:e.message});continue}throw Error("corruption accepted: "+name)
 }
 return results;
}

const root = fileURLToPath(new URL(".", import.meta.url));
const hash = text => createHash("sha256").update(text, "utf8").digest("hex");
const files = Object.fromEntries(readdirSync(root, {withFileTypes:true}).filter(e=>e.isFile()).map(e=>[e.name,readFileSync(join(root,e.name),"utf8")]));
console.log(JSON.stringify({...verifyPackage(files,hash),corruption_controls:negativeControls(files,hash)},null,2));
