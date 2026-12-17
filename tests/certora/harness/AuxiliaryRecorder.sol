// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

/// @dev A contract a batch calls. It records the argument, the caller and the ether of every call, in order. `rejects`
/// is never written, so the prover picks any value.
contract AuxiliaryRecorder {
    bool public rejects;
    uint256 public count;
    mapping(uint256 => uint256) public argumentAt;
    mapping(uint256 => address) public callerAt;
    mapping(uint256 => uint256) public etherAt;

    function record(uint256 argument) external payable {
        require(!rejects);
        argumentAt[count] = argument;
        callerAt[count] = msg.sender;
        etherAt[count] = msg.value;
        ++count;
    }
}
