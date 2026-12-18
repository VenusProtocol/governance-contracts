import "../helpers/GovernorTimelockSetup.spec";

/*
 * GovernorBravoDelegate: the `eta` of a proposal is set once, and only by `queue`. The model of the Timelocks and the
 * limits are in GovernorTimelockSetup.spec.
 */

methods {
    // Only a call back into the Governor reaches these here. They answer anything and leave the Timelocks as they are:
    // the rules here only look at the Governor's `eta`, which none of these changes.
    function _.queueTransaction(address, uint256, string, bytes, uint256) external => NONDET;
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external => NONDET;
    function _.queuedTransactions(bytes32) external => NONDET;
}

/// The `eta` of a proposal changes once, from 0, while it is Succeeded, to at least the minimum delay from now. Only
/// `queue` does that, also when an executed action calls it. An id not used yet has no `eta`
/// (GovernorBravoDelegate.sol:325). View functions are filtered: they change nothing. `initialize` is filtered: it
/// reverts once the Timelocks are set (GovernorBravoDelegate.sol:106). `execute` has its own two rules below
rule onlyQueueSetsEta(env e, method f, calldataarg args, uint256 id) filtered {
    f -> !f.isView && f.selector != sig:initialize(address, GovernorBravoDelegateStorageV3.ValidationParams,
        GovernorBravoDelegateStorageV2.ProposalConfig[], address[], address).selector
        && f.selector != sig:execute(uint256).selector
} {
    assumeDeployed();
    require typeOf(id) <= 2; // `propose` takes the type as an enum of three values (GovernorBravoDelegate.sol:233)
    // The step before: an unused id has no `eta`. The last assert shows it for the next step
    require id > currentContract.proposalCount => etaOf(id) == 0;
    // No proposal found before `_initiate` sets the initial id (GovernorBravoDelegate.sol:236, :548)
    require currentContract.initialProposalId == 0 => currentContract.proposalCount == 0;
    require currentContract.proposalCount < max_uint256; // It rises by one per proposal
    uint256 eta0 = etaOf(id);
    uint8 state0 = stateNumber@withrevert(e, id);
    bool found = !lastReverted;
    f(e, args);
    uint256 eta1 = etaOf(id);
    assert eta1 != eta0 => eta0 == 0 && found && state0 == SUCCEEDED();
    assert eta1 != eta0 => to_mathint(eta1) >= e.block.timestamp + normalTimelock.MINIMUM_DELAY();
    assert eta1 != eta0 => f.selector == sig:queue(uint256).selector;
    assert id > currentContract.proposalCount => eta1 == 0;
}

rule onlyQueueSetsEtaSatisfy(env e, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    uint256 eta0 = etaOf(id);
    queue(e, id);
    satisfy eta0 == 0 && etaOf(id) != 0;
}

/// The same when a proposal is executed: an action can call `queue`. Two rules, by the number of actions
function checkExecuteSetsEtaOnlyByQueue(env e, uint256 executing, uint256 id) {
    require typeOf(id) <= 2; // `propose` takes the type as an enum of three values (GovernorBravoDelegate.sol:233)
    // The step before: an unused id has no `eta`. The last assert shows it for the next step
    require id > currentContract.proposalCount => etaOf(id) == 0;
    uint256 eta0 = etaOf(id);
    uint8 state0 = stateNumber@withrevert(e, id);
    bool found = !lastReverted;
    execute(e, executing);
    uint256 eta1 = etaOf(id);
    assert eta1 != eta0 => eta0 == 0 && found && state0 == SUCCEEDED();
    assert eta1 != eta0 => to_mathint(eta1) >= e.block.timestamp + normalTimelock.MINIMUM_DELAY();
    assert id > currentContract.proposalCount => eta1 == 0;
}

rule executeSetsEtaOnlyByQueueOneAction(env e, uint256 executing, uint256 id) {
    require actionCount(executing) == 1; // Scope: one action. Two actions are in the next rule
    assumeDeployed();
    assumeSentProposal(executing);
    checkExecuteSetsEtaOnlyByQueue(e, executing, id);
}

rule executeSetsEtaOnlyByQueueTwoActions(env e, uint256 executing, uint256 id) {
    require actionCount(executing) == 2; // Scope: two actions. One action is in the rule above
    assumeDeployed();
    assumeSentProposal(executing);
    checkExecuteSetsEtaOnlyByQueue(e, executing, id);
}

/// An executed action calls `queue` for another proposal
rule executeSetsEtaOnlyByQueueOneActionSatisfy(env e, uint256 executing, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    assumeSentProposal(executing);
    uint256 eta0 = etaOf(id);
    execute(e, executing);
    satisfy eta0 == 0 && etaOf(id) != 0 && id != executing && actionCount(executing) == 1;
}

rule executeSetsEtaOnlyByQueueTwoActionsSatisfy(env e, uint256 executing, uint256 id) {
    assumeDeployed();
    assumeProposal(id);
    assumeSentProposal(executing);
    uint256 eta0 = etaOf(id);
    execute(e, executing);
    satisfy eta0 == 0 && etaOf(id) != 0 && id != executing && actionCount(executing) == 2;
}
