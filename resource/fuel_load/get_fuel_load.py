# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 12.07.2022'
__authors__ = 'Ying Deng'
__date__ = '08.01.2021'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

"""Module-level docstring
- Read the full dataset of air transport statistics, translated in English, generated a statistics report of the data
- Select a set of parameters and generate a statistics report of the data
- Prepare the model input of kerosene demand - aggregated to federal states level and distribute from daily to hourly
    - Unit of kerosene demand value in raw data: Liter
    - Unit of model input: MWh for each hour
- Data report & plot of total annual kerosene demand at each federal states is also available
Notes:
    Download the data for 2000-2020 from https://www.gov.br/anac/pt-br/assuntos/regulados/empresas-aereas/envio-de-informacoes/microdados/microdados
    so that the script runs successfully. Otherwise, set "select_year=2019"
"""
import glob
import os

import pandas as pd
import numpy as np
from matplotlib import pyplot as plt

from model.utility import create_folder
from model.utility import timestamp_for_given_year
from model.utility import PlotHelper
from model.utility import title_series_pt_words
from model.utility import translate_pt_to_en_df


def read_raw_data(year):
    """Read in the raw data (.txt) of air transport statistics from ANAC, translate from Portuguese to English
    - data source: https://www.gov.br/anac/pt-br/assuntos/regulados/empresas-aereas/envio-de-informacoes/microdados/microdados
        - access: Oct. 10 2021
        - time frame of raw data: 2000 - Sep. 2021; each month; downloaded are the Básica
        - resolution: each airport (Brazilian federal states, Brazilian region, country are available);
                      different timescale, e.g, date(YYYY-MM-DD), time (HH:MM:SS) for arriving, departure.
        - note: row data is in Portuguese
    - metadata: https://www.anac.gov.br/assuntos/setor-regulado/empresas/envio-de-informacoes/descricao-de-variaveis
        - fuel demand [liters] are available
        - there are a lot of parameters, the column name and values are translated into English, details see
          trans_PT_to_EN.yaml/column_anac_fuel
        - explanation of several parameters: https://www.anac.gov.br/acesso-a-informacao/dados-abertos/areas-de-atuacao/voos-e-operacoes-aereas/dados-estatisticos-do-transporte-aereo/48-dados-estatisticos-do-transporte-aereo

    Args
        - year: the data of the given year
    Returns:
        - df: pandas.DataFrame, the air transport statistics in English with full version of parameters
    """
    try:  # Columns (69,70) have mixed types; Columns (14,33,56,110) have mixed types
        df = pd.read_csv(f'{os.path.dirname(os.path.realpath(__file__))}/resource/ANAC_jet_fuel_demand_{year}.csv',
                         index_col=0, dtype=dict(zip(['group_digit', 'flight_number', 'airline_iata', 'character_digit',
                                                      'aircraft_model_icao', 'aircraft_model_description',
                                                      'flight_singularity', 'aircraft_registration',
                                                      'in_registration_stamp'], [str] * 9)))
    except FileNotFoundError:
        create_folder('resource')
        # configuration
        path = f'{os.path.dirname(os.path.realpath(__file__))}/raw/ANAC_air_transport_statistics/{year}/*.txt'
        # DO NOT set low_memory=False to solve the DtypeWarning: Columns (3,10,70) have mixed types. Too slow
        # set "dtype" (3, 10,68,69,70)->['sg_empresa_iata', 'cd_di', 'sg_equipamento_icao', 'ds_modelo', 'ds_matricula']
        df = pd.concat([pd.read_csv(f, sep=';', encoding='iso-8859-1', decimal=',',
                                    dtype=dict(zip(['sg_empresa_iata', 'ds_grupo_di', 'nm_empresa', 'nr_voo', 'id_di',
                                                    'cd_di', 'ds_di', 'nr_singular', 'dt_sistema', 'ds_modelo',
                                                    'sg_equipamento_icao', 'ds_matricula'], ['category'] * 12)))
                        for f in glob.glob(path)], ignore_index=True)
        df = translate_pt_to_en_df(df, 'column_anac_fuel')

        # manuel adaption on the prepositions of the string
        for col in ['airline_name', 'origin_airport_name', 'origin_city_name', 'destination_airport_name',
                    'destination_city_name']:
            df[col] = title_series_pt_words(df[col])
        # convert to datetime
        # Note: pay attention to the column name with 'date', 'time' and 'stamp' in the trans_PT_to_EN.yaml
        date = df.select_dtypes(include=['object']).filter(regex='date').columns
        df[date] = df[date].apply(lambda _: pd.to_datetime(_, format="%Y-%m-%d", errors='coerce'))

        year_month = df.filter(regex='year_month').columns
        df[year_month] = df[year_month].apply(lambda _: pd.to_datetime(_, format="%Y%m", errors='coerce'))

        time = df.select_dtypes(include=['object']).filter(regex='time').columns
        # Note:convert string to time only -> dt.time
        # .replace('24:00:00', '00:00:00') -> ValueError: time data '24:00:00' does not match format '%H:%M:%S'
        df[time] = df[time].replace('24:00:00', '00:00:00').apply(
            lambda _: pd.to_datetime(_, format="%H:%M:%S").dt.time)

        stamp = df.select_dtypes(include=['object']).filter(regex='stamp').columns
        df[stamp] = df[stamp].apply(lambda _: pd.to_datetime(_, format="%Y-%m-%d %H:%M:%S", errors='coerce'))

        # store the results
        df.to_csv(f'resource/ANAC_jet_fuel_demand_{year}.csv')
    else:
        assert f'No raw data for {year} in raw/year/*.csv'
    return df


