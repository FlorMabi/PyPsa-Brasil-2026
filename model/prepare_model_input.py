# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 17.02.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import geopandas as gpd
import numpy as np
import pandas as pd
import pypsa

import app_config
from utility import calculate_haversine_distance
from utility import calculate_annual_cost
from utility import timestamp_for_given_year
from utility import read_yaml
from utility import SINRegionMapping


# ---- general----
def convert_liter_to_mwh(df, parameter):
    """Convert L to MWh for kerosene"""
    cost = pd.read_excel(f"{app_config.input_folder}{parameter['input_filepath']['cost_path']}",
                         sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"])
    unit = cost.loc["unit_conversion"].set_index("parameter")

    m3_to_liter = unit.loc["m3_to_liter"]["value"]  # unit: L/m3
    kerosene_density = unit.loc["jet_density"]["value"]  # unit: kg/m3
    kerosene_heat = unit.loc["jet_heat"]["value"]  # unit: MJ/kg
    mwh_to_mj = unit.loc["MWh_to_MJ"]["value"]  # unit: MJ/MWh

    df = df / m3_to_liter * kerosene_density * kerosene_heat / mwh_to_mj

    return df


def convert_ton_to_mwh(df, parameter):
    """Convert ton to MWh for kerosene"""
    cost = pd.read_excel(f"{app_config.input_folder}{parameter['input_filepath']['cost_path']}",
                         sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"])
    unit = cost.loc["unit_conversion"].set_index("parameter")

    kerosene_heat = unit.loc["jet_heat"]["value"]  # unit: MJ/kg
    mwh_to_mj = unit.loc["MWh_to_MJ"]["value"]  # unit: MJ/MWh
    ton_to_kg = unit.loc["ton_to_kg"]["value"]  # unit: kg/t

    df = df * ton_to_kg * kerosene_heat / mwh_to_mj

    return df


def convert_dollar_to_euro(df, parameter):
    """Convert $ to €"""
    cost = pd.read_excel(io=f"{app_config.input_folder}{parameter['input_filepath']['cost_path']}",
                         sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"])
    unit = cost.loc["unit_conversion"].set_index("parameter")

    euro_to_dollar = unit.loc["euro_to_dollar"]["value"]  # unit: $/€

    df = df / euro_to_dollar

    return df


def convert_real_to_euro(df, parameter):
    """Convert R$ (Brazilian real) to €"""
    cost = pd.read_excel(f"{app_config.input_folder}{parameter['input_filepath']['cost_path']}",
                         sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"])
    unit = cost.loc["unit_conversion"].set_index("parameter")

    euro_to_real = unit.loc["euro_to_real"]["value"]  # unit: R$/€

    df = df / euro_to_real
    return df


# ---- power system ----
def prepare_defined_node(parameter):
    node = gpd.read_file(f"{app_config.input_folder}{parameter['input_filepath']['node_path']}")
    node = node[['name', 'x', 'y']].set_index('name')
    return node


def prepare_load_for_model(parameter):
    """Prepare the input of load for PyPSA-Brazil model, including:
        - the dataset of time-invariant parameter "name" and "bus" for Load component
        - the time series dataset for the time-variant parameter "p_set"
        - column of the time series dataset -> name of load center -> same as the name in the time variable parameter

    """
    # prepare time-invariant parameter: "name", "bus"
    electric_node = gpd.read_file(f"{app_config.input_folder}{parameter['input_filepath']['node_path']}")
    electric_node = electric_node[['name']]
    electric_node['bus'] = electric_node['name']
    electric_node['carrier'] = 'load'
    electric_node['name'] = electric_node['bus'] + '-' + electric_node['carrier']
    electric_node = electric_node.set_index('name')  # name is same as the column name in load_t

    # prepare time-variant parameter: "p_set"
    load_ts = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['elec_load_path']}",
                          index_col=0)
    load_ts = load_ts.query("sector=='Total'").pivot_table(index='time', values='value', columns='state')
    load_ts.columns = load_ts.columns + '-' + 'load'
    load_ts.index = pd.to_datetime(load_ts.index)
    return electric_node, load_ts


def prepare_import_export_for_model(parameter):
    """Prepare the international electricity transmission for PyPSA-Brazil model, including:
        - the dataset of time-invariant parameter "name" and "bus" for Load component
        - the time series dataset for the time-variant parameter "p_set"
        - column of the time series dataset -> name of load center -> same as the name in the time variable parameter
    """
    # time-invariant parameter: "name", "bus"
    import_export = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['elec_imp_exp_path']}",
                                index_col=0, parse_dates=True).loc[str(parameter['model']['base_year'])]
    import_export['carrier'] = 'import_export'
    import_export['name'] = import_export['start_node'] + '-' + import_export['end_node'] + '-' + import_export[
        'carrier']

    import_export_node = import_export[['name', 'start_node', 'carrier']].drop_duplicates().rename(
        columns={'start_node': 'bus'}).set_index('name')

    # time-variant parameter: "p_set" of Load Component
    import_export_ts = import_export.pivot_table(index='time',
                                                 values='power',
                                                 columns='name')
    return import_export_node, import_export_ts


