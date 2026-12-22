import { readFileSync } from "node:fs";
import { checkReceipt } from "../scripts/check-receipt.mjs";
const scenarios = JSON.parse(readFileSync(new URL("./cases.json", import.meta.url), "utf8"));
let failures = 0;
for (const s of scenarios) {
  const got = checkReceipt(s.receipt);
  const pass = JSON.stringify(got) === JSON.stringify(s.expected);
  console.log((pass ? "PASS " : "FAIL ") + s.name);
  if (!pass) failures++;
}
console.log(`${scenarios.length - failures}/${scenarios.length} scenarios passed`);
process.exitCode = failures ? 1 : 0;