def get_daily_fuel_demand_by_state(year):
    """Prepare the daily data for kerosene demand from the given historical year at federal state level
    Assumptions:
    - those flights departing from Brazilian airports are refueled and the corresponding kerosene demand makes up the
      demand for kerosene at that airport
        - filter values when column of 'origin_country' is Brazil -> in def preprocessing()
    - the kerosene demand are firstly aggregated to daily, then distribute equally to each hour
        - aggregation based on column of "departure_datetime"
    - add the missing time steps throughout the year and filled ZERO value
    Args:
        year: int, the reference year

    Returns:
        output: pd.DataFrame, kerosene consumption per federal states for the given reference year, [liter]

    """
    if year not in list(range(2000, 2021)):
        assert 'Given year outsize range 2000~2020'
    try:
        output = pd.read_csv(f'results/Daily_fuel_demand_per_state_{year}.csv', index_col=0)
        output['time'] = pd.to_datetime(output['time'])
    except FileNotFoundError:
        processed = read_raw_data(year)[['origin_state_name', 'departure_date',
                                         'fuel_consumption', 'origin_country']
        ].query("origin_country=='Brazil'"
                ).groupby(['origin_state_name', 'departure_date']
                          ).sum(numeric_only=True).reset_index()

        processed['departure_date'] = pd.to_datetime(processed['departure_date'])
        # fulfill the daily time steps for the year and fill the value with ZERO
        processed = processed.pivot_table(index='departure_date',
                                          columns='origin_state_name',
                                          values='fuel_consumption'
                                          ).loc[str(year)].reindex(timestamp_for_given_year(year, freq='d')
                                                                   ).fillna(0).unstack().reset_index()

        # form the output file
        output = processed.rename({'origin_state_name': 'state',
                                   'level_1': 'time',
                                   0: 'value'}, axis=1
                                  )[['time', 'state', 'value']]

        create_folder('results')

        output.to_csv(f'results/Daily_fuel_demand_per_state_{year}.csv')
    return output