def prepare_grid_for_model(parameter):
    """Prepare the transmission grid data for PyPSA-Brazil mode, including:
        - the dataset of time-invariant parameter "name", "bus0", "bus1", "p_nom" for Link component
    """
    grid = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['grid_path']}", index_col=0)
    grid = grid.rename(columns={'transfer_capacity': 'p_nom',
                                'node0': 'bus0',
                                'node1': 'bus1'})
    grid['name'] = grid['bus0'] + '-' + grid['bus1'] + '-' + grid['carrier']
    grid = grid.set_index('name')
    # only national transmission since international lines are considered via prepare_import_export_for_model()
    grid = grid[(grid.bus0.str.len() < 3) & (grid.bus1.str.len() < 3)]

    # add the hvdc lines, which is not in the grid topology considered (assume 600kV)
    if parameter['expansion']['line']['new_hvdc']:
        new_line = add_new_hvdc_line(parameter)
        grid = pd.concat([grid, new_line])

    # other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    grid['p_nom_extendable'] = parameter['expansion']['line']['extendable']
    if grid['p_nom_extendable'].all():
        grid['p_nom_min'] = grid['p_nom']
    else:
        grid['p_nom_min'] = 0
    grid['p_max_pu'] = 0.7  # N-1 security margin for each AC lines
    grid['p_min_pu'] = -0.7  # capacity transmitted bi-directional

    grid.loc[grid['carrier'] == 'ac', 'capital_cost'] = parameter['cost'].loc["ac", "capital_cost"] * grid.loc[
        grid['carrier'] == 'ac', 'length']
    grid.loc[grid['carrier'] == 'hvdc', 'capital_cost'] = parameter['cost'].loc["hvdc", "capital_cost"] * grid.loc[
        grid['carrier'] == 'hvdc', 'length']

    grid.loc[grid['carrier'] == 'ac', 'marginal_cost'] = parameter['cost'].loc["ac", "marginal_cost"]
    grid.loc[grid['carrier'] == 'hvdc', 'marginal_cost'] = parameter['cost'].loc["hvdc", "marginal_cost"]

    return grid


def add_new_hvdc_line(parameter):
    """New hvdc lines (assume 600kV)"""
    n = pypsa.Network()
    start_end = parameter['expansion']['line']['new_hvdc']
    pos = prepare_defined_node(parameter).loc[start_end, ['x', 'y']]
    # assume 25% since the line might not place straight due to the land use restriction
    # according to https://www.freemaptools.com/how-far-is-it-between.htm,
    # Distance as the Crow Flies, 2265.18 km; while the calculation 2361.15
    length = calculate_haversine_distance(pos.iloc[0, 0], pos.iloc[0, 1], pos.iloc[1, 0], pos.iloc[1, 1]) * 1.25
    new_line = pd.DataFrame({'bus0': start_end[0],
                             'bus1': start_end[1],
                             'voltage': 600,
                             'length': length,
                             }, index=[f'new_hvdc_{start_end[0]}_{start_end[1]}'])
    # note: this type is the same as the one used for grid data #todo: add the data paper REF
    line_type = n.line_types.loc['490-AL1/64-ST1A 380.0']
    new_line['p_nom'] = 4 * np.sqrt(3) * line_type.i_nom * new_line['voltage']
    new_line['carrier'] = 'hvdc'
    new_line['efficiency'] = 1
    new_line.drop('voltage', axis=1, inplace=True)

    return new_line


