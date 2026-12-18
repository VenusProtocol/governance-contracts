/*
 * RiskOracle `publishRiskParameterUpdate`: who can publish what, and what exactly is stored.
 *
 * Strings and bytes are compared by hash and read through RiskOracleHarness.sol. As usual for the Prover, two different
 * inputs never hash to the same value. Switching a type off or removing a sender stops only new updates, so nothing
 * here says that an update already stored loses its effect.
 *
 * Limits: every string and bytes value, given or stored, has at most 96 bytes (`loop_iter` 3 and
 * `hashing_length_bound` 96 in the conf). The stewards accept values of 32 or 64 bytes, and a type has at most 64.
 * The rules on the stored new value, previous value and additional data take lengths of 0, 32, 64 or 96 bytes.
 */

methods {
    function stringHash(string) external returns (bytes32) envfree;
    function bytesHash(bytes) external returns (bytes32) envfree;
    function referenceIdHash(uint256) external returns (bytes32) envfree;
    function updateTypeHash(uint256) external returns (bytes32) envfree;
    function newValueHash(uint256) external returns (bytes32) envfree;
    function previousValueHash(uint256) external returns (bytes32) envfree;
    function additionalDataHash(uint256) external returns (bytes32) envfree;
    function contentLengths(uint256) external returns (uint256, uint256, uint256, uint256, uint256) envfree;
}

definition counter() returns uint256 = currentContract.updateCounter;
definition latestId(bytes32 key, address market) returns uint256 =
    currentContract.latestUpdateIdByMarketAndType[key][market];

/// The stored strings and bytes of `id` can be read and are within the limit in the header
function assumeReadable(uint256 id) {
    uint256 a; uint256 b; uint256 c; uint256 d; uint256 f;
    // This read reverts on a length word Solidity never writes, which the Prover could start from
    a, b, c, d, f = contentLengths(id);
    // Scope: the limit in the header
    require a <= 96 && b <= 96 && c <= 96 && d <= 96 && f <= 96;
}

/// Whole 32 byte words. The Prover only approximates how Solidity cuts off a last word that is partly used
definition isWholeWords(uint256 length) returns bool = length == 0 || length == 32 || length == 64 || length == 96;

/// Publishing reverts for a sender that is not authorized, a type that is not active, and market 0
/// (RiskOracle.sol:43, :283, :285)
rule publishNeedsSenderTypeAndMarket(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    bool active = currentContract.activeUpdateTypes[stringHash(updateType)];
    publishRiskParameterUpdate@withrevert(
        e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData
    );
    bool ran = !lastReverted;
    assert ran => authorized;
    assert ran => active;
    assert ran => market != 0;
}

rule publishNeedsSenderTypeAndMarketSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy e.msg.sender != 0 && updateType.length == 9 && newValue.length == 32 && counter() == 2;
}

/// With an authorized sender, an active type and a nonzero market, publishing goes through
/// (RiskOracle.sol:43, :283, :285)
rule publishSucceedsOtherwise(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 key = stringHash(updateType);
    // Scenario under test: every condition holds, and the call sends no BNB
    require currentContract.authorizedSenders[e.msg.sender] && currentContract.activeUpdateTypes[key];
    require market != 0 && e.msg.value == 0;
    // Scope: the limit in the header
    require referenceId.length <= 96 && newValue.length <= 96 && updateType.length <= 96;
    require additionalData.length <= 96;
    // The counter rises by one per update, so it cannot get near 2^256
    require counter() < max_uint256;
    assumeReadable(latestId(key, market));
    assumeReadable(assert_uint256(counter() + 1));
    publishRiskParameterUpdate@withrevert(
        e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData
    );
    assert !lastReverted;
}

/// A second update for the same type and market goes through
rule publishSucceedsOtherwiseSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 latest0 = latestId(stringHash(updateType), market);
    publishRiskParameterUpdate@withrevert(
        e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData
    );
    satisfy !lastReverted && latest0 == 1 && counter() == 2;
}

/// The new update gets the next id and stores market, type key, pool, destination, time and sender as given
/// (RiskOracle.sol:288, :292 to :306)
rule publishStoresUpdate(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 key = stringHash(updateType);
    uint256 counter0 = counter();
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    uint256 id = counter();
    assert to_mathint(id) == counter0 + 1;
    assert currentContract.updatesById[id].updateId == id;
    assert currentContract.updatesById[id].market == market;
    assert currentContract.updatesById[id].updateTypeKey == key;
    assert currentContract.updatesById[id].timestamp == e.block.timestamp;
    assert currentContract.updatesById[id].publisher == e.msg.sender;
    assert currentContract.updatesById[id].poolId == poolId;
    assert currentContract.updatesById[id].destLzEid == dstEid;
}

