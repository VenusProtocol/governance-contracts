/*
 * RiskOracle `publishBulkRiskParameterUpdates` on the real code: each entry is stored like a single update, with ids in
 * order, and one bad entry or list length rejects the whole call.
 *
 * That the strings and bytes of every entry reach the publish step unchanged is in RiskOracleBulkContent.spec, and how
 * one publish stores them is in RiskOraclePublish.spec.
 *
 * Limits: lists of at most 2 entries, and strings and bytes, given or stored, of at most 64 bytes (`loop_iter` 2 and
 * `hashing_length_bound` 64 in the conf). The rules on what a call stores are for one entry. RiskOracleBulkContent.spec
 * shows that a longer call runs the same publish step once per entry, in order.
 */

methods {
    function stringHashAt(string[], uint256) external returns (bytes32) envfree;
    function referenceIdHash(uint256) external returns (bytes32) envfree;
    function updateTypeHash(uint256) external returns (bytes32) envfree;
    function newValueHash(uint256) external returns (bytes32) envfree;
    function additionalDataHash(uint256) external returns (bytes32) envfree;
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
    string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    bytes32 key = stringHashAt(updateTypes, i);
    // An active type and a nonzero market
    require currentContract.activeUpdateTypes[key] && markets[i] != 0;
    address market;
    uint96 poolId;
    uint32 dstEid;
    // Valid values of their types. Inside a list the Prover could also pick a larger one, which the call rejects
    require markets[i] == market && poolIds[i] == poolId && dstEids[i] == dstEid;
    // The limits in the header
    require referenceIds[i].length <= 64 && newValues[i].length <= 64 && updateTypes[i].length <= 64;
    require additionalData[i].length <= 64;
    // Shown by `latestIdMatchesItsPair` in RiskOracleUpdates.spec
    require latestId(key, markets[i]) <= counter();
    assumeReadable(latestId(key, markets[i]));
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

/// A call with valid entries from an authorized sender goes through (RiskOracle.sol:203 to :227). Two rules: for one
/// entry and for two
rule bulkSucceedsOtherwiseOneEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    assumeEntries(referenceIds, 1);
    // Scenario under test: equal lists
    require newValues.length == 1 && updateTypes.length == 1 && markets.length == 1 && poolIds.length == 1;
    require dstEids.length == 1 && additionalData.length == 1;
    // Scenario under test: an authorized sender, no BNB sent
    require currentContract.authorizedSenders[e.msg.sender] && e.msg.value == 0;
    // The counter rises by one per update, so it cannot get near 2^256
    require counter() < 2^255;
    assumeValidEntry(referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData, 0);
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert !lastReverted;
}

rule bulkSucceedsOtherwiseOneEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy !lastReverted && referenceIds.length == 1 && newValues[0].length == 32
        && updateTypes[0].length == 9;
}

rule bulkSucceedsOtherwiseTwoEntries(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    assumeEntries(referenceIds, 2);
    // Scenario under test: equal lists
    require newValues.length == 2 && updateTypes.length == 2 && markets.length == 2 && poolIds.length == 2;
    require dstEids.length == 2 && additionalData.length == 2;
    // Scenario under test: an authorized sender, no BNB sent
    require currentContract.authorizedSenders[e.msg.sender] && e.msg.value == 0;
    // The counter rises by one per update, so it cannot get near 2^256
    require counter() < 2^255;
    // Scope: the first new value has 32 or 64 bytes, the lengths the stewards accept. The second entry can read it
    // back, and the Prover only approximates how Solidity stores a last word that is partly used
    require newValues[0].length == 32 || newValues[0].length == 64;
    assumeValidEntry(referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData, 0);
    assumeValidEntry(referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData, 1);
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert !lastReverted;
}

rule bulkSucceedsOtherwiseTwoEntriesSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates@withrevert(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy !lastReverted && referenceIds.length == 2 && markets[0] != markets[1]
        && newValues[0].length == 32 && updateTypes[0].length == 9;
}

/// Scenario under test: `n` entries. The ids they get hold no texts yet (`noContentOutsideCounter` in
/// RiskOracleUpdates.spec)
function assumeEntries(string[] referenceIds, uint256 n) {
    require referenceIds.length == n; // See above
    assumeNoContent(idAt(counter(), 0));
    if (n == 2) {
        assumeNoContent(idAt(counter(), 1));
    }
}