def prepare_renewable_tec_for_model(parameter, tech):
    """Prepare the input for the given technologies - onshore wind, offshore wind, solar pv for PyPSA-Brazil mode
         - the dataset of time-invariant parameter "name", "bus", "p_nom", "p_nom_max" for Generator component
         - the time series dataset for the time-variant parameter "p_max_pu"
         - expansion options "p_nom_extendable"
         - cost assumptions "capital_cost", "marginal_cost"

    Args:
        parameter:
        tech: str, only 'on_wind', 'off_wind', 'solar_pv'

    Notes:
        - "p_nom_max": maximal installable capacity, it is the EnDATpy installable capacity
        - "p_nom": the capacity in operation + planning -> assume the RE plants under construction and installed are all
                   installed for the scenario year; offshore wind -> set to ZERO
        - "p_max_pu": availability factor, it is the EnDATpy time series of availability factor
    """

    # time series, p_max_pu
    ts = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath'][f'{tech}_p_max_pu_path']}",
                     sep=";", index_col=0, parse_dates=True)
    # shift the time series with 3 hours in advance (generation potential UTC 0, other time series UTC -3) # todo check
    ts_shift = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath'][f'{tech}_p_max_pu_path']}".replace(
        str(parameter['model']['base_year']), str(parameter['model']['base_year'] + 1)),
        sep=";", index_col=0, parse_dates=True).iloc[:3, :]
    ts_shift.index = ts_shift.index.shift(-3, freq='H')

    ts = ts.shift(-3).fillna(ts_shift)

    # rename the column with technology name
    ts.columns = ts.columns + '-' + tech

    # geographic potential, p_nom_max
    cap_potential = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath'][f'{tech}_path']}",
                                sep=";", index_col=0)
    cap_potential['name'] = cap_potential.index
    cap_potential = cap_potential.rename(columns={'installable_capacity': 'p_nom_max'})
    cap_potential.index.name = 'bus'
    # lower bound, p_nom AND combine p_nom_max and p_nom in one DataFrame
    cap = 0  # default value instead of using global variable
    if tech == 'off_wind':
        cap = cap_potential.copy().reset_index()
        # lower bound, p_nom set to ZERO for offshore wind
        cap['p_nom'] = 0
        cap['carrier'] = tech
    elif tech in ['solar_pv', 'on_wind']:
        # lower bound, p_nom
        cap_infra = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['power_plant']}"
                                ).query("type==@tech").groupby(['state', 'type']
                                                               ).sum(numeric_only=True
                                                                     )['value'].reset_index().rename(
                                                                    columns={'state': 'bus',
                                                                             'type': 'carrier',
                                                                             'value': 'p_nom'}
                                                                    ).set_index('bus')
        cap = pd.concat([cap_potential, cap_infra], axis=1).reset_index()
    else:
        assert "Only support 'on_wind', 'off_wind', 'solar_pv'"

    cap = cap[['name', 'bus', 'carrier', 'p_nom', 'p_nom_max']]
    cap['name'] = cap['name'] + '-' + cap['carrier']
    cap = cap.set_index('name')
    # other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    cap['p_nom_extendable'] = parameter['expansion'][tech]['extendable']
    if cap['p_nom_extendable'].all():
        cap['p_nom_min'] = cap['p_nom']
    else:
        cap['p_nom_min'] = 0
    cap['capital_cost'] = parameter['cost'].loc[tech, "capital_cost"]
    cap['marginal_cost'] = parameter['cost'].loc[tech, "marginal_cost"]

    return cap, ts


