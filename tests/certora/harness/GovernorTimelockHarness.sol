pragma solidity ^0.5.16;
pragma experimental ABIEncoderV2;

import "./GovernorBravoHarness.sol";

/// @dev Adds what the rules that run the Governor with its real Timelocks need.
contract GovernorTimelockHarness is GovernorBravoHarness {
    /// @dev The hash under which a Timelock queues action `i` at `eta`. The strings go through memory first, as in
    /// `queueOrRevertInternal`: encoding straight from storage also copies whatever the prover puts in the unused tail
    /// of a storage word, which gives another hash.
    function timelockHash(uint id, uint i, uint eta) external view returns (bytes32) {
        Proposal storage p = proposals[id];
        string memory signature = p.signatures[i];
        bytes memory data = p.calldatas[i];
        return keccak256(abi.encode(p.targets[i], p.values[i], signature, data, eta));
    }

    /// @dev The same hash for an action that `cancel` or `execute` sends. They encode the strings straight from storage,
    /// and the Timelock decodes them. The Prover approximates how a length is read from storage, and differently in
    /// these two ways, so this one goes through the same encoding and decoding.
    function sentHash(uint id, uint i, uint eta) external view returns (bytes32) {
        Proposal storage p = proposals[id];
        return this.hashAction(p.targets[i], p.values[i], p.signatures[i], p.calldatas[i], eta);
    }

    function hashAction(
        address target,
        uint value,
        string memory signature,
        bytes memory data,
        uint eta
    ) public pure returns (bytes32) {
        return keccak256(abi.encode(target, value, signature, data, eta));
    }

    /// @dev Whether signature and calldata of action `i` have at most 64 bytes each, when encoded straight from storage:
    /// offset, length and at most 2 words.
    function sentTextsFit(uint id, uint i) external view returns (bool) {
        Proposal storage p = proposals[id];
        return abi.encode(p.signatures[i]).length <= 128 && abi.encode(p.calldatas[i]).length <= 128;
    }

    function signatureLength(uint id, uint i) external view returns (uint) {
        return bytes(proposals[id].signatures[i]).length;
    }

    function calldataLength(uint id, uint i) external view returns (uint) {
        return proposals[id].calldatas[i].length;
    }
}
