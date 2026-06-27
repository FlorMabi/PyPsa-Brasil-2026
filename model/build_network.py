# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 19.06.2022'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import logging

import numpy as np
import pandas as pd
import pypsa
from pypsa.linopt import define_constraints
from pypsa.linopt import get_var
from pypsa.linopt import linexpr

import app_config
from prepare_model_input import prepare_battery_storage
from prepare_model_input import prepare_biokerosene_production
from prepare_model_input import prepare_biomass_for_model
from prepare_model_input import prepare_carriers
from prepare_model_input import prepare_conventional_tech_for_model
from prepare_model_input import prepare_defined_node
from prepare_model_input import prepare_e_kerosene_production
from prepare_model_input import prepare_electricity_consumption_scenarios
from prepare_model_input import prepare_fuel_demand_by_state
from prepare_model_input import prepare_grid_for_model
from prepare_model_input import prepare_hydro_for_model
from prepare_model_input import prepare_import_export_for_model
from prepare_model_input import prepare_jet_production
from prepare_model_input import prepare_kerosene_tank
from prepare_model_input import prepare_load_for_model
from prepare_model_input import prepare_renewable_tec_for_model
from prepare_model_input import prepare_techno_economic_parameter_for_model
from utility import timestamp_for_given_year, create_folder
from utility import read_yaml

logger = logging.getLogger(__name__)


def prepare_model_snapshots(para):
    """Get the snapshots(sp) used in model"""
    sp = timestamp_for_given_year(para['model']['base_year'], freq='h')
    return sp


def base_network(para):
    """ Prepare model using pypsa network """
    # add a new attribute "hydro_generation" to limit the hydro generation
    override_component_attrs = pypsa.descriptors.Dict(
        {k: v.copy() for k, v in pypsa.components.component_attrs.items()})

    # add carrier for plot
    override_component_attrs["Load"].loc["carrier"] = ["string", "none", '', "type of the load", "Input (optional)"]
    override_component_attrs["Link"].loc["carrier"] = ["string", "none", '', "type of the link", "Input (optional)"]
    override_component_attrs["Link"].loc["capital_cost_c"] = [np.float64, "none", 0, "the capital cost for "
                                                                                     "post-processing if Line "
                                                                                     "expansion allowed based on the "
                                                                                     "line volume cap",
                                                              "Input (optional)"]
    n = pypsa.Network(override_component_attrs=override_component_attrs, name=para["model"]["name"])
    sp = prepare_model_snapshots(para)
    n.set_snapshots(sp)
    n.srid = para["model"]["srid"]

    return n


def attach_carrier(n, para):
    carrier = prepare_carriers(para)
    n.madd("Carrier",
           names=carrier.index,
           co2_emissions=carrier.co2_emissions,
           color=carrier.color,
           nice_name=carrier.nice_name)


def attach_electric_bus(n, para):
    bus = prepare_defined_node(para)
    n.madd("Bus",
           names=bus.index,
           x=bus.x,
           y=bus.y,
           carrier="electric"
           )


def attach_electricity_load(n, para):
    """Add electricity load"""
    load_node, load_ts = prepare_load_for_model(para)
    load_ts_scenario = load_ts * prepare_electricity_consumption_scenarios(para) / load_ts.sum().sum()
    n.madd("Load",
           names=load_node.index,
           bus=load_node.bus,
           carrier=load_node.carrier,  # self add through override_component_attrs, used for plot
           p_set=load_ts_scenario
           )


def attach_grid(n, para):
    grid = prepare_grid_for_model(para)

    n.madd("Link",
           names=grid.index,
           bus0=grid.bus0,
           bus1=grid.bus1,
           carrier=grid.carrier,  # self add through override_component_attrs, used for plot
           p_nom=grid.p_nom,
           p_nom_extendable=grid.p_nom_extendable,
           p_nom_min=grid.p_nom_min,
           efficiency=grid.efficiency,
           p_max_pu=grid.p_max_pu,
           p_min_pu=grid.p_min_pu,
           length=grid.length,
           capital_cost=grid.capital_cost,
           marginal_cost=grid.marginal_cost
           )