function assumeNoContent(uint256 id) {
    uint256 a; uint256 b; uint256 c; uint256 d; uint256 f;
    a, b, c, d, f = contentLengths(id);
    // See `assumeEntries`
    require a == 0 && b == 0 && c == 0 && d == 0 && f == 0;
}

/// The counter rises by the number of entries. Entry `i` gets the id `i + 1` past the old counter and is stored with
/// its own market, type key, pool and destination, the sender and the time (RiskOracle.sol:216 to :226, :292 to
/// :306)
function checkBulkStores(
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

rule bulkStoresOneEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 i
) {
    assumeEntries(referenceIds, 1);
    checkBulkStores(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData, i
    );
}

rule bulkStoresOneEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy referenceIds.length == 1 && counter() == 2 && currentContract.updatesById[2].poolId == 1
        && currentContract.updatesById[2].destLzEid == 30101;
}

/// The entry is the latest of its pair. The latest id of every other pair stays (RiskOracle.sol:309)
rule bulkMovesLatestIdOneEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, bytes32 otherKey, address otherMarket
) {
    assumeEntries(referenceIds, 1);
    // Scenario under test: one entry
    require updateTypes.length == 1 && markets.length == 1;
    bytes32 key = stringHashAt(updateTypes, 0);
    uint256 counter0 = counter();
    uint256 other0 = latestId(otherKey, otherMarket);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert to_mathint(latestId(key, markets[0])) == counter0 + 1;
    assert otherKey != key || otherMarket != markets[0] => latestId(otherKey, otherMarket) == other0;
}

rule bulkMovesLatestIdOneEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: one entry
    require updateTypes.length == 1 && markets.length == 1;
    bytes32 key = stringHashAt(updateTypes, 0);
    uint256 latest0 = latestId(key, markets[0]);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy referenceIds.length == 1 && latest0 == 1 && latestId(key, markets[0]) == 2;
}

/// Scope: the stored new value of `id` has 0, 32 or 64 bytes. The Prover only approximates how Solidity cuts off a last
/// word that is partly used. The stewards accept 32 or 64 bytes
function assumeWholeWords(uint256 id) {
    uint256 a; uint256 b; uint256 length; uint256 c; uint256 d;
    a, b, length, c, d = contentLengths(id);
    require length == 0 || length == 32 || length == 64; // See above
}

/// The entry records the value before it: that of the latest update of its pair (RiskOracle.sol:289, :290, :299)
rule bulkRecordsPreviousValueOneEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    assumeEntries(referenceIds, 1);
    // Scenario under test: one entry
    require updateTypes.length == 1 && markets.length == 1;
    bytes32 key = stringHashAt(updateTypes, 0);
    uint256 counter0 = counter();
    // Shown by `latestIdMatchesItsPair` in RiskOracleUpdates.spec
    require latestId(key, markets[0]) <= counter0;
    assumeWholeWords(latestId(key, markets[0]));
    bytes32 before = newValueHash(latestId(key, markets[0]));
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert previousValueHash(idAt(counter0, 0)) == before;
}

rule bulkRecordsPreviousValueOneEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    // Scenario under test: one entry
    require updateTypes.length == 1 && markets.length == 1;
    bytes32 key = stringHashAt(updateTypes, 0);
    uint256 latest0 = latestId(key, markets[0]);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy referenceIds.length == 1 && latest0 == 1 && previousValueHash(2) == newValueHash(1)
        && newValueHash(2) != newValueHash(1);
}

/// The strings and bytes of every stored update stay as they are (RiskOracle.sol:306)
function checkBulkKeepsStoredContent(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 id
) {
    // Scenario under test: an update that is already stored
    require id != 0 && id <= counter();
    bytes32 referenceId0 = referenceIdHash(id);
    bytes32 updateType0 = updateTypeHash(id);
    bytes32 newValue0 = newValueHash(id);
    bytes32 previousValue0 = previousValueHash(id);
    bytes32 additionalData0 = additionalDataHash(id);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert referenceIdHash(id) == referenceId0;
    assert updateTypeHash(id) == updateType0;
    assert newValueHash(id) == newValue0;
    assert previousValueHash(id) == previousValue0;
    assert additionalDataHash(id) == additionalData0;
}

rule bulkKeepsStoredContentOneEntry(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 id
) {
    assumeEntries(referenceIds, 1);
    checkBulkKeepsStoredContent(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData, id
    );
}

rule bulkKeepsStoredContentOneEntrySatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    uint256 counter0 = counter();
    bytes32 value0 = newValueHash(1);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy counter0 == 1 && counter() == 2 && newValueHash(1) == value0 && newValueHash(2) != value0;
}
