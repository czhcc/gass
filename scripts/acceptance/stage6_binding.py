"""Stage 6 business contract and independently reviewed execution bindings."""

import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import stage_gate as gate


OWNER_APPROVAL_ENV = "GASS_STAGE6_BUSINESS_APPROVAL"
FINALIZATION_APPROVAL_ENV = "GASS_STAGE6_FINALIZATION_APPROVAL"
STAGE_PATH = PurePosixPath("docs/development/acceptance/stage-06")
BUSINESS_FILE = (STAGE_PATH / "business-contract.json").as_posix()
CLAIM_EVENT = "REASONING_REQUEST_CLAIMED"
CLAIM_AMENDMENT = "claim-audit-amendment-01"
DEVICE_AMENDMENT = "device-event-adjudication-02"
DEVICE_T3_AMENDMENT = "device-event-adjudication-03"
DEVICE_T3_EVALUATION = "committed-local-review-t3"
CLAIM_CASES = frozenset({
    "e2e-n-observed", "e2e-n-unaffected-E", "s6-35-device-A-B-C-D-E",
    "s6-35-external-import-explicit-approval", "s6-35-observed",
    "s6-36-different-coverage-fork", "s6-38-observed",
})
IMPORT_CUTOFF_CASES = {"s6-35-external-import-explicit-approval", "s6-36-different-coverage-fork"}
DEVICE_T3_CASES = CLAIM_CASES - IMPORT_CUTOFF_CASES
MANIFEST_FIELDS = (
    "schemaVersion", "manifestVersion", "stage", "baselineCommit", "baselineRecord", "plans", "scope",
    "previousStages", "prerequisiteRecords", "retrospective", "checks", "conditions", "verification", "execution",
    "coverage", "v2EvidencePolicy", "historicalFixtureSources",
)
BUDGET_LIMITS = {
    "maxOutputTokensPerCall", "maxModelRequestsPerRun", "maxActiveRuntimeSeconds",
    "maxReservedOutputTokensPerRun", "maxReasoningRequestsPerRun", "maxDelegationsPerReasoningRequest",
}


