function verifySwap(a,b,target,control,i,j){
 const ascii=s=>typeof s==="string"&&s.length>0&&s.length<=8192&&/^[\x20-\x7e\n]+$/.test(s);
 const out=(status,reason,details={})=>({status,reason,...details});
 if(![a,b,target,control].every(ascii)||target===control||target.length!==control.length||!Number.isSafeInteger(i)||!Number.isSafeInteger(j))return out("UNKNOWN","DOMAIN");
 const w=target.length;
 if(i<0||j<0||i+w>a.length||j+w>a.length||Math.abs(i-j)<w)return out("UNKNOWN","SPAN");
 const unique=(s,x)=>{const k=s.indexOf(x);return k>=0&&s.indexOf(x,k+1)===-1;};
 if(a.length!==b.length)return out("FAIL","BODY_LENGTH");
 if(![a,b].every(s=>unique(s,target)&&unique(s,control)))return out("FAIL","NONUNIQUE_OR_ABSENT");
 if(a.slice(i,i+w)!==target||a.slice(j,j+w)!==control)return out("FAIL","BASE_OFFSET");
 const lo=Math.min(i,j),hi=Math.max(i,j);
 const expect=a.slice(0,lo)+a.slice(hi,hi+w)+a.slice(lo+w,hi)+a.slice(lo,lo+w)+a.slice(hi+w);
 if(b!==expect)return out("FAIL","BODY_DELTA");
 return out("PASS","EXACT_ASCII_SWAP",{bytes:a.length,width:w,targetBefore:i,targetAfter:j,controlBefore:j,controlAfter:i});
}
function witness(){
 const t="ALPHA",c="BRAVO",a="BEGIN|ALPHA|xxxxxxxx|BRAVO|END",i=a.indexOf(t),j=a.indexOf(c),b="BEGIN|BRAVO|xxxxxxxx|ALPHA|END";
 const checks=[],check=(name,got,want)=>{checks.push({name,got,want,pass:got===want});};
 const call=(x,y,u=t,v=c,k=i,l=j)=>verifySwap(x,y,u,v,k,l).status;
 check("forward",call(a,b),"PASS");check("reverse",call(b,a,t,c,j,i),"PASS");
 check("same_length_unrelated_edit",call(a,b.replace("END","BAD")),"FAIL");
 check("same_body",call(a,a),"FAIL");
 check("wrong_offset",call(a,b,t,c,i+1,j),"FAIL");
 check("duplicate_target",call(a+"ALPHA",b+"ALPHA"),"FAIL");
 check("duplicate_control",call(a+"BRAVO",b+"BRAVO"),"FAIL");
 check("unequal_width",call(a,b,t,"BRAV"),"UNKNOWN");
 check("overlap",call(a,b,t,c,i,i+1),"UNKNOWN");
 check("non_ascii",call(a+"é",b+"é"),"UNKNOWN");
 check("empty",call("",b),"UNKNOWN");
 check("malformed_type",call(null,b),"UNKNOWN");
 check("noninteger_offset",call(a,b,t,c,1.5,j),"UNKNOWN");
 check("out_of_bounds",call(a,b,t,c,i,9999),"UNKNOWN");
 check("equal_blocks",call(a,b,t,t),"UNKNOWN");
 check("length_change",call(a,b+"!"),"FAIL");
 let swaps=0,mutations=0,failures=[];
 for(let left=0;left<9;left++)for(let gap=0;gap<9;gap++)for(let right=0;right<9;right++){
   const L="|"+ ".".repeat(left),G="|"+ ".".repeat(gap)+"|",R=".".repeat(right)+"|";
   const x=L+t+G+c+R,y=L+c+G+t+R,k=L.length,l=L.length+t.length+G.length;
   for(const [aa,bb,ii,jj] of [[x,y,k,l],[y,x,l,k]]){
     swaps++;if(call(aa,bb,t,c,ii,jj)!=="PASS")failures.push({kind:"swap",aa,bb,ii,jj});
     for(let q=0;q<bb.length;q++){if((q>=ii&&q<ii+t.length)||(q>=jj&&q<jj+t.length))continue;
       mutations++;const bad=bb.slice(0,q)+"!"+bb.slice(q+1);
       if(call(aa,bad,t,c,ii,jj)!=="FAIL")failures.push({kind:"mutation",aa,bad,ii,jj,q});
     }
   }
 }
 check("bounded_family_exact",failures.length,0);
 return {scope:"ASCII body only; not token parity, wire delivery, source identity or causal attribution",checks,passed:checks.filter(x=>x.pass).length,total:checks.length,swaps,mutations,failures,nominal:verifySwap(a,b,t,c,i,j),counterexample:{a,bad:b.replace("END","BAD"),equalBodyLength:a.length===b.length,target:t,actual:verifySwap(a,b.replace("END","BAD"),t,c,i,j)}};
}
