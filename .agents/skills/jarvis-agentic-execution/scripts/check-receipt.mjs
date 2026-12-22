export function checkReceipt(r) {
  const err = [];
  if (!r || typeof r !== "object" || Array.isArray(r)) return ["receipt must be an object"];
  const nonempty = (v) => typeof v === "string" && v.trim().length > 0;
  const known = (v) => nonempty(v) && !["UNKNOWN", "TBD", "NONE"].includes(v.trim().toUpperCase());
  const required = ["goal","criterion","owner","consumer","base_sha","version","proof","risk","next_act","goal_status","lot_status","outcome_scope","model","effort","closure_reason"];
  for (const k of required) if (!nonempty(r[k])) err.push("missing " + k);
  if (!["ACTIVE","PROVEN","STOP","LIMIT","NO_AUTHORIZED_NEXT"].includes(r.goal_status)) err.push("invalid goal_status");
  if (!["ACTIVE","PASSED","FAILED","BLOCKED"].includes(r.lot_status)) err.push("invalid lot_status");
  if (!["PLAN","LOCAL_DEV","INTEGRATED","ACTIVATED","USED","E2E","UNKNOWN"].includes(r.outcome_scope)) err.push("invalid outcome_scope");
  if (r.lot_status === "PASSED" && !known(r.proof)) err.push("passed lot requires proof");
  if (r.goal_status === "PROVEN") {
    if (r.lot_status !== "PASSED") err.push("proven mandate needs passed final lot");
    if (!known(r.mandate_proof) || !known(r.consumer_proof)) err.push("proven mandate needs mandate and consumer proof");
  }
  if (r.goal_status === "NO_AUTHORIZED_NEXT" && (!known(r.unblock_fact) || !known(r.verifier))) err.push("missing unblock fact or verifier");
  if (r.goal_status === "LIMIT" && !known(r.next_act)) err.push("limit requires next authorized gesture");
  if (r.goal_status === "ACTIVE" && !known(r.next_act)) err.push("active goal requires next act");
  if (r.repeated_failure === true) {
    if (!["NEW_HYPOTHESIS","PIVOT","STOP","LIMIT","RECONCILE"].includes(r.failure_action)) err.push("repeated failure must not blindly retry");
    if (r.failure_action === "NEW_HYPOTHESIS" && (!known(r.hypothesis) || !known(r.discriminating_test))) err.push("new hypothesis needs discriminating test");
  }
  if (r.uncertain_effect === true && !known(r.reconciliation)) err.push("uncertain effect needs reconciliation");
  return err;
}