def attach_import_export(n, para):
    """
    # sign in load- https://groups.google.com/g/pypsa/c/JNA3OFkrH5w/m/F6isDb4PAQAJ
    # Note: storage should be allowed since the import might be more than consumption at the bus

    """
    import_export_node, import_export_ts = prepare_import_export_for_model(para)

    n.madd("Load",
           names=import_export_node.index,
           bus=import_export_node.bus,
           carrier=import_export_node.carrier,  # define carrier, used for scenario_analysis.py
           p_set=import_export_ts,
           # sign=1  # default is -, however the sign for imp-/export is considered in the raw data
           )


def attach_battery(n, para):
    battery = prepare_battery_storage(para)

    n.madd("StorageUnit",
           names=battery.index,
           bus=battery.bus,
           carrier=battery.carrier,
           p_nom_extendable=battery.p_nom_extendable,
           max_hours=battery.max_hours,
           efficiency_store=battery.efficiency_store,
           efficiency_dispatch=battery.efficiency_dispatch,
           standing_loss=battery.standing_loss,
           cyclic_state_of_charge=battery.cyclic_state_of_charge,
           capital_cost=battery.capital_cost,
           marginal_cost=battery.marginal_cost
           )


def attach_on_wind(n, para):
    on_wind_cap, on_wind_ts = prepare_renewable_tec_for_model(para, 'on_wind')
    n.madd("Generator",
           names=on_wind_cap.index,
           bus=on_wind_cap.bus,
           carrier=on_wind_cap.carrier,
           p_nom=on_wind_cap.p_nom,
           p_nom_extendable=on_wind_cap.p_nom_extendable,
           p_nom_max=on_wind_cap.p_nom_max,
           p_nom_min=on_wind_cap.p_nom_min,
           p_max_pu=on_wind_ts,
           capital_cost=on_wind_cap.capital_cost,
           marginal_cost=on_wind_cap.marginal_cost
           )


def attach_off_wind(n, para):
    off_wind_cap, off_wind_ts = prepare_renewable_tec_for_model(para, 'off_wind')
    n.madd("Generator",
           names=off_wind_cap.index,
           bus=off_wind_cap.bus,
           carrier=off_wind_cap.carrier,
           p_nom=off_wind_cap.p_nom,
           p_nom_extendable=off_wind_cap.p_nom_extendable,
           p_nom_max=off_wind_cap.p_nom_max,
           p_nom_min=off_wind_cap.p_nom_min,
           p_max_pu=off_wind_ts,
           capital_cost=off_wind_cap.capital_cost,
           marginal_cost=off_wind_cap.marginal_cost
           )


def attach_solar_pv(n, para):
    solar_pv_cap, solar_pv_ts = prepare_renewable_tec_for_model(para, 'solar_pv')
    n.madd("Generator",
           names=solar_pv_cap.index,
           bus=solar_pv_cap.bus,
           carrier=solar_pv_cap.carrier,
           p_nom=solar_pv_cap.p_nom,
           p_nom_extendable=solar_pv_cap.p_nom_extendable,
           p_nom_max=solar_pv_cap.p_nom_max,
           p_nom_min=solar_pv_cap.p_nom_min,
           p_max_pu=solar_pv_ts,
           capital_cost=solar_pv_cap.capital_cost,
           marginal_cost=solar_pv_cap.marginal_cost
           )


def attach_hydro(n, para):
    hydro_cap, hydro_ts = prepare_hydro_for_model(para)
    n.madd("StorageUnit",
           names=hydro_cap.index,
           bus=hydro_cap.bus,
           carrier=hydro_cap.carrier,
           p_nom=hydro_cap.p_nom,
           p_nom_extendable=hydro_cap.p_nom_extendable,
           p_nom_max=hydro_cap.p_nom_max,
           p_nom_min=hydro_cap.p_nom_min,
           p_max_pu=hydro_cap.p_max_pu,  # discharging
           p_min_pu=hydro_cap.p_min_pu,  # charging
           efficiency_store=hydro_cap.efficiency_store,
           efficiency_dispatch=hydro_cap.efficiency_dispatch,
           capital_cost=hydro_cap.capital_cost,
           marginal_cost=hydro_cap.marginal_cost,
           max_hours=hydro_cap.max_hours,
           cyclic_state_of_charge=hydro_cap.cyclic_state_of_charge,  # assume the level is cyclic
           inflow=hydro_ts,
           )


