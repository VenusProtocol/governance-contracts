/*
 * RiskOracle `publishBulkRiskParameterUpdates` on the real code: each entry is stored like a single update, with ids in
 * order, and one bad entry or list length rejects the whole call.
 *
 * That the strings and bytes of every entry reach the publish step unchanged is in RiskOracleBulkContent.spec, and how
 * one publish stores them is in RiskOraclePublish.spec.
 *
 * Limits: lists of at most 2 entries, and strings and bytes, given or stored, of at most 64 bytes (`loop_iter` 2 and
 * `hashing_length_bound` 64 in the conf).
 */

methods {
    function stringHashAt(string[], uint256) external returns (bytes32) envfree;
    function newValueHash(uint256) external returns (bytes32) envfree;
    function previousValueHash(uint256) external returns (bytes32) envfree;
    function contentLengths(uint256) external returns (uint256, uint256, uint256, uint256, uint256) envfree;
}

definition counter() returns uint256 = currentContract.updateCounter;
definition latestId(bytes32 key, address market) returns uint256 =
    currentContract.latestUpdateIdByMarketAndType[key][market];
/// Id of entry `i`. The counter rises by one per update, so the sum cannot pass 2^256
definition idAt(uint256 counter0, uint256 i) returns uint256 = require_uint256(counter0 + 1 + i);

/// The stored strings and bytes of `id` can be read and are within the limit in the header
function assumeReadable(uint256 id) {
    uint256 a; uint256 b; uint256 c; uint256 d; uint256 f;
    // This read reverts on a length word Solidity never writes, which the Prover could start from
    a, b, c, d, f = contentLengths(id);
    // Scope: the limit in the header
    require a <= 64 && b <= 64 && c <= 64 && d <= 64 && f <= 64;
}

/// Scenario under test: entry `i` has an active type and a nonzero market, within the limits in the header
function assumeValidEntry(
    string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, bytes[] additionalData,
    uint256 i
) {
    bytes32 key = stringHashAt(updateTypes, i);
    // An active type and a nonzero market
    require currentContract.activeUpdateTypes[key] && markets[i] != 0;
    address market;
    // The market is a valid address. Inside a list the Prover could also pick a longer value, which no caller can send
    require markets[i] == market;
    // The limits in the header
    require referenceIds[i].length <= 64 && newValues[i].length <= 64 && updateTypes[i].length <= 64;
    require additionalData[i].length <= 64;
    assumeReadable(latestId(key, markets[i]));
    assumeReadable(idAt(counter(), i));
}

/// An empty call, and any list whose length differs from the first one, reverts (RiskOracle.sol:206 to :212)
rule bulkNeedsEqualLengths(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    bool ran = !lastReverted;
    assert ran => referenceIds.length != 0;
    assert ran => newValues.length == referenceIds.length;
    assert ran => updateTypes.length == referenceIds.length;
    assert ran => markets.length == referenceIds.length;
    assert ran => poolIds.length == referenceIds.length;
    assert ran => dstEids.length == referenceIds.length;
    assert ran => additionalData.length == referenceIds.length;
}

/// One destination too many rejects a call whose other lists match
rule bulkNeedsEqualLengthsSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy lastReverted && authorized && e.msg.value == 0 && referenceIds.length == 1 && newValues.length == 1
        && updateTypes.length == 1 && markets.length == 1 && poolIds.length == 1 && additionalData.length == 1
        && dstEids.length == 2;
}

/// The whole call reverts for a sender that is not authorized, and when any one entry has market 0 or a type that is
/// not active (RiskOracle.sol:43, :283, :285)
rule bulkNeedsEveryEntryValid(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    // Scenario under test: one position of the lists
    require i < markets.length && i < updateTypes.length;
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    bool active = currentContract.activeUpdateTypes[stringHashAt(updateTypes, i)];
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    bool ran = !lastReverted;
    assert ran => authorized;
    assert ran => active;
    assert ran => markets[i] != 0;
}

/// A good first entry does not save a call whose second entry has a type that is not active
rule bulkNeedsEveryEntryValidSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: two entries
    require updateTypes.length == 2 && markets.length == 2;
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    bool active0 = currentContract.activeUpdateTypes[stringHashAt(updateTypes, 0)];
    bool active1 = currentContract.activeUpdateTypes[stringHashAt(updateTypes, 1)];
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy lastReverted && authorized && active0 && !active1 && markets[0] != 0 && markets[1] != 0
        && e.msg.value == 0 && referenceIds.length == 2 && newValues.length == 2 && poolIds.length == 2
        && dstEids.length == 2 && additionalData.length == 2;
}

