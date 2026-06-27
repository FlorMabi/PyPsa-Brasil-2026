# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 17.03.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'

import os

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from model import app_config


def create_folder(folder_path):
    """Create a folder if not exist"""
    os.makedirs(folder_path, exist_ok=True)


def read_yaml(file):
    """Read a YAML file"""
    with open(file, encoding='utf-8') as file:
        yaml = YAML()
        return yaml.load(file)


def calculate_annual_cost(present_value, n, rate):
    """Calculate the overnight capital cost -> the annuity of cash flow in each of the lifetime for a given present value (-> investment)
    Notes
        - source: formulation 2-12, p. 14, Short, Walter, 1995, A manual for the economic evaluation of energy efficiency and renewable energy technologies
    Args:
        - present_value: pd.Series, the given present value, e.g., investment
        - n: pd.Series, lifetime
        - rate: pd.Series, annual discount rate

    Return:
        overnight capital cost
    """
    if isinstance(present_value, pd.Series) and isinstance(n, pd.Series) and isinstance(rate, pd.Series):
        rate = rate.astype(float)
        n = n.astype(float)
        return pd.Series(present_value * 1 / n, index=rate.index
                         ).where(rate == 0, present_value * rate / (1. - 1. / (1. + rate) ** n))
    if rate != 0.:
        return present_value * rate / (1. - 1. / (1. + rate) ** n)
    else:
        return present_value * 1 / n


