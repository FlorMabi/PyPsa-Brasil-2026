# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 17.02.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

"""
WIP: Manually adaption is needed for the legend for scenarios, especially when run with line_volume and without
"""

import warnings

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pypsa
import seaborn as sns
import squarify
from matplotlib.collections import PatchCollection
from matplotlib.legend_handler import HandlerPatch
from matplotlib.patches import Circle
from matplotlib.patches import Ellipse
from matplotlib.patches import Wedge
from matplotlib.ticker import AutoMinorLocator
from matplotlib.ticker import ScalarFormatter
from shapely.errors import ShapelyDeprecationWarning

import app_config
from utility import SINRegionMapping
from utility import create_folder
from utility import PlotHelper

warnings.filterwarnings("ignore", category=ShapelyDeprecationWarning)

float_format = "%.3f"
font_size, frame_size = 18, 2
FUEL_CARRIER_REGEX = 'fuel|biojet|jet|ptj'

# change the default font size
import matplotlib.pylab as pylab

params = {'legend.fontsize': 16,
          'axes.labelsize': 16,
          'xtick.labelsize': 16,
          'ytick.labelsize': 16,
          }
pylab.rcParams.update(params)


# utility functions
def convert_mwh_to_ton(df):
    """
    Args:
        df: pd.DataFrame, with unit of MWh
    """
    cost = pd.read_excel(f"../input/cost_2050.xlsx",
                         usecols=["technology", "parameter", "unit", "value"], index_col=0)
    unit = cost.loc["unit_conversion"].set_index("parameter")

    kerosene_heat = unit.loc["jet_heat"]["value"]  # unit: MJ/kg
    mwh_to_mj = unit.loc["MWh_to_MJ"]["value"]  # unit: MJ/MWh
    ton_to_kg = unit.loc["ton_to_kg"]["value"]  # unit: kg/t

    df = df / ton_to_kg / kerosene_heat * mwh_to_mj
    return df


def convert_ton_to_liter(df):
    cost = pd.read_excel(f"../input/cost_2050.xlsx",
                         usecols=["technology", "parameter", "unit", "value"], index_col=0)
    unit = cost.loc["unit_conversion"].set_index("parameter")

    ton_to_kg = unit.loc["ton_to_kg"]["value"]  # unit: ton/kg
    jet_density = unit.loc["jet_density"]["value"]  # unit: kg/m3
    m3_to_liter = unit.loc["m3_to_liter"]["value"]  # unit: L/m3

    df = df * ton_to_kg / jet_density * m3_to_liter

    return df


def make_legend_circles_for(sizes, scale=1.0, **kw):
    """from pypsa-eur"""
    return [Circle((0, 0), linewidth=0.2, radius=(s / scale) ** 0.5, **kw) for s in sizes]  # (s / scale) ** 0.5


def make_handler_map_to_scale_circles_as_in(ax, dont_resize_actively=False):
    """from pypsa-eur"""
    fig = ax.get_figure()

    def axes2pt():
        return np.diff(ax.transData.transform([(0, 0), (1, 1)]), axis=0)[0] * (72. / fig.dpi)

    ellipses = []
    if not dont_resize_actively:
        def update_width_height(event):
            dist = axes2pt()
            for e, radius in ellipses: e.width, e.height = 2. * radius * dist

        fig.canvas.mpl_connect('resize_event', update_width_height)
        ax.callbacks.connect('xlim_changed', update_width_height)
        ax.callbacks.connect('ylim_changed', update_width_height)

    def legend_circle_handler(legend, orig_handle, xdescent, ydescent, width, height, fontsize):
        w, h = 2. * orig_handle.get_radius() * axes2pt()
        e = Ellipse(xy=(0.5 * width - 0.5 * xdescent, 0.5 * height - 0.5 * ydescent), width=w, height=w)
        ellipses.append((e, orig_handle.get_radius()))
        return e

    return {Circle: HandlerPatch(patch_func=legend_circle_handler)}


# %% only fuel balance
def calculate_fuel_supply_per_node(n):
    """
    Calculate the fuel supply at each federal state in MWh
    """
    # % for the jet fuel balance
    df = pd.concat([n.generators_t.p.filter(regex=FUEL_CARRIER_REGEX), n.links_t.p1.filter(regex=FUEL_CARRIER_REGEX)],
                   axis=1).sum().rename('value').to_frame()
    df[df < 0] *= (-1)
    if HAVE_TANK:
        df[['state', 'technology']] = df.index.to_series().str.split('-', expand=True).drop(2,
                                                                                            axis=1)  # TEST, todo: rename fuelling index from "XX-tank-fuelling" -> "XX-fuelling
    else:
        df[['state', 'technology']] = df.index.to_series().str.split('-', expand=True)

    df = df.pivot(index='state', columns='technology', values='value')  # MWh
    if HAVE_TANK:
        df = df.drop('ptj', axis=1).rename(columns={'tank': 'ptj'})

    return df  # MWh


# %% only electricity balance
def calculate_generation_matrix_per_node(n):
    """Note: only electricity bus"""
    gen = calculate_energy_per_node(n)
    # electricity matrix
    elec_gen = gen[~gen['bus'].str.contains(FUEL_CARRIER_REGEX, regex=True)]
    elec_gen = elec_gen[~elec_gen.carrier.isin(['load', 'battery', 'import_export'])].pivot_table(index='bus',
                                                                                                  columns='carrier',
                                                                                                  values='value')
    elec_gen_matrix = (elec_gen.divide(elec_gen.sum(axis=1), axis=0) * 100).fillna(0).clip(lower=0)
    return elec_gen_matrix


def calculate_generation_matrix_per_tech(n):
    """Note: only electricity bus"""
    gen = calculate_energy_per_node(n)

    elec_gen = gen[gen.bus.str.len() == 2]
    elec_gen = elec_gen[~elec_gen['carrier'].str.contains(FUEL_CARRIER_REGEX, regex=True)]

    elec_gen = elec_gen[~elec_gen.carrier.isin(['load', 'battery', 'import_export'])].pivot_table(index='bus',
                                                                                                  columns='carrier',
                                                                                                  values='value')
    elec_gen_matrix_tech = elec_gen.sum() / elec_gen.sum().sum() * 100
    return elec_gen_matrix_tech


def calculate_left_renewable_availability_per_node(n):
    max_capacity = pd.Series(dtype='float64')
    optimum_capacity = pd.Series(dtype='float64')
    # generators, loads, storage_units, stores etc.
    for c in n.iterate_components({'Generator'}):
        elec_df = c.df[~c.df.index.str.contains(FUEL_CARRIER_REGEX, regex=True)]

        c_capacities_max = elec_df.p_nom_max.groupby([elec_df.bus, elec_df.carrier]
                                                     ).sum()
        c_capacities_opt = elec_df.p_nom_opt.groupby([elec_df.bus, elec_df.carrier]
                                                     ).sum()

        max_capacity = pd.concat([max_capacity, c_capacities_max])
        optimum_capacity = pd.concat([optimum_capacity, c_capacities_opt])
    left_potential = max_capacity - optimum_capacity
    left_potential.name = 'left_potential'
    max_capacity.name = 'maximum'
    optimum_capacity.name = 'optimum'
    capacity = pd.concat([max_capacity, optimum_capacity, left_potential], axis=1)
    # convert the tuple index to columns
    capacity = capacity.set_index(pd.MultiIndex.from_tuples(left_potential.index)
                                  ).reset_index().rename(columns={'level_0': 'bus',
                                                                  'level_1': 'carrier'}).query('left_potential!=0')

    return capacity


def calculate_curtailment_per_tech(n):
    """
    curtailment := we define curtailment as a reduction in the output of a generator from what it could otherwise
                   produce given available resources (e.g., wind or sunlight), typically on an involuntary  basis
    source: https://www.nrel.gov/docs/fy14osti/60983.pdf, p.1
    """
    available = n.generators_t.p_max_pu.multiply(n.generators.p_nom_opt)
    # for those time-constant p_max_pu generator
    for column in available.columns[available.isna().any()]:
        # .squeeze() convert 1 dimension series to scalar
        available[column] = (n.generators.filter(like=column, axis=0).p_max_pu * n.generators.filter(
            like=column, axis=0).p_nom_opt).squeeze()
    available = available.sum().groupby(n.generators.carrier).sum()
    generated = n.generators_t.p.sum().groupby(n.generators.carrier).sum()
    curtailment = (((available - generated) / available) * 100).round(3)

    return curtailment  # unit of %


def calculate_mean_effective_electricity_price(n):
    l = n.loads_t.p.filter(like='load')
    l.columns = l.columns.str.replace('-load', '')
    return ((n.buses_t.marginal_price * l).sum() / l.sum()).mean()


# %% fuel and electricity balance
def calculate_costs_per_node(n, only_existing=False):
    """Capital cost and marginal cost per technology

    Notes:
        - to check the p_attr for the given Component: https://github.com/PyPSA/PyPSA/blob/master/pypsa/variables.csv
        - `capital` is calculated here and `capital_cost` is a given attributes in the model
            - for Links: the unit of `capital_cost` is €/MW as it multiplies length, see prepare_model_input.py
        - `marginal` is calculated here and `marginal_cost`
    """

    components = dict(Link=("p_nom", "p0"),
                      Generator=("p_nom", "p"),
                      StorageUnit=("p_nom", "p_dispatch"))

    nodal_costs = pd.DataFrame()

    for c, (p_nom, p_attr) in zip(n.iterate_components(components.keys(), skip_empty=False), components.values()):
        if not only_existing: p_nom += "_opt"
        # % capital cost per state, for Links bus0 is chosen to present the node
        if c.name in ["Link"]:
            # note: the 'capital_cost_c' is manually added attribute, see build_network.py/def base_network(parameter)
            # reason: Constraint on expanding lines by line volume sets zero capital cost
            c.df["capital"] = c.df.capital_cost * (c.df[p_nom])
            capital = c.df.groupby(["bus0", "carrier"])["capital"].sum()
        else:
            c.df["capital"] = c.df.capital_cost * (c.df[p_nom])
            capital = c.df.groupby(["bus", "carrier"])["capital"].sum()
        # add more properties of component name and "capital costs"
        capital = pd.concat([capital], keys=[c.list_name])
        capital = pd.concat([capital], keys=["capital"])
        capital = capital.reset_index().rename(columns={'level_0': 'cost_type',
                                                        'level_1': 'technology',
                                                        'bus0': 'bus',  # only for Link and Line
                                                        'capital': 'value'})
        # update the output
        nodal_costs = pd.concat([nodal_costs, capital])

        # % marginal cost per state, for Links bus0 is chosen to present the node
        # for StorageUnit: p_dispatch -> only calculate the discharging
        p = c.pnl[p_attr].sum()
        c.df["marginal"] = p * c.df.marginal_cost
        if c.name in ["Link"]:
            marginal = c.df.groupby(["bus0", "carrier"])["marginal"].sum()
        else:
            marginal = c.df.groupby(["bus", "carrier"])["marginal"].sum()

        # add more properties of component name and "capital costs"
        marginal = pd.concat([marginal], keys=[c.list_name])
        marginal = pd.concat([marginal], keys=["marginal"])
        marginal = marginal.reset_index().rename(columns={'level_0': 'cost_type',
                                                          'level_1': 'technology',
                                                          'bus0': 'bus',  # only for Link and Line
                                                          'marginal': 'value'})
        # update the output
        nodal_costs = pd.concat([nodal_costs, marginal])

    return nodal_costs  # €


def calculate_costs_per_tech(n):
    """Including the share of marginal cost and capital cost"""
    if HAVE_TANK:
        # test
        exclude = calculate_costs_per_node(n).query("carrier=='tank' and technology =='links'")

        df = calculate_costs_per_node(n).loc[~calculate_costs_per_node(n).index.isin(exclude.index)]
        return df.groupby(['cost_type', 'carrier']).sum(numeric_only=True).reset_index()  # €
    else:
        return calculate_costs_per_node(n).groupby(['cost_type', 'carrier']).sum(numeric_only=True).reset_index()  # €


def calculate_costs_share_per_tech(n):
    cost_per_tech = calculate_costs_per_tech(n).pivot_table(index='cost_type', columns='carrier',
                                                            values='value'
                                                            ).sum().to_frame()
    return cost_per_tech.divide(cost_per_tech.sum()).multiply(100)  # %


