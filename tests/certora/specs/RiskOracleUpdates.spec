/*
 * RiskOracle stored updates: ids only rise, a stored update never changes, and the latest id of a type and market is
 * right. These are facts the risk stewards rely on when they read an update.
 *
 * The rules cover every function. `publishBulkRiskParameterUpdates` runs in confs of its own, since its lists of
 * strings make it heavy. The fields that are strings or bytes are in the rules on content, also in confs of their own.
 * The Access Control Manager is left free: any caller may be allowed.
 *
 * Limits: strings and bytes of at most 96 bytes, and lists of at most 3 types. In the confs for the bulk function:
 * strings and bytes of at most 64 bytes, and lists of at most 2 updates.
 */

methods {
    // Any answer. A manager that reverts only makes the call revert, and then nothing changes
    function _.isAllowedToCall(address, string) external => NONDET;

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
definition isStored(uint256 id) returns bool = id != 0 && id <= currentContract.updateCounter;
definition isPublish(method f) returns bool =
    f.selector == sig:publishRiskParameterUpdate(string,bytes,string,address,uint96,uint32,bytes).selector
    || f.selector == sig:publishBulkRiskParameterUpdates(
        string[],bytes[],string[],address[],uint96[],uint32[],bytes[]
    ).selector;

function isEmptyContent(uint256 id) returns bool {
    uint256 a; uint256 b; uint256 c; uint256 d; uint256 f;
    a, b, c, d, f = contentLengths(id);
    return a == 0 && b == 0 && c == 0 && d == 0 && f == 0;
}

// ---------------------------------------------------------------- what every stored update looks like

/// Every stored update carries its own id and a nonzero market, and its time is never in the future
/// (RiskOracle.sol:283, :294, :300). `e` is the time of reading
invariant storedUpdateIsWellFormed(env e, uint256 id)
    isStored(id) => currentContract.updatesById[id].updateId == id
        && currentContract.updatesById[id].market != 0
        && currentContract.updatesById[id].timestamp <= e.block.timestamp
    {
        preserved with (env e2) {
            // Time never runs back: the update is read at or after the last transaction
            require e2.block.timestamp <= e.block.timestamp;
        }
    }

rule storedUpdateIsWellFormedSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter() == 2 && currentContract.updatesById[2].updateId == 2
        && currentContract.updatesById[2].timestamp == e.block.timestamp && e.block.timestamp > 1;
}

/// No update exists at id 0 or above the counter (RiskOracle.sol:288, :306)
invariant noUpdateOutsideCounter(uint256 id)
    !isStored(id) => currentContract.updatesById[id].updateId == 0
        && currentContract.updatesById[id].market == 0
        && currentContract.updatesById[id].updateTypeKey == to_bytes32(0)
        && currentContract.updatesById[id].timestamp == 0
        && currentContract.updatesById[id].publisher == 0
        && currentContract.updatesById[id].poolId == 0
        && currentContract.updatesById[id].destLzEid == 0;

/// The next id is still empty after a publish
rule noUpdateOutsideCounterSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    requireInvariant noUpdateOutsideCounter(3);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter() == 2 && currentContract.updatesById[3].market == 0;
}

/// The latest id of a type and market is a stored update of that type and that market, or 0 when there is none
/// (RiskOracle.sol:309)
invariant latestIdMatchesItsPair(bytes32 key, address market)
    latestId(key, market) <= counter()
        && (latestId(key, market) != 0 =>
            currentContract.updatesById[latestId(key, market)].updateTypeKey == key
            && currentContract.updatesById[latestId(key, market)].market == market);

rule latestIdMatchesItsPairSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData, bytes32 key
) {
    requireInvariant latestIdMatchesItsPair(key, market);
    uint256 latest0 = latestId(key, market);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy latest0 == 1 && latestId(key, market) == 2 && currentContract.updatesById[2].updateTypeKey == key;
}

/// No stored update is newer than the latest id of its own type and market, so the latest id is the highest one
/// (RiskOracle.sol:309)
invariant latestIdIsHighest(uint256 id)
    isStored(id) => id <= latestId(
        currentContract.updatesById[id].updateTypeKey, currentContract.updatesById[id].market
    );

