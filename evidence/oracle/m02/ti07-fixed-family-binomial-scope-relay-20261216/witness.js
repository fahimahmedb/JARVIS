function witness(){
 const checks=[],p=4217n,d=2000000n,n=12n,F=6n,N=F*n,D=d*F;
 function ok(name,b){checks.push({name,pass:!!b});if(!b)throw Error(name)}
 function upperAtOne(num,den,k){const v=den**k;return [v-(den-num)**k,v]}
 const [a,b]=upperAtOne(p,d,n),[c,e]=upperAtOne(p,D,N);
 ok("probability domains",p>0n&&p<d&&D>d);
 ok("fixed equal family weights preserve mean",n*p*D===N*p*d);
 ok("fixed family count",N===72n&&n===12n&&F===6n);
 ok("IID upper tail below nominal 1/40",40n*c<e);
 ok("actual heterogeneous upper tail above nominal 1/40",40n*a>b);
 ok("actual coverage complement below 39/40",40n*(b-a)<39n*b);
 ok("heterogeneous tail exceeds equal-mean IID tail",a*e>c*b);
 ok("symmetry complements count and mean",N===72n&&D-p>0n&&40n*a>b);
 function dec(x,y,k=14){let t=10n**BigInt(k),z=x*t/y;return (z/t).toString()+"."+(z%t).toString().padStart(k,"0")}
 return {checks,mean:p.toString()+"/"+D.toString(),actualTail:[a.toString(),b.toString()],iidTail:[c.toString(),e.toString()],actualTailDecimalFloor:dec(a,b),iidTailDecimalFloor:dec(c,e),actualCoverageCeilingComplement:dec(b-a,b),excessAboveNominalFloor:dec(40n*a-b,40n*b),actualVsIidTailGapFloor:dec(a*e-c*b,b*e)};
}
