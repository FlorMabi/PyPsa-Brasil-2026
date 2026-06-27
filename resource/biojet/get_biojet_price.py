# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 30.01.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import math

import geopandas as gpd
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import LogNorm
import matplotlib.pyplot as plt

from model import app_config
from model.utility import create_folder
from model.utility import PlotHelper


def get_representative_production_cost(q=[0.1, 0.25, 0.5, 0.75, 0.9]):
    """ Get the representative production cost for biokerosene with the given quantile for Brazilian federal state level

    Important:
        - data source: DOI: 10.1111/gcbb.12659
        - scenario year 2030, resolution 5x5km
        - unit: USD/t

    Notes:
        - the value (production cost of biokerosene) determined by the given quantile is the of the all pixels within
          each federal state level
        - only the first value closest to the percentile is considered to be the value of the given percentile

    Args:
        q (array_like of float): list of quantile, value between 0~1

    Returns:
        res (pd.DataFrame):
            - columns: name (federal state), quantile, value (representative production cost for biokerosene), route
    """
    try:
        res = pd.read_csv(f'results/Biokerosene_price_at_state_2030_at_quantile_[$perTon].csv', index_col=0)  # USD/t
    except FileNotFoundError:

        # the joint_with_UF.shp is created in QGIS as the gpd.sjoin doesn't work
        joint = gpd.read_file('raw/joint_with_UF.shp')  # unit $perTon

        # select the data by routes at each pixel
        col_range = list(range(0, 13))
        col_range.append(26)
        data = joint.iloc[:, col_range]

        new = []
        for s in data['name'].unique():
            b = joint.iloc[:, col_range].query("name==@s")
            b = b.loc[:, b.all()].iloc[:, :-1]  # # drop the zero value; not include the information of federal state
            value = b.values.ravel()

            label = np.full(b.shape, b.columns.values).ravel()

            q_val = np.quantile(a=value, q=q)

            q_label = np.array([label[abs(value - q).argsort()[:1]][0] for q in q_val])

            state = np.full(q_val.shape, s)

            qq_label = np.full(q_val.shape, q)

            tem = pd.DataFrame({'name': state, 'quantile': qq_label, 'value': q_val, 'route': q_label})
            new.append(tem)

        res = pd.concat(new, axis=0)

        # give the explicit name for route
        map_head = pd.read_excel('raw/Summary_20152030.xlsx', sheet_name='2030')
        route_name = dict(zip(joint.columns[0:13], map_head.columns[0:13]))
        res = res.replace(route_name)

        # store the results
        create_folder('results')
        res.to_csv(f'results/Biokerosene_price_at_state_2030_at_quantile_[$perTon].csv')  # to compare with raw data

    return res  # USD/t


def plot_production_cost_dollar_per_ton():
    """Unit: USD/t"""
    df = get_representative_production_cost()

    to_plot = df.pivot_table(index='quantile', columns='name', values='value')[::-1]

    plot_helper = PlotHelper(figure_size=(8, 4))
    fig, ax = plot_helper.plot_setting()

    cbar_ticks = [math.pow(10, i) for i in
                  range(math.floor(math.log10(to_plot.min().min())), 1 + math.ceil(math.log10(to_plot.max().max())))]

    sns.heatmap(to_plot, cmap='viridis', ax=ax, square=True, norm=LogNorm(), linewidths=.5,
                cbar_kws={"ticks": cbar_ticks},
                fmt="d", vmin=0, vmax=1)

    ax.set_xlabel('')

    create_folder('resource')
    fig.savefig(fname=f'resource/heatmap_biokerosene_price_USD_per_ton.png',
                dpi=500, bbox_inches='tight')


def plot_production_cost_euro_per_mwh():
    """Unit: EURO/MWh"""
    # USD/t
    to_plot = get_representative_production_cost().pivot_table(index='quantile', columns='name', values='value')[::-1]
    # convert USD/t to Euro/MWh
    filepath = f"../{app_config.input_folder}cost_2050.xlsx"
    unit = pd.read_excel(io=filepath, sheet_name=0, index_col=0, usecols=["technology", "parameter", "unit", "value"]
                         ).loc["unit_conversion"].set_index("parameter")

    kerosene_heat = unit.loc["jet_heat"]["value"]  # unit: MJ/kg
    mwh_to_mj = unit.loc["MWh_to_MJ"]["value"]  # unit: MJ/MWh
    ton_to_kg = unit.loc["ton_to_kg"]["value"]  # unit: kg/t
    euro_to_dollar = unit.loc["euro_to_dollar"]["value"]  # unit: $/€
    to_plot = to_plot / euro_to_dollar / ton_to_kg / kerosene_heat * mwh_to_mj  # €/MWh
    to_plot.to_excel('resource/Biokerosene_price_at_state_2030_at_quantile_[€perMWh]_for_plot.xlsx')

    plot_helper = PlotHelper(figure_size=(8, 4))
    fig, ax = plot_helper.plot_setting()

    sns.heatmap(to_plot, cmap='viridis', ax=ax, square=True, linewidths=.5,
                fmt="d")

    ax.set_xlabel('')

    create_folder('resource')
    fig.savefig(fname=f'resource/heatmap_biokerosene_price_EURO_per_MWh.png',
                dpi=500, bbox_inches='tight')


def print_paper_plot():
    # read in data
    df = pd.read_excel('resource/Biokerosene_price_at_state_2030_at_quantile_[€perMWh]_for_plot.xlsx', index_col=0
                       ).loc[[0.1, 0.25, 0.5], :].rename(index={0.1: 'Low biokerosene cost',
                                                                0.25: 'Medium biokerosene cost',
                                                                0.5: 'High biokerosene cost'})
    # calculate the range of each column
    ranges = df.max() - df.min()

    # sort the DataFrame by these ranges in descending order
    df_sorted = df[ranges.sort_values(ascending=False).index]

    # specify different markers for scatter plot
    markers = ['o', 's', '^']  # 'o' for circle, 's' for square, '^' for triangle
    markers_color = ['#4cc9f0', '#480ca8', '#f72585']

    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()

    for i in range(df_sorted.shape[0]):
        ax.scatter(df_sorted.columns, df_sorted.iloc[i], marker=markers[i], color=markers_color[i], label=df.index[i],
                   s=50)

    ax.set_ylabel('€/MWh', fontsize=18)

    plot_helper.update_plot_params(ax, update_legend=True, bbox_to_anchor=[0.63, 0.87])

    plt.xticks(rotation=90)

    # Add dashed squares
    for idx in range(len(df_sorted.columns)):
        min_val = df_sorted.iloc[:, idx].min()
        max_val = df_sorted.iloc[:, idx].max()
        plt.hlines([min_val, max_val], xmin=idx - 0.2, xmax=idx + 0.2, colors='black', linestyles='dashed',
                   linewidth=0.5)
        plt.vlines([idx - 0.2, idx + 0.2], ymin=min_val, ymax=max_val, colors='black', linestyles='dashed',
                   linewidth=0.5)

    fig.savefig(fname='resource/Input_assumptions_biokerosene_cost_0.1_0.25_0.5.png',
                dpi=500, bbox_inches='tight')


if '__name__' == '__main__':
    get_representative_production_cost(q=[0.1, 0.25, 0.5, 0.75, 0.9])
    plot_production_cost_dollar_per_ton()
    plot_production_cost_euro_per_mwh()
    print_paper_plot