def get_fuel_cost_generation_per_tech_per_node(n):
    by_load_type = calculate_costs_per_node(n).groupby(['bus', 'carrier']).sum(numeric_only=True).reset_index()
    fuel_cost = by_load_type[by_load_type['bus'].str.contains(FUEL_CARRIER_REGEX) |
                             by_load_type['carrier'].str.contains(
                                 FUEL_CARRIER_REGEX)].copy()  # .copy to avoid SettingWithCopyWarning

    fuel_cost['bus'] = fuel_cost['bus'].copy().apply(lambda row: row.split('-')[0])
    fuel_cost = fuel_cost.pivot_table(index='bus', columns='carrier', values='value')

    # adapt the cost of e-kerosene (ptj)
    elec_price = n.buses_t.marginal_price.loc[:,
                 ~n.buses_t.marginal_price.columns.str.contains(
                     FUEL_CARRIER_REGEX)].median()
    if HAVE_TANK:  # TEST
        fuel_cost['ptj'] = fuel_cost['ptj'] + fuel_cost['tank']
        fuel_cost = fuel_cost.drop('tank', axis=1)
        used_elec = n.links_t.p0.loc[:, n.links_t.p0.columns.str.contains('ptj')].sum()

    else:
        used_elec = n.links_t.p0.loc[:, n.links_t.p0.columns.str.contains(FUEL_CARRIER_REGEX)].sum()
    used_elec.index = used_elec.index.str.split('-').str[0]

    fuel_cost['ptj'] += (elec_price * used_elec)

    fuel_nodal_generation = calculate_fuel_supply_per_node(n)
    return fuel_cost, fuel_nodal_generation


def calculate_nodal_fuel_lcof(n):
    """average fuel price (levelized cost of fuel) at each node, €/MWh"""
    f_c, f_g = get_fuel_cost_generation_per_tech_per_node(n)  # €, MWh
    nodal_lcof = f_c.sum(axis=1) / f_g.sum(axis=1)  # €/MWh

    return nodal_lcof


def calculate_lcof_per_tech(n):
    f_c, f_g = get_fuel_cost_generation_per_tech_per_node(n)

    lcof_per_tech = f_c.sum() / f_g.sum()

    return lcof_per_tech


def calculate_capacity_per_node(n):
    """Exiting installed capacity, optimum installed capacity, and expansion per node per technology (generator,
    storage, and transmission)
    Notes:
        the capacity here are all in the unit of MW
    """
    exist_capacity = pd.Series(dtype='float64')
    optimum_capacity = pd.Series(dtype='float64')
    # generators, loads, storage_units, stores etc.
    for c in n.iterate_components(n.controllable_one_port_components ^ {"Load"}):
        c_capacities_exist = c.df.p_nom.groupby([c.df.bus, c.df.carrier]
                                                ).sum()
        c_capacities_opt = c.df.p_nom_opt.groupby([c.df.bus, c.df.carrier]
                                                  ).sum()

        exist_capacity = pd.concat([exist_capacity, c_capacities_exist])
        optimum_capacity = pd.concat([optimum_capacity, c_capacities_opt])

    for c in n.iterate_components(n.controllable_branch_components):  # only Links
        c_capacities_exist = c.df.p_nom.groupby([c.df.bus0 + '_' + c.df.bus1, c.df.carrier]
                                                ).sum()
        c_capacities_opt = c.df.p_nom_opt.groupby([c.df.bus0 + '_' + c.df.bus1, c.df.carrier]
                                                  ).sum()

        exist_capacity = pd.concat([exist_capacity, c_capacities_exist])
        optimum_capacity = pd.concat([optimum_capacity, c_capacities_opt])

    expansion_capacity = (optimum_capacity - exist_capacity)
    expansion_capacity.name = 'expansion'
    exist_capacity.name = 'installed'
    optimum_capacity.name = 'optimum'

    capacity = pd.concat([exist_capacity, optimum_capacity, expansion_capacity], axis=1)
    # convert the tuple index to columns
    capacity = capacity.set_index(pd.MultiIndex.from_tuples(expansion_capacity.index)
                                  ).reset_index().rename(columns={'level_0': 'bus',
                                                                  'level_1': 'carrier'})
    return capacity  # MW


def calculate_capacity_per_tech(n):
    """Per plant type total of installed, optimum installed, expanded capacity for generator, storage, and transmission
    Args:
    n: pypsa.Network

    Returns
        pd.Series, installed capacity per plant type
    """
    return calculate_capacity_per_node(n).groupby('carrier').sum(numeric_only=True)  # MW


def calculate_storage_capacity_per_node(n):
    return (n.storage_units["p_nom_opt"] * n.storage_units["max_hours"]
            ).groupby([n.storage_units.bus, n.storage_units.carrier]
                      ).sum().reset_index().rename(columns={'level_0': 'bus', 'level_1': 'carrier', 0: 'value'})  # MWh


def calculate_storage_capacity_per_tech(n):
    return calculate_storage_capacity_per_node(n).groupby('carrier').sum(numeric_only=True)  # MWh


def calculate_storage_capacity_expand_per_node(n):
    return ((n.storage_units["p_nom_opt"] - n.storage_units["p_nom"]) * n.storage_units["max_hours"]
            ).groupby([n.storage_units.bus, n.storage_units.carrier]
                      ).sum().reset_index().rename(columns={'level_0': 'bus', 'level_1': 'carrier', 0: 'value'})  # MWh


def calculate_storage_capacity_expand_per_tech(n):
    return calculate_storage_capacity_expand_per_node(n).groupby('carrier').sum(numeric_only=True)  # MWh


def calculate_energy_per_node(n):
    """Calculate total energy of generator, storage, load
    Note: both electricity bus and fuel bus"""
    energy = pd.DataFrame()
    for c in n.iterate_components(n.one_port_components):
        # 'StorageUnit', 'Load', 'Generator', 'Store'
        # assign round(3) to avoid value that is very close to zero since it will be remains after sum
        c_energies = c.pnl.p.multiply(n.snapshot_weightings.generators,
                                      axis=0
                                      ).sum().multiply(c.df.sign
                                                       ).groupby([c.df.bus, c.df.carrier]
                                                                 ).sum().reset_index().rename(
            columns={0: 'value'})
        energy = pd.concat([energy, c_energies])

    if HAVE_FUEL:
        for c in n.iterate_components(n.controllable_branch_components):
            # the e-kerosene production
            c_energies = (-c.pnl.p1.filter(regex=n.FUEL_CARRIER_REGEX).sum().groupby([c.df.bus0]).sum()
                          ).reset_index().rename(columns={'bus0': 'bus',
                                                          0: 'value'})
            c_energies['carrier'] = 'ptj'

            energy = pd.concat([energy, c_energies])

    return energy  # MWh


def calculate_supply_max_energy_per_node(n):
    """Calculate the annual maximal dispatch of each component at the buses aggregated by carrier"""
    # create a supply_max_energy to store the calculated output
    supply_max_energy = pd.DataFrame()

    # determine the load type by the carriers of bus
    bus_carriers = n.buses.carrier.unique()

    for i in bus_carriers:
        bus_map = (n.buses.carrier == i)
        bus_map.at[""] = False

        # generators, loads, storage_units, stores etc.
        for c in n.iterate_components(n.one_port_components):
            items = c.df.index[c.df.bus.map(bus_map)]
            if len(items) == 0:
                continue
            # note: for Load (negative value), the max() is also find the largest negative
            c_energies = c.pnl.p[items].max().multiply(c.df.loc[items, 'sign'],
                                                       axis=0
                                                       ).groupby([c.df.loc[items, 'bus'],
                                                                  c.df.loc[items, 'carrier']]).sum()
            c_energies = pd.concat([c_energies], keys=[c.list_name])
            c_energies = pd.concat([c_energies], keys=[i])
            c_energies = c_energies.reset_index().rename(columns={'level_0': 'load_type',
                                                                  'level_1': 'technology',
                                                                  0: 'value'})
            # update the output
            supply_max_energy = pd.concat([supply_max_energy, c_energies])

        # links, lines
        for c in n.iterate_components(n.branch_components):
            for i_bus in [col[3:] for col in c.df.columns if col[:3] == "bus"]:

                items = c.df.index[c.df["bus" + i_bus].map(bus_map, na_action=None)]

                if len(items) == 0:
                    continue

                # lots of sign compensation for direction and to do maximums
                c_energies = (-1) ** (1 - int(i_bus)) * ((-1) ** int(i_bus) * c.pnl["p" + i_bus][items]).max().groupby(
                    [c.df.loc[items, 'bus0'] + '_' + c.df.loc[items, 'bus1'],
                     c.df.loc[items, 'carrier']
                     ]).sum()

                c_energies = pd.concat([c_energies], keys=[c.list_name])
                c_energies = pd.concat([c_energies], keys=[i])

                c_energies = c_energies.reset_index().rename(columns={'level_0': 'load_type',
                                                                      'level_1': 'technology',
                                                                      'level_2': 'bus',  # this could be links
                                                                      0: 'value'})

                # assign the bus of the links or lines
                c_energies.carrier = c_energies.carrier + i_bus
                supply_max_energy = pd.concat([supply_max_energy, c_energies])

    return supply_max_energy


def calculate_supply_energy_per_node(n):
    """Calculate the annual dispatch of each component at the buses where the loads are attached"""
    # create a supply_energy to store the calculated output
    supply_energy = pd.DataFrame()

    # determine the load type by the carriers of bus
    bus_carriers = n.buses.carrier.unique()

    for i in bus_carriers:
        bus_map = (n.buses.carrier == i)
        bus_map.at[""] = False

        # generators, loads, storage_units, stores etc.
        for c in n.iterate_components(n.one_port_components):  # c is the ts of each component instance

            items = c.df.index[c.df.bus.map(bus_map)]
            if len(items) == 0 or c.pnl.p.empty:
                continue

            # annual sum of the energy classified by energy carrier
            c_energies = c.pnl.p[items].multiply(n.snapshot_weightings.generators,
                                                 axis=0
                                                 ).sum().multiply(c.df.loc[items, 'sign']
                                                                  ).groupby([c.df.loc[items, 'bus'],
                                                                             c.df.loc[items, 'carrier']]
                                                                            ).sum()
            # add more properties of demand, dispatched component, carrier to the multiple index of s
            c_energies = pd.concat([c_energies], keys=[c.list_name])  # c.list_name is the component name
            c_energies = pd.concat([c_energies], keys=[i])  # 'i' denotes the load type
            c_energies = c_energies.reset_index().rename(columns={'level_0': 'load_type',
                                                                  'level_1': 'technology',
                                                                  0: 'value'})
            # update the output
            supply_energy = pd.concat([supply_energy, c_energies])

        # links, lines
        for c in n.iterate_components(n.branch_components):
            for i_bus in [col[3:] for col in c.df.columns if col[:3] == "bus"]:
                items = c.df.index[c.df["bus" + str(i_bus)].map(bus_map, na_action=None)]
                if len(items) == 0 or c.pnl['p' + i_bus].empty:
                    continue

                c_energies = (-1) * c.pnl["p" + i_bus][items].multiply(n.snapshot_weightings.generators,
                                                                       axis=0).sum().groupby(
                    [c.df.loc[items, 'bus0'] + '_' + c.df.loc[items, 'bus1'],
                     c.df.loc[items, 'carrier']
                     ]).sum()
                c_energies = pd.concat([c_energies], keys=[c.list_name])
                c_energies = pd.concat([c_energies], keys=[i])

                c_energies = c_energies.reset_index().rename(columns={'level_0': 'load_type',
                                                                      'level_1': 'technology',
                                                                      'level_2': 'bus',  # this could be links
                                                                      0: 'value'})
                # assign the bus of the links or lines
                c_energies.carrier = c_energies.carrier + i_bus
                supply_energy = pd.concat([supply_energy, c_energies])

    return supply_energy


def calculate_prices_per_node(n):
    """Local average marginal price over time per state"""
    # The buses wo carries is default filled with electricity
    bus_type = pd.Series(n.buses.index.str[3:], n.buses.index).replace("", "load")

    prices = n.buses_t.marginal_price.mean().groupby([bus_type, bus_type.index]).mean().unstack().T
    prices.index = prices.index.str.split('-').str[0]
    prices = prices.groupby(prices.index).sum()
    return prices  # unit of €/MWh


def calculate_energy_per_tech(n):
    """Calculate total energy of generation, storage, load, import_export"""
    return calculate_energy_per_node(n).pivot_table(index='bus',
                                                    columns='carrier',
                                                    values='value'
                                                    ).sum()


def calculate_supply_energy_per_tech(n):
    """Calculate the total dispatch of each component at the buses where the loads are attached
    Note: Electricity and Fuel"""
    return calculate_supply_energy_per_node(n).pivot_table(index='bus', columns='carrier', values='value').sum()