# data report and plotting
def summary_annual_per_state_kerosene_demand():
    """Historical annual demand
    Notes:
        due the repository storage capacity limit, only the data for 2019 is downloaded. Please download the data
        2000-2020 from the provided link to get the same plot as in the paper
    """
    try:
        summary = pd.read_excel('resource/DATA_REPORT_historical_annual_kerosene_demand_per_state_Megalitres.xlsx',
                                index_col=0)
    except FileNotFoundError:
        summary = []
        for year in range(2000, 2021):
            annual = get_daily_fuel_demand_by_state(year=year).pivot(index='time', columns='state', values='value'
                                                                     ).resample('y').sum(numeric_only=True) / 1e6
            annual.index = annual.index.year

            summary.append(annual)
        summary = pd.concat(summary)
        summary.to_excel(f'resource/DATA_REPORT_historical_annual_kerosene_demand_per_state_Megaliters.xlsx')

    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    summary.T.plot(kind='bar', ax=ax, linewidth=0, width=0.8,
                   color=['#2a9d8f', '#264653', '#e9c46a', '#f4a261', '#283618', '#6d6875', '#f1faee',
                          '#a8dadc', '#457b9d', '#ff006e', '#cdb4db', '#ffc8dd', '#ffafcc', '#bde0fe',
                          '#a2d2ff', '#606c38', '#e76f51', '#06d6a0', '#dda15e', '#bc6c25', '#003049',
                          '#d62828', '#80ffdb', '#fcbf49', '#eae2b7', '#3a86ff', '#8338ec'])
    ax.set_ylabel(f'mega-litres', fontsize=18)
    ax.set_xlabel('')

    factor = 1 * 1e6 / 1e3 * 775 * 42.8 / 3600 / 1e6  # Mega-liter -> TWh
    ax2 = ax.twinx()

    ax2.set_ylabel(r"$TWh_{kerosene}$", color='#e76f51', fontsize=18)
    ax2.tick_params('y', colors='#e76f51', labelsize=18)
    ax2.set_ylim(np.array(ax.get_ylim()) * factor)

    plot_helper.update_plot_params(ax, update_legend=True, legend_title='year', legend_n_col=2, bbox_to_anchor=[1.06, 0.5])
    fig.savefig(fname=f'resource/historical_annual_kerosene_demand_per_state_Megalitres.png',
                dpi=500, bbox_inches='tight')


def plot_daily_time_series(year):
    plt.close('all')
    output = pd.read_csv(f'results/Daily_fuel_demand_per_state_{year}.csv', index_col=0)
    output['time'] = pd.to_datetime(output['time'])
    plot_helper = PlotHelper(figure_size=(15, 6))
    fig, ax = plot_helper.plot_setting()
    (output.pivot_table(index='time', columns='state', values='value'
                        ) / 1e6).plot(ax=ax, kind='area', stacked=True, linewidth=.8,
                                      color=['#2a9d8f', '#264653', '#e9c46a', '#f4a261', '#283618', '#6d6875',
                                             '#f1faee', '#a8dadc', '#457b9d', '#ff006e', '#cdb4db', '#ffc8dd',
                                             '#ffafcc', '#bde0fe', '#a2d2ff', '#606c38', '#e76f51', '#06d6a0',
                                             '#dda15e', '#bc6c25', '#003049', '#d62828', '#80ffdb', '#fcbf49',
                                             '#eae2b7', '#3a86ff', '#8338ec'])
    ax.set_ylabel(f'mega-litre', fontsize=30)
    ax.set_xlabel('')
    ax.set_ylim(ymin=0)

    factor = 1 * 1e6 / 1e3 * 775 * 42.8 / 3600 / 1e6  # Mega-liter -> TWh
    ax2 = ax.twinx()

    ax2.set_ylabel(r"$TWh_{kerosene}$", color='#e76f51', fontsize=18)
    ax2.tick_params('y', colors='#e76f51', labelsize=18)
    ax2.set_ylim(np.array(ax.get_ylim()) * factor)

    plot_helper.update_plot_params(ax, update_legend=True, legend_n_col=2, bbox_to_anchor=[1.06, 0.5], legend_title='state')
    fig.savefig(fname=f'resource/kerosene_demand_time_series_daily_{year}.png',
                dpi=500, bbox_inches='tight')


if __name__ == '__main__':
    select_year = 2019
    get_daily_fuel_demand_by_state(select_year)
    plot_daily_time_series(select_year)

    # """
    # Uncomment the following lines to generate the plots for all years
    # Note: due the repository storage capacity limit, only the data for 2019 is downloaded.
    # Download the data for 2000-2020 from
    # https://www.gov.br/anac/pt-br/assuntos/regulados/empresas-aereas/envio-de-informacoes/microdados/microdados
    # so that the script runs successfully. Otherwise, set "select_year=2019"
    # """
    # for select_year in list(range(2000, 2021)):
    #     # plot_daily_time_series(select_year)
    #     summary_annual_per_state_kerosene_demand()