def prepare_hydro_for_model(parameter):
    """
    assumption: all hydropower plants are the hydropower plants with reservoir
    """
    ts = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['inflow_path']}",
                     index_col=0, parse_dates=True)
    ts.columns = ts.columns + '-' + 'hydro'

    cap_infra = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['power_plant']}"
                            ).query("type.str.contains('hydro')")
    cap_infra = cap_infra.groupby(['state', 'phase']).sum(numeric_only=False
                                                          ).pivot_table(index='state', columns='phase', values='value')
    cap_infra['planning'] = cap_infra['planning'] + cap_infra['operation']

    cap = cap_infra.reset_index().rename(columns={'state': 'bus',
                                                  'operation': 'p_nom',
                                                  'planning': 'p_nom_max'})

    # assign max_hour by the historical stored_capacity
    mapper = SINRegionMapping()
    sin_mapping_series = mapper.map_sin_state_region_in_series()
    nominal_power = pd.concat([cap[['bus', 'p_nom']].set_index('bus').squeeze(), sin_mapping_series],
                              axis=1)

    storage_cap = pd.read_csv(
        f"{app_config.input_folder}{parameter['input_filepath']['hydro_storage_capacity']}", index_col=0)  # MWh

    for region in storage_cap.index:
        tem = nominal_power.query("region==@region")
        nominal_power.loc[tem.index, 'total'] = tem['p_nom'].sum()
        nominal_power.loc[tem.index, 'storage_capacity'] = storage_cap.loc[region].values[0]

    max_hour = (nominal_power['p_nom'] * nominal_power['storage_capacity'] / nominal_power['total'] ** 2).rename(
        'max_hours')
    max_hour = max_hour.where(max_hour > parameter['cost'].loc['hydro', "max_hour"],
                              parameter['cost'].loc['hydro', "max_hour"]).rename('max_hours').round(0).astype(int)
    cap = pd.concat([cap.set_index('bus'), max_hour], axis=1).reset_index().rename(columns={'index': 'bus'})

    cap['name'] = cap['bus']
    cap['carrier'] = 'hydro'
    cap = cap[['name', 'bus', 'carrier', 'p_nom', 'p_nom_max', 'max_hours']]
    cap['name'] = cap['name'] + '-' + cap['carrier']
    cap = cap.set_index('name')

    # % other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    cap['p_nom_extendable'] = parameter['expansion']['hydro']['extendable']
    if cap['p_nom_extendable'].all():
        cap['p_nom_min'] = cap['p_nom']
    else:
        cap['p_nom_min'] = 0
    cap['p_max_pu'] = 1  # discharging
    cap['p_min_pu'] = 0  # charging
    cap['efficiency_store'] = 0  # parameter['cost'].loc['hydro', 'efficiency'],
    cap['efficiency_dispatch'] = parameter['cost'].loc['hydro', 'efficiency']
    cap['cyclic_state_of_charge'] = True
    cap['capital_cost'] = parameter['cost'].loc['hydro', "capital_cost"]
    cap['marginal_cost'] = parameter['cost'].loc['hydro', "marginal_cost"]
    return cap, ts


def prepare_biomass_for_model(parameter):
    # lower bound, p_nom
    cap_infra = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['power_plant']}"
                            ).query("type=='biomass' and phase=='operation'")[['state', 'type', 'value']]
    cap_infra['name'] = cap_infra['state']
    cap_infra = cap_infra.rename(columns={'state': 'bus',
                                          'type': 'carrier',
                                          'value': 'p_nom'}).set_index('bus')

    # upper bound, p_nom_max
    cap_potential = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['biomass_path']}",
                                )[['state', 'value']]
    cap_potential = cap_potential.rename(columns={'state': 'bus',
                                                  'value': 'p_nom_max'}).set_index('bus')
    cap = pd.concat([cap_infra, cap_potential], axis=1).reset_index()
    cap = cap[['name', 'bus', 'carrier', 'p_nom', 'p_nom_max']]
    cap['name'] = cap['name'] + '-' + cap['carrier']
    cap = cap.set_index('name')
    # % other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    cap['p_nom_extendable'] = parameter['expansion']['biomass']['extendable']
    if cap['p_nom_extendable'].all():
        cap['p_nom_min'] = cap['p_nom']
    else:
        cap['p_nom_min'] = 0
    cap['efficiency'] = parameter['cost'].loc['biomass', 'efficiency']
    cap['capital_cost'] = parameter['cost'].loc['biomass', "capital_cost"]
    cap['marginal_cost'] = parameter['cost'].loc['biomass', "marginal_cost"]
    cap['p_max_pu'] = 0.6  # Note: this is different from other thermal technologies (others use default value 1)
    cap['capital_cost'] = parameter['cost'].loc['biomass', "capital_cost"]
    cap['marginal_cost'] = parameter['cost'].loc['biomass', "marginal_cost"]
    return cap