def attach_biomass(n, para):
    bio_cap = prepare_biomass_for_model(para)

    n.madd("Generator",
           names=bio_cap.index,
           bus=bio_cap.bus,
           carrier=bio_cap.carrier,
           p_nom=bio_cap.p_nom,
           p_nom_extendable=bio_cap.p_nom_extendable,
           p_nom_min=bio_cap.p_nom_min,
           p_nom_max=bio_cap.p_nom_max,
           p_max_pu=bio_cap.p_max_pu,  # Note: this is different from other thermal technologies
           efficiency=bio_cap.efficiency,
           capital_cost=bio_cap.capital_cost,
           marginal_cost=bio_cap.marginal_cost
           )


def attach_conventional(n, para):
    conv_cap = prepare_conventional_tech_for_model(para)

    n.madd("Generator",
           names=conv_cap.index,
           bus=conv_cap.bus,
           carrier=conv_cap.carrier,
           p_nom=conv_cap.p_nom,
           p_nom_extendable=conv_cap.p_nom_extendable,
           # p_nom_max=conv_cap.p_nom_max,  # default value is inf
           efficiency=conv_cap.efficiency,
           capital_cost=conv_cap.capital_cost,
           marginal_cost=conv_cap.marginal_cost
           )


def attach_slack_generator(n, para):
    """
    to copy with the infeasible model, add slack generator(also known as dummy generator) to each node which has a
    relative higher cost than other generators.
    used for validation and scenarios.
    """
    if para["electricity_consumption_scenario"] == 'validation':
        slack_marginal_cost = 1044  # 10% more expensive than oil
    else:
        slack_marginal_cost = 900

    n.madd("Generator",
           names=n.buses.index,
           suffix="_slack",
           bus=n.buses.index,
           carrier="slack",
           p_nom_extendable=True,
           capital_cost=0,
           marginal_cost=slack_marginal_cost
           )


# % add kerosene balance
def attach_fuel_bus(n, para):
    bus = prepare_defined_node(para)
    n.madd("Bus",
           names=bus.index,
           suffix="-fuel",
           x=bus.x,
           y=bus.y,
           carrier="fuel"
           )


def prepare_fuel_consumption_scenarios(data_reference, para):
    """
    Important:
        ANAC scenario
        - source: https://www.gov.br/anac/pt-br/assuntos/meio-ambiente/arquivos/BrazilsActionPlanonCO2EmissionsReductionfromAviation3rdEditionBaseYear2018.pdf
        - annual: 13203000.90 tonnes for 2050, tonnes -> MWh for jet

    """
    factor = 1
    if para["kerosene_consumption_scenario"] == 'validation':
        factor = 1
    if para["kerosene_consumption_scenario"] == 'ANAC':
        factor = 13203000.90 * 1000 * 42.8 / 3600 / data_reference.sum().sum()
    return factor


def attach_fuel_load(n, para):
    """Add fuel consumption"""
    # this is total kerosene demand with kerosene-equivalents
    fuel_node, fuel_ts = prepare_fuel_demand_by_state(para)
    fuel_ts_scenario = fuel_ts * prepare_fuel_consumption_scenarios(fuel_ts, para)
    n.madd("Load",
           names=fuel_node.index,
           bus=fuel_node.bus,
           carrier=fuel_node.carrier,
           p_set=fuel_ts_scenario
           )


def attach_simple_ptj(n, para):
    e_kerosene = prepare_e_kerosene_production(para)
    n.madd("Link",
           names=e_kerosene.index,
           bus0=e_kerosene.bus0,
           bus1=e_kerosene.bus1,
           carrier="ptj",
           p_nom_extendable=e_kerosene.p_nom_extendable,
           efficiency=e_kerosene.efficiency,
           capital_cost=e_kerosene.capital_cost,
           marginal_cost=e_kerosene.marginal_cost
           )


