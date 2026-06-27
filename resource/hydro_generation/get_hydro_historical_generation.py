# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 25.08.2022'
__authors__ = 'Ying Deng'
__date__ = '25.08.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import glob

import pandas as pd

from model.utility import create_folder
from model.utility import translate_pt_to_en_df


def read_ref_gen_ons_per_plant(base_year):
    """Read in reference data of ONS power generation: hourly, by each plant, by plant type
    
    Important  
    data: Time series of electricity generation in Brazil
    source: http://www.ons.org.br/Paginas/resultados-da-operacao/historico-da-operacao/geracao_energia.aspx
    access date: 04 05 2021
    local file: 
    - raw_first half (second half)_XXXX_Simples_Geração_de_Energia_Dia_Full_Data_data.csv: Time series of full dataset
      of electricity generation: plants, location, states, generations
    - raw_first half (second half)_XXXX together are the data for the whole year in XXXX
    Note during download: Choose index: 01.01.2018 – 01.01.2019 -> to avoid the missing data of the last day of 2018


    Args
        - subdivision: bool, True, the default plant type is to further subdivided
                        - default type: 'on_wind', 'hydro','solar_pv','nuclear','thermal'
                        - subdivided type: see dict, type_subdivision
        - base_year: base year is the key for the generated hdf5

    Returns
        - harmonised info about the historical generation for the given year
        
    Notes
        - the output contains NaN values in column plant_id
        - the region information might not be correct in the ONS dataset
        - TODO: category data https://www.dataquest.io/blog/pandas-big-data/; performanceWarning-https://github.com/pandas-dev/pandas/issues/3622
    """
    try:
        per_plant = pd.read_csv(f'resource/ONS_{base_year}_historical_generation.csv', index_col=0, low_memory=False)
    except FileNotFoundError:
        # get data file names
        filename = f'*_{str(base_year)}_*_Simples_Geração_de_Energia_Dia_Full_Data_data.csv'
        files = glob.glob(f'raw/{filename}')

        # red in the file
        datasets = []
        for fn in files:
            dtypes = {'dsc_estado': 'category',
                      'id_subsistema': 'category',
                      'nom_tipocombustivel2': 'category',
                      'nom_usina2': 'category',
                      'Codigo Aneel': 'category',
                      'Val Geraenergiaconmwmed': 'float32'}
            df = pd.read_csv(fn,
                             sep=';',
                             decimal=',',
                             usecols=[1, 2, 4, 5, 6, 20, 22, 28], index_col=6,
                             dtype=dtypes,  # set dtype to avoid DtypeWarning
                             engine='c',
                             low_memory=True)
            # to avoid ValueError: time data '09.02.2020 03:00:00' does not match format '%d.%m.%y %H:%M:%S' (match)
            # %y used for 2-digit, while %Y for 4-digit year
            df.index = pd.to_datetime(df.index, format='%d.%m.%Y %H:%M:%S')
            datasets.append(df)

        # combine the all datasets into one DataFrame, drop duplicated records and stored to hdf5 format
        per_plant = pd.concat(datasets, axis=0).reset_index().drop_duplicates()

        # translate the PT words into EN
        per_plant = translate_pt_to_en_df(per_plant, 'column_ons_gen')
        # remove the  leading and trailing white space in plant_name
        per_plant['plant_name'] = per_plant['plant_name'].str.strip()
        # select data based on the given year
        per_plant = per_plant[per_plant['time'].dt.year == int(base_year)]

        type_subdivision = {'biomass_thermal': ['Biomass', 'Industrial waste'],
                            'gas_thermal': ['Gas', 'Natural gas'],
                            'oil_thermal': ['Diesel oil', 'Petroleum', 'Fuel oil'],
                            'coal_thermal': ['Coal'],
                            'nuclear': ['Nuclear'],
                            'solar_pv': ['Photovoltaic'],
                            'on_wind': ['Wind'],
                            'hydro': ['Hydraulic']
                            }
        for subdivision_type, fuel_primary in type_subdivision.items():
            per_plant.loc[per_plant['fuel_primary'].isin(fuel_primary), 'type'] = subdivision_type

        create_folder('resource')
        per_plant.to_csv(f'resource/ONS_{base_year}_historical_generation.csv', index_label=False)

    return per_plant  # MWh


if '__name__' == '_main_':
    select_year = 2019
    hourly_generation = read_ref_gen_ons_per_plant(select_year).query("type=='hydro'")

    create_folder('results')
    hourly_generation.to_csv(f'results/hydro_generation_{select_year}.csv')
    max_generation = hourly_generation.groupby(['time', 'state']).sum(numeric_only=True
                                                                      ).pivot_table(index='time', columns='state',
                                                                                    values='capacity').max()
    max_generation.to_csv(f'results/hydro_generation_{select_year}_hourly_maximum.csv')
