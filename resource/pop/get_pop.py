# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 17.02.2023'
__authors__ = 'Ying Deng'
__date__ = '23.11.2021'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import os

import matplotlib.pyplot as plt
import pandas as pd

from model.utility import translate_pt_to_en_df
from model.utility import plot_setting
from model.utility import create_folder


def get_per_state_population():
    """Read the estimated resident population

    Important:
        - source: 'IBGE Population Estimates <https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html?=&t=downloads>'
        - download link: to download a version of historical data combined, see 'here <https://sidra.ibge.gov.br/tabela/6579>'
        - resolution: annual 2001-2021, federal states is downloaded (in fact: Brazil/regions/federal states/municipality)
        - access data: Dec. 2021
        - note: the value is dimensionless, it is the number of people

    Returns:
        pandas.DataFrame: time series of annual estimated resident population
            - index: no the row number
            - columns:
                - state: the abbreviation of federal states
                - year: str
            - value: number of people
    """
    # select the column, this might need adaption when data updates
    select_column = list(range(3, 41))[::2]
    select_column.insert(0, 2)
    # notice: the column of state information should be either with name "state" or "Unnamed: 2",
    # since this is the item recognised in the "trans_PT_to_EN.yaml" under "column_pop"
    df = pd.read_excel(f'{os.path.dirname(os.path.realpath(__file__))}/raw/raw_IBGE_2001-2020_federal state_population.xlsx',
                       skiprows=[0, 1, 2, 4, 32], usecols=select_column).rename(columns={'Unnamed: 2': 'state'})
    df = translate_pt_to_en_df(df, 'column_pop')

    # export the result
    create_folder('resource')
    df.to_csv(f'{os.path.dirname(os.path.realpath(__file__))}/resource/population_per_state_2001-2021.csv')
    return df


def plot_historical_population():
    """plot the historical population and save it"""

    # prepare the data
    df = get_per_state_population()
    df = df.set_index('state').T
    df.index = pd.to_datetime(df.index, format='%Y')

    # plotting
    fig, ax = plot_setting(figure_size=(15, 5))
    df.plot(ax=ax)
    ax.legend(bbox_to_anchor=(1.0, 1), ncol=2)
    ax.set_ylim(bottom=0)
    ax.set_xlim(left=df.index[0], right=df.index[-1])
    plt.tight_layout()

    # save the plot
    fig.savefig(fname=f'resource/pop_per_state_2001-2021',
                dpi=500, bbox_inches='tight')


if __name__ == '__main__':
    # % analysis
    plot_historical_population()
