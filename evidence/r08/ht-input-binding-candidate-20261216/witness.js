function witness(){
 const id=s=>{if(typeof s!=="string"||!s.length||!/^[\x20-\x7E]+$/.test(s))throw Error("id");return s};
 const gcd=(a,b)=>b===0n?a:gcd(b,a%b);
 const frac=(v,unit=true)=>{if(typeof v!=="string"||!/^(0|[1-9]\d*)\/[1-9]\d*$/.test(v))throw Error("fraction");let [a,b]=v.split("/").map(BigInt);if(a<=0n||(unit&&a>b))throw Error("range");const g=gcd(a,b);return `${a/g}/${b/g}`};
 const cmp=(a,b)=>a<b?-1:a>b?1:0;
 const canonical=(d)=>{
  const seen=new Set(),origins=new Set(),pairs=new Set();
  const strata=d.strata.map(([o,w,n])=>{id(o);if(origins.has(o)||!Number.isSafeInteger(n)||n<=0)throw Error("stratum");origins.add(o);return [o,frac(w),n]}).sort((a,b)=>cmp(a[0],b[0]));
  const rows=d.rows.map(([u,o,y,p])=>{id(u);id(o);if(seen.has(u)||!origins.has(o)||!(y===0||y===1))throw Error("row");seen.add(u);return [u,o,y,p===null?null:frac(p)]}).sort((a,b)=>cmp(a[0],b[0]));
  const pairwise=d.pairs===null?null:d.pairs.map(([a,b,p])=>{id(a);id(b);if(!seen.has(a)||!seen.has(b))throw Error("pair");const k=[a,b].sort(cmp);const token=JSON.stringify(k);if(pairs.has(token))throw Error("duplicate pair");pairs.add(token);return [...k,frac(p)]}).sort((a,b)=>cmp(a[0],b[0])||cmp(a[1],b[1]));
  return JSON.stringify({schema:"R08_SYNTHETIC_HT_INPUT_V1",subject:"git-blob:3bf6babca10c1600a97ba26f624ef451495b985a",strata,rows,pairwise})+"\n";
 };
 const x={strata:[["A","1/2",4],["B","1/2",2]],rows:[["A1","A",1,"1/4"],["A2","A",0,"1/2"],["B1","B",0,"1/2"]],pairs:[["A1","A2","1/8"],["B1","B1","1/2"]]};
 const clone=()=>JSON.parse(JSON.stringify(x)),out=[];const test=(name,ok)=>{if(!ok)throw Error(name);out.push(name)};
 const ref=canonical(x),perm=clone();perm.strata.reverse();perm.rows.reverse();perm.pairs.reverse();perm.pairs[1]=[perm.pairs[1][1],perm.pairs[1][0],perm.pairs[1][2]];
 test("1 order and pair orientation stable",canonical(perm)===ref);
 const changed=clone();changed.rows[1][3]="1/4";const changedText=canonical(changed);
 test("2 zero-outcome probability mutation binds separately",changedText!==ref);
 const eq=clone();eq.strata[0][1]="2/4";eq.rows[0][3]="3/12";eq.pairs[0][2]="2/16";
 test("3 equivalent fractions normalize",canonical(eq)===ref);
 const absent=clone(),empty=clone(),pc=clone();absent.pairs=null;empty.pairs=[];pc.pairs[0][2]="1/16";
 test("4 absent versus empty and changed pair distinct",canonical(absent)!==canonical(empty)&&canonical(pc)!==ref);
 const opaque=clone();opaque.rows[1][0]="a2";opaque.pairs[0][1]="a2";
 test("5 opaque ID case preserved",canonical(opaque)!==ref);
 const rejects=f=>{try{canonical(f);return false}catch{return true}};
 const dup=clone();dup.rows.push(dup.rows[0]);const dp=clone();dp.pairs.push(["A2","A1","1/8"]);const bool=clone();bool.rows[0][2]=true;const fp=clone();fp.rows[0][3]=0.25;const invalid=clone();invalid.rows[0][3]="2/1";const unicode=clone();unicode.rows[0][0]="Ａ1";
 test("6 invalid/duplicate inputs refused",[dup,dp,bool,fp,invalid,unicode].every(rejects));
 return {groups:out,pass:out.length,negative_cases:6,reference:ref,changed:changedText};
}

// Evaluate and call witness() in ECMAScript.