def prepare_conventional_tech_for_model(parameter):
    """Installed capacity for the base year"""
    tech = parameter['conventional_tech']
    cap_infra = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['power_plant']}"
                            ).query("type in @tech and phase=='operation'")[['state', 'type', 'value']]
    cap_infra['name'] = cap_infra['state']
    cap = cap_infra.rename(columns={'state': 'bus',
                                    'type': 'carrier',
                                    'value': 'p_nom'})
    cap = cap[['name', 'bus', 'carrier', 'p_nom']]
    cap['name'] = cap['name'] + '-' + cap['carrier']
    cap = cap.set_index('name')
    for t in tech:
        cap.loc[cap['carrier'] == t, 'p_nom_extendable'] = parameter['expansion'][t]['extendable']
        cap.loc[cap['carrier'] == t, 'efficiency'] = parameter['cost'].loc[t, 'efficiency']
        cap.loc[cap['carrier'] == t, 'capital_cost'] = 0  # parameter['cost'].loc[t, "capital_cost"]
        cap.loc[cap['carrier'] == t, 'marginal_cost'] = parameter['cost'].loc[t, "marginal_cost"]
    # logger.warning(f'Capital costs for conventional generators put to 0 EUR/MW.')
    return cap


def prepare_battery_storage(parameter):
    """StorageUnit component"""
    battery = prepare_defined_node(parameter)
    if parameter['battery_bus'] == 'all':
        pass
    elif isinstance(parameter['battery_bus'], list):
        battery = battery.loc[parameter['battery_bus']]
    else:
        assert "Not implemented, see def prepare_battery_storage(parameter)"
    battery['bus'] = battery.index
    # other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    battery['carrier'] = 'battery'
    battery['name'] = battery['bus'] + '-' + battery['carrier']
    battery['p_nom_extendable'] = True
    battery['max_hours'] = parameter['cost'].loc['battery_storage', 'max_hour']
    battery['efficiency_store'] = parameter['cost'].loc['battery_inverter', 'charge_efficiency']
    battery['efficiency_dispatch'] = parameter['cost'].loc['battery_inverter', 'discharge_efficiency']
    battery['standing_loss'] = parameter['cost'].loc['battery_storage', 'loss']
    battery['cyclic_state_of_charge'] = True

    # cost for battery
    battery['capital_cost'] = parameter['cost'].loc['battery_inverter', 'capital_cost'] + parameter['cost'].loc[
        'battery_storage', 'max_hour'] * parameter['cost'].loc['battery_storage', 'capital_cost']
    battery['marginal_cost'] = parameter['cost'].loc['battery_inverter', 'marginal_cost']

    battery = battery.set_index('name').drop(labels=['x', 'y'], axis=1)
    return battery


def prepare_electricity_consumption_scenarios(parameter):
    """Get the annual total value for the scenario year 2050
    Notes:
        - NOT all scenarios have 'Total final consumption', use the sum of the sectorial power demand
    """
    df = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['electricity_scenario_path']}", sep=';',
                     decimal=',', usecols=['Alias', 'Product', 'Flow', 'Year', 'Value'], low_memory=False)  # PJ

    scenario_electricity = (df.query("Product=='Electricity' and Flow != 'Total final consumption' and Year == 2050"
                                     ).pivot_table(index='Flow', columns='Alias',
                                                   values='Value') * 277777.77778).sum()  # MWh

    return scenario_electricity[parameter["electricity_consumption_scenario"]]


