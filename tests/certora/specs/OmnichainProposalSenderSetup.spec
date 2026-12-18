import "../helpers/AcmSummary.spec";

/*
 * Shared by the OmnichainProposalSender specs. It holds no rule.
 *
 * Payload check: decoding four nested lists in every rule is too heavy, so `_validateProposal` is replaced here. For
 * each payload, by its hash, it either rejects (bytes that do not decode, or lists of different lengths) or runs the
 * real daily limit check with any number of commands. The real payload check runs in
 * OmnichainProposalSenderPayload.spec and the daily limit check has its own rules in OmnichainDailyLimit.spec.
 */

methods {
    function proposalCount() external returns (uint256) envfree;
    function storedExecutionHashes(uint256) external returns (bytes32) envfree;
    function LZ_ENDPOINT() external returns (address) envfree;
    function accessControlManager() external returns (address) envfree;
    function owner() external returns (address) envfree;
    function paused() external returns (bool) envfree;
    function chainIdToMaxDailyLimit(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourCommandsSent(uint16) external returns (uint256) envfree;
    function chainIdToLast24HourWindowStart(uint16) external returns (uint256) envfree;
    function chainIdToLastProposalSentTimestamp(uint16) external returns (uint256) envfree;

    function remoteLength(uint16) external returns (uint256) envfree;
    function remoteHash(uint16) external returns (bytes32) envfree;
    function pathHash(bytes) external returns (bytes32) envfree;
    function isZeroAddress(bytes) external returns (bool) envfree;
    function messageHash(bytes, uint256) external returns (bytes32) envfree;
    function failedSendHash(uint16, bytes, uint256, bytes, uint256) external returns (bytes32) envfree;
    function executionHash(uint16, bytes, bytes, uint256) external returns (bytes32) envfree;
    function proposalHash(bytes) external returns (bytes32) envfree;

    function OmnichainProposalSender._validateProposal(uint16 chain, bytes memory payload) internal with (env e)
        => checkPayload(e, chain, payload);
}

/// Per payload hash: whether the payload check rejects it, and how many commands it carries
persistent ghost mapping(bytes32 => bool) malformedG;
persistent ghost mapping(bytes32 => uint256) commandCountG;

function checkPayload(env e, uint16 chain, bytes payload) {
    bytes32 key = keccak256(payload);
    if (malformedG[key]) {
        revert();
    }
    env inner;
    // Same block as the send. The harness function takes no ether and does not read its caller
    require inner.block.timestamp == e.block.timestamp && inner.msg.value == 0;
    countCommands@withrevert(inner, chain, commandCountG[key]);
    if (lastReverted) {
        revert();
    }
}

definition ONE_DAY() returns mathint = 86400;

definition opensWindow(env e, uint16 chain) returns bool =
    e.block.timestamp - chainIdToLast24HourWindowStart(chain) > ONE_DAY();

/// Commands counted in the window once this send is added (BaseOmnichainControllerSrc.sol:119 to :123)
definition countAfter(env e, uint16 chain, mathint count) returns mathint =
    opensWindow(e, chain) ? count : chainIdToLast24HourCommandsSent(chain) + count;

/// The daily limit check passes (BaseOmnichainControllerSrc.sol:127, :129)
definition fitsDailyLimit(env e, uint16 chain, mathint count) returns bool =
    e.block.timestamp >= chainIdToLast24HourWindowStart(chain)
        && countAfter(e, chain, count) <= to_mathint(chainIdToMaxDailyLimit(chain))
        && chainIdToLastProposalSentTimestamp(chain) != e.block.timestamp;

/// Functions only the harness has, next to the contract's own
definition isHarnessOnly(method f) returns bool =
    f.selector == sig:countCommands(uint16,uint256).selector
    || f.selector == sig:validateLists(uint16,address[],uint256[],string[],bytes[],uint8).selector;

definition isExecute(method f) returns bool = f.selector == sig:execute(uint16,bytes,bytes,address).selector;
definition isRetry(method f) returns bool =
    f.selector == sig:retryExecute(uint256,uint16,bytes,bytes,address,uint256).selector;
definition isWithdraw(method f) returns bool =
    f.selector == sig:fallbackWithdraw(address,uint256,uint16,bytes,bytes,uint256).selector;