def calculate_left_potential_per_tech(n):
    # %% left geographic potential and the optimum installed capacity after optimisation
    df = calculate_left_renewable_availability_per_node(n)
    df = df[~df.carrier.isin(['ac', 'hvdc'])].set_index(['bus', 'carrier']).divide(1e3)
    df1 = df.pivot_table(index='bus', columns='carrier', values='optimum').rename(columns=n.carriers.nice_name).fillna(
        0).sum().rename('optimal_capacity')
    df2 = df.pivot_table(index='bus', columns='carrier', values='left_potential').rename(
        columns=n.carriers.nice_name).fillna(0).sum().rename('left_potential')
    left_and_optimum = pd.concat([df1, df2], axis=1)
    return left_and_optimum


def calculate_line_volume_per_node(n):
    l_v = pd.DataFrame()

    # %% line volume; default transfer model so that the transmission lines are modeled as Link
    line_volume_dc = (n.links.length * n.links.p_nom_opt
                      )[n.links.carrier == "hvdc"].groupby(n.links.bus0 + '_' + n.links.bus1
                                                           ).sum().rename("line_volume_hvdc")  # MWkm

    line_volume_ac = (n.links.length * n.links.p_nom_opt
                      )[n.links.carrier == "ac"].groupby(n.links.bus0 + '_' + n.links.bus1
                                                         ).sum().rename("line_volume_ac")  # MWkm
    l_v = pd.concat([l_v, line_volume_dc, line_volume_ac], axis=1)
    l_v.loc[:, "line_volume_total"] = l_v[['line_volume_hvdc', 'line_volume_ac']].sum(axis=1)
    l_v.loc['Total', :] = l_v.sum()
    return l_v


def calculate_line_volume_expand_per_node(n):
    l_v_expand = pd.DataFrame()

    # %% line volume; default transfer model so that the transmission lines are modeled as Link
    line_volume_dc = (n.links.length * (n.links.p_nom_opt - n.links.p_nom)
                      )[n.links.carrier == "hvdc"].groupby(n.links.bus0 + '_' + n.links.bus1
                                                           ).sum().rename("line_volume_hvdc_expand")  # MWkm

    line_volume_ac = (n.links.length * (n.links.p_nom_opt - n.links.p_nom)
                      )[n.links.carrier == "ac"].groupby(n.links.bus0 + '_' + n.links.bus1
                                                         ).sum().rename("line_volume_ac_expand")  # MWkm
    l_v_expand = pd.concat([l_v_expand, line_volume_dc, line_volume_ac], axis=1)
    l_v_expand.loc[:, "line_volume_total_expand"] = l_v_expand[
        ['line_volume_hvdc_expand', 'line_volume_ac_expand']].sum(
        axis=1)

    l_v_expand.loc['Total', :] = l_v_expand.sum()

    return l_v_expand


def calculate_national(n):
    """national numerical summary"""
    calculate_line_volume_per_node(n)
    # total generation
    if HAVE_TANK:
        exclude = ['load', 'fuel', 'battery', 'import_export', 'ac0', 'ac1', 'hvdc0', 'hvdc1', 'ptj0', 'tank', 'tank0',
                   'tank1']
    else:
        exclude = ['load', 'fuel', 'battery', 'import_export', 'ac0', 'ac1', 'hvdc0', 'hvdc1', 'ptj0']
    gen = calculate_supply_energy_per_tech(n
                                           )[~calculate_supply_energy_per_tech(n
                                                                               ).index.isin(exclude)].sum()  # MWh

    # total load
    elec_load = abs(calculate_energy_per_tech(n).loc['load'])
    if HAVE_FUEL:
        kero_load = abs(calculate_energy_per_tech(n).loc['fuel'])
    else:
        kero_load = 0
    load_sum = elec_load + kero_load  # MWh

    # %% Total system cost
    annual_system_cost = calculate_costs_per_tech(n).groupby('carrier').sum(numeric_only=True).sum().squeeze()

    # averaged system cost = optimised system cost / total generation
    asc = annual_system_cost / gen  # €/MWh

    eff_elec_price = calculate_mean_effective_electricity_price(n)

    # grid expansion
    grid_absolute_exp_total = calculate_line_volume_expand_per_node(n).loc['Total', 'line_volume_total_expand']
    grid_opt_total = calculate_line_volume_per_node(n).loc['Total', 'line_volume_total']
    grid_exp_ratio = grid_absolute_exp_total / (grid_opt_total - grid_absolute_exp_total) * 100

    # create a table and convert to an appropriate unit
    output = pd.Series({'Annual generation [TWh]': gen / 1e6,
                        'Annual demand [TWh]': load_sum / 1e6,
                        'Annual electricity demand': elec_load / 1e6,
                        'Annual kerosene demand': kero_load / 1e6,
                        'Annual system cost[billion €/year]': annual_system_cost / 1e9,  # €/annual->/1e9 billion
                        'Averaged system cost [€/MWh]': asc,
                        'Effective electricity price [€/MWh]': eff_elec_price,
                        'Grid expansion ratio [%]': grid_exp_ratio
                        })

    if HAVE_FUEL:
        # share of e-kerosene
        total_fuel = calculate_fuel_supply_per_node(n).sum()
        e_kerosene_share = total_fuel['ptj'] / total_fuel.sum() * 100
        bio_kerosene_share = total_fuel['biojet'] / total_fuel.sum() * 100
        conventional_kerosene_share = total_fuel['jet'] / total_fuel.sum() * 100

        fuel_res = pd.Series({'E-kerosene_share[%]': e_kerosene_share,
                              'Biokerosene_share[%]': bio_kerosene_share,
                              'Conventional_kerosene_share[%]': conventional_kerosene_share})
        output = pd.concat([output, fuel_res], axis=0)

    return output


# excel summary
def make_summary_to_excel(n):
    excel_fn = f'{app_config.output_folder}/{n.name}/summary_{n.name}.xlsx'
    open(excel_fn, 'a').close()
    with pd.ExcelWriter(excel_fn, engine='openpyxl') as writer:
        # %% export the unit used
        pd.DataFrame.from_dict({'capacity': 'MW',
                                'storage_capacity': 'MWh',
                                'transfer_cap_ac': 'MW',
                                'transfer_cap_hvdc': 'MW',
                                'line_volume_ac': 'MWkm',
                                'line_volume_hvdc': 'MWkm',
                                'co2_shadow': '€/ton',
                                'energy': 'MWh',
                                'transfer_loss': 'MWh',
                                'supply_energy': 'MWh',
                                'supply_max_energy': 'MWh',
                                'capacity_factor': 'None (0~1)',
                                'price': '€/MWh',
                                'cost': '€',
                                'capital costs': '€/MW',
                                'marginal costs': '€/MWh',
                                'share': '%',
                                'fuel_supply': 'ton',
                                'fuel_price': '€/ton',
                                'levelized cost of fuel (lcof)': '€/MWh'
                                }, orient='index').to_excel(excel_writer=writer,
                                                            sheet_name='units')

        # national total summary
        calculate_national(n).to_excel(excel_writer=writer,
                                       sheet_name='national_summary',
                                       float_format=float_format)

        LCOE, flh, lcof, total = lcof_per_technology(n)

        LCOE.to_excel(excel_writer=writer,
                      sheet_name='LCOE_per_technology',
                      float_format=float_format)

        flh.to_excel(excel_writer=writer,
                     sheet_name='Full_load_hour',
                     float_format=float_format)
        lcof.to_excel(excel_writer=writer,
                      sheet_name='LCOF',
                      float_format=float_format)

        total.to_excel(excel_writer=writer,
                       sheet_name='cost_details',
                       float_format=float_format)

        if HAVE_FUEL:
            # additional to the summary
            calculate_fuel_supply_per_node(n).to_excel(excel_writer=writer,
                                                       sheet_name='fuel_supply',
                                                       float_format=float_format)

        calculate_capacity_per_tech(n).to_excel(excel_writer=writer,
                                                sheet_name='capacity_per_tech',
                                                float_format=float_format)

        calculate_energy_per_tech(n).to_excel(excel_writer=writer,
                                              sheet_name='energy_per_tech',
                                              float_format=float_format)

        calculate_costs_per_tech(n).to_excel(index=False,
                                             excel_writer=writer,
                                             sheet_name='cost_per_tech',
                                             float_format=float_format)

        calculate_costs_share_per_tech(n).to_excel(excel_writer=writer,
                                                   sheet_name='cost_share_per_tech',
                                                   float_format=float_format)

        calculate_left_potential_per_tech(n).to_excel(excel_writer=writer,
                                                      sheet_name='left_potential_per_tech',
                                                      float_format=float_format)

        calculate_storage_capacity_per_tech(n).to_excel(excel_writer=writer,
                                                        sheet_name='storage_capacity_per_tech',
                                                        float_format=float_format)

        calculate_storage_capacity_expand_per_tech(n).to_excel(excel_writer=writer,
                                                               sheet_name='storage_expand_per_tech',
                                                               float_format=float_format)

        calculate_line_volume_per_node(n).to_excel(excel_writer=writer,
                                                   sheet_name='line_volume',
                                                   float_format=float_format)

        calculate_line_volume_expand_per_node(n).to_excel(excel_writer=writer,
                                                          sheet_name='line_volume_expand',
                                                          float_format=float_format)

        calculate_curtailment_per_tech(n).to_excel(excel_writer=writer,
                                                   sheet_name='curtailment_per_tech',
                                                   float_format=float_format)

        calculate_generation_matrix_per_tech(n).to_excel(excel_writer=writer,
                                                         sheet_name='generation_matrix_per_tech',
                                                         float_format=float_format)

        calculate_supply_energy_per_tech(n).to_excel(excel_writer=writer,
                                                     sheet_name='supply_per_tech',
                                                     float_format=float_format)

        # ---- details ----

        # system cost
        calculate_costs_per_node(n).sort_values(['bus', 'technology', 'carrier']
                                                ).set_index('bus').to_excel(excel_writer=writer,
                                                                            sheet_name='cost_per_node',
                                                                            float_format=float_format)

        # average price at node
        calculate_prices_per_node(n).to_excel(excel_writer=writer,
                                              sheet_name='avg_local_marginal_per_node',  # €/MWh
                                              float_format=float_format)

        # capacity per technology
        calculate_capacity_per_node(n).to_excel(index=False,
                                                excel_writer=writer,
                                                sheet_name='capacity_per_node',
                                                float_format=float_format)

        calculate_storage_capacity_per_node(n).to_excel(index=False,
                                                        excel_writer=writer,
                                                        sheet_name='storage_capacity_per_node',
                                                        float_format=float_format)

        # energy generation todo: could be duplicated with supply_energy
        calculate_energy_per_node(n).pivot_table(index='bus',
                                                 columns='carrier',
                                                 values='value'
                                                 ).to_excel(excel_writer=writer,
                                                            sheet_name='energy_per_node',
                                                            float_format=float_format)

        # generation matrix
        calculate_generation_matrix_per_node(n).to_excel(excel_writer=writer,
                                                         sheet_name='elec_gen_matrix_per_node',
                                                         float_format=float_format)

        # the left renewables
        calculate_left_renewable_availability_per_node(n).to_excel(index=False,
                                                                   excel_writer=writer,
                                                                   sheet_name='left_re_potentials_per_node',
                                                                   float_format=float_format)

        # energy supply
        calculate_supply_energy_per_node(n).pivot_table(index='bus',
                                                        columns='carrier',
                                                        values='value'
                                                        ).to_excel(excel_writer=writer,
                                                                   sheet_name='supply_per_node',
                                                                   float_format=float_format)
        calculate_supply_max_energy_per_node(n).pivot_table(index='bus',
                                                            columns='carrier',
                                                            values='value'
                                                            ).to_excel(excel_writer=writer,
                                                                       sheet_name='max_supply_per_node',
                                                                       float_format=float_format)

        # todo: energy flow at each node? -> from calculate_supply_energy_per_node(n)


# ==== Plots for one scenario ====
# only fuel
def plot_fuel_supply_per_node(n):
    """
    Absolute supply value and the share (%) of each fuel type
    """
    plt.close('all')

    to_plot = calculate_fuel_supply_per_node(n).rename(columns=n.carriers.nice_name.str.replace('Supply with b', 'B'))  # dev, for the moment)
    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()
    color_list.index = color_list.index.str.replace('Supply with b', 'B')  # dev, for the moment)

    (to_plot / 1e6).plot(ax=ax, kind='bar', stacked=True, color=color_list[to_plot.columns], linewidth=0.5, legend=True)
    ax.set_ylabel('TWh', fontsize=font_size)
    ax.set_xlabel('')

    plot_helper.update_plot_params(ax, update_legend=True)

    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_fuel_supply.png',
                dpi=300, bbox_inches='tight')

    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    to_plot_percentage = to_plot.divide(to_plot.sum(axis=1), axis=0) * 100
    ax = to_plot_percentage.plot(ax=ax, kind='bar', stacked=True, color=color_list[to_plot.columns],
                                 linewidth=0.2)
    ax.set_ylabel('%', fontsize=font_size)
    ax.set_xlabel('')
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, loc=[1.01, 0.5], handlelength=2)
    plot_helper.update_plot_params(ax, update_legend=True)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_fuel_supply_in_100%.png',
                dpi=300, bbox_inches='tight')
    # for p in ax.patches:
    #     ax.annotate(str(int(p.get_height() * 100)) + '%', (p.get_x(), p.get_height()), size=3)