def prepare_techno_economic_parameter_for_model(parameter, overwrite):
    """Read in the techno-economic parameters and append it to parameter
        - convert the unit to the standard -> €, MWh, km
        - calculate the marginal cost and the capital cost
        - techno-economical assumptions
    Args:
        parameter: CommentedMap
        overwrite: pd.DataFrame

    Note:
        the unit after conversion shown in the pd.DataFrame does not make sense as they are the unit in pypsa component
    """
    cost = pd.read_excel(f"{app_config.input_folder}{parameter['input_filepath']['cost_path']}",
                         sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"])

    unit_conversion = cost.loc["unit_conversion"].set_index("parameter")
    # unit conversion value
    euro_to_real = unit_conversion.loc["euro_to_real"]["value"]  # unit: R$/€
    ton_to_kg = unit_conversion.loc["ton_to_kg"]["value"]  # unit: kg/t
    mwh_to_mj = unit_conversion.loc["MWh_to_MJ"]["value"]  # unit: MJ/MWh

    # economic unit conversion value
    discount_rate = unit_conversion.loc["discount_rate"]["value"]

    # fuel unit conversion value
    jet_density = unit_conversion.loc["jet_density"]["value"]  # kg/m3
    jet_heat = unit_conversion.loc["jet_heat"]["value"]  # MJ/kg

    # select techno-economical assumptions
    tech_cost = cost.loc[~cost.index.isin(["unit_conversion", "target"])]

    # convert unit to kgJet/kgCo2eq -> tonnesCo2eq/MWhJet
    tech_cost.loc[tech_cost.unit.str.contains("kgCO2eq/kgJet"), "value"] /= (ton_to_kg * jet_heat / mwh_to_mj)
    tech_cost.loc[tech_cost.unit.str.contains("kgCO2eq/kgJet"), "unit"] = 'tCo2eq/MWh'

    # convert the R$/MW/km to €/MW/km
    tech_cost.loc[tech_cost.unit.str.contains("R\$/MW/km"), "value"] /= euro_to_real
    tech_cost.loc[tech_cost.unit.str.contains("R\$/MW/km"), "unit"] = '€/MW/km'

    # convert unit of kerosene tank from the €/liter to €/MWh
    tech_cost.loc[tech_cost.unit.str.contains("€/liter"), "value"] = 1 / convert_liter_to_mwh(
        1 / tech_cost.loc[tech_cost.unit.str.contains("€/liter"), "value"], parameter)
    tech_cost.loc[tech_cost.unit.str.contains("€/liter"), "unit"] = '€/MWh'

    # convert unit of fuel transport from the R$/m3/km to €/m3/km
    tech_cost.loc[tech_cost.unit.str.contains("R\$/m3/km"), "value"] /= (
            euro_to_real * jet_density * jet_heat / mwh_to_mj)
    tech_cost.loc[tech_cost.unit.str.contains("R\$/m3/km"), "unit"] = '€/MWh/km'

    tech_cost = tech_cost.set_index([tech_cost.index, 'parameter'])['value'].unstack()
    # Assumptions: for missing value fill with the default
    parameter["default_parameter"].update({"discount_rate": discount_rate})

    for key in parameter["default_parameter"].keys():
        if key not in tech_cost.columns:
            # add nan value to the new added columns
            tech_cost[key] = np.nan
    tech_cost = tech_cost.fillna(parameter["default_parameter"])
    # FOM/100 convert % to decimal
    tech_cost["capital_cost"] = calculate_annual_cost(tech_cost["investment"], tech_cost["lifetime"],
                                                      # todo: applied for battery?
                                                      tech_cost["discount_rate"]
                                                      ) + tech_cost["FOM"] / 100. * tech_cost["investment"]

    tech_cost['marginal_cost'] = tech_cost['VOM'] + tech_cost['fuel'] / tech_cost['efficiency']

    if overwrite is not None:
        for attr in ('marginal_cost', 'capital_cost'):
            overwrites = overwrite.get(attr)
            if overwrites is not None:
                overwrites = pd.Series(overwrites)
                tech_cost.loc[overwrites.index, attr] = overwrites
    parameter.update({'cost': tech_cost})
    return parameter


def prepare_carriers(parameter):
    """ Notes: make sure that all the carriers added in previous function prepare_XX() is included here """
    co2 = parameter['cost'].loc[:, 'co2_emissions']  # note: in .xlsx it must be "co2_emissions"
    nice_name = pd.Series(parameter['nice_name'], name='nice_name')
    color = pd.Series(parameter["tech_color"], name='color')
    carrier = pd.concat([nice_name, color, co2], axis=1).fillna(0)
    return carrier


# ---- fuel ----
def prepare_fuel_demand_by_state(parameter):
    """Hourly kerosene demand at each federal state"""
    # prepare time-invariant parameter: "name", "bus"
    fuel_node = gpd.read_file(f"{app_config.input_folder}{parameter['input_filepath']['node_path']}")
    fuel_node = fuel_node[['name']]
    fuel_node['carrier'] = 'fuel'
    fuel_node['name'] = fuel_node['name'] + '-' + fuel_node['carrier']
    fuel_node['bus'] = fuel_node['name']
    fuel_node = fuel_node.set_index('name')  # name is same as the column name in load_t

    # read in daily time series of fuel load, unit is liters
    fuel_load_ts = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['fuel_load_path']}",
                               index_col=0).pivot_table(index='time', columns='state', values='value')  # liters
    fuel_load_ts.columns = fuel_load_ts.columns + '-' + 'fuel'
    fuel_load_ts.index = pd.to_datetime(fuel_load_ts.index)

    # convert liters to MWh
    # average the daily kerosene demand to each hour (those missing daily values, fill in with zeros - no fuel demand)
    fuel_load_ts = convert_liter_to_mwh(fuel_load_ts, parameter=parameter
                                        ).reindex(timestamp_for_given_year(year=parameter['model']['base_year'],
                                                                           freq='h')).ffill() / 24
    return fuel_node, fuel_load_ts  # MWh, hourly


