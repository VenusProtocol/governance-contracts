pragma solidity ^0.5.16;
pragma experimental ABIEncoderV2;

import "../../../contracts/Governance/GovernorBravoDelegate.sol";

/// @dev GovernorBravoDelegate with its stored proposals made readable.
contract GovernorBravoHarness is GovernorBravoDelegate {
    function actionCounts(uint id) external view returns (uint, uint, uint, uint) {
        Proposal storage p = proposals[id];
        return (p.targets.length, p.values.length, p.signatures.length, p.calldatas.length);
    }

    function actionTarget(uint id, uint i) external view returns (address) {
        return proposals[id].targets[i];
    }

    function actionValue(uint id, uint i) external view returns (uint) {
        return proposals[id].values[i];
    }

    function actionSignatureHash(uint id, uint i) external view returns (bytes32) {
        return keccak256(bytes(proposals[id].signatures[i]));
    }

    function actionCalldataHash(uint id, uint i) external view returns (bytes32) {
        return keccak256(proposals[id].calldatas[i]);
    }

    function stateNumber(uint id) external view returns (uint8) {
        return uint8(state(id));
    }
}
