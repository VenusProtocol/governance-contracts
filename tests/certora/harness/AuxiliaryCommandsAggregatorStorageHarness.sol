// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { AuxiliaryCommandsAggregatorHarness } from "./AuxiliaryCommandsAggregatorHarness.sol";

/// @dev Also reads past the last batch. Kept apart so the raw storage read stays out of the specs that do not need it.
contract AuxiliaryCommandsAggregatorStorageHarness is AuxiliaryCommandsAggregatorHarness {
    /// @dev Length stored at `index` without the bounds check, so also past the last batch
    function rawBatchLength(uint256 index) external view returns (uint256) {
        Call[] storage batch;
        assembly {
            mstore(0, batches.slot)
            batch.slot := add(keccak256(0, 0x20), index)
        }
        return batch.length;
    }
}

/// @dev Only for the rule on when `addBatch` succeeds.
contract AuxiliaryCommandsAggregatorAddHarness is AuxiliaryCommandsAggregatorStorageHarness {
    /// @dev Empties the storage of the next batch, for 2 calls. On chain it is always empty, since batches are never
    /// removed. The Prover starts from any storage, where those slots can hold a broken string
    function clearNextBatch() external {
        Call[] storage batch = batches.push();
        batch.push();
        batch.push();
        batches.pop();
    }
}

/// @dev Stores one signature and one data, written and read like those of a batch, for a rule to compare with.
contract AuxiliaryCommandsTextStore {
    string internal signature;
    bytes internal data;

    function signatureHash(string calldata given) external returns (bytes32) {
        signature = given;
        return keccak256(bytes(signature));
    }

    function dataHash(bytes calldata given) external returns (bytes32) {
        data = given;
        return keccak256(data);
    }
}
