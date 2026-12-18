import "../helpers/AcmSummary.spec";

/*
 * OmnichainProposalSender payload check with the real decoding: which payloads are accepted and how many commands they
 * count. The other specs replace this check, see OmnichainProposalSenderSetup.spec.
 *
 * A rule cannot write a nested encoding itself, so OmnichainProposalSenderHarness.sol encodes the given lists and runs
 * the real `_validateProposal` on the result. `execute` and `retryExecute` run here on any bytes.
 *
 * Limits: lists of at most 2 commands, signatures and calldata of at most 64 bytes each.
 */

methods {
    function chainIdToMaxDailyLimit(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourCommandsSent(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourWindowStart(uint16) external returns (uint256) envfree;
    function chainIdToLastProposalSentTimestamp(uint16) external returns (uint256) envfree;
    function proposalCount() external returns (uint256) envfree;
    function storedExecutionHashes(uint256) external returns (bytes32) envfree;

    // Takes the message or rejects it. What is sent is checked in the execute and retry specs
    function _.send(uint16, bytes, bytes, address, address, bytes) external => endpointSend() expect void;
}

persistent ghost bool endpointRejectsG;

function endpointSend() {
    if (endpointRejectsG) {
        revert();
    }
}

definition ONE_DAY() returns mathint = 86400;

/// Lists of different lengths revert (OmnichainProposalSender.sol:313 to :318)
rule unequalListsRevert(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    validateLists@withrevert(e, chain, targets, values, signatures, calldatas, proposalType);
    bool reverted = lastReverted;
    assert values.length != targets.length => reverted;
    assert signatures.length != targets.length => reverted;
    assert calldatas.length != targets.length => reverted;
}

rule unequalListsRevertSatisfy(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    validateLists@withrevert(e, chain, targets, values, signatures, calldatas, proposalType);
    satisfy !lastReverted && targets.length == 2 && targets[0] != targets[1];
}

/// An accepted payload counts one command per target toward the daily limit of its chain, and passes that limit
/// (OmnichainProposalSender.sol:319)
rule acceptedPayloadCountsItsTargets(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    mathint sent0 = chainIdToLast24HourCommandsSent(chain);
    bool opens = e.block.timestamp - chainIdToLast24HourWindowStart(chain) > ONE_DAY();
    validateLists(e, chain, targets, values, signatures, calldatas, proposalType);
    assert to_mathint(chainIdToLast24HourCommandsSent(chain)) == (opens ? 0 : sent0) + targets.length;
    assert chainIdToLast24HourCommandsSent(chain) <= chainIdToMaxDailyLimit(chain);
    assert chainIdToLastProposalSentTimestamp(chain) == e.block.timestamp;
}

rule acceptedPayloadCountsItsTargetsSatisfy(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    validateLists(e, chain, targets, values, signatures, calldatas, proposalType);
    satisfy targets.length == 1 && sent0 != 0 && to_mathint(chainIdToLast24HourCommandsSent(chain)) == sent0 + 1;
}

/// Lists of equal length that fit the daily limit are accepted (OmnichainProposalSender.sol:313 to :319)
rule equalListsAreAccepted(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType,
    address target0, address target1
) {
    require e.msg.value == 0; // The function takes no ether
    // Scenario under test: equal lists, within the limits in the header
    require targets.length <= 2 && values.length == targets.length && signatures.length == targets.length
        && calldatas.length == targets.length;
    // Scope: the text limits in the header
    require targets.length > 0 => signatures[0].length <= 64 && calldatas[0].length <= 64;
    require targets.length > 1 => signatures[1].length <= 64 && calldatas[1].length <= 64;
    // Each target is a well formed address. The ABI decoder rejects any other calldata
    require (targets.length > 0 => targets[0] == target0) && (targets.length > 1 => targets[1] == target1);
    uint256 start = chainIdToLast24HourWindowStart(chain);
    mathint sent = e.block.timestamp - start > ONE_DAY() ? 0 : chainIdToLast24HourCommandsSent(chain);
    // Scenario under test: the daily limit has room, and nothing was sent to this chain at this timestamp
    require e.block.timestamp >= start && sent + targets.length <= to_mathint(chainIdToMaxDailyLimit(chain));
    require chainIdToLastProposalSentTimestamp(chain) != e.block.timestamp;
    validateLists@withrevert(e, chain, targets, values, signatures, calldatas, proposalType);
    assert !lastReverted;
}

/// Two commands that use the limit up exactly
rule equalListsAreAcceptedSatisfy(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    validateLists@withrevert(e, chain, targets, values, signatures, calldatas, proposalType);
    bool ran = !lastReverted;
    satisfy ran && targets.length == 2 && signatures[1].length == 64 && calldatas[1].length == 64
        && chainIdToLast24HourCommandsSent(chain) == chainIdToMaxDailyLimit(chain);
}

/// A payload without any target is accepted, also when the limit is 0 (OmnichainProposalSender.sol:313)
rule emptyPayloadIsAcceptedSatisfy(
    env e, uint16 chain, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType
) {
    validateLists(e, chain, targets, values, signatures, calldatas, proposalType);
    satisfy targets.length == 0 && chainIdToMaxDailyLimit(chain) == 0;
}

/// With no part of the sender replaced, `execute` goes through for a payload of one command
rule executeWithRealDecodingSatisfy(env e, uint16 chain, bytes payload, bytes params, address zroPayer) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    execute(e, chain, payload, params, zroPayer);
    satisfy to_mathint(chainIdToLast24HourCommandsSent(chain)) == sent0 + 1 && !endpointRejectsG;
}

/// With no part of the sender replaced, `retryExecute` goes through for a payload of one command
rule retryWithRealDecodingSatisfy(
    env e, uint256 id, uint16 chain, bytes message, bytes params, address zroPayer, uint256 originalValue
) {
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    retryExecute(e, id, chain, message, params, zroPayer, originalValue);
    satisfy to_mathint(chainIdToLast24HourCommandsSent(chain)) == sent0 + 1;
}