/// A call with one or two valid entries from an authorized sender goes through (RiskOracle.sol:203 to :227)
rule bulkSucceedsOtherwise(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    uint256 n = referenceIds.length;
    // Scenario under test: one or two entries, equal lists, an authorized sender, no BNB sent
    require n == 1 || n == 2;
    require newValues.length == n && updateTypes.length == n && markets.length == n && poolIds.length == n;
    require dstEids.length == n && additionalData.length == n;
    require currentContract.authorizedSenders[e.msg.sender] && e.msg.value == 0;
    // The counter rises by one per update, so it cannot get near 2^256
    require counter() < 2^255;
    assumeValidEntry(referenceIds, newValues, updateTypes, markets, additionalData, 0);
    if (n == 2) {
        assumeValidEntry(referenceIds, newValues, updateTypes, markets, additionalData, 1);
    }
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert !lastReverted;
}

rule bulkSucceedsOtherwiseSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy !lastReverted && referenceIds.length == 2 && markets[0] != markets[1]
        && newValues[0].length == 32 && updateTypes[0].length == 9;
}

/// The counter rises by the number of entries. Entry `i` gets the id `i + 1` past the old counter and is stored with
/// its own market, type key, pool and destination, the sender and the time (RiskOracle.sol:216 to :226, :292 to :306)
rule bulkStoresEveryEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    uint256 counter0 = counter();
    // Scenario under test: one position of the lists
    require i < markets.length && i < updateTypes.length && i < poolIds.length && i < dstEids.length;
    bytes32 key = stringHashAt(updateTypes, i);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert to_mathint(counter()) == counter0 + referenceIds.length;
    uint256 id = idAt(counter0, i);
    assert currentContract.updatesById[id].updateId == id;
    assert currentContract.updatesById[id].market == markets[i];
    assert currentContract.updatesById[id].updateTypeKey == key;
    assert currentContract.updatesById[id].timestamp == e.block.timestamp;
    assert currentContract.updatesById[id].publisher == e.msg.sender;
    assert currentContract.updatesById[id].poolId == poolIds[i];
    assert currentContract.updatesById[id].destLzEid == dstEids[i];
}

/// Two different entries end up under ids 1 and 2
rule bulkStoresEveryEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy counter() == 2 && referenceIds.length == 2
        && currentContract.updatesById[1].market != currentContract.updatesById[2].market
        && currentContract.updatesById[1].poolId == 0 && currentContract.updatesById[2].poolId == 1;
}

/// After two entries the second one is the latest of its pair, and the first one is too unless both name the same pair.
/// The latest id of every other pair stays (RiskOracle.sol:309)
rule bulkMovesOnlyItsLatestIds(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, bytes32 otherKey, address otherMarket
) {
    // Scenario under test: two entries
    require updateTypes.length == 2 && markets.length == 2;
    uint256 counter0 = counter();
    bytes32 key0 = stringHashAt(updateTypes, 0);
    bytes32 key1 = stringHashAt(updateTypes, 1);
    bool samePair = key0 == key1 && markets[0] == markets[1];
    uint256 other0 = latestId(otherKey, otherMarket);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert to_mathint(latestId(key1, markets[1])) == counter0 + 2;
    assert !samePair => to_mathint(latestId(key0, markets[0])) == counter0 + 1;
    assert (otherKey != key0 || otherMarket != markets[0]) && (otherKey != key1 || otherMarket != markets[1])
        => latestId(otherKey, otherMarket) == other0;
}

/// Two types of one market, each with its own latest id
rule bulkMovesOnlyItsLatestIdsSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: two entries
    require updateTypes.length == 2 && markets.length == 2;
    bytes32 key0 = stringHashAt(updateTypes, 0);
    bytes32 key1 = stringHashAt(updateTypes, 1);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy markets[0] == markets[1] && latestId(key0, markets[0]) == 1 && latestId(key1, markets[1]) == 2;
}

/// Every entry records the value before it: that of the latest update of its pair, which for a second entry with the
/// same pair is the first entry (RiskOracle.sol:289, :290, :299)
rule bulkRecordsPreviousValues(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: two entries
    require updateTypes.length == 2 && markets.length == 2;
    uint256 counter0 = counter();
    bytes32 key0 = stringHashAt(updateTypes, 0);
    bytes32 key1 = stringHashAt(updateTypes, 1);
    bool samePair = key0 == key1 && markets[0] == markets[1];
    // Shown by `latestIdMatchesItsPair` in RiskOracleUpdates.spec
    require latestId(key0, markets[0]) <= counter0 && latestId(key1, markets[1]) <= counter0;
    bytes32 before0 = newValueHash(latestId(key0, markets[0]));
    bytes32 before1 = newValueHash(latestId(key1, markets[1]));
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    uint256 id0 = idAt(counter0, 0);
    uint256 id1 = idAt(counter0, 1);
    assert previousValueHash(id0) == before0;
    assert previousValueHash(id1) == (samePair ? newValueHash(id0) : before1);
}

/// Two entries for one pair with different values
rule bulkRecordsPreviousValuesSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: two entries
    require updateTypes.length == 2 && markets.length == 2;
    bool samePair = stringHashAt(updateTypes, 0) == stringHashAt(updateTypes, 1) && markets[0] == markets[1];
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy samePair && counter() == 2 && previousValueHash(2) == newValueHash(1)
        && newValueHash(2) != newValueHash(1);
}