def plot_fuel_lcof(n):
    plt.close('all')
    to_plot = calculate_nodal_fuel_lcof(n).sort_values()  # € /MWh

    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    plt.vlines(x=to_plot.index, ymin=0, ymax=to_plot.values, color='#001233', linewidths=1)
    sns.scatterplot(ax=ax, data=to_plot, color='#001233', marker="o", legend=False)

    ax.set_ylabel('€/MWh')
    ax.set_xlabel('')
    ax.set_ylim(bottom=0)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_lcof.png',
                dpi=300, bbox_inches='tight')


def plot_clustered_stacked_bar(df_list, labels=None, title="Clustered stacked bar plot", H="/", legend_y_offset=0,
                               **kwargs):
    """
    inspiration: https://stackoverflow.com/questions/22787209/how-to-have-clusters-of-stacked-bars-with-python-pandas
    Args:
        title: title of the plot
        df_list: a list of dataframes, with identical columns and index, create a clustered stacked bar plot.
        labels: a list of the names of the dataframe, used for the legend title is a string for the title of the plot
        H: is the hatch used for identification of the different dataframe
        legend_y_offset: the y offset of legend
    """

    n_df = len(df_list)
    n_col = len(df_list[0].columns)
    n_ind = len(df_list[0].index)
    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    # for each data frame
    for df in df_list:
        ax = df.plot(kind="bar",
                     linewidth=0.2,
                     stacked=True,
                     ax=ax,
                     legend=False,
                     grid=False,
                     # edgecolor='0.5',
                     **kwargs)  # make bar plots

    # get the handles and labels to modify
    h, l = ax.get_legend_handles_labels()
    for i in range(0, n_df * n_col, n_col):  # len(h) = n_col * n_df
        for j, pa in enumerate(h[i:i + n_col]):
            for rect in pa.patches:  # for each index
                rect.set_x(rect.get_x() + 1 / float(n_df + 1) * i / float(n_col))
                rect.set_hatch(H * int(i / n_col))  # edited part
                rect.set_width(1 / float(n_df + 1))
    # make sure the plot start from y-axis

    ax.set_xlim(left=min([item[0].xy[0] for item in h]))
    ax.set_xticks((np.arange(0, 2 * n_ind, 2) + 1 / float(n_df + 1)) / 2.)
    ax.set_xticklabels(df.index, rotation=0)
    ax.set_title(title)

    # avoid duplicated legends
    from collections import OrderedDict
    d = OrderedDict((x, l.index(x)) for x in l)
    l_new = d.keys()
    h_new = []
    for i in d.values():
        h_new.append(list(h)[i])

    l1 = ax.legend(h_new, l_new, bbox_to_anchor=(1.01, 0.8), loc='center left',  # h[:n_col], l[:n_col]
                   title='Technology',
                   ncol=1,
                   bbox_transform=ax.transAxes,
                   frameon=False)
    # align the legend title to the left
    l1._legend_box.align = 'left'
    ax.add_artist(l1)

    # Add invisible data to add another legend
    n = []
    for i in range(n_df):
        n.append(ax.bar(0, 0, color="white", hatch=H * i))
    if labels is not None:
        l2 = ax.legend(n, labels, bbox_to_anchor=(1.01, 0.3), loc='center left',
                       title='Scenario',
                       ncol=1,
                       bbox_transform=ax.transAxes,
                       frameon=False)
        # align the legend title to the left
        l2._legend_box.align = 'left'
        ax.add_artist(l2)
    ax.set_xlabel("")
    return fig, ax


def plot_treemap_generation(n):
    df = calculate_generation_matrix_per_tech(n)

    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    g = squarify.plot(sizes=list(df), color=n.carriers.color[df.index],
                      label=[f'{i}\n({df[i]:.2f} %)' for i in df.index], ax=ax)
    plt.title(f'Energy matrix of generation for {n.name}')
    plt.axis('off')
    g.get_figure()
    g.get_figure().savefig(f'{app_config.output_folder}/{n.name}/{n.name}_energy_matrix.png')


def plot_stacked_installed_capacity(n):
    # prepare data
    df = calculate_capacity_per_node(n)
    # exclude the electric transmission line
    df = df[~df.carrier.isin(['ac', 'hvdc'])]
    if HAVE_FUEL:
        # note: the ptj is included if fuel balance exist
        df['bus'] = df['bus'].str.split('-').str[0].str.split('_').str[0]  # hard coded based on the bus name

    # plotting
    df = df.set_index(['bus', 'carrier']).divide(1e3).reset_index().replace(n.carriers.nice_name)
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()
    df1 = df.pivot_table(index='bus', columns='carrier', values='installed')
    df2 = df.pivot_table(index='bus', columns='carrier', values='optimum')
    fig, ax = plot_clustered_stacked_bar([df1, df2],
                                         ['installed', 'optimum'],
                                         title="Capacity",
                                         color=color_list[df1.columns])
    ax.set_ylabel('GW')
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_installed_capacity.png', dpi=300, bbox_inches='tight')

    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    df3 = df.pivot_table(index='bus', columns='carrier', values='expansion')
    df3.plot(ax=ax, kind='bar', stacked='True', color=color_list[df3.columns], linewidth=0.2)
    ax.set_ylabel('GW')
    plt.close('all')


def plot_stacked_energy_generation(n):
    df = calculate_energy_per_node(n)
    if HAVE_FUEL:
        df['bus'] = df['bus'].str.replace('-fuel', '')
        # exclude the demand of kerosene
        df = df[~df.carrier.isin(['fuel'])]
        if HAVE_TANK:
            # exclude the supply of e-kerosene and tank storage
            df = df[df.bus.str.len() <= 2]  # only name is the abbreviation of federal state
        # df = df[~df['bus'].str.contains(FUEL_CARRIER_REGEX, regex=True)]
    df = df[~df.carrier.isin(['load', 'import_export', 'battery']
                             )].pivot_table(index='bus',
                                            columns='carrier',
                                            values='value').rename(columns=n.carriers.nice_name).divide(1e6)
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()
    fig, ax = plot_clustered_stacked_bar([df],
                                         title="Energy Generation, TWh",
                                         color=color_list[df.columns])
    ax.set_ylabel('TWh')
    ax.set_ylim(0)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_energy_generation.png', dpi=300,
                bbox_inches='tight')
    plt.close('all')


def plot_annual_system_cost(n):
    # billion €/yr
    df = calculate_costs_per_tech(n).pivot_table(index='cost_type', columns='carrier',
                                                 values='value').rename(columns=n.carriers.nice_name
                                                                        ).sum().to_frame().T.divide(1e9)
    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()
    df.plot(ax=ax, kind="bar", stacked=True, color=color_list[df.columns],
            title="Annual system cost")

    ax.set_ylabel("billion €/year")
    ax.set_xlabel("")
    ax.set_xticklabels("")

    handles, labels = ax.get_legend_handles_labels()
    # labels = list(n.carriers.nice_name[labels])  # could be out of figure box range
    handles.reverse()
    labels.reverse()
    ax.legend(handles, labels, loc=[1.01, 0.5], frameon=False, handlelength=2)
    plot_helper.update_plot_params(ax, update_legend=True)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_annual_system_cost.png',
                dpi=300, bbox_inches='tight')
    plt.close('all')


def plot_average_system_cost(n):
    """for project, total cost/generation"""

    total_cost = calculate_costs_per_tech(n).replace(n.carriers.nice_name
                                                     ).pivot_table(index='cost_type', columns='carrier',
                                                                   values='value'
                                                                   ).rename(columns=n.carriers.nice_name
                                                                            ).sum().to_frame().T  # €
    gen = calculate_supply_energy_per_tech(n
                                           )[~calculate_supply_energy_per_tech(n
                                                                               ).index.isin(
        ['load', 'fuel', 'battery',
         'import_export', 'ac0',
         'ac1', 'hvdc0', 'hvdc1',
         'ptj0'])].sum()  # MWh

    average_cost = total_cost / gen

    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()
    average_cost.plot(ax=ax, kind="bar", stacked=True, color=color_list[average_cost.columns],
                      title="Averaged system cost")

    ax.set_ylabel("€/MWh")
    ax.set_xlabel("")
    ax.set_xticklabels("")
    # ax.grid(axis="y")

    handles, labels = ax.get_legend_handles_labels()
    # labels = list(n.carriers.nice_name[labels])  # could be out of figure box range
    handles.reverse()
    labels.reverse()
    ax.legend(handles, labels, loc=[1.01, 0.5], frameon=False, handlelength=2)
    plot_helper.update_plot_params(ax, update_legend=True)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_averaged_system_cost.png',
                dpi=300, bbox_inches='tight')
    plt.close('all')


def plot_stacked_left_re_potentials(n):
    """Plot the per state remained renewable potentials for onshore, offshore, solar"""
    df = calculate_left_renewable_availability_per_node(n)
    df = df[~df.carrier.isin(['ac', 'hvdc'])].set_index(['bus', 'carrier']).divide(1e3)
    df1 = df.pivot_table(index='bus', columns='carrier', values='optimum').rename(columns=n.carriers.nice_name)
    df2 = df.pivot_table(index='bus', columns='carrier', values='left_potential').rename(columns=n.carriers.nice_name)
    color = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df2.columns]
    fig, ax = plot_clustered_stacked_bar([df1, df2],
                                         ['optimum', 'left potentials'],
                                         title="",
                                         color=color)
    ax.set_ylabel("Optimised installed capacity and left potentials [GW]")
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_left_re_potentials.png', dpi=300, bbox_inches='tight')
    plt.close('all')


def plot_local_marginal(n):
    """for electricity node"""
    df = calculate_prices_per_node(n)

    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    df.plot(ax=ax, kind='bar', title="Local marginal price [€/MWh]", legend=False)

    ax.set_xlabel("")

    plot_helper.update_plot_params(ax, update_legend=True)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_local_marginal_cost.png',
                bbox_inches='tight')
    plt.close('all')


