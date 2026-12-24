// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

import { RiskOracle } from "../../../contracts/RiskSteward/RiskOracle.sol";
import { RiskParameterUpdate } from "../../../contracts/RiskSteward/Interfaces/IRiskOracle.sol";

/// @dev RiskOracle with its stored strings and bytes made readable as hashes and lengths. Adds only views.
contract RiskOracleHarness is RiskOracle {
    function stringHash(string calldata text) external pure returns (bytes32) {
        return keccak256(bytes(text));
    }

    function bytesHash(bytes calldata data) external pure returns (bytes32) {
        return keccak256(data);
    }

    function stringHashAt(string[] calldata texts, uint256 i) external pure returns (bytes32) {
        return keccak256(bytes(texts[i]));
    }

    function referenceIdHash(uint256 id) external view returns (bytes32) {
        return keccak256(bytes(updatesById[id].referenceId));
    }

    function updateTypeHash(uint256 id) external view returns (bytes32) {
        return keccak256(bytes(updatesById[id].updateType));
    }

    function newValueHash(uint256 id) external view returns (bytes32) {
        return keccak256(updatesById[id].newValue);
    }

    function previousValueHash(uint256 id) external view returns (bytes32) {
        return keccak256(updatesById[id].previousValue);
    }

    function additionalDataHash(uint256 id) external view returns (bytes32) {
        return keccak256(updatesById[id].additionalData);
    }

    /// @dev Lengths of referenceId, updateType, newValue, previousValue and additionalData
    function contentLengths(uint256 id) external view returns (uint256, uint256, uint256, uint256, uint256) {
        RiskParameterUpdate storage u = updatesById[id];
        return (
            bytes(u.referenceId).length,
            bytes(u.updateType).length,
            u.newValue.length,
            u.previousValue.length,
            u.additionalData.length
        );
    }

    function typeExists(bytes32 key) external view returns (bool) {
        return _updateTypeExists(key);
    }

    /// @dev Hash of the listed type at `i`, zero past the end of the list
    function typeHashAt(uint256 i) external view returns (bytes32) {
        return i < allUpdateTypes.length ? keccak256(bytes(allUpdateTypes[i])) : bytes32(0);
    }

    /// @dev Length of the listed type at `i`, zero past the end of the list
    function typeLengthAt(uint256 i) external view returns (uint256) {
        return i < allUpdateTypes.length ? bytes(allUpdateTypes[i]).length : 0;
    }
}
