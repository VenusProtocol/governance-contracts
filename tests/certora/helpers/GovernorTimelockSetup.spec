import "XvsVaultSummary.spec";

/*
 * The Governor with its three real Timelocks, one per proposal type. Shared by the GovernorOutcome, GovernorQueue,
 * GovernorExecute and GovernorQueuedActions specs.
 *
 * The arbitrary call in `executeTransaction` (Timelock.sol:202) can:
 * - hit a Timelock: `setDelay` and `setPendingAdmin`, which only pass as a call to itself;
 * - hit TargetModel, which calls the Governor back: queue, cancel, vote, set the guardian, accept the admin role;
 * - hit any other contract: the call succeeds or fails, and the Governor and the Timelocks stay as they are. This loses
 *   nothing: their storage changes only through their own functions, and the one other contract they read, the vault,
 *   answers any value. (HAVOC_ECF would not fit here: it keeps only the calling Timelock and would let a plain call
 *   rewrite the Governor and the other two Timelocks.)
 * Not run inside an execution: a longer chain of calls, the execution of another proposal, and a direct call from a
 * Timelock to the Governor (TargetModel makes the same calls with another sender, which can hold any role). Each such
 * step is a call to one Governor or Timelock function. The rules on one step hold for any caller, so for the property
 * in GovernorQueuedActions.spec they cover these steps too. A nested execution makes its own calls and unqueues its own
 * actions, on top of what GovernorExecute.spec counts for the outer one.
 *
 * Left out: a Timelock that accepts the admin role of another Timelock. It needs a passed proposal that names it, and
 * from then on the Governor is no longer the admin there, which `assumeDeployed` excludes.
 *
 * Limits: at most 2 actions per proposal, each with a signature and calldata of at most 64 bytes, which makes the
 * encoded action at most 352 bytes, the hash length bound in the confs.
 */

/*
 * Each spec that imports this one says itself how `queueTransaction`, `cancelTransaction` and `queuedTransactions` of
 * the Timelocks run: the real code, or any answer.
 */

using NormalTimelock as normalTimelock;
using FastTrackTimelock as fastTrackTimelock;
using CriticalTimelock as criticalTimelock;
using TargetModel as callBackTarget;

methods {
    function _.executeTransaction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function _.delay() external => DISPATCHER(true);
    function _.GRACE_PERIOD() external => DISPATCHER(true);
    function _.acceptAdmin() external => DISPATCHER(true);
    // Asked once, by `_initiate`, on the former Governor: any count, and no call back
    function _.proposalCount() external => NONDET;

    function timelockHash(uint256, uint256, uint256) external returns (bytes32) envfree;
    function sentHash(uint256, uint256, uint256) external returns (bytes32) envfree;
    function sentTextsFit(uint256, uint256) external returns (bool) envfree;
    // Only `sentHash` calls it, on the Governor harness itself
    function _.hashAction(address, uint256, string, bytes, uint256) external => DISPATCHER(true);
    function signatureLength(uint256, uint256) external returns (uint256) envfree;
    function calldataLength(uint256, uint256) external returns (uint256) envfree;
    function actionTarget(uint256, uint256) external returns (address) envfree;
    function actionValue(uint256, uint256) external returns (uint256) envfree;
    function NormalTimelock.GRACE_PERIOD() external returns (uint256) envfree;
    function NormalTimelock.MINIMUM_DELAY() external returns (uint256) envfree;

    unresolved external in _.executeTransaction(address, uint256, string, bytes, uint256) => DISPATCH [
        _.setDelay(uint256),
        _.setPendingAdmin(address),
        TargetModel.callBack(uint256, uint256)
    ] default NONDET;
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

function timelockOf(uint8 proposalType) returns address {
    if (proposalType == 0) {
        return normalTimelock;
    }
    if (proposalType == 1) {
        return fastTrackTimelock;
    }
    return criticalTimelock;
}

function delayOf(uint8 proposalType) returns uint256 {
    if (proposalType == 0) {
        return normalTimelock.delay;
    }
    if (proposalType == 1) {
        return fastTrackTimelock.delay;
    }
    return criticalTimelock.delay;
}

/// Whether the Timelock of this proposal type has `hash` queued
function isQueuedOn(uint8 proposalType, bytes32 hash) returns bool {
    if (proposalType == 0) {
        return normalTimelock.queuedTransactions[hash];
    }
    if (proposalType == 1) {
        return fastTrackTimelock.queuedTransactions[hash];
    }
    return criticalTimelock.queuedTransactions[hash];
}

function assumeDeployed() {
    // The Timelocks are deployed contracts. Solidity checks for code before each call to them
    require nativeCodesize[normalTimelock] != 0 && nativeCodesize[fastTrackTimelock] != 0
        && nativeCodesize[criticalTimelock] != 0;
    // As deployed: one Timelock per type. `initialize` sets them, and never again (GovernorBravoDelegate.sol:106, :130)
    require currentContract.proposalTimelocks[0] == normalTimelock
        && currentContract.proposalTimelocks[1] == fastTrackTimelock
        && currentContract.proposalTimelocks[2] == criticalTimelock;
    // Scope: the Governor is the admin of each Timelock, since `_initiate`. Only a passed proposal can move that role
    // (Timelock.sol:111), and after that the Governor can no longer queue, cancel or execute there
    require normalTimelock.admin == currentContract && fastTrackTimelock.admin == currentContract
        && criticalTimelock.admin == currentContract;
    // Shown in Timelock.spec (`delayStaysWithinBounds`)
    require normalTimelock.delay >= normalTimelock.MINIMUM_DELAY()
        && fastTrackTimelock.delay >= normalTimelock.MINIMUM_DELAY()
        && criticalTimelock.delay >= normalTimelock.MINIMUM_DELAY();
}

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

/// Whether one of the proposal's actions has this hash at `eta`
function hasAction(uint256 id, uint256 eta, bytes32 hash) returns bool {
    if (timelockHash(id, 0, eta) == hash) {
        return true;
    }
    if (actionCount(id) == 2) {
        return timelockHash(id, 1, eta) == hash;
    }
    return false;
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
