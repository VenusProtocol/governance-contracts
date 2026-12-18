pragma solidity ^0.5.16;

interface ITimelockCallBack {
    function acceptAdmin() external;

    function queueTransaction(
        address target,
        uint value,
        string calldata signature,
        bytes calldata data,
        uint eta
    ) external returns (bytes32);

    function cancelTransaction(
        address target,
        uint value,
        string calldata signature,
        bytes calldata data,
        uint eta
    ) external;
}

/// @dev A contract a queued action calls. `record` keeps what it was called with. `callBack` calls the Timelock again,
/// as its pending admin or its admin. `which` and `eta` come from the action's calldata, which holds two words at most.
/// The target and value of the call back are never written. So the prover picks all four.
/// The conf links `timelock` to the Timelock under check. The pure functions build calls and hashes for the rules.
contract TimelockTarget {
    ITimelockCallBack internal timelock;
    address internal callBackTarget;
    uint internal callBackValue;

    uint public recordCount;
    uint public first;
    uint public second;
    uint public paid;
    address public caller;

    function record(uint first_, uint second_) external payable {
        ++recordCount;
        first = first_;
        second = second_;
        paid = msg.value;
        caller = msg.sender;
    }

    function callBack(uint which, uint eta) external payable {
        if (which == 0) timelock.acceptAdmin();
        if (which == 1) timelock.queueTransaction(callBackTarget, callBackValue, "", "", eta);
        if (which == 2) timelock.cancelTransaction(callBackTarget, callBackValue, "", "", eta);
    }

    function actionHash(
        address target,
        uint value,
        string memory signature,
        bytes memory data,
        uint eta
    ) public pure returns (bytes32) {
        return keccak256(abi.encode(target, value, signature, data, eta));
    }

    function selectorOf(string memory signature) public pure returns (bytes4) {
        return bytes4(keccak256(bytes(signature)));
    }

    function recordArguments(uint first_, uint second_) public pure returns (bytes memory) {
        return abi.encode(first_, second_);
    }

    function recordCall(uint first_, uint second_) public pure returns (bytes memory) {
        return abi.encodeWithSignature("record(uint256,uint256)", first_, second_);
    }

    function setDelayCall(uint delay_) public pure returns (bytes memory) {
        return abi.encodeWithSignature("setDelay(uint256)", delay_);
    }
}
