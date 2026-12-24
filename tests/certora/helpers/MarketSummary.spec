/*
 * The markets a risk steward acts on.
 *
 * - Comptrollers are the two contracts in ComptrollerModels.sol, one Core and one isolated. Both accept a steward, as its
 *   permissions are given for every contract. Their setters write what they are given or fail.
 * - A vToken names one of the two comptrollers. Its interest rate model is stored per market. The Core setter may
 *   return an error code and write nothing, the isolated one returns nothing. Either may revert.
 * Every conf that imports this file lists both model contracts.
 */

using CoreComptrollerModel as corePool;
using IsolatedComptrollerModel as isolatedPool;

methods {
    function _.comptroller() external => marketComptrollerG[calledContract] expect address;
    function _.interestRateModel() external => rateModelG[calledContract] expect address;
    function _._setInterestRateModel(address model) external => setCoreRateModel(calledContract, model) expect uint256;
    function _.setInterestRateModel(address model) external => setIsolatedRateModel(calledContract, model) expect void;

    function _.supplyCaps(address) external => DISPATCHER(true);
    function _.borrowCaps(address) external => DISPATCHER(true);
    function _.markets(address) external => DISPATCHER(true);
    function _.setMarketSupplyCaps(address[], uint256[]) external => DISPATCHER(true);
    function _.setMarketBorrowCaps(address[], uint256[]) external => DISPATCHER(true);
    function _.setCollateralFactor(uint96, address, uint256, uint256) external => DISPATCHER(true);
    function _.setCollateralFactor(address, uint256, uint256) external => DISPATCHER(true);

    function CoreComptrollerModel.supplyCaps(address) external returns (uint256) envfree;
    function CoreComptrollerModel.borrowCaps(address) external returns (uint256) envfree;
    function CoreComptrollerModel.factor(uint96, address) external returns (uint256) envfree;
    function CoreComptrollerModel.threshold(uint96, address) external returns (uint256) envfree;
    function CoreComptrollerModel.errorCode() external returns (uint256) envfree;
    function CoreComptrollerModel.rejects() external returns (bool) envfree;
    function IsolatedComptrollerModel.supplyCaps(address) external returns (uint256) envfree;
    function IsolatedComptrollerModel.borrowCaps(address) external returns (uint256) envfree;
    function IsolatedComptrollerModel.factor(uint96, address) external returns (uint256) envfree;
    function IsolatedComptrollerModel.threshold(uint96, address) external returns (uint256) envfree;
    function IsolatedComptrollerModel.rejects() external returns (bool) envfree;
}

persistent ghost mapping(address => address) marketComptrollerG;
ghost mapping(address => address) rateModelG;
/// Fixed per rule, any value: whether the rate model setter reverts, and the error code the Core one returns
persistent ghost bool rateModelSetterRevertsG;
persistent ghost uint256 rateModelErrorG;

function setCoreRateModel(address market, address model) returns uint256 {
    if (rateModelSetterRevertsG) {
        revert();
    }
    if (rateModelErrorG == 0) {
        rateModelG[market] = model;
    }
    return rateModelErrorG;
}

function setIsolatedRateModel(address market, address model) {
    if (rateModelSetterRevertsG) {
        revert();
    }
    rateModelG[market] = model;
}

definition isCoreMarket(address market) returns bool = marketComptrollerG[market] == corePool;
definition isIsolatedMarket(address market) returns bool = marketComptrollerG[market] == isolatedPool;
