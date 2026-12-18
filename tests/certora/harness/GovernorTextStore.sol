pragma solidity ^0.5.16;
pragma experimental ABIEncoderV2;

/// @dev Stores one signature and one calldata, written and read like those of a proposal, for a rule to compare with.
contract GovernorTextStore {
    string internal signature;
    bytes internal data;

    function signatureHash(string memory given) public returns (bytes32) {
        signature = given;
        return keccak256(bytes(signature));
    }

    function calldataHash(bytes memory given) public returns (bytes32) {
        data = given;
        return keccak256(data);
    }
}