def attach_biokerosene_production(n, para):
    biokerosene = prepare_biokerosene_production(para)
    n.madd("Generator",
           names=biokerosene.index,
           bus=biokerosene.bus,
           carrier=biokerosene.carrier,
           p_nom_max=biokerosene.p_nom_max,  # TEST
           p_nom_extendable=biokerosene.p_nom_extendable,
           marginal_cost=biokerosene.marginal_cost
           )


def attach_jet_fuel_production(n, para):
    jet_price, jet_price_ts = prepare_jet_production(para)
    n.madd("Generator",
           names=jet_price.index,
           bus=jet_price.bus,
           carrier=jet_price.carrier,
           p_nom_extendable=jet_price.p_nom_extendable,
           marginal_cost=jet_price_ts
           )


def attach_kerosene_tank(n, para):
    def attach_e_kerosene_bus(n, para):
        """
        Add e-kerosene bus
        """
        bus = prepare_defined_node(para)
        # add new bus for e-kerosene production
        n.madd("Bus",
               names=bus.index,
               suffix="-ptj",
               x=bus.x,
               y=bus.y,
               carrier='ptj'
               )

    attach_e_kerosene_bus(n, para)

    tank = prepare_kerosene_tank(para)
    n.madd("StorageUnit",
           names=tank.index,
           bus=tank.bus,
           carrier=tank.carrier,
           p_nom_extendable=tank.p_nom_extendable,
           max_hours=tank.max_hours,
           efficiency_store=tank.efficiency_store,
           efficiency_dispatch=tank.efficiency_dispatch,
           cyclic_state_of_charge=tank.cyclic_state_of_charge,
           capital_cost=tank.capital_cost,
           marginal_cost=tank.marginal_cost
           )

    n.madd("Link",
           names=tank.index,
           suffix='-fuelling',
           bus0=tank.bus,  # XX-ptj
           bus1=tank.bus.str.replace('ptj', 'fuel'),  # XX-fuel
           carrier="tank",
           efficiency=1,
           capital_cost=0,
           p_nom_extendable=True)


def constrain_biojet_jet_supply_share(n, snapshots):
    """
    Note:
        - the two attribute 'n.fix_biojet_share' and 'n.fix_jet_share' are added under def solve_model()
        - it applies to the case: pyomo  = False
    """
    if (n.fix_biojet_share is None) and (n.fix_jet_share is None):
        logger.info("No value set for 'fix_biojet_share' and 'fix_jet_share' in .yaml")
        return None
    else:
        # fix singular values
        if n.fix_biojet_share == 0:
            n.fix_biojet_share = 1e-3
        if n.fix_jet_share == 0:
            n.fix_jet_share = 1e-3

        # check the value range
        if n.fix_biojet_share is not None:
            if not (0 <= n.fix_biojet_share <= 1):
                raise ValueError("'fix_biojet_share' in .yaml file should be within [0,1]")
        if n.fix_jet_share is not None:
            if not (0 <= n.fix_jet_share <= 1):
                raise ValueError("'fix_jet_share' in .yaml file should be within [0,1]")
        if (n.fix_biojet_share is not None) and (n.fix_jet_share is not None):
            if not (0 <= (n.fix_biojet_share + n.fix_jet_share) <= 1.001):
                raise ValueError("Sum of 'fix_biojet_share' and 'fix_jet_share' in .yaml file should be within [0,1]")

    total_fuel_demand = n.loads_t.p_set.filter(regex=n.FUEL_CARRIER_REGEX).multiply(n.snapshot_weightings.generators,
                                                                                    axis=0).sum().sum()

    # biojet share
    if n.fix_biojet_share is not None:
        biojet_i = n.generators.query("carrier=='biojet'").index
        biojet_var = get_var(n, 'Generator', 'p').loc[snapshots, biojet_i]
        lhs = linexpr((1, biojet_var)).sum().sum()
        define_constraints(n, lhs, "==", total_fuel_demand * n.fix_biojet_share, "Generator", "fix_biojet_share")

    # jet share
    if n.fix_jet_share is not None:
        jet_i = n.generators.query("carrier=='jet'").index
        jet_var = get_var(n, 'Generator', 'p').loc[snapshots, jet_i]
        lhs = linexpr((1, jet_var)).sum().sum()
        define_constraints(n, lhs, "==", total_fuel_demand * n.fix_jet_share, "Generator", "fix_jet_share")


