/*
 * RiskOracle getters: the stewards and the receiver read updates through them, so each one must answer exactly what is
 * stored, and revert exactly when there is nothing to answer.
 *
 * Limits: every string and bytes value, given or stored, has at most 96 bytes (`loop_iter` 3 and
 * `hashing_length_bound` 96 in the conf). `getAllUpdateTypes` is not covered.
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
    function getUpdateById(uint256) external returns (RiskOracleHarness.RiskParameterUpdate) envfree;
    function getLatestUpdateByTypeAndMarket(string, address) external
        returns (RiskOracleHarness.RiskParameterUpdate) envfree;
    function getLatestUpdateIdByTypeAndMarket(string, address) external returns (uint256) envfree;
    function getActiveUpdateTypes(string) external returns (bool) envfree;
    function allUpdateTypesLength() external returns (uint256) envfree;
    function updateCounter() external returns (uint256) envfree;
}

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

/// The fixed size fields of `u` are those stored under `id`
function sameFixedFields(RiskOracleHarness.RiskParameterUpdate u, uint256 id) returns bool {
    return u.updateId == currentContract.updatesById[id].updateId
        && u.market == currentContract.updatesById[id].market
        && u.updateTypeKey == currentContract.updatesById[id].updateTypeKey
        && u.timestamp == currentContract.updatesById[id].timestamp
        && u.publisher == currentContract.updatesById[id].publisher
        && u.poolId == currentContract.updatesById[id].poolId
        && u.destLzEid == currentContract.updatesById[id].destLzEid;
}

/// The strings and bytes of `u` are those stored under `id`
function sameContent(RiskOracleHarness.RiskParameterUpdate u, uint256 id) returns bool {
    return stringHash(u.referenceId) == referenceIdHash(id)
        && stringHash(u.updateType) == updateTypeHash(id)
        && bytesHash(u.newValue) == newValueHash(id)
        && bytesHash(u.previousValue) == previousValueHash(id)
        && bytesHash(u.additionalData) == additionalDataHash(id);
}

/// `getUpdateById` answers exactly for the ids 1 to the counter, with the fields stored there (RiskOracle.sol:255)
rule getUpdateByIdIsExact(uint256 id) {
    assumeReadable(id);
    RiskOracleHarness.RiskParameterUpdate u = getUpdateById@withrevert(id);
    bool ran = !lastReverted;
    assert ran <=> id != 0 && id <= updateCounter();
    assert ran => sameFixedFields(u, id);
}

/// The newest update can be read
rule getUpdateByIdIsExactSatisfy(uint256 id) {
    RiskOracleHarness.RiskParameterUpdate u = getUpdateById(id);
    satisfy id == 2 && updateCounter() == 2 && u.market != 0 && u.poolId == 1;
}

/// `getUpdateById` answers with the stored strings and bytes (RiskOracle.sol:258)
rule getUpdateByIdReturnsContent(uint256 id) {
    RiskOracleHarness.RiskParameterUpdate u = getUpdateById(id);
    assert sameContent(u, id);
}

rule getUpdateByIdReturnsContentSatisfy(uint256 id) {
    RiskOracleHarness.RiskParameterUpdate u = getUpdateById(id);
    satisfy u.newValue.length == 32 && u.updateType.length == 9 && sameContent(u, id);
}

/// `getLatestUpdateByTypeAndMarket` answers with the update under the latest id of that type and market, and reverts
/// exactly when there is none (RiskOracle.sol:240 to :245)
rule getLatestUpdateIsExact(string updateType, address market) {
    // Scope: the limit in the header
    require updateType.length <= 96;
    uint256 id = latestId(stringHash(updateType), market);
    assumeReadable(id);
    RiskOracleHarness.RiskParameterUpdate u = getLatestUpdateByTypeAndMarket@withrevert(updateType, market);
    bool ran = !lastReverted;
    assert ran <=> id != 0;
    assert ran => sameFixedFields(u, id);
}

rule getLatestUpdateIsExactSatisfy(string updateType, address market) {
    uint256 id = latestId(stringHash(updateType), market);
    RiskOracleHarness.RiskParameterUpdate u = getLatestUpdateByTypeAndMarket(updateType, market);
    satisfy id == 2 && u.updateId == 2 && u.market == market && updateType.length == 9;
}

/// `getLatestUpdateByTypeAndMarket` answers with the stored strings and bytes (RiskOracle.sol:245)
rule getLatestUpdateReturnsContent(string updateType, address market) {
    uint256 id = latestId(stringHash(updateType), market);
    RiskOracleHarness.RiskParameterUpdate u = getLatestUpdateByTypeAndMarket(updateType, market);
    assert sameContent(u, id);
}

rule getLatestUpdateReturnsContentSatisfy(string updateType, address market) {
    uint256 id = latestId(stringHash(updateType), market);
    RiskOracleHarness.RiskParameterUpdate u = getLatestUpdateByTypeAndMarket(updateType, market);
    satisfy u.newValue.length == 32 && sameContent(u, id);
}

/// The id, switch and length getters answer what is stored (RiskOracle.sol:329, :343, :353)
rule smallGettersAreExact(string updateType, address market) {
    bytes32 key = stringHash(updateType);
    assert getLatestUpdateIdByTypeAndMarket(updateType, market) == latestId(key, market);
    assert getActiveUpdateTypes(updateType) == currentContract.activeUpdateTypes[key];
    assert allUpdateTypesLength() == currentContract.allUpdateTypes.length;
}

rule smallGettersAreExactSatisfy(string updateType, address market) {
    satisfy getLatestUpdateIdByTypeAndMarket(updateType, market) == 3 && !getActiveUpdateTypes(updateType)
        && allUpdateTypesLength() == 4 && updateType.length == 9;
}
