// Four synthetic rows; calculation only, not a production evaluator.
function witness() {
  const p = [9, 2, 9, 2];
  const disposition = [1, 0, 1, 0];
  const answerable = [1, 1, 0, 0];
  const actualAnswer = [1, null, null, 0];
  function brierTenths(ps, ys) {
    if (ps.length !== ys.length || !ps.length ||
        ps.some(x => !Number.isInteger(x) || x < 0 || x > 10) ||
        ys.some(x => x !== 0 && x !== 1)) return null;
    return [ps.reduce((s,x,i)=>s+(x-10*ys[i])**2,0),100*ps.length];
  }
  const scores = {
    disposition: brierTenths(p, disposition),
    wrong_event_relabel: brierTenths(p, answerable),
    illustrative_answered_only: brierTenths([p[0],p[3]],[actualAnswer[0],actualAnswer[3]]),
    actual_answer_all_assigned: brierTenths(p,actualAnswer),
    wrong_zero_imputation: brierTenths(p,actualAnswer.map(x=>x===null?0:x)),
    missing_probability: brierTenths([9,null,9,2],disposition)
  };
  const expected = {
    disposition: [10,400], wrong_event_relabel: [150,400],
    illustrative_answered_only: [5,200], actual_answer_all_assigned: null,
    wrong_zero_imputation: [90,400], missing_probability: null
  };
  const assertions = Object.keys(expected).map(k=>({name:k,pass:JSON.stringify(scores[k])===JSON.stringify(expected[k])}));
  return {scores, assertions, passed: assertions.filter(x=>x.pass).length, total:assertions.length};
}
return witness();