def calculate_haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate the Haversine distance between two coordinates
    source: https://towardsdatascience.com/heres-how-to-calculate-distance-between-2-geolocations-in-python-93ecab5bbba4
    formulation: 6.2 (19). https://www.cambridge.org/core/journals/journal-of-navigation/article/nonsingular-horizontal-position-representation/9DA5AFB5EC91CFF0E755C18BBAA37171
    test:
    lon1, lan1 = 40.6976637, -74.1197643  # New York
    lon2, lan2 = 69.7645187, -104.9951948  # Denver
    calculate_haversine_distance(lon1, lan1, lon2, lan2) -> 2609.59
    """
    r = 6371  # km
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    delta_phi = np.radians(lat2 - lat1)
    delta_lambda = np.radians(lon2 - lon1)
    a = np.sin(delta_phi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(delta_lambda / 2) ** 2
    res = r * (2 * np.arctan2(np.sqrt(a), np.sqrt(1 - a)))
    return np.round(res, 2)
    # return pd.Series(res)


def timestamp_for_given_year(year, freq='h'):
    """
    Prepares the timestamp index for the given year, determined by whether the year is a leap year or not
    Args:
        - year: str, int
        - freq: str, frequency of timestamp (e.g., 'h' for hourly, 'd' for daily)
    Returns:
        - idx: Timestamp
    """
    # noinspection PyTypeChecker
    periods = 366 if pd.Timestamp(int(year)).is_leap_year else 365
    periods *= 24 if freq == 'h' else 1
    idx = pd.date_range(f'{str(year)}-01-01', periods=periods, freq=freq)
    return idx


class PlotHelper:
    """A helper class to handle plot settings and parameters"""

    def __init__(self, figure_size=(15, 5), font_size=18, frame_size=2, x_point=5, y_point=0):
        self.figure_size = figure_size
        self.font_size = font_size
        self.frame_size = frame_size
        self.x_point = x_point
        self.y_point = y_point
        # Set the plot style
        plt.style.use(f'{os.path.dirname(os.path.realpath(__file__))}/{app_config.plot_style_file}')

    def plot_setting(self, n_rows=1, n_cols=1, **kwargs):
        """Set the plot style
        Notes:
            inspiration: https://aeturrell.com/2018/01/31/publication-quality-plots-in-python/
        """
        plt.close('all')
        # Adjust the font size
        font_scale = kwargs.pop('font_scale', None)
        if font_scale:
            font_keys = ["axes.labelsize", "axes.titlesize", "legend.fontsize",
                         "xtick.labelsize", "ytick.labelsize", "font.size", "figure.titlesize",
                         "legend.title_fontsize"]
            font_dict = {k: plt.rcParams[k] * font_scale for k in font_keys}
            plt.rcParams.update(font_dict)

        # Create the subplots
        fig, ax = plt.subplots(nrows=n_rows, ncols=n_cols, sharex='all', sharey='all', frameon=True,
                               figsize=self.figure_size, **kwargs)
        return fig, ax

    def update_plot_params(self, ax, update_legend=False, legend_n_col=None, legend_title=None, bbox_to_anchor=None):
        if legend_n_col is None:
            legend_n_col = 1

        # Update plot parameters
        ax.tick_params(axis='both', which='major', labelsize=self.font_size)
        # add horizontal grid lines
        ax.yaxis.grid(True, linestyle='-', linewidth=0.1, color='gray', zorder=0)
        # add frame around the plot
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_linewidth(self.frame_size)

        if update_legend:
            # set legend frame
            if bbox_to_anchor is None:
                bbox_to_anchor = [1.01, 0.5]
            legend = ax.legend(loc='center left', bbox_to_anchor=bbox_to_anchor, ncol=legend_n_col,
                               fontsize=self.font_size)  # set the legend location and font size
            if legend_title is not None:
                legend.set_title(legend_title, prop={'size': self.font_size})
            legend.get_frame().set_linewidth(self.frame_size)  # set the legend frame linewidth
            legend.get_frame().set_edgecolor('black')  # set the legend frame color

    def offset_xlabel_position(self, figure, axes, rotation):
        """Create offset transform by 5 points in x direction
        source: https://stackoverflow.com/questions/28615887/how-to-move-a-ticks-label-in-matplotlib
        Args:
            - y_point: int, create offset transform by y_point in y direction
            - x_point: int, create offset transform by x_point in x direction
            - figure: matplotlib.figure
            - axes: matplotlib.axes.Axes
            - rotation: int, rotation degree
        """
        # create offset transform by 5 points in x direction
        plt.setp(axes.xaxis.get_majorticklabels(), rotation=rotation)
        dx = self.x_point / 72.
        dy = self.y_point / 72.
        offset = matplotlib.transforms.ScaledTranslation(dx, dy, figure.dpi_scale_trans)
        # apply offset transform to all x ticklabels.
        for label in axes.xaxis.get_majorticklabels():
            label.set_transform(label.get_transform() + offset)


class SINRegionMapping:
    """Map each state to the belonging region in SIN in Portuguese with Abbreviation"""

    def __init__(self):
        self.trans_cfg = self.load_translation_cfg()
        self.trans_region = self.trans_cfg['region_en']
        self.trans_state = self.trans_cfg['state']

    @staticmethod
    def load_translation_cfg():
        return read_yaml(file=f'{os.path.dirname(os.path.realpath(__file__))}/{app_config.trans_file}')

    @staticmethod
    def get_state_region_dict():
        state_region = {'North': ['Pará', 'Tocantins', 'Maranhão', 'Amapá', 'Amazonas', 'Roraima'],
                        'Northeast': ['Piauí', 'Ceará', 'Rio Grande do Norte', 'Paraíba', 'Pernambuco', 'Alagoas',
                                      'Sergipe', 'Bahia'],
                        'Southeast/Midwest': ['Espírito Santo', 'Rio de Janeiro', 'Minas Gerais', 'São Paulo', 'Goiás',
                                              'Distrito Federal', 'Mato Grosso', 'Acre', 'Rondônia',
                                              'Mato Grosso do Sul'],
                        'South': ['Rio Grande do Sul', 'Santa Catarina', 'Paraná']}
        return state_region

    def map_sin_state_region(self):
        state_region = self.get_state_region_dict()
        output = {self.trans_region[k]: [self.trans_state[element] for element in v] for k, v in state_region.items()}
        return output

    def map_sin_state_region_in_series(self):
        sin = self.map_sin_state_region()
        output = {s: r for r, s_all in sin.items() for s in s_all}
        output = pd.Series(output)
        output.name = 'region'
        return output


def translate_pt_to_en_df(df, col_name):
    """Translate the column name and the values of each column for a DataFrame
    Args:
        - df: pd.DataFrame, the data to be translated from PT to EN
        - col_name: str, the group of the column name in tools/trans_PT_to_EN.yaml to be used

    Notes:
        - translation of the value in each column is based on the column name
        - different column name but same translation of value is supported by giving the column name in the
            trans_PT_to_EN.yaml
        - the translation is based on the exact string match
    Return:
        df: pd.DataFrame, translated df
    """
    # %% read in translation configuration file
    # get the directory of module which is running + the translation file name
    trans_cfg = read_yaml(file=f'{os.path.dirname(os.path.realpath(__file__))}/{app_config.trans_file}')
    # convert the duplicated key-value translation, see trans_PT_to_EN.yaml
    for k, v in trans_cfg.items():
        if not isinstance(v, CommentedMap):
            trans_cfg[k] = trans_cfg[v]

    # %% translate the column name
    # translate pandas.DataFrame value of those columns type are object (string) and exists in the trans_cfg
    # replace or remove the string invisible but lead to failure in rename
    # \n new line; .strip() leading and trailing characters
    df.columns = df.columns.str.replace('\n', ' ').str.strip()
    df = df.rename(trans_cfg[col_name], axis=1)

    # %% translate the value of each column
    translated = df.select_dtypes(include=['object', 'category'])
    for col in translated.columns:
        if col in trans_cfg.keys():
            # to avoid SettingWithCopyException

            translated_cp = translated.copy()
            # first remove the leading and trailing white space
            # then remove the white space including space, tab, form-feed, and so on
            # last replace the PT with EN

            trans_comp = trans_cfg[col]

            # replace the whole string
            df[col] = translated_cp[col].str.strip().replace(r'\s+|\\n', ' ', regex=True
                                                             ).replace(to_replace=trans_comp)
    return df


def title_series_pt_words(series):
    """Convert first character of each work to upper case while keeping the remaining to lowercase. The
    prepositions should always be lower case. Keep the Roman number uppercase (I-V)
    Args:
        - series: pd.Series, the value should be string
    """
    replace_preposition = {' De ': ' de ',
                           ' Do ': ' do ',
                           ' Da ': ' da ',
                           ' Dos ': ' dos ',
                           ' Das ': ' das ',
                           ' E ': ' e '}
    # $ end of the string
    replace_roman = {' Ii$': ' II',
                     ' Iii$': ' III',
                     ' Iv$': ' IV',
                     ' Vi$': ' VI',
                     ' Vii$': ' VII',
                     ' Viii$': ' VIII',
                     ' Ix$': ' IX'}
    replace_roman_revise = {' IIi': ' III',
                            ' VIi': ' VII',
                            ' VIIi': ' VIII'}
    if isinstance(series, pd.Series):
        if isinstance(series.dtypes, object):
            return series.str.title().replace(replace_preposition, regex=True
                                              ).replace(replace_roman, regex=True, limit=1, method='bfill'
                                                        ).replace(replace_roman_revise, regex=True, limit=1,
                                                                  method='bfill')
        else:
            assert "Values in series are not string"
    else:
        assert "Input not pd.Series"
