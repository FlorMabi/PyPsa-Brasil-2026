# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 23.11.2021'
__authors__ = 'Ying Deng'
__date__ = '23.11.2021'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import glob
import os

import numpy as np
import pandas as pd

from model.utility import create_folder
from model.utility import translate_pt_to_en_df


def read_gdp():
    """Read historical GDP per capital
    Important:
        - source: 'IBGE Gross Domestic Product of Municipalities <https://www.ibge.gov.br/estatisticas/economicas/contas-nacionais/9088-produto-interno-bruto-dos-municipios.html?edicao=29720&t=downloads>
        - access date: 23 Nov. 2021
        - resolution: municipalities, annual, 2002-2018
        - note: the translation of the columns name in the raw data (in PT) is listed in trans_PT_to_EN.yaml;
                ordered version see README.docx
    Returns:
        pandas.DataFrame: time series of annual capital per capital - average value of the value of municipality
            - index: year
            - columns: abbreviation of federal unit (state)
            - value: unit is [1000 R$], GDP per capital
    """
    # TODO: not all columns are properly translated, not all value are translated
    path = f'{os.path.dirname(os.path.realpath(__file__))}/raw/*.xls'
    df = pd.concat(pd.read_excel(f, usecols=[0, 4, 38]) for f in glob.glob(path))
    df = translate_pt_to_en_df(df, 'column_ibge_gpd')
    df = df.pivot_table(index='year', values='gdp', columns='state', aggfunc=np.sum)

    create_folder('results')
    df.to_csv('results/gdp_2002-2018.csv')
    return df


if __name__ == '__main__':
    read_gdp()