def plot_network(n, line_volume=True):
    """Load of fuel and electricity + grid
    Note:
        the plot with fuel and without fuel is NOT comparable with each other by the size of the circle because https://stackoverflow.com/questions/14827650/pyplot-scatter-plot-marker-size
    """
    # set style of plotting
    plot_helper = PlotHelper(figure_size=(4, 4))
    fig, ax = plot_helper.plot_setting()

    # plot the map of state with SIN electric region
    node = gpd.read_file(f'{app_config.input_folder}/node_epsg4087.shp')

    mapper = SINRegionMapping()
    region = mapper.map_sin_state_region_in_series()
    base_map = pd.concat([node.set_index('name'), region], axis=1)
    base_map.plot(ax=ax, column='region', cmap='Blues', alpha=0.5, edgecolor='grey', linewidth=0.2)
    for idx, row in base_map.iterrows():
        plt.annotate(text=idx, xy=(row['x'], row['y']),
                     xytext=(5, -3),
                     textcoords='offset points',
                     xycoords='data',
                     horizontalalignment='left',
                     # arrowprops={'width': '->'},
                     # annotation_clipbool=False,
                     fontsize=4,
                     zorder=30
                     )
    # base_map.apply(lambda row: ax.annotate(text=row.index, xy=[row['x'], row['y']], ha='center'), axis=0)
    # base_map.apply(lambda x: ax.annotate(text=x.index, xy=(x.x, x.y), ha='center'), axis=1)
    if line_volume:
        # set style of plotting
        line_size_factor = 5e6
        #  plot the transmission line with optimum line volume
        line = n.links[['bus0', 'bus1', 'carrier', 'p_nom_opt', 'length']].copy()
        if HAVE_FUEL:
            line = line[~line.carrier.str.contains(FUEL_CARRIER_REGEX, regex=True)]
            if HAVE_TANK:
                line = line[~line.carrier.str.contains('tank', regex=True)]
        line['line_volume'] = line['p_nom_opt'] * line['length']
        geometry = line[['bus0', 'bus1']].apply(lambda row: base_map.centroid.loc[row].unary_union.convex_hull, axis=1)
        line = gpd.GeoDataFrame(line, geometry=geometry)
        line.plot(ax=ax, color=line['carrier'].replace(n.carriers.color),  # column='carrier',
                  linewidth=line['line_volume'] / line_size_factor)
    else:
        # set style of plotting
        line_size_factor = 1e6
        # plot the transmission line with optimum transmission capacity
        line = n.links[['bus0', 'bus1', 'carrier', 'p_nom_opt']]
        if HAVE_FUEL:
            line = line[~line.carrier.str.contains(FUEL_CARRIER_REGEX, regex=True)]
            if HAVE_TANK:
                line = line[~line.carrier.str.contains('tank', regex=True)]
        geometry = line[['bus0', 'bus1']].apply(lambda row: base_map.centroid.loc[row].unary_union.convex_hull, axis=1)
        line = gpd.GeoDataFrame(line, geometry=geometry)
        line.plot(ax=ax, color=line['carrier'].replace(n.carriers.color),  # column='carrier',
                  linewidth=line['p_nom_opt'] / line_size_factor)

    ax.set_aspect('equal')
    ax.axis('off')

    if HAVE_FUEL:
        bus_size_factor = 0.01
        # if demand for fuel exist, pie plot
        # the pie plot
        load = n.loads_t.p_set.filter(regex='load|fuel').sum().rename('value').to_frame()
        load['bus'] = load.index.str.split('-', expand=True).get_level_values(0)
        load['carrier'] = load.index.str.split('-', expand=True).get_level_values(1)
        load = load.pivot_table(index='bus', columns='carrier', values='value')

        load_attr = pd.concat([base_map.centroid, load], axis=1).rename(columns={0: 'geometry'})
        load_attr['total'] = load_attr["load"] + load_attr['fuel']
        color_list = n.carriers.loc[['fuel', 'load'], ['color', 'nice_name']]

        # issue: the unmatched diameter and the radius
        patches = []
        for row in load_attr.to_dict("records"):
            x_loc = row["geometry"].x
            y_loc = row["geometry"].y
            radius = (row['total'] / bus_size_factor) ** 0.5
            ratios = [row["fuel"] / row['total'], row["load"] / row['total']]
            start = 0.25
            for i, ratio in enumerate(ratios):
                patches.append(Wedge(center=(x_loc, y_loc),
                                     r=radius,
                                     theta1=360 * start,
                                     theta2=360 * (start + ratio),
                                     facecolor=color_list.iloc[i]['color'],
                                     linewidth=0.2,
                                     )
                               )
                start += ratio
            bus_collection = PatchCollection(patches, match_original=True, zorder=20)
            ax.add_collection(bus_collection)
    else:
        bus_size_factor = 3e6
        # if only electricity demand exist, only a circle
        load = n.loads_t.p_set.filter(like='load').sum()
        load.index = load.index.str.split('-').str[0]
        load.name = 'load'
        load_attr = pd.concat([base_map.centroid, load], axis=1).rename(columns={0: 'geometry'}).set_geometry(
            'geometry')
        load_attr.plot(ax=ax, markersize=(load_attr['load'] / bus_size_factor),
                       color=n.carriers.color['load'], edgecolor='black', linewidth=0.2, zorder=20)

    # %% legend
    # legend of load
    if HAVE_FUEL:
        handles = make_legend_circles_for([20e6, 10e6], scale=bus_size_factor, facecolor="grey")
        labels = ["{} TWh         ".format(s) for s in (20, 10)]
    else:
        handles = [plt.Line2D([0], [0], color='w', marker='o', markersize=(size / bus_size_factor),
                              markeredgewidth=0.2, linewidth=0) for size in [20e6, 10e6]]

        labels = ["{} TWh         ".format(s) for s in (20, 10)]
    l1 = ax.legend(handles, labels,
                   fontsize=4, title_fontsize=4.5,
                   loc="lower left",
                   frameon=False,
                   bbox_to_anchor=(0.08, 0.45),
                   labelspacing=0.8,
                   title='Demand                     ',  # the whitespace here is to put legend title at left
                   handler_map=make_handler_map_to_scale_circles_as_in(ax),
                   columnspacing=0.5)
    ax.add_artist(l1)

    # legend of line width
    handles = []
    labels = []
    for s in (10e6, 5e6):
        if line_volume:
            handles.append(plt.Line2D([0], [0],
                                      color='gray',
                                      linewidth=s / line_size_factor))
            # the whitespace here is to put legend title at left
            labels.append(f"{int(s / 1e3)} GWkm                           ")
        else:
            handles.append(plt.Line2D([0], [0],
                                      color='gray',
                                      linewidth=s / line_size_factor))
            # the whitespace here is to put legend title at left
            labels.append(f"{int(s / 1e3)} GW                           ")
    l2 = ax.legend(handles, labels,
                   fontsize=4, title_fontsize=4.5,
                   loc="lower left",
                   frameon=False,
                   bbox_to_anchor=(0.08, 0.25),
                   labelspacing=0.8,
                   title='Transmission capacity                     ',
                   columnspacing=0.5)
    ax.add_artist(l2)

    # legend of technology
    if HAVE_FUEL:
        techs = np.concatenate((line['carrier'].unique(), ['load', 'fuel']))
        loc = (0.08, 0.05)
    else:
        techs = np.concatenate((line['carrier'].unique(), ['load']))
        loc = (0.08, 0.1)
    handles = []
    labels = []
    for t in techs:
        handles.append(plt.Line2D([0], [0], color=n.carriers.color[t],
                                  marker='o', markersize=3, markeredgewidth=0, linewidth=0))
        labels.append(n.carriers.nice_name.get(t))
    l3 = ax.legend(handles, labels,
                   fontsize=4, title_fontsize=4.5,
                   loc="lower left",
                   frameon=False,
                   bbox_to_anchor=loc,
                   handletextpad=0., columnspacing=0.5)
    ax.add_artist(l3)

    year = n.snapshots.year[0]
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_base_{year}_network.png',
                dpi=300, bbox_inches='tight')
    plt.close('all')


def plot_fuel_supply_by_type_ts(n):
    if HAVE_TANK:  # TEST
        g = pd.concat(
            [n.generators_t.p.filter(regex=FUEL_CARRIER_REGEX), n.links_t.p1.filter(regex='tank') * (-1)],
            axis=1)
        gg = g.T.set_index(pd.MultiIndex.from_tuples([tuple(item[0: 2]) for item in g.T.index.str.split('-')],
                                                     names=['bus', 'carrier'])).rename(index={'tank': 'ptj'})
    else:
        g = pd.concat(
            [n.generators_t.p.filter(regex=FUEL_CARRIER_REGEX), n.links_t.p1.filter(regex=FUEL_CARRIER_REGEX) * (-1)],
            axis=1)
        gg = g.T.set_index(
            pd.MultiIndex.from_tuples([tuple(item) for item in g.T.index.str.split('-')], names=['bus', 'carrier']))
    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    gg.groupby(gg.index.get_level_values(1)).sum().T.plot(kind='line', ax=ax, linewidth=1, ylabel='MWh', xlabel='')
    ax.legend(frameon=False, loc=[1.01, 0.5], handlelength=2)
    ax.set_ylim(bottom=0)

    plot_helper.update_plot_params(ax, update_legend=True)
    fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_kerosene_supply_time_series.png',
                dpi=300, bbox_inches='tight')


def plot_energy_dispatch_ts(n):
    plt.close('all')

    # Brazil-aggregated energy dispatch: generation, storage
    def plot_heatmap_ts(df):
        """Brazil-aggregated"""
        series = df.sum(axis=1).rename('value').to_frame()
        series.loc[:, 'dayofyear'] = series.index.dayofyear
        series.loc[:, 'hourofday'] = series.index.hour

        MIN_VALUE = series.value.min()
        MAX_VALUE = series.value.max()
        plot_helper = PlotHelper(figure_size=(15, 6))
        fig, ax = plot_helper.plot_setting()
        sns.heatmap(ax=ax, data=series.pivot_table(index='hourofday', columns='dayofyear', values='value'),
                    vmin=MIN_VALUE, vmax=MAX_VALUE, xticklabels=30, yticklabels=3, cmap='rocket')

        ax.set_ylabel('Hour of the day')
        ax.set_xlabel('Day of the year')
        return ax, fig

    # battery storage
    PLOT_PARA = ['p_dispatch', 'p_store', 'state_of_charge']
    if HAVE_TANK:
        PLOT_STORAGE_TECH = ['battery', 'hydro', 'tank']
    else:
        PLOT_STORAGE_TECH = ['battery', 'hydro']

    for para in PLOT_PARA:
        for tech in PLOT_STORAGE_TECH:
            data = n.storage_units_t[para].filter(like=tech)

            _, fig = plot_heatmap_ts(data)
            fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_{tech}_{para}_ts.png',
                        dpi=300, bbox_inches='tight')

    # e-kerosene generation
    if HAVE_FUEL:
        if HAVE_TANK:
            data = - n.links_t.p1.filter(like='tank')
        else:
            data = - n.links_t.p1.filter(like='ptj')

        _, fig = plot_heatmap_ts(data)
        fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_e-kerosene_supply_ts.png',
                    dpi=300, bbox_inches='tight')

    # power generation technology
    # note: use '-jet' to avoid the selection of biojet
    if HAVE_FUEL:
        PLOT_TECH = ['on_wind', 'off_wind', 'solar_pv', 'biomass', 'biojet', '-jet']
    else:
        PLOT_TECH = ['on_wind', 'off_wind', 'solar_pv', 'biomass']
    for para in PLOT_TECH:
        data = n.generators_t.p.filter(like=para)
        _, fig = plot_heatmap_ts(data)
        fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_{para}_generation_ts.png',
                    dpi=300, bbox_inches='tight')


def plot_capacity_installation_map(n):
    plt.close('all')
    gen = n.generators.loc[:, ['bus', 'carrier', 'p_nom_opt']].replace(to_replace='-fuel', value='', regex=True
                                                                       ).pivot_table(index='bus', columns='carrier',
                                                                                     values='p_nom_opt')

    if HAVE_FUEL:
        e_kerosene = n.links.query("carrier=='ptj'").loc[:, ['bus1', 'carrier', 'p_nom_opt']]
        if HAVE_TANK:  # TEST
            e_kerosene = e_kerosene.replace(to_replace='-ptj', value='', regex=True)
        else:
            e_kerosene = e_kerosene.replace(to_replace='-fuel', value='', regex=True)

        e_kerosene = e_kerosene.rename(columns={'bus1': 'bus'}).pivot_table(index='bus',
                                                                            columns='carrier', values='p_nom_opt')
    else:
        e_kerosene = pd.DataFrame()

    storage = n.storage_units.pivot_table(index='bus', columns='carrier',
                                          values='p_nom_opt') * n.storage_units.pivot_table(index='bus',
                                                                                            columns='carrier',
                                                                                            values='max_hours')
    if HAVE_TANK:
        storage.index = storage.index.str.replace('-ptj', '')
        storage = storage.groupby(storage.index).sum()

    elec_demand = n.loads_t.p_set.filter(like='load').sum().rename('load')
    elec_demand.index = elec_demand.index.str.replace('-load', '')
    data = pd.concat([gen, storage, e_kerosene, elec_demand], axis=1)

    if HAVE_FUEL:
        kerosene_demand = n.loads_t.p_set.filter(like='fuel').sum().rename('fuel')
        kerosene_demand.index = kerosene_demand.index.str.replace('-fuel', '')
        data = pd.concat([data, kerosene_demand], axis=1)

    node = gpd.read_file(f'{app_config.input_folder}/node_epsg4087.shp').set_index('name')
    to_plot = pd.concat([node, data], axis=1)

    to_plot.drop(['x', 'y'], axis=1).round(decimals=3).to_file(
        f'{app_config.output_folder}/{n.name}/{n.name}_capacity_MW_or_load_storage_MWh.shp')

    tech = data.columns
    for t in tech:
        c_n = n.carriers.loc[t, ['color', 'nice_name']]
        if t in ['load']:
            c_n['nice_name'] = 'Electricity demand'  # temp solution as name in yaml file should be adapted
        if t in ['fuel']:
            c_n['nice_name'] = 'Kerosene demand'
        plot_helper = PlotHelper(figure_size=(5, 5))
        fig, ax = plot_helper.plot_setting()

        vmin = to_plot[t].min()
        vmax = to_plot[t].max()
        vmean = to_plot[t].mean()

        to_plot.plot(ax=ax, kind='geo', column=t, cmap=sns.light_palette(f"{c_n['color']}", as_cmap=True),
                     edgecolor='grey', linewidth=0.2, legend=True,
                     legend_kwds={'shrink': 0.4, 'ticks': [vmin, vmean, vmax],
                                  'anchor': (-1.5, 0.5), 'drawedges': False})
        ax.set_title(label=c_n.nice_name, fontdict={'fontsize': 8})
        colourbar = ax.get_figure().get_axes()[1]
        if t in ['battery', 'hydro', 'load', 'fuel']:
            legend_title = 'MWh'
        else:
            legend_title = 'MW'
        colourbar.set_title(legend_title, fontdict={'fontsize': 5})
        colourbar.set_yticklabels(['{0:,.0f}'.format(i) for i in colourbar.get_yticks()], fontdict={'fontsize': 5})

        for idx, row in node.iterrows():
            plt.annotate(text=idx, xy=(row['x'], row['y']),
                         xytext=(0, -3),
                         textcoords='offset points',
                         xycoords='data',
                         horizontalalignment='left',
                         # arrowprops={'width': '->'},
                         # annotation_clipbool=False,
                         fontsize=4,
                         zorder=50
                         )

        ax.set_aspect('equal')
        ax.axis('off')
        fig.savefig(f'{app_config.output_folder}/{n.name}/{n.name}_installed_capacity_{t}.png',
                    dpi=300, bbox_inches='tight')


