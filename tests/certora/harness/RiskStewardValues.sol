// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

/// @dev Reads the 32 byte words of an update's value, so a rule can name them. A word past the end reads as 0.
contract RiskStewardValues {
    function word(bytes calldata data, uint256 index) public pure returns (uint256) {
        if (data.length < 32 * index + 32) return 0;
        return uint256(bytes32(data[32 * index:32 * index + 32]));
    }

    function addressWord(bytes calldata data) external pure returns (address) {
        return address(uint160(word(data, 0)));
    }
}