def prepare_e_kerosene_production(parameter):
    e_kerosene = prepare_defined_node(parameter)
    if parameter['e_kerosene_bus'] == 'all':
        pass
    elif isinstance(parameter['e_kerosene_bus'], list):
        e_kerosene = e_kerosene.loc[parameter['e_kerosene_bus']]

    else:
        assert "Not implemented, see def prepare_e_kerosene_production(parameter)"
    e_kerosene['bus0'] = e_kerosene.index
    # other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    # the unassigned attributes are the PyPSA default value
    e_kerosene['carrier'] = 'ptj'
    e_kerosene['name'] = e_kerosene['bus0'] + '-' + e_kerosene['carrier']

    if parameter['kerosene_tank']:
        e_kerosene['bus1'] = e_kerosene['bus0'] + '-' + 'ptj'
    else:
        e_kerosene['bus1'] = e_kerosene['bus0'] + '-' + 'fuel'
    e_kerosene['p_nom_extendable'] = True
    e_kerosene['p_min_pu'] = 0
    e_kerosene['efficiency'] = parameter['cost'].loc['ptj', 'efficiency']
    e_kerosene['capital_cost'] = parameter['cost'].loc['ptj', 'capital_cost']
    e_kerosene['marginal_cost'] = parameter['cost'].loc['ptj', 'marginal_cost']

    e_kerosene = e_kerosene.set_index('name').drop(labels=['x', 'y'], axis=1)
    return e_kerosene


def prepare_kerosene_tank(parameter):
    """where to produce e-kerosene, where the produced could be stored"""
    tank = prepare_defined_node(parameter)
    if parameter['e_kerosene_bus'] == 'all':
        pass
    elif isinstance(parameter['e_kerosene_bus'], list):
        tank = tank.loc[parameter['e_kerosene_bus']]

    tank['bus'] = tank.index + '-' + 'ptj'
    # other parameters due to model assumption in .yaml or techno-economic assumption in cost.xlsx
    tank['carrier'] = 'tank'
    tank['name'] = tank.index + '-' + tank['carrier']
    tank['p_nom_extendable'] = True
    tank['max_hours'] = parameter['cost'].loc['tank', 'max_hour']
    tank['efficiency_store'] = parameter['cost'].loc['tank', 'efficiency']
    tank['efficiency_dispatch'] = parameter['cost'].loc['tank', 'efficiency']

    tank['cyclic_state_of_charge'] = True

    # cost for tank
    tank['capital_cost'] = parameter['cost'].loc['tank', 'capital_cost']
    tank['marginal_cost'] = parameter['cost'].loc['tank', 'marginal_cost']

    tank = tank.set_index('name').drop(labels=['x', 'y'], axis=1)

    return tank


def prepare_biokerosene_production(parameter):
    # raw data $/t -> convert to €/MWh
    q = parameter['biokerosene_quantile']
    biokerosene_data = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['biokerosene_price_path']}",
                                   index_col=1).query("quantile==@q")
    cost = biokerosene_data.loc[:, 'value']
    cost = (1 / convert_ton_to_mwh(df=(1 / cost), parameter=parameter))

    biokerosene = convert_dollar_to_euro(df=cost, parameter=parameter).to_frame()

    #    potential = pd.read_excel('../resource/biokerosene_potential.xlsx', index_col=0)
    #    geo_region = {'N': ['RO', 'AC', 'AM', 'RR', 'PA', 'AP', 'TO'],
    #                  'NE': ['MA', 'PI', 'CE', 'RN', 'PB', 'PE', 'AL', 'SE', 'BA'],
    #                  'SE': ['SP', 'MG', 'ES', 'RJ'],
    #                  'S': ['PR', 'SC', 'RS'],
    #                  'CE': ['MS', 'MT', 'GO', 'DF']}
    #    output = {}
    #    for r, s_all in geo_region.items():
    #        for s in s_all:
    #            output.update({s: r})
    #    output = pd.Series(output).rename('region').to_frame()
    #    for i, v in output.iterrows():
    #        t = biokerosene_data.loc[i, 'route']
    #        biokerosene.loc[i, 'p_nom_max'] = potential.loc[t, v['region']] / len(
    #            geo_region[v['region']]) * 277777777.77778 / (0.6 * 8760)  # EJ to MWh
    biokerosene['p_nom_max'] = np.inf
    biokerosene['carrier'] = 'biojet'
    biokerosene['bus'] = biokerosene.index + '-' + 'fuel'  # each fuel bus
    biokerosene['name'] = biokerosene.index + '-' + biokerosene['carrier']
    biokerosene['p_nom_extendable'] = True

    biokerosene = biokerosene.set_index('name').rename(columns={'value': 'marginal_cost'})
    return biokerosene  # €/MWh, MW


