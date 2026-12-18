// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { AuxiliaryCommandsAggregator } from "../../../contracts/Utils/AuxiliaryCommandsAggregator.sol";

/// @dev AuxiliaryCommandsAggregator with its stored calls made readable.
contract AuxiliaryCommandsAggregatorHarness is AuxiliaryCommandsAggregator {
    function batchLength(uint256 index) external view returns (uint256) {
        return batches[index].length;
    }

    function callTarget(uint256 index, uint256 i) external view returns (address) {
        return batches[index][i].target;
    }

    function callSignatureHash(uint256 index, uint256 i) external view returns (bytes32) {
        return keccak256(bytes(batches[index][i].signature));
    }

    function callDataHash(uint256 index, uint256 i) external view returns (bytes32) {
        return keccak256(batches[index][i].data);
    }

    function hasSignature(uint256 index, uint256 i) public view returns (bool) {
        return bytes(batches[index][i].signature).length != 0;
    }

    /// @dev Length of the calldata call `i` must be sent with
    function calldataLength(uint256 index, uint256 i) external view returns (uint256) {
        return batches[index][i].data.length + (hasSignature(index, i) ? 4 : 0);
    }

    /// @dev Selector call `i` must be sent with: from its signature, or the first 4 bytes of its data
    function selectorOf(uint256 index, uint256 i) external view returns (uint32) {
        if (hasSignature(index, i)) return uint32(bytes4(keccak256(bytes(batches[index][i].signature))));
        // In memory first: the Prover cannot follow a direct conversion from storage
        bytes memory data = batches[index][i].data;
        return uint32(bytes4(data));
    }

    /// @dev First argument call `i` must be sent with. Reverts if the data is too short to hold one
    function firstArgumentOf(uint256 index, uint256 i) external view returns (uint256 word) {
        bytes memory data = batches[index][i].data;
        uint256 offset = hasSignature(index, i) ? 0 : 4;
        require(data.length >= offset + 32);
        assembly {
            word := mload(add(add(data, 32), offset))
        }
    }
}