# %% plot summary for several scenarios
def plot_summary(n):
    plot_stacked_installed_capacity(n)
    plot_stacked_energy_generation(n)
    plot_treemap_generation(n)
    plot_annual_system_cost(n)
    plot_average_system_cost(n)
    plot_stacked_left_re_potentials(n)
    plot_network(n)

    if HAVE_FUEL:
        plot_fuel_supply_per_node(n)
        plot_fuel_lcof(n)
        plot_fuel_supply_by_type_ts(n)

    compare_plot_average_system_cost_at_node([n])
    plot_energy_dispatch_ts(n)
    plot_capacity_installation_map(n)


def find_largest_size_df_in_nest_df_list(data_list):
    """Find the dataframe of the largest size within the list of 1-array dataframe (index is technology)"""
    tem, m_df = 0, 0
    for a in data_list:
        m_size = a.size
        if m_size > tem:
            tem = m_size
            m_df = a
    return m_df


# def compare_plot_annual_cost(n_list, compare_item=None):
#     data_list, name_list = [], []
#     for n in n_list:
#         df = calculate_costs_per_tech(n).replace(n.carriers.nice_name
#                                                  ).pivot_table(index='cost_type', columns='carrier', values='value'
#                                                                ).sum().to_frame().T.divide(1e9)  # billion €/year
#         data_list.append(df)
#         name_list.append(n.name)
#
#     m_df = find_largest_size_df_in_nest_df_list(data_list)
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[m_df.columns]
#     if compare_item == 'line_volume':
#         fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                              labels=name_list,
#                                              title='Annual system cost with different line expansion',
#                                              color=color_list)
#         ax.set_xlabel("")
#         ax.set_xticklabels("")
#
#     else:
#         to_plot = pd.concat(data_list, keys=name_list, axis=0).fillna(0)
#         to_plot.index = to_plot.index.get_level_values(0)
#         plot_helper = PlotHelper(figure_size=(10, 8))
#         fig, ax = plot_helper.plot_setting()
#         to_plot.plot(ax=ax, kind='bar', stacked=True, title=f'Annual system cost', color=color_list, linewidth=0.2,
#                      rot=0)
#         ax.legend(frameon=False, loc=[1.01, 0.5], handlelength=2)
#
#     ax.set_ylabel("billion €/year")
#
#     # a folder name
#     if compare_item == 'line_volume':
#         # open the nested list, then drop the duplicated but keep the order in the list
#         new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     else:
#         new_name = 'with_wo_fuel' + '_' + '_'.join(
#             list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_annual_system_cost.png',
#                 dpi=300, bbox_inches='tight')
#
#     plt.close('all')


# def compare_plot_average_system_cost(n_list, compare_item=None):
#     """for project, total cost/generation"""
#     data_list, name_list = [], []
#     for n in n_list:
#         total_cost = calculate_costs_per_tech(n).replace(n.carriers.nice_name
#                                                          ).pivot_table(index='cost_type', columns='carrier',
#                                                                        values='value'
#                                                                        ).sum().to_frame().T  # billion €
#         gen = calculate_supply_energy_per_tech(n
#                                                )[~calculate_supply_energy_per_tech(n
#                                                                                    ).index.isin(
#             ['load', 'fuel', 'battery',
#              'import_export', 'ac0',
#              'ac1', 'hvdc0', 'hvdc1',
#              'ptj0'])].sum()  # MWh
#
#         average_cost = total_cost / gen
#
#         data_list.append(average_cost)
#         name_list.append(n.name)
#
#     m_df = find_largest_size_df_in_nest_df_list(data_list)
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[m_df.columns]
#     if compare_item == 'line_volume':
#         fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                              labels=name_list,
#                                              title='Average system cost with different line expansion',
#                                              color=color_list)
#         ax.set_xlabel("")
#         ax.set_xticklabels("")
#
#     else:
#         to_plot = pd.concat(data_list, keys=name_list, axis=0).fillna(0)
#         to_plot.index = to_plot.index.get_level_values(0)
#         plot_helper = PlotHelper(figure_size=(10, 8))
#         fig, ax = plot_helper.plot_setting()
#         to_plot.plot(ax=ax, kind='bar', stacked=True, title=f'Average system cost', color=color_list, linewidth=0.2,
#                      rot=0)
#         ax.legend(frameon=False, loc=[1.01, 0.5], handlelength=2)
#
#     ax.set_ylabel("€/MWh")
#
#     # a folder name
#     if compare_item == 'line_volume':
#         # open the nested list, then drop the duplicated but keep the order in the list
#         new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     else:
#         new_name = 'with_wo_fuel' + '_' + '_'.join(
#             list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_average_system_cost.png',
#                 dpi=300, bbox_inches='tight')
#
#     plt.close('all')
#
#
def compare_plot_average_system_cost_at_node(n_list, compare_item=None):
    """for project, total cost/generation"""
    data_list, name_list = [], []
    for n in n_list:
        df = calculate_costs_per_node(n).copy()
        if HAVE_FUEL:
            df['bus'] = df['bus'].apply(lambda row: row.split('-')[0])
        df = df.groupby(['carrier', 'bus']).sum(numeric_only=True)  # €
        total_cost = df.pivot_table(index='bus', columns='carrier', values='value').fillna(0).rename(
            columns=n.carriers.nice_name)

        gen = calculate_supply_energy_per_tech(n
                                               )[~calculate_supply_energy_per_tech(n
                                                                                   ).index.isin(
            ['load', 'fuel', 'battery',
             'import_export', 'ac0',
             'ac1', 'hvdc0', 'hvdc1',
             'ptj0'])].sum()  # MWh

        average_cost = total_cost.div(gen, axis=0)
        data_list.append(average_cost)
        name_list.append(n.name)

    m_df = find_largest_size_df_in_nest_df_list(data_list)
    color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[m_df.columns]

    fig, ax = plot_clustered_stacked_bar(df_list=data_list,
                                         labels=name_list,
                                         title='Average total system costs per unit of generated energy',
                                         color=color_list)
    ax.set_ylabel("€/MWh")
    ax.yaxis.tick_left()

    # offset the x ticks to the right
    plot_helper = PlotHelper()
    plot_helper.offset_xlabel_position(figure=fig, axes=ax, rotation=0)
    plt.tight_layout()

    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.major.formatter._useMathText = True
    ax.yaxis.set_minor_locator(AutoMinorLocator(5))
    ax.set_ylim(top=12)

    # a folder name
    if compare_item == 'line_volume':
        # open the nested list, then drop the duplicated but keep the order in the list
        new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
        new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
    else:
        if len(name_list) == 1:
            new_folder, new_name = f'{app_config.output_folder}{name_list[0]}', name_list[0]
        else:
            new_name = 'with_wo_fuel' + '_' + '_'.join(
                list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))

            new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'

    create_folder(new_folder)
    fig.savefig(f'{new_folder}/{new_name}_compare_plot_average_system_cost_at_node.png',
                dpi=300, bbox_inches='tight')

    plt.close('all')


# def compare_plot_annual_cost_area(n_list, compare_item=None):
#     """Annualized system cost / generation -> only for line_volume variation
#     Args:
#         n_list: list of PyPSA network representing different scenarios
#     """
#     data_list, name_list, axis_list = [], [], []
#
#     for n in n_list:
#         df = calculate_costs_per_tech(n).pivot_table(index='cost_type', columns='carrier',
#                                                      values='value'
#                                                      ).sum().to_frame().T.divide(1e9)  # billion €/year
#         # sort the technology (rows) so that the small value of 'ac' is not in the bottom
#         df = df.reindex(df.columns.sort_values(ascending=False), axis=1).rename(columns=n.carriers.nice_name)
#         data_list.append(df)
#         name_list.append(n.name)
#         axis_list.append(int(np.divide(n.line_volume_limit, 1e6)))  # convert MWkm -> GWkm
#
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df.columns]
#
#     data = pd.concat(data_list, axis=0).fillna(0).T
#     data.columns = axis_list
#     # data.columns = [float(item) for item in sum([string.split('_') for string in name_list], []) if
#     #                 sum([string.split('_') for string in name_list], []).count(item) == 1]
#     # drop the inf
#     data = data.loc[:, ~data.columns.isin([float('inf')])]
#
#     plot_helper = PlotHelper(figure_size=(15, 6))
#     fig, ax = plot_helper.plot_setting()
#     data.T.plot(ax=ax, kind='area', stacked=True, xticks=data.columns, color=color_list, rot=45)
#
#     ax.yaxis.set_major_formatter(ScalarFormatter())
#     ax.yaxis.major.formatter._useMathText = True
#     ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#     ax.xaxis.set_minor_locator(AutoMinorLocator(5))
#
#     ax.set_xlabel("Upper limit of total line volume expansion [TWkm]")
#     ax.set_ylabel("Annual system cost [billion R$/year]")
#     ax.yaxis.tick_left()
#     ax.set_xlim(min(axis_list), max(axis_list) + 0.1)
#     ax.set_xticklabels(axis_list)
#     ax.legend(frameon=False, ncol=int(len(data.index) / 2), bbox_to_anchor=(0., -0.3, 1., .102),
#               loc='center', handlelength=2)
#     # a new folder name
#     if compare_item == 'line_volume':
#         # open the nested list, then drop the duplicated but keep the order in the list
#         new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     else:
#         new_name = 'with_wo_fuel' + '_' + '_'.join(
#             list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_annual_system_cost_area.png',
#                 dpi=300, bbox_inches='tight')
#
#
# def compare_plot_energy_mix(n_list):
#     data_list = []
#     name_list = []
#     for n in n_list:
#         df = calculate_generation_matrix_per_tech(n).to_frame().T  # %
#         data_list.append(df)
#         name_list.append(n.name)
#
#     color_list = n.carriers.color[df.columns]
#     fig, ax = plot_clustered_stacked_bar(df_list=data_list, labels=name_list,
#                                          title='Energy matrix with different line expansion [%]',
#                                          color=color_list)
#     ax.set_xlabel("")
#     ax.set_xticklabels("")
#
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#
#     fig.tight_layout()
#     fig.savefig(f'{new_folder}/{new_name}_energy_mix.png',
#                 )
#     plt.close('all')