def constrain_line_volume(n):
    if n.line_extendable and n.line_expansion_factor != 1:
        # read settings for expansion
        if n.line_expansion_type == 'length':
            constrains_type_name = 'transmission_volume_expansion_limit'
            constrains_name, attribute = 'line_volume_limit', 'p_nom_max'

        else:
            constrains_type_name = 'transmission_expansion_cost_limit'
            constrains_name, attribute = 'line_capital_cost_limit', 'capital_cost'

        n.links[attribute] *= float(n.line_expansion_factor)
        n.links.p_nom_extendable = n.line_extendable

        today = n.links.p_nom @ n.links[n.line_expansion_type]
        n.line_volume_limit = float(n.line_expansion_factor) * today
        n.add('GlobalConstraint',
              name=constrains_name,
              type=constrains_type_name,
              sense='<=', constant=n.line_volume_limit, carrier_attribute='ac, hvdc')
        n.links.p_nom_max.clip(upper=np.inf, inplace=True)
    else:
        n.line_volume_limit = n.links.p_nom @ n.links[n.line_expansion_type]
        n.links.p_nom_extendable = False


def constrain_fuel_demand_increase(n):
    # if fuel_demand_mul = 1.5 -> 150% of the base scenarios
    fuel_demand = n.loads_t.p_set.filter(regex=n.FUEL_CARRIER_REGEX)
    if n.demand_mul >= 1:
        n.loads_t.p_set.loc[:, fuel_demand.columns] = fuel_demand * n.demand_mul
    else:
        raise ValueError("'fuel_demand_multiplier' in .yaml should be >=1")


def constrain_carbon_emission_price(n):
    ep = (pd.Series(n.co2_price).rename(lambda x: 'co2_emissions') *
          n.carriers.filter(like='_emissions')).squeeze()
    gen_ep = n.generators.carrier.map(ep) / n.generators.efficiency
    n.generators['marginal_cost'] += gen_ep
    if n.generators_t.marginal_cost.notna().sum().sum():
        n.generators_t.marginal_cost = (n.generators_t.marginal_cost + n.generators['marginal_cost']).dropna(axis=1)


def constrain_carbon_target(n):
    carbon_target = 0
    if '100RE_fuel' in n.name:
        # zero emission power system + cap from aviation;
        # source: ANAC; https://www.anac.gov.br/assuntos/paginas-tematicas/meio-ambiente/arquivos/BrazilsActionPlanonCO2EmissionsReductionfromAviation3rdEditionBaseYear2018.pdf
        # Assumptions: same emissions as in year 2018(domestic+international; scenarios with mitigation)
        carbon_target = 13138911.7 * n.carbon_limit_share  # tonnes
    elif n.name == '100RE':
        carbon_target = 0
    elif 'BAU' in n.name:
        # source: EPE annual statistics 2011, ANEEL iNDC
        # assumption: derived from iNDC, assuming the total reduction of 75.7% from 2006 (26.42 MtCO2e) to 2050
        carbon_target = 6.42 * 1e6
    elif 'BAU_fuel' in n.name:
        carbon_target = (6.42 * 1e6 + 13138911.7 * n.carbon_limit_share)

    n.add("GlobalConstraint",
          name="co2_limit",
          sense="<=",
          carrier_attribute="co2_emissions",
          constant=carbon_target)


def extra_functionality(n, snapshots):
    """scenario setting"""

    if n.fuel_balance:
        # force share of biojet and jet
        constrain_biojet_jet_supply_share(n, snapshots)


