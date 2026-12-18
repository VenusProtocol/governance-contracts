/*
 * A stored proposal for the rules that follow its actions into a Timelock, and the hash of each action. For the harness
 * GovernorTimelockHarness.sol. Shared by GovernorTimelockSetup.spec (real Timelocks) and GovernorSteps.spec.
 *
 * Limits: at most 2 actions per proposal, each with a signature and calldata of at most 64 bytes.
 */

methods {
    function sentHash(uint256, uint256, uint256) external returns (bytes32) envfree;
    function sentTextsFit(uint256, uint256) external returns (bool) envfree;
    // Only `sentHash` calls it, on the Governor harness itself
    function _.hashAction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function signatureLength(uint256, uint256) external returns (uint256) envfree;
    function calldataLength(uint256, uint256) external returns (uint256) envfree;
    function actionTarget(uint256, uint256) external returns (address) envfree;
    function actionValue(uint256, uint256) external returns (uint256) envfree;
}

definition typeOf(uint256 id) returns uint8 = currentContract.proposals[id].proposalType;
definition etaOf(uint256 id) returns uint256 = currentContract.proposals[id].eta;
definition isCanceled(uint256 id) returns bool = currentContract.proposals[id].canceled;
definition isExecuted(uint256 id) returns bool = currentContract.proposals[id].executed;
definition actionCount(uint256 id) returns uint256 = currentContract.proposals[id].targets.length;

/// Queued, and neither executed nor canceled since
definition isLive(uint256 id) returns bool = etaOf(id) != 0 && !isExecuted(id) && !isCanceled(id);

/// Results of `stateNumber`, in the order of the enum (GovernorBravoInterfaces.sol `ProposalState`)
definition SUCCEEDED() returns uint8 = 4;
definition QUEUED() returns uint8 = 5;
definition EXECUTED() returns uint8 = 7;

/// A proposal as `propose` stores it, within the limits in the header
function assumeProposal(uint256 id) {
    // `propose` takes the type as an enum of three values (GovernorBravoDelegate.sol:233)
    require typeOf(id) <= 2;
    // Equal lists, at least one action (GovernorBravoDelegate.sol:243, :248)
    require currentContract.proposals[id].values.length == actionCount(id)
        && currentContract.proposals[id].signatures.length == actionCount(id)
        && currentContract.proposals[id].calldatas.length == actionCount(id);
    // Scope: at most 2 actions
    require actionCount(id) == 1 || actionCount(id) == 2;
    // Scope: short signatures and calldata
    require signatureLength(id, 0) <= 64 && calldataLength(id, 0) <= 64;
    if (actionCount(id) == 2) {
        // The same scope for the second action
        require signatureLength(id, 1) <= 64 && calldataLength(id, 1) <= 64;
    }
}

/// `assumeProposal` for the rules on `cancel` and `execute`, which encode signatures and calldata straight from storage
function assumeSentProposal(uint256 id) {
    assumeProposal(id);
    // Scope: the same limit of 64 bytes, for the lengths as that encoding reads them
    require sentTextsFit(id, 0);
    if (actionCount(id) == 2) {
        // The same scope for the second action
        require sentTextsFit(id, 1);
    }
}

/// `hasAction` for the rules on `cancel` and `execute`
function hasSentAction(uint256 id, uint256 eta, bytes32 hash) returns bool {
    if (sentHash(id, 0, eta) == hash) {
        return true;
    }
    if (actionCount(id) == 2) {
        return sentHash(id, 1, eta) == hash;
    }
    return false;
}

/// `other` has the action with this hash, at its own `eta`, on the Timelock of this type
function sharesSentAction(uint256 other, uint8 proposalType, bytes32 hash) returns bool {
    return hasSentAction(other, etaOf(other), hash) && typeOf(other) == proposalType;
}
