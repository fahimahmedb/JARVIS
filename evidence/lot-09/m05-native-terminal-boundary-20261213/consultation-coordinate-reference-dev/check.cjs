function checkAndTransform(v,t){
 const oldLabel="Coordonnées annoncées : line et column à partir de 1 (lignes séparées par LF, colonnes en points de code Unicode). start_byte inclus, end_byte exclu : octets UTF-8 de l'extrait ; pages à partir de 0.";
 const label="Coordonnées annoncées : line, column et excerpt_start_column à partir de 1 (lignes séparées par LF, colonnes en points de code Unicode). start_byte inclus, end_byte exclu : intervalle de l’extrait dans les octets UTF-8 du blob annoncé ; pages : indices à partir de 0 des segments qui recouvrent cet intervalle.";
 const old1="    expect(coordinateText).toContain('line et column à partir de 1')";
 const new1="    expect(coordinateText).toContain('line, column et excerpt_start_column à partir de 1')";
 const old2="    expect(coordinateText).toContain('pages à partir de 0')";
 const new2="    expect(coordinateText).toContain('intervalle de l’extrait dans les octets UTF-8 du blob annoncé')\n    expect(coordinateText).toContain('pages : indices à partir de 0 des segments qui recouvrent cet intervalle')";
 function once(s,a,b){if(s.split(a).length!==2)throw Error("nonunique "+a);return s.replace(a,b)}
 const nv=once(v,oldLabel,label),nt=once(once(t,old1,new1),old2,new2);
 const log=[];function ok(name,b){if(!b)throw Error(name);log.push("PASS "+name)}
 const assertions=["line, column et excerpt_start_column à partir de 1","intervalle de l’extrait dans les octets UTF-8 du blob annoncé","pages : indices à partir de 0 des segments qui recouvrent cet intervalle"];
 ok("RED legacy label fails all 3 new semantic assertions",assertions.every(a=>!oldLabel.includes(a)));
 ok("GREEN corrected label meets all 3 semantic assertions",assertions.every(a=>label.includes(a)));
 ok("all 3 exact native assertions prepared",assertions.every(a=>nt.includes("toContain('"+a+"')")));
 ok("view reverse byte-equivalent string",once(nv,label,oldLabel)===v);
 ok("test reverse byte-equivalent string",once(once(nt,new2,old2),new1,old1)===t);
 const titles=s=>Array.from(s.matchAll(/^\s*it\((['"])(.*?)\1/gm),m=>m[2]);
 ok("eight native titles exact",titles(t).length===8&&JSON.stringify(titles(t))===JSON.stringify(titles(nt)));
 ok("detail visibility and UNKNOWN unchanged",nv.includes("rawAllowed && detailOpen &&")&&nv.includes("Concordance au blob non vérifiée par cette vue (UNKNOWN).")&&nt.includes("expect(screen.queryByLabelText(coordinateLabel)).toBeNull()"));
 const bytes=s=>encodeURIComponent(s).replace(/%[0-9A-F]{2}/g,"x").length;
 const prefix="préfixe\n",excerpt="éxtrait",start=bytes(prefix),end=start+bytes(excerpt);
 ok("UTF8 offset counterexample absolute [9,17) vs relative [0,8)",start===9&&end===17&&bytes(excerpt)===8);
 const segs=[[0,9],[9,12],[12,17],[17,18]];
 ok("half-open intersecting segments exactly 1,2",JSON.stringify(segs.flatMap(([a,b],i)=>a<end&&b>start?[i]:[]))==="[1,2]");
 ok("Unicode code-point column differs from UTF16","😀a".indexOf("a")===2&&Array.from("😀a").indexOf("a")===1);
 return {nv,nt,log,delta:bytes(nv)-bytes(v)+bytes(nt)-bytes(t),sizes:[bytes(nv),bytes(nt)]};
}
// Node reproduction: node check.cjs OLD_VIEW OLD_TEST
const fs=require('node:fs');const x=checkAndTransform(fs.readFileSync(process.argv[2],'utf8'),fs.readFileSync(process.argv[3],'utf8'));console.log(x.log.join('\n'));console.log(JSON.stringify({delta:x.delta,sizes:x.sizes}));