/// Update 1 is older than the latest update of its pair
rule latestIdIsHighestSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    requireInvariant latestIdIsHighest(1);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter() == 2 && currentContract.updatesById[1].market == market
        && latestId(currentContract.updatesById[1].updateTypeKey, market) == 2;
}

// ---------------------------------------------------------------- what can change

/// The counter never falls, and rises only when an authorized sender publishes (RiskOracle.sol:43, :288). View and pure
/// functions are filtered: they change nothing
rule counterRisesOnlyByPublishing(env e, method f, calldataarg args) filtered { f -> !f.isView && !f.isPure } {
    uint256 counter0 = counter();
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    f(e, args);
    assert counter() >= counter0;
    assert counter() != counter0 => isPublish(f) && authorized;
}

rule counterRisesOnlyByPublishingSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 counter0 = counter();
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter0 == 5 && counter() == 6;
}

/// No function changes a fixed size field of a stored update (RiskOracle.sol:306). View and pure functions are
/// filtered: they change nothing
rule storedUpdateNeverChanges(env e, method f, calldataarg args, uint256 id) filtered {
    f -> !f.isView && !f.isPure
} {
    // Scenario under test: an update that is already stored
    require isStored(id);
    uint256 updateId0 = currentContract.updatesById[id].updateId;
    address market0 = currentContract.updatesById[id].market;
    bytes32 key0 = currentContract.updatesById[id].updateTypeKey;
    uint256 timestamp0 = currentContract.updatesById[id].timestamp;
    address publisher0 = currentContract.updatesById[id].publisher;
    uint96 poolId0 = currentContract.updatesById[id].poolId;
    uint32 destLzEid0 = currentContract.updatesById[id].destLzEid;
    f(e, args);
    assert currentContract.updatesById[id].updateId == updateId0;
    assert currentContract.updatesById[id].market == market0;
    assert currentContract.updatesById[id].updateTypeKey == key0;
    assert currentContract.updatesById[id].timestamp == timestamp0;
    assert currentContract.updatesById[id].publisher == publisher0;
    assert currentContract.updatesById[id].poolId == poolId0;
    assert currentContract.updatesById[id].destLzEid == destLzEid0;
}

/// A newer update of the same type and market leaves the older one as it was
rule storedUpdateNeverChangesSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 counter0 = counter();
    address publisher0 = currentContract.updatesById[1].publisher;
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter0 == 1 && publisher0 != 0 && publisher0 != e.msg.sender
        && currentContract.updatesById[1].publisher == publisher0 && currentContract.updatesById[1].market == market;
}

/// The latest id of a type and market changes only when an authorized sender publishes, and only to a new update
/// (RiskOracle.sol:309). View and pure functions are filtered: they change nothing
rule latestIdMovesOnlyToNewUpdate(
    env e, method f, calldataarg args, bytes32 key, address market
) filtered { f -> !f.isView && !f.isPure } {
    uint256 counter0 = counter();
    uint256 latest0 = latestId(key, market);
    bool authorized = currentContract.authorizedSenders[e.msg.sender];
    f(e, args);
    uint256 latest1 = latestId(key, market);
    assert latest1 != latest0 => isPublish(f) && authorized && latest1 > counter0 && latest1 <= counter();
}

rule latestIdMovesOnlyToNewUpdateSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData, bytes32 key
) {
    uint256 latest0 = latestId(key, market);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy latest0 == 0 && latestId(key, market) == 4;
}

// ---------------------------------------------------------------- strings and bytes

/// Every stored update keeps its type under the hash of that type (RiskOracle.sol:284, :297)
invariant storedTypeKeyIsHashOfType(uint256 id)
    isStored(id) => currentContract.updatesById[id].updateTypeKey == updateTypeHash(id)
    // The two publish functions are in the rules below, where the texts are named arguments
    filtered { f -> !isPublish(f) }

