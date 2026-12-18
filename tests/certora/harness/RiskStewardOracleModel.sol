// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { RiskParameterUpdate } from "../../../contracts/RiskSteward/Interfaces/IRiskOracle.sol";

/// @dev RiskOracle as RiskStewardReceiver reads it. A stored update never changes, and its id is its key. Each text or
/// bytes field holds 32 bytes of any content, the new value 32 or 64. RiskStewardReceiver never reads their content, it
/// only passes them on. The type key is any value per type name, not its hash: the real names ("supplyCap" and others)
/// are shorter than 32 bytes, so a hash of 32 bytes could never be a key the real stewards accept.
contract RiskStewardOracleModel {
    struct Stored {
        address market;
        uint256 timestamp;
        address publisher;
        uint96 poolId;
        uint32 destLzEid;
        bool twoWords;
        bytes32 typeName;
        bytes32 firstWord;
        bytes32 secondWord;
        bytes32 referenceId;
        bytes32 previousValue;
        bytes32 additionalData;
    }

    uint256 public updateCounter;
    mapping(uint256 => Stored) internal stored;
    /// @dev Never written, so the prover picks any key for each type name
    mapping(bytes32 => bytes32) internal keyOfName;
    mapping(bytes32 => mapping(address => uint256)) public latestUpdateIdByMarketAndType;

    function getUpdateById(uint256 id) external view returns (RiskParameterUpdate memory) {
        require(id != 0 && id <= updateCounter);
        return _read(id);
    }

    function getLatestUpdateIdByTypeAndMarket(
        string memory updateType,
        address market
    ) external view returns (uint256) {
        require(bytes(updateType).length == 32);
        return latestUpdateIdByMarketAndType[keyOfName[bytes32(bytes(updateType))]][market];
    }

    /// @dev Stands for a publish: `id` becomes the latest update of its type and market
    function setLatest(uint256 id) external {
        latestUpdateIdByMarketAndType[typeKeyOf(id)][stored[id].market] = id;
    }

    function latestFor(uint256 id) external view returns (uint256) {
        return latestUpdateIdByMarketAndType[typeKeyOf(id)][stored[id].market];
    }

    /// @dev Hash of the whole update, in the encoding every receiver of the update gets
    function encodedHash(uint256 id) external view returns (bytes32) {
        return keccak256(abi.encode(_read(id)));
    }

    /// @dev The words of an update's value, as a number and as an address
    function firstValue(uint256 id) external view returns (uint256) {
        return uint256(stored[id].firstWord);
    }

    function secondValue(uint256 id) external view returns (uint256) {
        return uint256(stored[id].secondWord);
    }

    function addressValue(uint256 id) external view returns (address) {
        return address(uint160(uint256(stored[id].firstWord)));
    }

    function hashOf(string memory name) external pure returns (bytes32) {
        return keccak256(bytes(name));
    }

    function typeKeyOf(uint256 id) public view returns (bytes32) {
        return keyOfName[stored[id].typeName];
    }

    function _read(uint256 id) internal view returns (RiskParameterUpdate memory update) {
        Stored storage s = stored[id];
        update.referenceId = string(abi.encodePacked(s.referenceId));
        update.updateId = id;
        update.market = s.market;
        update.updateType = string(abi.encodePacked(s.typeName));
        update.updateTypeKey = typeKeyOf(id);
        update.newValue = s.twoWords ? abi.encode(s.firstWord, s.secondWord) : abi.encode(s.firstWord);
        update.previousValue = abi.encodePacked(s.previousValue);
        update.timestamp = s.timestamp;
        update.publisher = s.publisher;
        update.poolId = s.poolId;
        update.destLzEid = s.destLzEid;
        update.additionalData = abi.encodePacked(s.additionalData);
    }
}
