# -*- coding:utf-8 -*-

__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 10.02.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2022'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'DLR'
__license__ = 'BSD-3-Clause'


# ---file folder structure--- 
input_folder = '../input/'  # input data used for modelling
output_folder = '../output/'  # results folder
resource_folder = '../resource/'  # for supplementary data files that is not included in repo open_brazil_energy_data
scenario_folder = 'scenario_setting/'  # folder of scenario setting files - .yaml format

# ---supplementary files---
# translate sheet
trans_file = 'trans_PT_to_EN.yaml'
# plot style setting
plot_style_file = 'pypsa-brazil_plot_style.txt'
