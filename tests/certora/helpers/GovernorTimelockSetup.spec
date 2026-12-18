import "GovernorProposalSetup.spec";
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
 * actions, on top of what GovernorSteps.spec counts for the outer one.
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
    function NormalTimelock.GRACE_PERIOD() external returns (uint256) envfree;
    function NormalTimelock.MINIMUM_DELAY() external returns (uint256) envfree;

    unresolved external in _.executeTransaction(address, uint256, string, bytes, uint256) => DISPATCH [
        _.setDelay(uint256),
        _.setPendingAdmin(address),
        TargetModel.callBack(uint256, uint256)
    ] default NONDET;
}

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