# def compare_plot_energy_mix_area(n_list):
#     data_list, name_list, axis_list = [], [], []
#     for n in n_list:
#         df = calculate_generation_matrix_per_tech(n).to_frame().T.rename(columns=n.carriers.nice_name)  # %
#         data_list.append(df)
#         name_list.append(n.name)
#         axis_list.append(int(np.divide(n.line_volume_limit, 1e6)))
#
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df.columns]
#
#     data = pd.concat(data_list, axis=0).T
#     data.columns = axis_list
#
#     # drop the inf
#     data = data.loc[:, ~data.columns.isin([float('inf')])]
#
#     plot_helper = PlotHelper(figure_size=(15, 6))
#     fig, ax = plot_helper.plot_setting()
#     data.T.plot(ax=ax, kind='area', stacked=True, xticks=data.columns, color=color_list, rot=45)
#
#     ax.yaxis.set_major_formatter(ScalarFormatter())
#     ax.yaxis.major.formatter._useMathText = True
#     ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#     ax.xaxis.set_minor_locator(AutoMinorLocator(5))
#
#     ax.set_xlabel("Upper limit of total line volume expansion [TWkm]")
#     ax.set_ylabel("Energy matrix [%]")
#     ax.yaxis.tick_left()
#     ax.set_xlim(min(axis_list), max(axis_list) + 0.1)
#     ax.set_ylim(0, 100)
#     ax.set_xticklabels(axis_list)
#
#     ax.legend(frameon=False, ncol=int(len(axis_list) / 2), bbox_to_anchor=(0., -0.3, 1., .102),
#               loc='center', handlelength=2)
#
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#
#
#     fig.savefig(f'{new_folder}/{new_name}_energy_mix_area.png',
#                 dpi=300, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_capacity_national(n_list, compare_item=None):
#     for attr, attr_name in {'optimum': 'Optimum',
#                             'expansion': 'Expanded'}.items():
#         data_list, name_list, axis_list, df_installed_list = [], [], [], []
#         # create the list of optimum capacity from each scenario
#         for n in n_list:
#             df = calculate_capacity_per_tech(n).reset_index().replace(n.carriers.nice_name
#                                                                       ).set_index('carrier').divide(1e3)  # GW
#             df_select = df[attr]
#
#             data_list.append(df_select)
#             name_list.append(n.name)
#             df_installed_list.append(df['installed'])
#             if compare_item == 'line_volume':
#                 axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#             else:
#                 axis_list.append(n.name)
#
#         if attr == 'optimum':
#             # append the installed capacity (p.s. this is the same for each scenario compared) at the front
#             df_installed = find_largest_size_df_in_nest_df_list(df_installed_list)
#             data_list.insert(0, df_installed)
#             name_list.insert(0, 'installed')
#             axis_list.insert(0, 'installed')
#
#         to_plot = pd.concat(data_list, axis=1, keys=axis_list).fillna(0).T
#         plot_helper = PlotHelper(figure_size=(15, 6))
#         fig, ax = plot_helper.plot_setting()
#
#         m_df = find_largest_size_df_in_nest_df_list(data_list)
#         color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[m_df.index]
#         to_plot.plot(ax=ax, kind='bar', stacked=True, title=f'{attr_name} capacity', color=color_list, linewidth=0.2)
#
#         ax.legend(frameon=False, loc=[1.01, 0.5], handlelength=2)
#         ax.yaxis.set_major_formatter(ScalarFormatter())
#         ax.yaxis.major.formatter._useMathText = True
#         ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#
#         ax.set_ylabel("GW")
#         ax.yaxis.tick_left()
#
#         # offset the x ticks to the right
#         PlotHelper().offset_xlabel_position(figure=fig, axes=ax, rotation=45)
#
#         # remove the 'installed' when naming the folder and file
#         if attr == 'optimum':
#             name_list.remove('installed')
#
#         # a new folder name
#         if compare_item == 'line_volume':
#             # open the nested list, then drop the duplicated but keep the order in the list
#             new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#         else:
#             new_name = 'with_wo_fuel' + '_' + '_'.join(
#                 list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#         new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#         create_folder(new_folder)
#         fig.savefig(f'{new_folder}/{new_name}_national_{attr_name}_capacity.png',
#                     dpi=300, bbox_inches='tight')
#
#         plt.close('all')
#
#
# def compare_plot_capacity_per_node(n_list, compare_item=None):
#     for attr, attr_name in {'optimum': 'Optimum',
#                             'expansion': 'Expanded'}.items():
#         data_list, name_list, axis_list, df_installed_list = [], [], [], []
#         # create the list of optimum capacity from each scenario
#         for n in n_list:
#             df = calculate_capacity_per_node(n)
#             df = df[~df.carrier.isin(['ac', 'hvdc'])]
#             if HAVE_FUEL:
#                 # note: the ptj is included if fuel balance exist
#                 df['bus'] = df['bus'].str.split('-').str[0].str.split('_').str[0]  # hard coded based on the bus name
#
#             df = df.set_index(['bus', 'carrier']).divide(1e3).reset_index().replace(n.carriers.nice_name)
#             df_opt = df.pivot_table(index='bus', columns='carrier', values=attr)
#             df_installed = df.pivot_table(index='bus', columns='carrier', values='installed')
#
#             df_installed_list.append(df_installed)
#             data_list.append(df_opt)
#             name_list.append(n.name)
#             if compare_item == 'line_volume':
#                 axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#             else:
#                 axis_list.append(n.name)
#
#         if attr == 'optimum':
#             # append the installed capacity (p.s. this is the same for each scenario compared) at the front
#             df_installed = find_largest_size_df_in_nest_df_list(df_installed_list)
#             data_list.insert(0, df_installed)
#             name_list.insert(0, 'installed')
#             axis_list.insert(0, 'installed')
#
#         m_df = find_largest_size_df_in_nest_df_list(data_list)
#         color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[m_df.columns]
#         fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                              labels=axis_list,
#                                              color=color_list,
#                                              title=f'{attr_name} capacity')
#
#         ax.yaxis.set_major_formatter(ScalarFormatter())
#         ax.yaxis.major.formatter._useMathText = True
#         ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#
#         ax.set_ylabel("GW")
#         ax.yaxis.tick_left()
#
#         # offset the x ticks to the right
#         PlotHelper().offset_xlabel_position(figure=fig, axes=ax, rotation=45)
#         plt.tight_layout()
#
#         # remove the 'installed' when naming the folder and file
#         if attr == 'optimum':
#             name_list.remove('installed')
#
#         # a folder name
#         if compare_item == 'line_volume':
#             # open the nested list, then drop the duplicated but keep the order in the list
#             new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#         else:
#             new_name = 'with_wo_fuel' + '_' + '_'.join(
#                 list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#         new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#         create_folder(new_folder)
#         fig.savefig(f'{new_folder}/{new_name}_{attr_name}_capacity.png',
#                     dpi=300, bbox_inches='tight')
#
#         plt.close('all')
#
#
# def compare_plot_cost_per_node(n_list):
#     data_list, name_list, axis_list = [], [], []
#     # create the list of optimum capacity from each scenario
#     for n in n_list:
#         df = calculate_costs_per_node(n).copy()
#         HAVE_FUEL = 'fuel' in n.loads.carrier.values
#         if HAVE_FUEL:
#             df['bus'] = df['bus'].apply(lambda row: row.split('-')[0])
#         df = df.groupby(['carrier', 'bus']).sum(numeric_only=True).divide(1e9)  # billion €
#         df = df.pivot_table(index='bus', columns='carrier', values='value').rename(columns=n.carriers.nice_name)
#
#         data_list.append(df)
#         name_list.append(n.name)
#         axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#
#     # the columns of each df is the same
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df.columns]
#
#     # TODO: temporal, adapted in yaml
#     new_data_list = []
#     for elements in data_list:
#         elements.columns = elements.columns.astype(str).str.replace("Transmission ", "").str.replace("DC", "HVDC")
#         new_data_list.append(elements)
#     data_list = new_data_list
#     fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                          labels=axis_list,
#                                          color=color_list,
#                                          title='')
#
#     ax.yaxis.set_major_formatter(ScalarFormatter())
#     ax.yaxis.major.formatter._useMathText = True
#     ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#     ax.set_ylim(top=25)
#
#     ax.set_ylabel("Annual system cost [billion €/year]")
#     ax.yaxis.tick_left()
#
#     # offset the x ticks to the right
#     PlotHelper().offset_xlabel_position(figure=fig, axes=ax, rotation=45)
#     plt.tight_layout()
#
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_cost_per_node.png',
#                 dpi=500, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_generated_energy_per_node(n_list):
#     data_list, name_list, axis_list = [], [], []
#     # create the list of optimum capacity from each scenario
#     for n in n_list:
#         df = calculate_energy_per_node(n)
#         df = df[~df.carrier.isin(['load', 'import_export', 'battery']
#                                  )].pivot_table(index='bus',
#                                                 columns='carrier',
#                                                 values='value').divide(1e6).rename(columns=n.carriers.nice_name)  # TWh
#
#         data_list.append(df)
#         name_list.append(n.name)
#         axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#
#     # the columns of each df is the same
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df.columns]
#     fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                          labels=axis_list,
#                                          color=color_list,
#                                          title='')
#
#     ax.yaxis.set_major_formatter(ScalarFormatter())
#     ax.yaxis.major.formatter._useMathText = True
#     ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#
#     ax.set_ylabel("Generation [TWh]")
#     ax.yaxis.tick_left()
#
#     # offset the x ticks to the right
#     PlotHelper().offset_xlabel_position(figure=fig, axes=ax, rotation=45)
#     plt.tight_layout()
#
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_generated_energy_per_node.png',
#                 dpi=300, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_left_re_potentials(n_list):
#     data_list, name_list, axis_list = [], [], []
#     # create the list of optimum capacity from each scenario
#     for n in n_list:
#         df = calculate_left_renewable_availability_per_node(n)
#         df = df[~df.carrier.isin(['ac', 'hvdc'])].set_index(['bus', 'carrier']).divide(1e3)
#         df_opt = df.pivot_table(index='bus', columns='carrier', values='left_potential').rename(
#             columns=n.carriers.nice_name)
#         data_list.append(df_opt)
#         name_list.append(n.name)
#         axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#
#     # append the installed capacity (p.s. this is the same for each scenario compared) at the front
#     df_installed = df.pivot_table(index='bus', columns='carrier', values='optimum').rename(columns=n.carriers.nice_name)
#     data_list.insert(0, df_installed)
#     name_list.insert(0, 'optimum')
#
#     # the columns of each df is the same
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df_installed.columns]
#     fig, ax = plot_clustered_stacked_bar(data_list,
#                                          name_list,
#                                          title="",
#                                          color=color_list)
#     ax.set_ylabel("Optimised installed capacity and left potentials [GW]")
#     # remove the 'installed' when naming the folder and file
#     name_list.remove('optimum')
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_left_re_potentials.png', dpi=300, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_local_marginal_cost(n_list):
#     data_list = []
#     name_list = []
#     # create the list of optimum capacity from each scenario
#     for n in n_list:
#         df = calculate_prices_per_node(n)
#         data_list.append(df)
#         name_list.append(n.name)
#
#     fig, ax = plot_clustered_stacked_bar(data_list,
#                                          name_list,
#                                          title="Local marginal cost with different line expansion [GW]")
#
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_local_marginal.png',
#                 dpi=300, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_line_capacity_btw_node(n_list, line_volume=False):
#     """The optimal transfer capacity btw scenarios (n_list), results shown with line volume (transfer capacity * length)
#     and transfer capacity
#     """
#     data_list, name_list, axis_list = [], [], []
#     # create the list of optimum capacity from each scenario
#     for n in n_list:
#         df = calculate_capacity_per_node(n)
#         df = df[df.carrier.isin(['ac', 'hvdc'])].set_index(['bus', 'carrier']).divide(1e3)
#         if line_volume:
#             line_length = pd.concat([n.links.bus0 + '_' + n.links.bus1, n.links.length], axis=1).set_index(0)
#             df *= line_length
#         df_opt = df.pivot_table(index='bus', columns='carrier', values='optimum').rename(columns=n.carriers.nice_name)
#
#         data_list.append(df_opt)
#         name_list.append(n.name)
#         axis_list.append(f'{int(np.divide(n.line_volume_limit, 1e6))} TWkm')  # convert MWkm -> TWkm
#
#     # append the installed capacity (p.s. this is the same for each scenario compared) at the front
#     df_installed = df.pivot_table(index='bus',
#                                   columns='carrier',
#                                   values='installed').rename(columns=n.carriers.nice_name)
#     data_list.insert(0, df_installed)
#     name_list.insert(0, 'installed')
#     axis_list.insert(0, 'installed')
#
#     # the columns of each df is the same
#     color_list = n.carriers[['color', 'nice_name']].set_index('nice_name').squeeze()[df_installed.columns]
#     if line_volume:
#         y_label = "Line volume [GWkm]"
#     else:
#         y_label = "Transmission capacity [GW]"
#     fig, ax = plot_clustered_stacked_bar(df_list=data_list,
#                                          labels=axis_list,
#                                          color=color_list,
#                                          title='',
#                                          legend_y_offset=-0.1)
#
#     ax.yaxis.set_major_formatter(ScalarFormatter())
#     ax.yaxis.major.formatter._useMathText = True
#     ax.yaxis.set_minor_locator(AutoMinorLocator(5))
#
#     ax.set_ylabel(y_label)
#     ax.yaxis.tick_left()
#
#     # offset the x ticks to the right
#     PlotHelper().offset_xlabel_position(figure=fig, axes=ax, rotation=90, x_point=3)
#     plt.tight_layout()
#
#     # TODO: combine the legend in two separate
#     # remove the 'installed' when naming the folder and file
#     name_list.remove('installed')
#     # open the nested list, then drop the duplicated but keep the order in the list
#     new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#
#     fig.savefig(f'{new_folder}/{new_name}_line_capacity_btw_node.png',
#                 dpi=300, bbox_inches='tight')
#     plt.close('all')
#
#
# def compare_plot_cost_e_kerosene_share(network_list, compare_item=None):
#     """Scatter plot of the scenarios: total system cost ~ e-kerosene share"""
#     to_plot, name_list = [], []
#     for n in network_list:
#         total_cost = np.divide(calculate_costs_per_tech(n).groupby('carrier').sum(numeric_only=True).sum().squeeze(),
#                                1e9)  # billion €
#
#         total_fuel = calculate_fuel_supply_per_node(n).sum()
#         e_kerosene_share = total_fuel['ptj'] / total_fuel.sum() * 100
#
#         df = pd.Series({'cost': total_cost,
#                         'share': e_kerosene_share}).rename(n.name)
#         to_plot.append(df)
#         name_list.append(n.name)
#
#     to_plot = pd.concat(to_plot, axis=1).T
#     plot_helper = PlotHelper(figure_size=(10, 8))
#     fig, ax = plot_helper.plot_setting()
#     to_plot.plot(ax=ax, kind='scatter', x='share', y='cost', linewidth=0.2)
#     for line in range(0, to_plot.shape[0]):
#         plt.text(to_plot['share'][line], to_plot['cost'][line], s=to_plot.index[line], horizontalalignment='left',
#                  size='medium')
#
#     ax.set_xlabel('E-kerosene share [%]')
#     ax.set_ylabel('Total system cost [billion €/year]')
#     if compare_item == 'line_volume':
#         new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     else:
#         new_name = 'with_wo_fuel' + '_' + '_'.join(
#             list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_cost_e-kerosene_share_scatter.png',
#                 dpi=300, bbox_inches='tight')