def checksum(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def manifest_contract_view(manifest):
    view = {key: copy.deepcopy(manifest[key]) for key in MANIFEST_FIELDS if key in manifest}
    view["execution"].pop("businessContract", None)
    return view


def approved_slot(path):
    if (len(path) < 4 or path[0] != "verification" or type(path[1]) is not int or path[1] < 0
            or path[2] != "capture"):
        return False
    path = tuple(path[3:])
    if path in {("cwd",), ("argv",), ("fixtures",), ("suites",), ("checkoutOutputs",)}:
        return True
    # Frozen report kinds remain in place. Only their concrete paths can be completed.
    if len(path) == 2 and path[0] == "outputs":
        return isinstance(path[1], str)
    if len(path) == 4 and path[:2] == ("runtime", "services"):
        return path[2] in {"backend", "frontend", "browser"} and path[3] in {"argv", "cwd", "readyPath"}
    if len(path) == 4 and path[:2] == ("runtime", "builds"):
        return path[2] in {"backend", "frontend"} and path[3] in {"argv", "cwd", "artifact"}
    if len(path) == 2 and path[0] == "proof":
        return False
    if len(path) == 3 and path[:2] == ("proof", "browser"):
        return path[2] in {"httpPath", "ssePath", "statePath"}
    if len(path) == 5 and path[:3] == ("proof", "browser", "scenarios"):
        return type(path[3]) is int and path[3] >= 0 and path[4] == "navigationPath"
    if len(path) == 5 and path[:3] == ("proof", "browser", "dom"):
        return isinstance(path[3], str) and path[4] in {"selector", "attribute", "jsonField"}
    if len(path) == 3 and path[:2] == ("proof", "recovery"):
        return path[2] in {"statePath", "faultPath"}
    if len(path) == 5 and path[:3] == ("proof", "state", "cases"):
        return isinstance(path[3], str) and path[4] in {"fixture", "suite", "case"}
    return False


def parent(data, path):
    try:
        for part in path[:-1]:
            gate.require((type(part) is int and isinstance(data, list))
                         or (isinstance(part, str) and isinstance(data, dict)), "invalid execution binding path")
            data = data[part]
        data[path[-1]]
        return data, path[-1]
    except (KeyError, IndexError, TypeError) as error:
        raise gate.GateError("binding must refer to an existing approved field") from error


def load_finalization_approval(repo):
    value = os.environ.get(FINALIZATION_APPROVAL_ENV)
    if value is None:
        return None
    path = Path(value).resolve(strict=True)
    gate.require(path.is_file() and not path.is_relative_to(repo.resolve()),
                 "finalization approval must come from outside the candidate")
    return gate.load_json(path)


def device_lifecycle(case_id):
    return "through-import" if case_id in IMPORT_CUTOFF_CASES else "through-activation"


def revise_device_lifecycle(match, case_id):
    """Replace just the mutually exclusive legacy event and bind the approved lifecycle."""
    legacy = [rule for rule in match["required"] if rule["id"] == "legacy-import-request"]
    gate.require(case_id in CLAIM_CASES and len(legacy) == 1
                 and legacy[0]["match"]["eventType"] == "EXTERNAL_IMPORT_REQUESTED"
                 and "lifecycle" not in match, "device lifecycle source differs from the approved amendment")
    match["required"].remove(legacy[0])
    match["forbidden"].append({"eventType": "EXTERNAL_IMPORT_REQUESTED"})
    match["lifecycle"] = device_lifecycle(case_id)


def apply_finalization(original, final, owner, approval, earliest, latest):
    """Apply the one owner-approved delta to a copy of the original contract."""
    fields = {"schemaVersion", "stage", "status", "approverRole", "source", "approvedAt",
              "baselineCommit", "contractCommit", "contractSha256", "previousTrustedCommit",
              "infrastructure", "amendment"}
    amendment = owner.get("amendment") if isinstance(owner, dict) else None
    revised = amendment in (DEVICE_AMENDMENT, DEVICE_T3_AMENDMENT)
    gate.require(isinstance(owner, dict) and owner.keys() == (fields | {"deviceRulesSha256"} if revised else fields),
                 "invalid independent finalization approval")
    prior = original["execution"]["infrastructure"]
    next_pin = final["execution"]["infrastructure"]
    gate.require(type(owner["schemaVersion"]) is int and owner["schemaVersion"] == 1
                 and owner["stage"] == 6 and owner["status"] == "APPROVED"
                 and owner["approverRole"] == approval["approverRole"]
                 and isinstance(owner["source"], str) and owner["source"].strip()
                 and earliest <= gate.timestamp(owner["approvedAt"]) <= latest
                 and owner["baselineCommit"] == original["baselineCommit"]
                 and owner["contractCommit"] == approval["contractCommit"]
                 and owner["contractSha256"] == approval["contractSha256"]
                 and owner["previousTrustedCommit"] == prior["commit"] != next_pin["commit"]
                 and owner["infrastructure"] == next_pin
                 and amendment in (CLAIM_AMENDMENT, DEVICE_AMENDMENT, DEVICE_T3_AMENDMENT),
                 "independent finalization approval identity or chronology differs")
    device = gate.index_by_id(original["verification"], "frozen verification").get("STAGE6-DEVICE-E2E", {})
    state = device.get("capture", {}).get("proof", {}).get("state", {})
    cases = state.get("cases", {})
    gate.require(state.get("kind") == "device-state" and CLAIM_CASES <= cases.keys(),
                 "approved claim cases are missing from the first freeze")
    for ident in CLAIM_CASES:
        match = cases[ident].get("eventMatch", {})
        gate.require(match.get("mode") == "key-business-events" and isinstance(match.get("auxiliary"), list)
                     and CLAIM_EVENT not in match["auxiliary"], "claim case identity or mode differs")
        match["auxiliary"].append(CLAIM_EVENT)
        if revised:
            revise_device_lifecycle(match, ident)
        if amendment == DEVICE_T3_AMENDMENT and ident in DEVICE_T3_CASES:
            match["evaluation"] = DEVICE_T3_EVALUATION
    if revised:
        gate.require(owner["deviceRulesSha256"] == checksum({ident: cases[ident]["eventMatch"] for ident in CLAIM_CASES}),
                     "independent approval digest differs from the exact seven device rules")
    original["execution"]["infrastructure"] = copy.deepcopy(next_pin)


def verify_transition(contract, approval, manifest, reviews, contract_commit_time, finalization=None):
    gate.require(contract["schemaVersion"] == 1 and contract["stage"] == 6
                 and isinstance(reviews, list), "invalid business contract schema")
    first = gate.timestamp(contract["frozenAt"])
    approved = gate.timestamp(approval["approvedAt"])
    final_approval = gate.timestamp(manifest["approval"]["approvedAt"])
    final_freeze = gate.timestamp(manifest["frozenAt"])
    gate.require(approval["status"] == "APPROVED" and approval["approverRole"] == "项目负责人"
                 and isinstance(approval["source"], str) and approval["source"].strip(),
                 "independent owner approval is required for the business contract")
    gate.require(approved <= first <= contract_commit_time <= final_approval <= final_freeze,
                 "invalid two-layer freeze chronology")
    original = copy.deepcopy(contract["manifest"])
    final = manifest_contract_view(manifest)
    if finalization is not None:
        apply_finalization(original, final, finalization, approval, contract_commit_time, final_approval)
    budgets = original["execution"]["budgets"]
    policy = original["execution"]["reviewPolicy"]
    gate.require(BUDGET_LIMITS <= budgets.keys() and all(type(budgets[key]) is int and budgets[key] > 0
                 for key in BUDGET_LIMITS) and type(budgets["enforceTotalOutputReservation"]) is bool
                 and policy.get("role") == "REVIEWER" and policy.get("independent") is True,
                 "first-layer model budgets and independent Reviewer policy are required")
    allowed = set()
    changes = {}
    for slot in contract["executionBindings"]:
        gate.require(isinstance(slot, list) and all(type(key) in (int, str) for key in slot)
                     and approved_slot(slot) and tuple(slot) not in allowed,
                     "invalid or duplicate execution binding slot")
        allowed.add(tuple(slot))
        before, key = parent(original, slot)
        after, _ = parent(final, slot)
        if before[key] != after[key]:
            if key == "fixtures" and isinstance(before[key], dict):
                gate.require(isinstance(after[key], dict) and all(
                    name in after[key] and (pin is None or after[key][name] == pin) for name, pin in before[key].items()),
                    "existing execution minimum changed")
            if key == "suites" and isinstance(before[key], dict):
                gate.require(isinstance(after[key], dict) and all(
                    name in after[key] and set(cases or []) <= set(after[key][name]) for name, cases in before[key].items()),
                    "existing execution minimum changed")
            changes[tuple(slot)] = (checksum(before[key]), checksum(after[key]))
            before[key] = after[key]
    gate.require(original == final, "frozen business contract differs from final manifest")
    recorded = {}
    for review in reviews:
        slot = tuple(review["path"])
        before, after = review["beforeSha256"], review["afterSha256"]
        reviewed_at = gate.timestamp(review["reviewedAt"])
        gate.require(slot in changes and review["status"] == "APPROVED" and review["reviewerRole"] == "REVIEWER"
                     and isinstance(review["sessionId"], str) and review["sessionId"].strip()
                     and gate.HEX_64.fullmatch(before) and gate.HEX_64.fullmatch(after) and before != after
                     and contract_commit_time <= reviewed_at <= final_approval,
                     "invalid or unrelated independent execution binding review")
        row = recorded.setdefault(slot, (changes[slot][0], contract_commit_time))
        gate.require(row[0] == before and row[1] <= reviewed_at, "execution binding review chain differs")
        recorded[slot] = (after, reviewed_at)
    gate.require({slot: row[0] for slot, row in recorded.items()} == {slot: pair[1] for slot, pair in changes.items()},
                 "independent execution binding review is missing")


def verify_frozen(repo, manifest, git_blob, finalization=None):
    approval_path = os.environ.get(OWNER_APPROVAL_ENV)
    gate.require(approval_path, "independently supplied Stage 6 business contract approval is required")
    path = Path(approval_path).resolve(strict=True)
    gate.require(not path.is_relative_to(repo), "business contract approval must come from outside the candidate")
    owner = gate.load_json(path)
    ref = manifest["execution"]["businessContract"]
    commit = owner["contractCommit"]
    candidate = manifest["candidateCommit"]
    gate.require(owner["schemaVersion"] == 1 and owner["stage"] == 6 and gate.HEX_40.fullmatch(commit)
                 and owner["contractSha256"] == ref["sha256"] and commit == ref["commit"]
                 and gate.HEX_64.fullmatch(ref["sha256"]) and ref["path"] == BUSINESS_FILE
                 and gate.git_ancestor(repo, manifest["baselineCommit"], commit)
                 and gate.git_ancestor(repo, commit, candidate) and commit != candidate
                 and not gate.git(repo, "diff", "--name-only", manifest["baselineCommit"], commit, "--",
                                  "backend", "frontend").stdout.strip(),
                 "business contract does not match independently approved Git identity")
    raw = git_blob(repo, commit, BUSINESS_FILE)
    gate.require(hashlib.sha256(raw).hexdigest() == ref["sha256"] and raw == git_blob(repo, candidate, BUSINESS_FILE),
                 "frozen business contract bytes differ")
    review = ref["reviews"]
    review_path = (STAGE_PATH / "execution-binding-reviews.json").as_posix()
    gate.require(review["path"] == review_path, "invalid execution binding review path")
    review_data = git_blob(repo, candidate, review_path)
    gate.require(hashlib.sha256(review_data).hexdigest() == review["sha256"], "execution binding review digest differs")
    review_document = json.loads(review_data, object_pairs_hook=gate.object_no_duplicates)
    gate.require(review_document["schemaVersion"] == 1 and review_document["businessContractSha256"] == ref["sha256"],
                 "execution binding reviews belong to a different contract")
    commit_time = gate.timestamp(gate.git(repo, "show", "-s", "--format=%cI", commit).stdout.strip())
    verify_transition(json.loads(raw, object_pairs_hook=gate.object_no_duplicates), owner, manifest,
                      review_document["reviews"], commit_time, finalization)
