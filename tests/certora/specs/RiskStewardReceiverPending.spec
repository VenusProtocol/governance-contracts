import "./RiskStewardReceiverBase.spec";

/*
 * RiskStewardReceiver: at most one open local update per type and market. Open means Pending and within its 2 days.
 *
 * This holds when a market address names one market on one chain, so that the oracle never has both a local and a
 * remote update for one type and market address. A remote update skips the check for an open one and becomes the last
 * registered update (RiskStewardReceiver.sol:279, :515), so without that assumption a second local update can be
 * registered.
 */

methods {
    // The owner in `sweepNative`: only its answer matters here, see RiskStewardReceiverBase.spec
    unresolved external in _._ => DISPATCH(use_fallback=true) [] default NONDET;
}

definition isOpen(uint256 id, mathint time) returns bool = isPending(id) && !outlived(id, time);

/// Every open local update is the last registered one of its type and market, so two open ones are the same update.
/// This is one step of an induction: an update that is open now was open before, so the statement after the last call
/// gives the statement before this one. View functions are filtered: they change nothing
rule openLocalUpdateIsTheLastRegistered(env e, method f, calldataarg args, uint256 processed, uint256 id)
    filtered { f -> !f.isView }
{
    bytes32 key = oracle.typeKeyOf(id);
    address market = marketOf(id);
    // The same statement after the call before
    require isOpen(id, e.block.timestamp) && isLocal(id) => registeredFor(key, market) == id;
    // A registered id is never 0, see `registeredUpdatesExist` in RiskStewardReceiverStatus.spec
    require !isNone(id) => id != 0;
    // The assumption of this spec: updates for one type and market are for one chain
    require oracle.typeKeyOf(processed) == key && marketOf(processed) == market
        => (isLocal(processed) <=> isLocal(id));
    if (f.selector == sig:processUpdate(uint256).selector) {
        processUpdate(e, processed);
    } else {
        f(e, args);
    }
    assert isOpen(id, e.block.timestamp) && isLocal(id) => registeredFor(key, market) == id;
}

/// An open update of one market next to an open update of the same type for another market
rule openLocalUpdateIsTheLastRegisteredSatisfy(env e, uint256 processed, uint256 id) {
    bytes32 key = oracle.typeKeyOf(id);
    bool open0 = isOpen(id, e.block.timestamp);
    processUpdate(e, processed);
    satisfy open0 && isLocal(id) && isLocal(processed) && processed != id && isOpen(processed, e.block.timestamp)
        && oracle.typeKeyOf(processed) == key && registeredFor(key, marketOf(id)) == id;
}

/// Without the assumption two local updates of one type and market can be open at once: a remote update with the same
/// market address is sent in between
rule mixedChainsAllowTwoOpenUpdates(env e1, env e2, uint256 first, uint256 remote, uint256 second) {
    bytes32 key = oracle.typeKeyOf(first);
    address market = marketOf(first);
    // Scenario under test: `first` is open and the last registered one. `remote` and `second` have its type and market
    // and are published after it, `remote` for another chain
    require isLocal(first) && isLocal(second) && !isLocal(remote);
    require first != 0 && first < remote && remote < second;
    require oracle.typeKeyOf(remote) == key && marketOf(remote) == market;
    require oracle.typeKeyOf(second) == key && marketOf(second) == market;
    require isOpen(first, e1.block.timestamp) && registeredFor(key, market) == first;
    processUpdate(e1, remote);
    oracle.setLatest(e2, second);
    processUpdate(e2, second);
    satisfy isOpen(first, e2.block.timestamp) && isOpen(second, e2.block.timestamp)
        && e2.block.timestamp > e1.block.timestamp;
}
