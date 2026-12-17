import "../helpers/AcmSummary.spec";

/*
 * Daily command limit of the cross chain sender: how commands are counted per destination chain.
 *
 * The window is fixed, not rolling. It opens at the first send more than one day after the last opening, and the count
 * restarts there. The contract under check is BaseOmnichainControllerSrc, with its internal check made callable
 * (OmnichainDailyLimitHarness.sol). `execute` and `retryExecute` reach it through the payload check.
 */

methods {
    function chainIdToMaxDailyLimit(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourCommandsSent(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourWindowStart(uint16) external returns (uint256) envfree;
    function chainIdToLastProposalSentTimestamp(uint16) external returns (uint256) envfree;
}

definition ONE_DAY() returns mathint = 86400;

/// A send reverts exactly when the clock is before the window start, the count of the window passes the limit, or a
/// proposal already went to this chain at this timestamp. Otherwise it goes through
/// (BaseOmnichainControllerSrc.sol:119, :123, :127, :129)
rule sendRevertsExactlyWhenNotEligible(env e, uint16 chain, uint256 count) {
    // The harness function takes no ether
    require e.msg.value == 0;
    mathint start0 = chainIdToLast24HourWindowStart(chain);
    mathint sent0 = chainIdToLast24HourCommandsSent(chain);
    mathint last0 = chainIdToLastProposalSentTimestamp(chain);
    mathint limit = chainIdToMaxDailyLimit(chain);
    mathint sent1 = e.block.timestamp - start0 > ONE_DAY() ? to_mathint(count) : sent0 + count;
    isEligibleToSend@withrevert(e, chain, count);
    assert lastReverted <=> to_mathint(e.block.timestamp) < start0 || sent1 > limit
        || last0 == to_mathint(e.block.timestamp);
}

/// The last command that fits goes through in a window that already has some
rule sendRevertsExactlyWhenNotEligibleSatisfy(env e, uint16 chain, uint256 count) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    uint256 start0 = chainIdToLast24HourWindowStart(chain);
    isEligibleToSend@withrevert(e, chain, count);
    satisfy !lastReverted && sent0 != 0 && count != 0 && start0 != 0
        && chainIdToLast24HourWindowStart(chain) == start0
        && chainIdToLast24HourCommandsSent(chain) == chainIdToMaxDailyLimit(chain);
}

/// More than one day after the opening, the window opens again at now and counts only this send. Up to and including
/// exactly one day, the send adds to the open window. The send time is now
/// (BaseOmnichainControllerSrc.sol:119 to :134)
rule sendCountsInItsWindow(env e, uint16 chain, uint256 count) {
    mathint start0 = chainIdToLast24HourWindowStart(chain);
    mathint sent0 = chainIdToLast24HourCommandsSent(chain);
    isEligibleToSend(e, chain, count);
    bool opens = e.block.timestamp - start0 > ONE_DAY();
    assert to_mathint(chainIdToLast24HourWindowStart(chain)) == (opens ? to_mathint(e.block.timestamp) : start0);
    assert to_mathint(chainIdToLast24HourCommandsSent(chain)) == (opens ? to_mathint(count) : sent0 + count);
    assert chainIdToLastProposalSentTimestamp(chain) == e.block.timestamp;
}

/// Exactly one day after the opening, the old window still counts
rule sendCountsInItsWindowSatisfy(env e, uint16 chain, uint256 count) {
    mathint start0 = chainIdToLast24HourWindowStart(chain);
    mathint sent0 = chainIdToLast24HourCommandsSent(chain);
    isEligibleToSend(e, chain, count);
    satisfy e.block.timestamp - start0 == ONE_DAY() && start0 != 0 && sent0 != 0 && count != 0
        && to_mathint(chainIdToLast24HourCommandsSent(chain)) == sent0 + count;
}

/// A send to one chain leaves the window of every other chain, and every limit, as they were
/// (BaseOmnichainControllerSrc.sol:121, :132, :134)
rule sendLeavesOtherChains(env e, uint16 chain, uint256 count, uint16 other) {
    uint256 start0 = chainIdToLast24HourWindowStart(other);
    uint256 sent0 = chainIdToLast24HourCommandsSent(other);
    uint256 last0 = chainIdToLastProposalSentTimestamp(other);
    uint256 limit0 = chainIdToMaxDailyLimit(other);
    isEligibleToSend(e, chain, count);
    assert chainIdToMaxDailyLimit(other) == limit0;
    assert other != chain => chainIdToLast24HourWindowStart(other) == start0
        && chainIdToLast24HourCommandsSent(other) == sent0
        && chainIdToLastProposalSentTimestamp(other) == last0;
}

/// The window of one chain restarts while another chain keeps its count
rule sendLeavesOtherChainsSatisfy(env e, uint16 chain, uint256 count, uint16 other) {
    uint256 start0 = chainIdToLast24HourWindowStart(chain);
    uint256 sent0 = chainIdToLast24HourCommandsSent(other);
    isEligibleToSend(e, chain, count);
    satisfy other != chain && sent0 != 0 && chainIdToLast24HourCommandsSent(other) == sent0
        && chainIdToLast24HourWindowStart(chain) != start0;
}

/// Two sends in one window never pass the limit together. With more sends the same holds step by step, as the count
/// after the first one is everything sent in the window so far (BaseOmnichainControllerSrc.sol:123, :127)
rule sendsInOneWindowStayWithinLimit(env e1, env e2, uint16 chain, uint256 count1, uint256 count2) {
    isEligibleToSend(e1, chain, count1);
    uint256 start1 = chainIdToLast24HourWindowStart(chain);
    isEligibleToSend(e2, chain, count2);
    assert chainIdToLast24HourWindowStart(chain) == start1
        => count1 + count2 <= to_mathint(chainIdToMaxDailyLimit(chain));
}

rule sendsInOneWindowStayWithinLimitSatisfy(env e1, env e2, uint16 chain, uint256 count1, uint256 count2) {
    isEligibleToSend(e1, chain, count1);
    uint256 start1 = chainIdToLast24HourWindowStart(chain);
    isEligibleToSend(e2, chain, count2);
    satisfy chainIdToLast24HourWindowStart(chain) == start1 && count1 != 0 && count2 != 0
        && count1 + count2 == to_mathint(chainIdToMaxDailyLimit(chain));
}

/// Twice the limit can go out within two seconds: the full limit at the end of one window, and again as the next one
/// opens. This shows what a fixed window allows
rule twiceTheLimitAcrossWindowsSatisfy(env e1, env e2, uint16 chain, uint256 count) {
    isEligibleToSend(e1, chain, count);
    isEligibleToSend(e2, chain, count);
    satisfy count != 0 && count == chainIdToMaxDailyLimit(chain)
        && e2.block.timestamp > e1.block.timestamp && e2.block.timestamp - e1.block.timestamp <= 2;
}

/// A send of no commands can open a new window, also when the limit is 0 (BaseOmnichainControllerSrc.sol:119 to :127)
rule emptySendOpensWindowSatisfy(env e, uint16 chain) {
    uint256 start0 = chainIdToLast24HourWindowStart(chain);
    isEligibleToSend(e, chain, 0);
    satisfy start0 != 0 && chainIdToMaxDailyLimit(chain) == 0
        && chainIdToLast24HourWindowStart(chain) == e.block.timestamp;
}

/// A window never opens later than the last send, and the last send is never in the future. So the subtraction in the
/// window check never reverts (BaseOmnichainControllerSrc.sol:119, :121, :134)
invariant windowOpensBeforeLastSend(env eNow, uint16 chain)
    chainIdToLast24HourWindowStart(chain) <= chainIdToLastProposalSentTimestamp(chain)
        && chainIdToLastProposalSentTimestamp(chain) <= eNow.block.timestamp
    {
        preserved with (env e) {
            // Block time never goes back, and `eNow` is the latest block
            require e.block.timestamp <= eNow.block.timestamp;
        }
    }

rule windowOpensBeforeLastSendSatisfy(env e, uint16 chain, uint256 count) {
    isEligibleToSend(e, chain, count);
    satisfy chainIdToLast24HourWindowStart(chain) != 0
        && chainIdToLast24HourWindowStart(chain) < chainIdToLastProposalSentTimestamp(chain);
}