def check_value(n):
    """Check the assumed renewable capacity potential is lower than the existing infrastructure"""
    if not (n.generators.p_nom_max >= n.generators.p_nom).all():
        logger.info(f'The p_nom_max is replaced by p_nom at \n'
                    f'{n.generators[n.generators.p_nom > n.generators.p_nom_max]}')
        exception = n.generators[n.generators.p_nom > n.generators.p_nom_max]
        # Assumptions: the potentials = installed capacity, when potential < installed capacity
        n.generators.loc[exception.index, "p_nom_max"] = exception["p_nom"]


def solve_model(n, para):
    """Perform linear OPF"""
    # create output folder to store the results
    create_folder(app_config.output_folder)

    # assign attribute used in adding additional constraints
    n.fuel_balance = para['fuel_balance']
    n.fix_biojet_share = para['fix_biojet_share']
    n.fix_jet_share = para['fix_jet_share']
    n.FUEL_CARRIER_REGEX = 'fuel|biojet|jet|ptj'
    n.demand_mul = para['fuel_demand_multiplier']
    n.line_extendable = para["expansion"]['line']["extendable"]
    n.line_expansion_factor = para['expansion']['line']['expansion_factor']
    n.line_expansion_type = para["expansion"]['line']['type']
    n.co2_price = para['co2_price']
    n.carbon_limit_share = para['carbon_limit_share']

    # no inspection PyTypeChecker
    check_value(n)

    n.consistency_check()

    if n.co2_price and n.carbon_limit_share:
        raise ValueError(f"Cannot set both boundaries!")
    elif n.co2_price:
        constrain_carbon_emission_price(n)
    elif n.carbon_limit_share:
        constrain_carbon_target(n)
    else:
        logger.info(f"Neither the boundaries of the price of CO2 nor the limits of CO2")

    constrain_line_volume(n)

    constrain_fuel_demand_increase(n)

    # solve the model
    if para['run']['pyomo']:
        logger.info("Default pyomo=False. To make this running, model adaption needed in def extra_functionality(), "
                    "def constrain_line_volume() def constrain_carbon_target()")
    else:
        n.lopf(snapshots=n.snapshots,
               pyomo=False,
               solver_name=para['run']['solver_name'],
               solver_options=para['run']['solver_options'],
               extra_functionality=extra_functionality)

    # reason: bool cannot be exported
    n.line_extendable = str(n.line_extendable)
    n.fuel_balance = str(para['fuel_balance'])

    # export the results
    n.export_to_netcdf(f"{app_config.output_folder}{para['model']['name']}.nc")


def run_pypsa_brazil(para):
    # set up the model
    n = base_network(para)

    attach_carrier(n, para)
    attach_electric_bus(n, para)
    attach_electricity_load(n, para)
    attach_import_export(n, para)
    attach_grid(n, para)
    attach_battery(n, para)
    attach_solar_pv(n, para)
    attach_on_wind(n, para)
    attach_off_wind(n, para)
    attach_hydro(n, para)
    attach_biomass(n, para)
    # attach_slack_generator(n, para)

    if len(para['conventional_tech']) != 0:
        attach_conventional(n, para)

    if para['fuel_balance']:
        attach_fuel_bus(n, para)
        attach_fuel_load(n, para)
        attach_biokerosene_production(n, para)
        attach_jet_fuel_production(n, para)
        if para['kerosene_tank']:
            attach_kerosene_tank(n, para)
        attach_simple_ptj(n, para)

    solve_model(n, para)


if '__name__' == '_main_':
    parameter = read_yaml("100RE_fuel_no_biojet_no_jet_150%_export_no_t.yaml")

    # # for validation, resign the cost assumptions
    # # source: PMO AGOSTO 2021| SEMANA OPERATIVA DE 31/07 A 06/08/2021; ONS; 2021 08 02
    # overwrite = pd.DataFrame.from_dict({"biomass": 178.6811111,
    #                                     "nuclear": 25.645,
    #                                     "gas": 399.7764865,
    #                                     "oil": 949.0303704,
    #                                     "coal": 267.61}, orient='index').rename(columns={0: 'marginal_cost'})

    parameter = prepare_techno_economic_parameter_for_model(parameter, overwrite=None)

    run_pypsa_brazil(parameter)
