# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 25.08.2022'
__authors__ = 'Ying Deng'
__date__ = '25.08.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'

import pandas as pd

from model.utility import create_folder
from model.utility import translate_pt_to_en_df


def get_storage_capacity_at_region(base_year):
    """Get the storage capacity at each federal state
    Important:
        - data source: `DADOS ABERTOS ONS - EAR DIÁRIO POR SUBSISTEMA <https://dados.ons.org.br/dataset/ear-diario-por-subsistema>`
        - resolution: daily, four SIN regions (Subsystems)
        - access date: August 2022
        - local data:
            - raw data: raw_EAR_DIARIO_SUBSISTEMA_2019.csv
            - metadata: dict_EAR_DicionarioDados_EarPorSubsistema.pdf

    Args:
        base_year: int, the given year
    Notes:
        assume to be the maximum value throughout the year for the daily time series
    """
    try:
        storage_capacity = pd.read_csv(
            f'raw/ONS_{base_year}_historical_storage_capacity_at_region.csv', index_col=0)
    except FileNotFoundError:
        data = pd.read_csv(f'raw/raw_EAR_DIARIO_SUBSISTEMA_{base_year}.csv', sep=';')
        harmonised = translate_pt_to_en_df(data, 'column_ons_hydro_EAR')
        # convert the MWmês to MWh for daily data
        # source: http://www.ons.org.br/sites/multimidia/Documentos%20Compartilhados/dados/DADOS2014_ONS/9_1.html
        harmonised['storage_capacity'] *= (720/30)  # MWmes * (30*24) MWh/month * 30 days
        storage_capacity = harmonised.pivot_table(index='time', columns='region', values='storage_capacity').max()

        create_folder('results')
        storage_capacity.to_csv(f'results/ONS_{base_year}_historical_storage_capacity_at_region.csv',
                                index_label=False)
    return storage_capacity


if '__name__' == '_main_':
    cap = get_storage_capacity_at_region(2019)


