__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 17.02.2023'
__authors__ = 'Ying Deng'
__date__ = '19.07.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

"""Module-level docstring
Fuel distribution prices at states
- Resolution: monthly, state level, Nov.2018~ May.2022
- Unit: R$/Liter
- Assumptions:
    at one time step, the nan value in state dataset will be replaced with the value of belonging regions in region 
    dataset. Because the missing price value doesn't indicate the non-commercialization of the aviation kerosene.
    Assumption base:
    https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/precos-de-distribuicao-de-combustiveis 

Note: 
1. Footnote in raw data: The weighted average fuel prices are disclosed per Federation unit of destination of 
   the product when there are at least three distributors selling in that state in a given month.
2. This is price: 
   https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/precos-de-distribuicao-de-combustiveis
   The average prices published here are weighted by the respective volumes sold, considering the unit values contained 
   in the sales invoices
2. Fuel price composition:  
    https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/composicao-e-estruturas-de-formacao-dos-precos
    since 2002, free pricing regime has been in force in Brazil in all segments of the fuel and oil derivatives market: 
    production, distribution and resale
    - ANP: https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/composicao-e-estruturas-de-formacao-dos-precos
            below the page
    - EPE: https://www.epe.gov.br/pt/publicacoes-dados-abertos/publicacoes/serie-de-formacao-de-precos-de-combustiveis
"""

import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib import pyplot as plt

from model.utility import PlotHelper
from model.utility import create_folder
from model.utility import translate_pt_to_en_df


def read_price(filepath):
    """
    Args:
        - filepath: filepath of the file from ANP
    Returns:
        - df: DataFrame, only the distribution price of Kerosene
    Notes:
        - it contains the standard deviation of the price
    """
    df = pd.read_excel(filepath, skiprows=8, na_values="-", skipfooter=2)
    df = translate_pt_to_en_df(df, 'column_anp_fuel_price').query("product=='Kerosene'")
    df['time'] = pd.to_datetime(df['time'])
    return df


def get_all_jet_month_jet_price_uncertainty():
    """Read in the distribution price of kerosene and its uncertainty at federal state level with missing values filled
    Notes:
        - source: https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/mensal_estados-desde_nov2018_aviacao.xlsx
        - resolution: monthly, state-level (26 federal states + federal district(Brasilia))
        - raw data of xlsx can only open with read-only view
        - but it can be read into pandas
        - access date: 19.07.2022
        - for several states price are missing(SE, AP), or missing value in some time step, will be filled with value at regional level
            - source: https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/mensal_regioes-desde_nov2018_aviacao.xlsx
            - resolution: monthly, 5 geographic regions
            - No missing value
        - file access date:
            - raw_combustiveis-aviacao-estados.xlsx, July 19. 2022
        - resolution: monthly, state level, Nov.2018~ May.2022

    Returns:
        s_price: pd.DataFrame, the cleaned historical distribution price for kerosene. Nov.2018~ May.2022
    """
    try:
        price_uncertainty = pd.read_csv(
            'resource/ANP_jet_distribution_price_and_uncertainty_by_state_Nov.2018-May.2022.csv', index_col=0)
    except FileNotFoundError:

        price_uncertainty = read_price('raw/raw_combustiveis-aviacao-estados.xlsx')
        # to fill the nan in s_price, read in the price at region level
        r_price = read_price('raw/raw_combustiveis-aviacao-regioes.xlsx')

        price_uncertainty = price_uncertainty.set_index(['time', 'region']
                                                        ).combine_first(r_price.set_index(['time', 'region'])
                                                                        ).reset_index().drop_duplicates()
        create_folder('resource')
        price_uncertainty.to_csv('resource/ANP_jet_distribution_price_and_uncertainty_by_state_Nov.2018-May.2022.csv')
    return price_uncertainty


