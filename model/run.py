# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 19.06.2022'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import copy
import logging
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from app_config import scenario_folder

from build_network import run_pypsa_brazil
from prepare_model_input import prepare_techno_economic_parameter_for_model
from utility import read_yaml


# 100% renewable scenario
def iterate_option_w_line_expansion(scenario_fn, factor, i_type):
    """For the scenario given, iterate the line expansion
    Args:
        i_type: str, 'length' OR 'capital_cost'
        factor: list, a list of factor to iterate
        scenario_fn: str, filename of the yaml for the scenario considered
    """
    # read the scenario yaml file
    para = read_yaml(scenario_fn)

    # # for validation, resign the cost assumptions
    # # source: PMO AGOSTO 2021| SEMANA OPERATIVA DE 31/07 A 06/08/2021; ONS; 2021 08 02
    # ow = pd.DataFrame.from_dict({"biomass": 178.6811111,
    #                              "nuclear": 25.645,
    #                              "gas": 399.7764865,
    #                              "oil": 949.0303704,
    #                              "coal": 267.61}, orient='index').rename(columns={0: 'marginal_cost'})
    #
    # ow = pd.DataFrame.from_dict({"on_wind": 0.015,
    #                              "off_wind": 0.015,
    #                              "solar_pv": 0.015}, orient='index').rename(columns={0: 'marginal_cost'})

    ow = pd.DataFrame.from_dict({"on_wind": 0,
                                 "off_wind": 0,
                                 "solar_pv": 0}, orient='index').rename(columns={0: 'marginal_cost'})

    # overwrite = None
    para = prepare_techno_economic_parameter_for_model(para, overwrite=ow)

    # iterate list for varying expansion factor
    iterate_option = []
    for i in factor:
        temp_option = copy.deepcopy(para)
        # default line_factor is inf in config
        temp_option['model']['name'] = f"{temp_option['model']['name']}_{i_type}_factor_{i}_PV_0.5_biojet_no_cap_"
        temp_option['expansion']['line']['expansion_factor'] = float(i)
        temp_option['expansion']['line']['type'] = i_type  # expansion type
        iterate_option.append(temp_option)
    return iterate_option


# # ---------------------------------
# # % TEST
# scenario_yaml = '100RE_fuel_no_biojet_no_jet_has_t.yaml'
#
# parameter = read_yaml(scenario_folder + scenario_yaml)
# # overwrite = pd.DataFrame.from_dict({"on_wind": 0,
# #                                     "off_wind": 0,
# #                                     "solar_pv": 0}, orient='index').rename(columns={0: 'marginal_cost'})
# overwrite = None
# parameter = prepare_techno_economic_parameter_for_model(parameter, overwrite=overwrite)
# run_pypsa_brazil(parameter)
#
#
# # ---------------------------------

def iterate_scenario_by_yaml_file(file_list=None):
    iterate_option = []
    for sce_yaml in file_list:
        para = read_yaml(scenario_folder + sce_yaml)
        # ow = pd.DataFrame.from_dict({"on_wind": 0,
        #                              "off_wind": 0,
        #                              "solar_pv": 0}, orient='index').rename(columns={0: 'marginal_cost'})
        ow = None
        para = prepare_techno_economic_parameter_for_model(para, overwrite=ow)
        iterate_option.append(para)
    return iterate_option


def run_optimisation(para):
    logger = logging.getLogger(__name__)
    logger.info(f"PyPSA-Brazil: Solving {para['model']['name']}")
    run_pypsa_brazil(para)
    logger.info(f"PyPSA-Brazil: Solving {para['model']['name']} finished")


if __name__ == '__main__':
    para_list = iterate_scenario_by_yaml_file(
        [
            # only power vs 100 % e-kerosene
            '100RE.yaml',
            # '100RE_fuel_no_biojet_no_jet_has_t.yaml',
            #
            # # varying biokerosene and carbon price
            # '100RE_fuel_c_price_160_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_160_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_160_b_0.25_has_t.yaml',
            # '100RE_fuel_c_price_200_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_200_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_200_b_0.25_has_t.yaml',
            # '100RE_fuel_c_price_260_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_260_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_260_b_0.25_has_t.yaml',
            # '100RE_fuel_c_price_320_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_320_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_320_b_0.25_has_t.yaml',
            # '100RE_fuel_c_price_500_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_500_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_500_b_0.25_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_has_t.yaml',
            #
            # # export scenarios
            # '100RE_fuel_c_price_1000_b_0.1_50%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_100%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_150%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_200%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_400%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.1_500%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_50%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_100%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_150%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_200%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_400%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.5_500%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_50%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_100%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_150%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_200%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_400%_export_has_t.yaml',
            # '100RE_fuel_c_price_1000_b_0.25_500%_export_has_t.yaml',

            # # export scenarios - compare with 100% supply
            # '100RE_fuel_no_biojet_no_jet_50%_export_has_t.yaml',
            # '100RE_fuel_no_biojet_no_jet_100%_export_has_t.yaml',
            # '100RE_fuel_no_biojet_no_jet_150%_export_has_t.yaml',
            # '100RE_fuel_no_biojet_no_jet_200%_export_has_t.yaml',
            # '100RE_fuel_no_biojet_no_jet_400%_export_has_t.yaml',
            # '100RE_fuel_no_biojet_no_jet_500%_export_has_t.yaml',
        ])
    # use ProcessPoolExecutor to parallelize across processes
    with ProcessPoolExecutor(max_workers=4) as executor:
        executor.map(run_optimisation, para_list)