# def compare_plot_lcof_fuel_demand(network_list, compare_item=None):
#     """Scatter plot of the scenarios: average LCOF ~ demand"""
#     to_plot, name_list = [], []
#     for n in network_list:
#         avg_lcof = calculate_nodal_fuel_lcof(n).mean()  # €/L
#
#         total_fuel_demand = n.loads_t.p_set.filter(regex=FUEL_CARRIER_REGEX).sum().sum()  # MWh
#         total_fuel_demand = convert_mwh_to_ton(total_fuel_demand) / 1e6  # ton
#
#         df = pd.Series({'avg_lcof': avg_lcof,
#                         'total_fuel_demand': total_fuel_demand}).rename(n.name)
#         to_plot.append(df)
#         name_list.append(n.name)
#
#     to_plot = pd.concat(to_plot, axis=1).T
#     plot_helper = PlotHelper(figure_size=(10, 8))
#     fig, ax = plot_helper.plot_setting()
#     to_plot.plot(ax=ax, kind='line', x='total_fuel_demand', y='avg_lcof', linewidth=0.2)
#
#     ax.set_xlabel('Demand [Million tonnes]')
#     ax.set_ylabel('Average LCOF [€/L]')
#
#     if compare_item == 'line_volume':
#         new_name = '_'.join(list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     else:
#         new_name = 'with_wo_fuel' + '_' + '_'.join(
#             list(dict.fromkeys(sum([string.split('_') for string in name_list], []))))
#     new_folder = f'{app_config.output_folder}comparison_btw_scenarios/{new_name}'
#     create_folder(new_folder)
#     fig.savefig(f'{new_folder}/{new_name}_avg_lcof_total_fuel_demand_scatter.png',
#                 dpi=300, bbox_inches='tight')


# def plot_summary_comparison(fn_list, compare_item=None):
#     """Compare results from different scenarios
#     Args
#         fn_list: list of results file in .nc
#         compare_item: str, None or others
#     """
#     network_list = []
#     for fn in fn_list:
#         file = f"{app_config.output_folder}{fn}"
#         network = pypsa.Network(file)
#         network_list.append(network)
#
#     # # % between with fuel/wo fuel
#     compare_plot_annual_cost(network_list, compare_item)
#     compare_plot_capacity_national(network_list, compare_item)
#
#     # % between different line volume
#     compare_plot_annual_cost_area(network_list, compare_item)
#
#     compare_plot_average_system_cost(network_list, compare_item)
#     compare_plot_average_system_cost_at_node(network_list, compare_item)
#     # % only fuel scenarios
#     ONLY_FUEL_SCENARIO = []
#     for network in network_list:
#         HAVE_FUEL = 'fuel' in network.loads.carrier.values
#         ONLY_FUEL_SCENARIO.append(HAVE_FUEL)
#     if all(ONLY_FUEL_SCENARIO):
#         compare_plot_cost_e_kerosene_share(network_list)
#         compare_plot_lcof_fuel_demand(network_list)


def lcof_per_technology(n):
    """
    # Levelized cost of energy (LCOE)
    # The LCOE is defined as the net present sum of all investment, fuel, operational and maintenance costs averaged
    # over each unit of energy that is actually generated.
    # source: https://arxiv.org/pdf/2002.05209.pdf
    """
    # line
    l = pd.concat([n.links.loc[:, ["carrier", 'capital_cost', 'p_nom_opt', 'marginal_cost']], n.links_t.p0.sum()],
                  axis=1).rename(
        columns={'capital_cost': 'capital cost[€/MW]', 'marginal_cost': 'marginal cost[€/MWh]',
                 'p_nom_opt': 'optimum capacity[MW]', 0: 'p[MWh]'})
    if HAVE_FUEL:
        df = n.links_t.p1.filter(regex=FUEL_CARRIER_REGEX).sum()
        df[df < 0] *= (-1)
        l.loc[l['carrier'].str.contains(FUEL_CARRIER_REGEX), 'p[MWh]'] = df
        l = l.replace(n.carriers.nice_name)

    # generator
    g = pd.concat(
        [n.generators.loc[:, ["carrier", 'capital_cost', 'p_nom_opt', 'marginal_cost']], n.generators_t.p.sum()],
        axis=1).rename(columns={'capital_cost': 'capital cost[€/MW]', 'marginal_cost': 'marginal cost[€/MWh]',
                                'p_nom_opt': 'optimum capacity[MW]', 0: 'p[MWh]'}).replace(n.carriers.nice_name)

    # storage
    s = pd.concat([n.storage_units.loc[:, ["carrier", 'capital_cost', 'p_nom_opt', 'marginal_cost']],
                   n.storage_units_t.p_dispatch.sum()], axis=1).rename(
        columns={'capital_cost': 'capital cost[€/MW]', 'marginal_cost': 'marginal cost[€/MWh]',
                 'p_nom_opt': 'optimum capacity[MW]', 0: 'p[MWh]'}).replace(n.carriers.nice_name)

    total = pd.concat([l, s, g])
    total['cost sum[€]'] = total['capital cost[€/MW]'] * total['optimum capacity[MW]'] + total[
        'marginal cost[€/MWh]'] * total['p[MWh]']

    if HAVE_FUEL:
        # the marginal cost for conventional kerosene is time series
        if n.generators_t.marginal_cost.notna().sum().sum():
            kerosene_cost = (n.generators_t.marginal_cost * n.generators_t.p).dropna(axis=1).sum()
            total.loc[kerosene_cost.index, 'cost sum[€]'] = kerosene_cost.values
            total.loc[kerosene_cost.index, 'marginal cost[€/MWh]'] = float(np.nan)

        # post calculating the e-kerosene cost by including the electricity price

        elec_price = n.buses_t.marginal_price.loc[:,
                     ~n.buses_t.marginal_price.columns.str.contains(
                         FUEL_CARRIER_REGEX)].median()
        elec_price.index = elec_price.index + '-' + 'ptj'
        if HAVE_TANK:  # TEST
            used_elec = n.links_t.p0.loc[:, n.links_t.p0.columns.str.contains('ptj')].sum()
        else:
            used_elec = n.links_t.p0.loc[:, n.links_t.p0.columns.str.contains(FUEL_CARRIER_REGEX)].sum()

        elec_median_cost = (elec_price * used_elec)

        total.loc[elec_price.index, 'Median electricity cost[€/MWh]'] = elec_price
        total.loc[used_elec.index, 'Used electricity[MWh]'] = used_elec
        total.loc[elec_median_cost.index, 'expense of electricity used[€]'] = elec_median_cost

        total.loc[:, 'cost sum[€]'] += total['expense of electricity used[€]'].fillna(0)
        total = total[['carrier', 'capital cost[€/MW]', 'optimum capacity[MW]',
                       'marginal cost[€/MWh]', 'p[MWh]', 'Median electricity cost[€/MWh]', 'Used electricity[MWh]',
                       'expense of electricity used[€]', 'cost sum[€]']]
        if HAVE_TANK:
            tank_cost = total.loc[
                total.index.str.contains('-tank') & (~total.index.str.contains('-tank-')), 'cost sum[€]']
            tank_cost.index = tank_cost.index.str.replace('tank', 'ptj')
            total.loc[total.index.str.contains('ptj'), 'cost sum[€]'] += tank_cost

    LCOE = total.query("~carrier.str.contains('Line|Battery|tank')"
                       ).loc[:, ['carrier', 'p[MWh]', 'cost sum[€]']].groupby('carrier').sum()
    LCOE['LCOE[€/MWh]'] = LCOE['cost sum[€]'].divide(LCOE['p[MWh]'])

    if HAVE_FUEL:
        # % LCOF
        lcof = calculate_nodal_fuel_lcof(n).sort_values().rename('LCOF[€/MWh]')  # € /MWh
    else:
        lcof = pd.Series(dtype='float64')

    flh = total.query("~carrier.str.contains('Line|Battery|tank')").loc[:,
          ['carrier', 'p[MWh]', 'optimum capacity[MW]']].groupby('carrier').sum()
    flh['Full load hour[h]'] = flh['p[MWh]'].divide(flh['optimum capacity[MW]'])
    if HAVE_FUEL:
        flh.loc['E-kerosene'] /= n.links.query("carrier=='ptj'")[
            'efficiency'].unique()  # make sure the capacity and generated energy are all in the measure of kerosene

    return LCOE, flh, lcof, total


# if __name__ == '__main__':
sce_list = [
    # only power vs 100 % e-kerosene
    '100RE.nc',
    '100RE_fuel_no_biojet_no_jet_has_t.nc',
    
    # varying biokerosene and carbon price
    '100RE_fuel_c_price_160_b_0.1_has_t.nc',
    '100RE_fuel_c_price_160_b_0.5_has_t.nc',
    '100RE_fuel_c_price_160_b_0.25_has_t.nc',
    '100RE_fuel_c_price_200_b_0.1_has_t.nc',
    '100RE_fuel_c_price_200_b_0.5_has_t.nc',
    '100RE_fuel_c_price_200_b_0.25_has_t.nc',
    '100RE_fuel_c_price_260_b_0.1_has_t.nc',
    '100RE_fuel_c_price_260_b_0.5_has_t.nc',
    '100RE_fuel_c_price_260_b_0.25_has_t.nc',
    '100RE_fuel_c_price_320_b_0.1_has_t.nc',
    '100RE_fuel_c_price_320_b_0.5_has_t.nc',
    '100RE_fuel_c_price_320_b_0.25_has_t.nc',
    '100RE_fuel_c_price_500_b_0.1_has_t.nc',
    '100RE_fuel_c_price_500_b_0.5_has_t.nc',
    '100RE_fuel_c_price_500_b_0.25_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_has_t.nc',

    # export scenarios
    '100RE_fuel_c_price_1000_b_0.1_50%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_100%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_150%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_200%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_400%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.1_500%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_50%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_100%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_150%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_200%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_400%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.5_500%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_50%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_100%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_150%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_200%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_400%_export_has_t.nc',
    '100RE_fuel_c_price_1000_b_0.25_500%_export_has_t.nc',

    # export scenarios - compare with 100% supply
    '100RE_fuel_no_biojet_no_jet_50%_export_has_t.nc',
    '100RE_fuel_no_biojet_no_jet_100%_export_has_t.nc',
    '100RE_fuel_no_biojet_no_jet_150%_export_has_t.nc',
    '100RE_fuel_no_biojet_no_jet_200%_export_has_t.nc',
    '100RE_fuel_no_biojet_no_jet_400%_export_has_t.nc',
    '100RE_fuel_no_biojet_no_jet_500%_export_has_t.nc',
]

for filename in sce_list:
    file = f"{app_config.output_folder}{filename}"
    n = pypsa.Network(file)
    create_folder(f'{app_config.output_folder}/{n.name}')

    HAVE_TANK = n.links.carrier.str.contains('tank').any()  # test
    HAVE_FUEL = 'fuel' in n.loads.carrier.values

    make_summary_to_excel(n)
    plot_summary(n)