/// An update for pool 1 on another chain
rule publishStoresUpdateSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    uint256 id = counter();
    satisfy id == 1 && poolId == 1 && dstEid == 30101 && currentContract.updatesById[id].poolId == 1
        && currentContract.updatesById[id].destLzEid == 30101 && newValue.length == 64;
}

/// The new update becomes the latest one of its type and market. The latest id of every other pair, and every other
/// update, stay as they were (RiskOracle.sol:306, :309)
rule publishMovesOnlyItsLatestId(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData, bytes32 otherKey, address otherMarket, uint256 otherId
) {
    bytes32 key = stringHash(updateType);
    uint256 other0 = latestId(otherKey, otherMarket);
    uint256 updateId0 = currentContract.updatesById[otherId].updateId;
    address market0 = currentContract.updatesById[otherId].market;
    bytes32 key0 = currentContract.updatesById[otherId].updateTypeKey;
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert latestId(key, market) == counter();
    assert otherKey != key || otherMarket != market => latestId(otherKey, otherMarket) == other0;
    assert otherId != counter() => currentContract.updatesById[otherId].updateId == updateId0
        && currentContract.updatesById[otherId].market == market0
        && currentContract.updatesById[otherId].updateTypeKey == key0;
}

/// Another market keeps its own latest update of the same type
rule publishMovesOnlyItsLatestIdSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData, address otherMarket
) {
    bytes32 key = stringHash(updateType);
    uint256 latest0 = latestId(key, market);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy latest0 == 1 && latestId(key, market) == 3 && otherMarket != market && latestId(key, otherMarket) == 2;
}

// ---------------------------------------------------------------- stored strings and bytes

/// The reference id is stored as given (RiskOracle.sol:293)
rule publishStoresReferenceId(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = stringHash(referenceId);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert referenceIdHash(counter()) == given;
}

rule publishStoresReferenceIdSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = stringHash(referenceId);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy referenceId.length == 40 && referenceIdHash(counter()) == given;
}

/// The type is stored as given (RiskOracle.sol:296)
rule publishStoresUpdateType(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = stringHash(updateType);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert updateTypeHash(counter()) == given;
}

rule publishStoresUpdateTypeSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = stringHash(updateType);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy updateType.length == 9 && updateTypeHash(counter()) == given;
}

/// The new value is stored as given (RiskOracle.sol:298)
rule publishStoresNewValue(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    // Scope: the lengths in the header
    require isWholeWords(newValue.length);
    bytes32 given = bytesHash(newValue);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert newValueHash(counter()) == given;
}

rule publishStoresNewValueSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = bytesHash(newValue);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy newValue.length == 64 && newValueHash(counter()) == given;
}

/// The additional data is stored as given (RiskOracle.sol:304)
rule publishStoresAdditionalData(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    // Scope: the lengths in the header
    require isWholeWords(additionalData.length);
    bytes32 given = bytesHash(additionalData);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert additionalDataHash(counter()) == given;
}

rule publishStoresAdditionalDataSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    bytes32 given = bytesHash(additionalData);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy additionalData.length == 32 && additionalDataHash(counter()) == given;
}

/// The new update records the new value of the update that was the latest of its type and market
/// (RiskOracle.sol:289, :290, :299). For a first update that is update 0, which is always empty: see
/// `noUpdateOutsideCounter` in RiskOracleUpdates.spec
rule publishRecordsPreviousValue(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 latest0 = latestId(stringHash(updateType), market);
    // Shown by `latestIdMatchesItsPair` in RiskOracleUpdates.spec
    require latest0 <= counter();
    uint256 a; uint256 b; uint256 length; uint256 c; uint256 d;
    a, b, length, c, d = contentLengths(latest0);
    // Scope: the lengths in the header
    require isWholeWords(length);
    bytes32 previous = newValueHash(latest0);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert previousValueHash(counter()) == previous;
}

/// The value changes from one update to the next
rule publishRecordsPreviousValueSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 latest0 = latestId(stringHash(updateType), market);
    bytes32 previous = newValueHash(latest0);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy latest0 == 1 && counter() == 2 && previousValueHash(2) == previous && newValueHash(2) != previous
        && newValue.length == 32;
}