/// A stored update keeps its type while a sender is added
rule storedTypeKeyIsHashOfTypeSatisfy(env e, address sender) {
    requireInvariant storedTypeKeyIsHashOfType(1);
    addAuthorizedSender(e, sender);
    satisfy counter() == 1 && currentContract.updatesById[1].updateTypeKey == updateTypeHash(1);
}

/// The same after a publish
rule storedTypeKeyIsHashOfTypeAfterPublish(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData, uint256 id
) {
    requireInvariant storedTypeKeyIsHashOfType(id);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    assert isStored(id) => currentContract.updatesById[id].updateTypeKey == updateTypeHash(id);
}

rule storedTypeKeyIsHashOfTypeAfterPublishSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter() == 1 && currentContract.updatesById[1].updateTypeKey == updateTypeHash(1)
        && updateType.length == 9;
}

/// The same after a bulk publish of one entry, for a type of 0, 32 or 64 bytes. The Prover only approximates how a text
/// that does not fill its last 32 bytes is stored from a list. The rule above covers the other lengths, and
/// RiskOracleBulkContent.spec shows that a bulk call hands each entry to the same publish step
rule storedTypeKeyIsHashOfTypeAfterBulk(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData, uint256 id
) {
    // Scenario under test: one entry
    require referenceIds.length == 1 && updateTypes.length == 1;
    // Scope: the lengths above
    require updateTypes[0].length == 0 || updateTypes[0].length == 32 || updateTypes[0].length == 64;
    requireInvariant storedTypeKeyIsHashOfType(id);
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    assert isStored(id) => currentContract.updatesById[id].updateTypeKey == updateTypeHash(id);
}

rule storedTypeKeyIsHashOfTypeAfterBulkSatisfy(
    env e, string[] referenceIds, bytes[] newValues, string[] updateTypes, address[] markets, uint96[] poolIds,
    uint32[] dstEids, bytes[] additionalData
) {
    publishBulkRiskParameterUpdates(
        e, referenceIds, newValues, updateTypes, markets, poolIds, dstEids, additionalData
    );
    satisfy referenceIds.length == 1 && updateTypes.length == 1 && updateTypes[0].length == 32 && counter() == 1
        && currentContract.updatesById[1].updateTypeKey == updateTypeHash(1);
}

/// The strings and bytes at id 0 and above the counter are empty, so a first update records an empty previous value
/// (RiskOracle.sol:290, :306)
invariant noContentOutsideCounter(uint256 id)
    !isStored(id) => isEmptyContent(id);

rule noContentOutsideCounterSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    requireInvariant noContentOutsideCounter(2);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter() == 1 && newValue.length == 32 && isEmptyContent(2);
}

/// No function changes a string or bytes field of a stored update (RiskOracle.sol:306). View and pure functions are
/// filtered: they change nothing. The bulk function has its own rule in RiskOracleBulk.spec
rule storedContentNeverChanges(env e, method f, calldataarg args, uint256 id) filtered {
    f -> !f.isView && !f.isPure
} {
    // Scenario under test: an update that is already stored
    require isStored(id);
    bytes32 referenceId0 = referenceIdHash(id);
    bytes32 updateType0 = updateTypeHash(id);
    bytes32 newValue0 = newValueHash(id);
    bytes32 previousValue0 = previousValueHash(id);
    bytes32 additionalData0 = additionalDataHash(id);
    f(e, args);
    assert referenceIdHash(id) == referenceId0;
    assert updateTypeHash(id) == updateType0;
    assert newValueHash(id) == newValue0;
    assert previousValueHash(id) == previousValue0;
    assert additionalDataHash(id) == additionalData0;
}

/// A newer update with another value leaves the value of the older one
rule storedContentNeverChangesSatisfy(
    env e, string referenceId, bytes newValue, string updateType, address market, uint96 poolId, uint32 dstEid,
    bytes additionalData
) {
    uint256 counter0 = counter();
    bytes32 value0 = newValueHash(1);
    publishRiskParameterUpdate(e, referenceId, newValue, updateType, market, poolId, dstEid, additionalData);
    satisfy counter0 == 1 && newValueHash(1) == value0 && newValueHash(2) != value0 && newValue.length == 32;
}