def get_per_state_price(year):
    if year not in [2019, 2020]:
        assert 'Only 2019, 2020 data are available'
    try:
        price = pd.read_csv(f'results/ANP_monthly_kerosene_price_by_state_{year}_[R$perLiter].csv', index_col=0)
        price.index = pd.to_datetime(price.index)
    except FileNotFoundError:
        # the price for each state for the given year 2019, 2020 (as 2018 and 2022 not full)

        price = get_all_jet_month_jet_price_uncertainty().pivot_table(index='time', columns='state', values='price')
        price.index = pd.to_datetime(price.index)

        create_folder('results')
        price.loc[str(year)].to_csv(f'results/ANP_monthly_kerosene_price_by_state_{year}_[R$perLiter].csv')

    return price


def plot_all_historical_price():
    # all historical data
    data = get_all_jet_month_jet_price_uncertainty().pivot_table(index='time', columns='state', values='price')
    data.index = pd.to_datetime(data.index)
    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel(f'R$/L', fontsize=18)
    ax.set_xlabel('')

    ax.set_ylim(ymin=0)
    plot_helper.update_plot_params(ax, update_legend=True, legend_title='state', legend_n_col=2,
                                   bbox_to_anchor=[1.01, 0.5])
    fig.savefig(fname=f'resource/ANP_historical_monthly_jet_price.png',
                dpi=500, bbox_inches='tight')


def plot_price_by_state_with_percentile(year):
    # lollipop plot the input
    create_folder('resource')
    # prepare the data
    for percentile in ['mean', 'min', '50%', '75%', '95%', 'max']:
        plt.close('all')
        use_input = get_per_state_price(year).describe(percentiles=[.5, .75, .95]).loc[percentile].sort_values()

        # lollipop plot
        plot_helper = PlotHelper(figure_size=(8, 4))
        fig, ax = plot_helper.plot_setting()
        plt.vlines(x=use_input.index, ymin=0, ymax=use_input.values, color='#001233', linewidths=1)
        sns.scatterplot(ax=ax, data=use_input, color='#001233', marker="o")
        ax.set_xlabel('')
        ax.set_ylabel('R$/L', fontsize=18)
        ax.set_ylim(bottom=0)

        plot_helper.update_plot_params(ax, update_legend=False)
        plt.xticks(rotation=90)
        fig.savefig(fname=f'resource/lollipop_plot_{percentile} of monthly jet price in {year}.png',
                    dpi=500, bbox_inches='tight')


def plot_price_by_state_with_boxplot(year):
    plot_helper = PlotHelper()
    fig, ax = plot_helper.plot_setting()
    to_plot = get_per_state_price(year).melt(ignore_index=False).reset_index()

    boxplot_kwargs = {
        'linewidth': 1.25,
        'fliersize': 1.5,
        'boxprops': {'facecolor': 'none', 'edgecolor': 'black'},
        'whiskerprops': {'color': 'black'},
        'capprops': {'color': 'black'},
        'medianprops': {'color': '#8338ec'},
    }
    sns.boxplot(ax=ax, data=to_plot, x="variable", y="value", **boxplot_kwargs)

    ax.set_xlabel('')
    ax.set_ylabel(r"$R\$_{2015}/L$", fontsize=18)

    ax2 = ax.twinx()
    ax2.set_ylabel(r"$€_{2019}/MWh$", color='#e76f51', fontsize=18)
    ax2.tick_params('y', colors='#e76f51', labelsize=18)
    factor = 1 / 4.413 * 1000 / 775 / 42.8 * 3600  # see cost table
    ax2.set_ylim(np.array(ax.get_ylim()) * factor)

    plot_helper.update_plot_params(ax, update_legend=False)
    plt.xticks(rotation=90)

    fig.savefig(fname=f'resource/boxplot_{year}_jet_price.png', dpi=500, bbox_inches='tight')


def summary_plots():
    create_folder('resource')
    plot_all_historical_price()
    for y in [2019, 2020]:
        plot_price_by_state_with_percentile(y)
        plot_price_by_state_with_boxplot(y)


if __name__ == '__main__':
    summary_plots()