def prepare_jet_production(parameter):
    """
    Notes:
        - input data is R$/liter; PyPSA-Brazil input unit: marginal_cost: €/MWh
        - input data is monthly; Generator component -> marginal_cost only static or series -> maximal monthly value
    """
    jet_price_node = gpd.read_file(f"{app_config.input_folder}{parameter['input_filepath']['node_path']}")
    jet_price_node = jet_price_node[['name']]
    jet_price_node['bus'] = jet_price_node['name']
    jet_price_node['carrier'] = 'jet'
    jet_price_node['name'] = jet_price_node['bus'] + '-' + jet_price_node['carrier']
    jet_price_node['bus'] = jet_price_node['bus'] + '-' + 'fuel'  # each fuel bus

    jet_price_node['p_nom_extendable'] = True
    jet_price_node = jet_price_node.set_index('name')

    # prepare time-variant parameter: "marginal_cost"
    # convert the R$/L -> €/MWh
    jet_price_ts = pd.read_csv(f"{app_config.input_folder}{parameter['input_filepath']['jet_price_path']}",
                               index_col=0, parse_dates=True)  # R$/L
    jet_price_ts = convert_real_to_euro(jet_price_ts, parameter)  # €/L
    jet_price_ts = (1 / convert_liter_to_mwh((1 / jet_price_ts), parameter=parameter))  # €/MWh
    jet_price_ts = jet_price_ts.resample('H').ffill().reindex(
        timestamp_for_given_year(year=jet_price_ts.index.year.unique()[0], freq='h')).ffill()
    jet_price_ts.columns = jet_price_ts.columns + '-' + 'jet'
    return jet_price_node, jet_price_ts  # €/MWh


if '__name__' == '_main_':
    para = read_yaml("scenario_setting/100RE_fuel_no_biojet_no_jet_has_t.yaml")

    # # for validation, resign the cost assumptions
    # # source: PMO AGOSTO 2021| SEMANA OPERATIVA DE 31/07 A 06/08/2021; ONS; 2021 08 02
    # overwrite = pd.DataFrame.from_dict({"biomass": 178.6811111,
    #                                     "nuclear": 25.645,
    #                                     "gas": 399.7764865,
    #                                     "oil": 949.0303704,
    #                                     "coal": 267.61}, orient='index').rename(columns={0: 'marginal_cost'})
    # for scenarios not the validation
    # make the marginal cost of solar, onshore, offshore in oder solar < onshore < offshore (but all small);
    # However, marginal cost occupy a very small share compared to the capital cost
    # overwrite = pd.DataFrame.from_dict({'on_wind': 0.01 * 5.9,
    #                                     'off_wind': 0.01 * 0.59}, orient='index').rename(columns={0: 'marginal_cost'})

    para = prepare_techno_economic_parameter_for_model(para, overwrite=None)

    prepare_electricity_consumption_scenarios(para)
    # prepare_defined_node(para)
    # prepare_load_for_model(para)
    # prepare_import_export_for_model(para)
    prepare_grid_for_model(para)
    on_wind_cap, on_wind_ts = prepare_renewable_tec_for_model(para, 'on_wind')
    off_wind_cap, off_wind_ts = prepare_renewable_tec_for_model(para, 'off_wind')
    solar_pv_cap, solar_pv_ts = prepare_renewable_tec_for_model(para, 'solar_pv')
    prepare_hydro_for_model(para)
    # prepare_biomass_for_model(para)
    # prepare_conventional_tech_for_model(para)
    prepare_carriers(para)
    prepare_fuel_demand_by_state(para)
    prepare_e_kerosene_production(para)
    prepare_biokerosene_production(para)
    prepare_jet_production(para)
    # add_new_hvdc_line(para)
    prepare_kerosene_tank(para)
