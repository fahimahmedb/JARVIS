function witness() {
  const checks = [];
  function check(name, ok) {
    checks.push({name, pass: Boolean(ok)});
  }
  function enumerate(n) {
    let same = 0, disjoint = 0, unions1 = 0, unions2 = 0;
    let intersections0 = 0, intersections1 = 0, maxUnion = 0;
    let allMarginalSingleton = true, allIntersectionContained = true;
    for (let a = 0; a < n; a++) {
      for (let b = 0; b < n; b++) {
        let ra = 0, rb = 0, union = 0, intersection = 0;
        for (let w = 0; w < n; w++) {
          const A = w === a, B = w === b;
          ra += Number(A); rb += Number(B);
          union += Number(A || B); intersection += Number(A && B);
        }
        if (a === b) same++; else disjoint++;
        if (union === 1) unions1++;
        if (union === 2) unions2++;
        if (intersection === 0) intersections0++;
        if (intersection === 1) intersections1++;
        allMarginalSingleton &&= ra === 1 && rb === 1;
        allIntersectionContained &&= intersection <= ra && intersection <= rb;
        maxUnion = Math.max(maxUnion, union);
      }
    }
    return {worlds:n, pairs:n*n, same, disjoint, unions1, unions2,
      intersections0, intersections1, maxUnion, allMarginalSingleton, allIntersectionContained,
      maxUnionRisk: String(maxUnion)+"/"+String(n)};
  }
  const u20 = enumerate(20), u40 = enumerate(40);
  check("20-world marginal each 1/20", u20.allMarginalSingleton);
  check("20-world coincident pairs and 1/20 union", u20.same === 20 && u20.unions1 === 20);
  check("20-world disjoint pairs and 2/20 union", u20.disjoint === 380 && u20.unions2 === 380);
  check("20-world union can exceed 1/20", u20.maxUnion === 2);
  check("40-world marginal each 1/40", u40.allMarginalSingleton);
  check("40-world union at most 2/40", u40.maxUnion === 2 && u40.unions1 === 40 && u40.unions2 === 1560);
  check("intersection contained in each event", u20.allIntersectionContained && u40.allIntersectionContained);
  check("intersection counts", u20.intersections0 === 380 && u20.intersections1 === 20 && u40.intersections0 === 1560 && u40.intersections1 === 40);
  return {scope:"abstract equally likely worlds, not empirical campaign",execution_authorized:false,
    checks,passed:checks.filter(c=>c.pass).length,total:checks.length,
    u20,u40,all_pass:checks.every(c=>c.pass)};
}
