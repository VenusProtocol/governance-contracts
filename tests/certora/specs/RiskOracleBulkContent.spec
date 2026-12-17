/*
 * RiskOracle `publishBulkRiskParameterUpdates`: every entry reaches the publish step complete and in order.
 *
 * `_publishUpdate` is replaced here by a record of what each call receives, and it may fail for any entry. What the
 * real step does with its input is in RiskOraclePublish.spec, and the real bulk call is in RiskOracleBulk.spec.
 *
 * Limits: lists of at most 3 entries, strings and bytes of at most 96 bytes (`loop_iter` 3 and
 * `hashing_length_bound` 96 in the conf).
 */

methods {
    // Records the input. The real step returns nothing. It can revert, and so can this
    function RiskOracle._publishUpdate(
        string memory referenceId, bytes memory newValue, string memory updateType, address market, uint96 poolId,
        uint32 dstEid, bytes memory additionalData
    ) internal => recordEntry(referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
}

/// Number of publish steps so far, and what each one received
persistent ghost mathint stepsG;
persistent ghost mapping(mathint => bytes32) referenceIdG;
persistent ghost mapping(mathint => bytes32) newValueG;
persistent ghost mapping(mathint => bytes32) updateTypeG;
persistent ghost mapping(mathint => address) marketG;
persistent ghost mapping(mathint => uint96) poolIdG;
persistent ghost mapping(mathint => uint32) dstEidG;
persistent ghost mapping(mathint => bytes32) additionalDataG;
/// Whether the step at this position fails
persistent ghost mapping(mathint => bool) stepRevertsG;

function recordEntry(
    string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    if (stepRevertsG[stepsG]) {
        revert();
    }
    referenceIdG[stepsG] = keccak256(referenceId);
    newValueG[stepsG] = keccak256(newValue);
    updateTypeG[stepsG] = keccak256(updateType);
    marketG[stepsG] = market;
    poolIdG[stepsG] = poolId;
    dstEidG[stepsG] = dstEid;
    additionalDataG[stepsG] = keccak256(additionalData);
    stepsG = stepsG + 1;
}

/// One publish step runs per entry, in list order, with the values at that position of every list
/// (RiskOracle.sol:216 to :226)
rule bulkPublishesEveryEntryInOrder(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    // The record starts empty
    require stepsG == 0;
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert stepsG == to_mathint(referenceIds.length);
    // Scenario under test: one position. The lists have equal lengths here: see `bulkNeedsEqualLengths`
    require i < referenceIds.length && i < newValues.length && i < updateTypes.length && i < markets.length;
    require i < poolIds.length && i < dstEids.length && i < additionalData.length;
    assert referenceIdG[i] == keccak256(referenceIds[i]);
    assert newValueG[i] == keccak256(newValues[i]);
    assert updateTypeG[i] == keccak256(updateTypes[i]);
    assert marketG[i] == markets[i];
    assert poolIdG[i] == poolIds[i];
    assert dstEidG[i] == dstEids[i];
    assert additionalDataG[i] == keccak256(additionalData[i]);
}

/// Three entries with different values
rule bulkPublishesEveryEntryInOrderSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // The record starts empty
    require stepsG == 0;
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy stepsG == 3 && newValueG[0] != newValueG[1] && newValueG[1] != newValueG[2] && marketG[0] != marketG[2]
        && updateTypeG[0] != updateTypeG[2];
}

/// When the publish step of any one entry fails, the whole call reverts and nothing is stored
/// (RiskOracle.sol:217)
rule bulkIsAllOrNothing(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    // The record starts empty
    require stepsG == 0;
    // Scenario under test: the step of one entry of the list fails
    require i < referenceIds.length && stepRevertsG[i];
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert lastReverted;
}

/// The last of three entries fails after two went through
rule bulkIsAllOrNothingSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // The record starts empty
    require stepsG == 0;
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy lastReverted && stepRevertsG[2] && stepsG == 2 && referenceIds.length == 3;
}
