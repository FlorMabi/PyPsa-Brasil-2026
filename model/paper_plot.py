__version__ = '0.1.0'
__maintainer__ = 'Ying Deng 12.07.2023'
__authors__ = 'Ying Deng'
__date__ = '19.06.2023'
__status__ = 'dev'  # options are: dev, test, prod
__copyright__ = 'Ying Deng'
__license__ = 'BSD-3-Clause'

import pandas as pd
import numpy as np
import seaborn as sns
import pypsa
from mpl_toolkits.axes_grid1 import make_axes_locatable

import matplotlib.ticker as ticker
from app_config import output_folder, input_folder
from utility import create_folder, PlotHelper
import matplotlib.pyplot as plt
import geopandas as gpd

# ----Notes: this script should run after the successful running os scenario_analysis.py to generate the .xlsx file---


# Setting up the plot
create_folder(f'{output_folder}/paper_plots')
font_size, frame_size = 18, 2

# Setting up nice_name and nice_colors for the carriers
n = pypsa.Network(f'{output_folder}/100RE.nc')
nice_name = n.carriers.nice_name
nice_name = nice_name.str.replace('Supply with b', 'B')  # dev, for the moment
nice_colors = n.carriers.color.replace({'c0b9dd': '#c0b9dd'}).rename(
    index=nice_name)  # dev, for the moment; uncomment the next line after new scenario run


# ----------- RQ2: only power scenario VS 100% e-kerosene scenario ---------------

def read_scenario_data(scenario, sheet, carriers=None, index_name=None, column_name=None):
    """Read scenario data from Excel file and process it

    Args:
        - scenario (str): The scenario name.
        - sheet (str): The sheet name to read from the Excel file.
        - index_name (str): The index name of the value
        - column_name (str, optional): The column name of the value. If not provided, the function will return the value in the provided index.
        - carriers (list, optional): A list of carriers to filter the data. Defaults to None.

    Returns:
        - df (pd.DataFrame) or value : The processed DataFrame if carriers are given, else the value in the specified index and column.
    """
    file = f'{output_folder}/{scenario}/summary_{scenario}.xlsx'
    df = pd.read_excel(file, sheet_name=sheet)
    if carriers:
        df = df.query(f"carrier in {carriers}")
    if 'cost' in sheet:
        df = df.groupby('carrier').sum(numeric_only=True)
    else:
        df = df.set_index('carrier')
    df = df.rename(columns={'value': scenario, 0: scenario})
    return df


def concatenate_scenario(scenarios, sheet, carriers):
    """Read data for all scenarios and concatenate into a single dataframe

    Args:
        - scenarios (list): A list of scenarios.
        - sheet (str): The sheet name to read from the Excel file.
        - carriers (list, optional): A list of carriers to filter the data. Defaults to None.

    Returns:
        - df (pd.DataFrame): The processed DataFrame.
    """
    data = [read_scenario_data(scenario, sheet, carriers) for scenario in scenarios]
    df = pd.concat(data, axis=1).rename(index=nice_name).fillna(0)
    return df


def add_arrow_and_text(ax, start, end, increase, fontsize, show_start_end=True):
    """Adds arrow and text to the plot
    Notes:
        - default: text will be added to start, end, increase
        """
    text_background = {'facecolor': 'none', 'alpha': 0, 'edgecolor': 'none', 'boxstyle': 'round'}
    if show_start_end:
        start_value = "{:.1f}".format(start)
        ax.text(0, start + 2, start_value, ha='center', va='bottom',
                fontsize=fontsize)

        end_value = "{:.1f}".format(end)
        ax.text(1, end + 2, end_value, ha='center', va='bottom',
                fontsize=fontsize)
        ax.annotate("", xy=(1, end), xytext=(0, start),
                    arrowprops={'arrowstyle': '->', 'color': 'black', 'lw': 2}, zorder=2)

        ax.text(0.5, (start + end) / 2 + 4, increase, ha='center', va='bottom',
                fontsize=fontsize, bbox=text_background, zorder=3)

    else:
        ax.annotate("", xy=(0.77, end), xytext=(0.24, start),
                    arrowprops={'arrowstyle': '->', 'color': 'black', 'lw': 2}, zorder=2)

        ax.text(0.5, (start + end) / 2 + 35, increase, ha='center', va='bottom',
                fontsize=fontsize, bbox=text_background, zorder=3)


def plot_stacked_bar(df, y_label, ylim_top=None, filename=None, arrows=None):
    """Plot the stacked bar between two scenarios
    Args:
        - df (pd.DataFrame): DataFrame to plot.
        - y_label (str): Label for y-axis.
        - ylim_top (int, optional): Top limit for y-axis. Defaults to None.
        - filename (str, optional): Name of the file to save the plot. If None, the plot is shown. Defaults to None.
        - arrows (list, optional): List of dictionaries with information to plot arrows. Defaults to None.

    Returns: None
    """
    plt.close('all')
    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    df.plot(ax=ax, kind='bar', stacked='True', color=nice_colors[df.columns], linewidth=0.2)

    # Customise x-tick positions and labels
    ax.set_xticklabels(SCENARIOS.values(), rotation=0, fontsize=font_size)
    ax.set_ylabel(y_label, fontsize=font_size)  # set the y label

    plot_helper.update_plot_params(ax=ax, update_legend=True)
    if ylim_top:
        ax.set_ylim(top=ylim_top)
    if arrows:
        for arrow in arrows:
            add_arrow_and_text(ax, **arrow)
    if filename:
        fig.savefig(f'{output_folder}/paper_plots/{filename}.png',
                    dpi=300, bbox_inches='tight')
    else:
        plt.show()


def read_geo_data(scenario, techs):
    """Read geospatial data for a scenario and selected techs."""
    file = f'{output_folder}/{scenario}/{scenario}_capacity_MW_or_load_storage_MWh.shp'
    df = gpd.read_file(file).set_index('index')
    if scenario == '100RE':
        df['ptj'] = 0
    df = df.loc[:, techs].set_geometry(df.geometry)
    return df  # MW


def get_scenario_diff(scenarios, sheet, carriers=None):
    """Get the difference between scenarios."""
    df = concatenate_scenario(scenarios, sheet, carriers).rename(columns=SCENARIOS).fillna(0)
    df['Difference'] = df.diff(axis=1).sum(axis=1)
    return df  # MW or MWh


def plot_single_geospatial_data(fig, axes, df, column, diff):
    """Plot a single geospatial data of a technology"""
    axes.set_aspect('equal')
    axes.axis('off')
    # create a color map
    if column in ['Electricity demand']:
        df[column] = df[column] / 1e3  # convert GWh to TWh
    color_map = sns.light_palette(f"{nice_colors[column]}", as_cmap=True)
    vmin = df[column].min()
    vmax = df[column].max()
    # plot the column as subplot with varying color based on the value
    df.plot(ax=axes, column=column, kind='geo', cmap=color_map,
            edgecolor='grey', linewidth=0.2, legend=False,
            vmin=vmin, vmax=vmax)
    # add color bar to the subplot
    divider = make_axes_locatable(axes)
    # pad for position (small-> closer), size for bar width (smaller-> thinner)
    cax = divider.append_axes('right', size='2%', pad=-1)
    sm = plt.cm.ScalarMappable(cmap=color_map, norm=plt.Normalize(vmin=vmin, vmax=vmax))
    sm.set_array([])
    cbar = fig.colorbar(sm, cax=cax, ticks=[vmin, vmax])
    # formate the color bar tick labels
    formatter = ticker.StrMethodFormatter('{x:,.0f}')
    cbar.ax.yaxis.set_major_formatter(formatter)
    # customise legend title
    if column in ['Hydropower']:
        legend_title = 'GWh'
    elif column in ['Electricity demand']:
        legend_title = 'TWh'
        diff[column] = diff[column] / 1e3
    else:
        legend_title = 'GW'
    cbar.set_label(legend_title, labelpad=0)

    # add text of states
    for value, row in df.iterrows():
        centroid = row.geometry.centroid
        axes.text(centroid.x, centroid.y - 6, value, fontsize=9, ha='center', va='center', color='black')

    diff_rounded = diff.apply(lambda x: f"{'{:+,.2f}'.format(x)}" if x <= 1 else
    (f"{'{:+,.1f}'.format(x)}" if x <= 1000 else f"{'{:,.0f}'.format(x)}"))
    diff_value = diff_rounded[column]
    if diff_value not in ["-0.00", "=0.00"]:  # exclude text for zero values
        axes.text(x=0.05, y=0.2, s=f"{diff_value} {legend_title}", fontsize=font_size, ha='left', va='bottom',
                  color='black', transform=axes.transAxes)


def plot_geospatial_data(df, diff, filename):
    """Plot geospatial data of installed capacity per technology for scenario differences"""
    # convert value to GW, GWh
    float_columns = [col for col in df.columns if df[col].dtype == 'float64' and col != 'geometry']
    df[float_columns] = df[float_columns].div(1e3)  # GW / GWh
    diff = diff.div(1e3)  # GW/ GWh

    # specify the subplot
    df = df.rename(columns=nice_name)
    diff = diff.rename(index=nice_name)

    column_names = df.columns.to_list()
    column_names.remove('geometry')
    num_rows = int(len(column_names) / 2)

    plot_helper = PlotHelper(figure_size=(12, 15), )
    fig, ax = plot_helper.plot_setting(n_rows=num_rows, n_cols=2, font_scale=1.2,
                                       gridspec_kw={'width_ratios': [1] * 2})
    plt.subplots_adjust(hspace=0.3, wspace=-0.1)

    # plot each column in a separate subplot
    for i, column in enumerate(column_names):
        # specify the subplot position
        axes = ax[i // 2, i % 2]
        plot_single_geospatial_data(fig, axes, df, column, diff)
        axes.set_title(f'({chr(97 + i)}) {column}', loc='left', pad=-20)

    fig.savefig(f'{output_folder}/paper_plots/{filename}.png', dpi=300, bbox_inches='tight')


# Define constants
# name in the model results, and nice name when displaying the plots
SCENARIOS = {'100RE': '"only power system" \n scenario',
             '100RE_fuel_no_biojet_no_jet_has_t': '"100% e-kerosene supply" \n scenario'}

# 1. total system cost
# not plot biokerosene (biojet) and conventional kerosene (jet) since they should be zero
CARRIERS = ['ac', 'battery', 'biomass', 'hvdc', 'hydro', 'off_wind', 'on_wind', 'solar_pv', 'ptj', 'tank']
df_combined_tc = concatenate_scenario(SCENARIOS.keys(), 'cost_per_tech', carriers=CARRIERS) / 1e9  # billion euro
# prepare the arrow text
to_plot = df_combined_tc.T
arrow_start = to_plot.loc['100RE'].sum()
arrow_end = to_plot.loc['100RE_fuel_no_biojet_no_jet_has_t'].sum()
increase_ratio = "+ {:.0%}".format(arrow_end / arrow_start - 1)
plot_stacked_bar(df=to_plot, y_label='billion €/year', ylim_top=90,
                 filename='total_system_cost_power_vs_100_e_kerosene',
                 arrows=[{'start': arrow_start, 'end': arrow_end, 'increase': increase_ratio,
                          'fontsize': font_size}])

# 2. total generation
df_combined_g = concatenate_scenario(SCENARIOS.keys(), 'energy_per_tech',
                                     carriers=['solar_pv', 'on_wind', 'off_wind', 'biomass', 'hydro']) / 1e6  # TWh

to_plot = df_combined_g.T
# prepare the arrow text
tech_index = list(range(1, len(to_plot.columns) + 1))
tech_index.remove(3)  # drop offshore because increase is ~0
arrows = []
for i in tech_index:
    col_range = to_plot.columns[0:i]
    a_start = to_plot.loc['100RE', col_range].sum()
    a_end = to_plot.loc['100RE_fuel_no_biojet_no_jet_has_t', col_range].sum()
    increase_ratio = "+ {:.0f}".format(to_plot.diff().sum().abs()[i - 1])
    arrows.append({'start': a_start, 'end': a_end, 'increase': increase_ratio,
                   'fontsize': font_size, 'show_start_end': False})
plot_stacked_bar(df=to_plot, y_label='TWh', ylim_top=1600,
                 filename='energy_supply_power_vs_100_e_kerosene',
                 arrows=arrows)

# 3. distribution of capacities
TECHS = ['solar_pv', 'on_wind', 'biomass', 'ptj', 'hydro', 'load']  # 'load' refers to the electricity demand
# prepare data of 'only power' scenario
o_p_s_df = read_geo_data(list(SCENARIOS.keys())[0], TECHS)
o_p_s_df['load'] = 0  # plot the electricity demand (same in two scenarios)

# prepare data of '100 e-kerosene supply' scenario
k_s_df = read_geo_data(list(SCENARIOS.keys())[1], TECHS)

# prepare the data to plot (GeoDataFrame of '100 e-kerosene supply' scenario) and the text to show (per technology diff)
# display the capacity expansion difference in text
diff_text = (k_s_df.sum(numeric_only=True) - o_p_s_df.sum(numeric_only=True))  # MW
to_plot = k_s_df  # MW
plot_geospatial_data(to_plot, diff_text, f'{list(SCENARIOS.keys())[1]}_installed_capacity_MW_or_MWh')

# Additional insights: Expansion of storage capacity
storage_diff = get_scenario_diff(list(SCENARIOS.keys()), 'storage_expand_per_tech') / 1e3  # GWh


# Additional insights: Expansion of transmission line volume
# todo

# ------------ RQ3: varying carbon price and biojet cost --------
def read_and_process_data(carbon_price, biojet_cost):
    biojet_cost_nice_name = dict(zip(biojet_cost, ['Low', 'Medium', 'High']))
    # create a DataFrame with two levels of index
    data_list = []
    for b_c in biojet_cost:
        for c_p in carbon_price:
            multi_index = pd.MultiIndex.from_arrays([[biojet_cost_nice_name[b_c]], [c_p]],
                                                    names=['Biokerosene cost', 'Carbon price'])
            scenario_folder_nm = f'100RE_fuel_c_price_{c_p}_b_{b_c}_has_t'
            excel_fn = f'summary_{scenario_folder_nm}.xlsx'
            row = pd.read_excel(f'{output_folder}/{scenario_folder_nm}/{excel_fn}', sheet_name='national_summary',
                                index_col=0)[-3:].T
            row.index = multi_index
            data_list.append(row)

    data = pd.concat(data_list)
    data.columns = data.columns.str.replace('_share\[%\]', '', regex=True).str.replace('_', ' ')
    return data


def plot_data_grouped_stacked_bar(data):
    plot_helper = PlotHelper(figure_size=(15, 5))
    fig, ax = plot_helper.plot_setting()
    ax = data.plot(ax=ax, kind='bar', stacked=True, color=nice_colors[data.columns], linewidth=0.2)

    # set x-axis labels
    x_labels = []
    previous_subgroup = None
    for group, subgroup in data.index:
        if subgroup != previous_subgroup:
            x_labels.append(subgroup)
        else:
            x_labels.append('')
        previous_subgroup = subgroup

    ax.set_xticks(np.arange(len(data.index)))
    ax.set_xticklabels(x_labels, rotation=0)

    # add the group labels in the middle of the subgroups
    group_labels = ['Low', 'Medium', 'High']
    subgroup_count = len(data.index) // len(group_labels)
    group_label_positions = np.arange(len(group_labels)) * (subgroup_count - 1) + len(group_labels) - 1

    for i, group_label in enumerate(group_labels):
        position = group_label_positions[i]
        ax.text(position + i, -14, group_label, ha='left', fontsize=font_size)

    plot_helper.update_plot_params(ax=ax, update_legend=True)

    # set max value of y label
    ax.set_ylim(top=100)
    # set plot labels
    plt.xlabel('Carbon price (€/ton), Cost level of biokerosene production', fontsize=font_size)
    plt.ylabel('%', fontsize=font_size)

    # adjust x-axis label position
    ax.xaxis.set_label_coords(0.5, -0.16)
    # store the figure
    fig.savefig(f'{output_folder}/paper_plots/supply_share_varying_carbon_price_biokerosene.png',
                dpi=300, bbox_inches='tight')


CARBON_PRICES = [160, 200, 260, 320, 500, 1000]
BIOJET_COSTS = [0.1, 0.25, 0.5]
varying_share = read_and_process_data(carbon_price=CARBON_PRICES, biojet_cost=BIOJET_COSTS)
plot_data_grouped_stacked_bar(varying_share)

# ------------------------------------RQ4: export scenario ------------------------------
# Constants
TWH_CONVERSION = 1e6
MWH_CONVERSION = 1e6
BILLION_EURO_CONVERSION = 1e9


def read_scenario_cell_value(file_path, sheet_name, index_name, column_name=None):
    """
    Read a value from an Excel file given a file path, sheet name, index name and an optional column name.

    Args:
        - file_path (str): The path to the Excel file.
        - sheet_name (str): The name of the sheet in the Excel file.
        - index_name (str): The index name of the value.
        - column_name (str, optional): The column name of the value. If not provided, the function will return the value in the provided index.

    Returns:
    The value in the specified index and column in the Excel file.

    """
    try:
        data = pd.read_excel(file_path, sheet_name=sheet_name, index_col=0).squeeze()
        if column_name is not None:
            return data.loc[:, column_name].sum()
        return data.loc[index_name]
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return None


def read_scenario_file(scenario_folder_name, sheet_name, index_name, column_name=None):
    scenario_file_path = f'{output_folder}/{scenario_folder_name}/summary_{scenario_folder_name}.xlsx'
    return read_scenario_cell_value(scenario_file_path, sheet_name, index_name, column_name)


def get_scenario_folder_name(export_share, biojet_cost):
    if biojet_cost == 'no_biojet_no_jet':
        if export_share == 0:
            return f'100RE_fuel_{biojet_cost}_has_t'
        else:
            return f'100RE_fuel_{biojet_cost}_{export_share}%_export_has_t'
    else:
        if export_share == 0:
            return f'100RE_fuel_c_price_1000_b_{biojet_cost}_has_t'
        else:
            return f'100RE_fuel_c_price_1000_b_{biojet_cost}_{export_share}%_export_has_t'


def get_export_scenario_data(sheet_name, index_name, column_name=None):
    export_shares = [0, 50, 100, 150, 200, 400, 500]
    biojet_costs = [0.1, 0.25, 0.5, 'no_biojet_no_jet']
    biojet_cost_nice_name = dict(
        zip(biojet_costs, ['Low biokerosene cost', 'Medium biokerosene cost',
                           'High biokerosene cost', '100% e-kerosene supply']))

    system_costs = []
    # Process the biojet costs scenarios: export scenarios with varying biokerosene cost
    for biojet_cost in biojet_costs:
        system_cost_row = []
        for export_share in export_shares:
            scenario_folder_name = get_scenario_folder_name(export_share, biojet_cost)

            # Read data from the scenario file
            system_cost_value = read_scenario_file(scenario_folder_name, sheet_name, index_name, column_name)

            system_cost_row.append(system_cost_value)

        system_costs.append(system_cost_row)

    index_names = list(biojet_cost_nice_name.values())
    df = pd.DataFrame(system_costs, columns=export_shares, index=index_names)
    return df


def plot_connected_line(df, y_label):
    LINE_COLOR = ['#fe218b', '#fed700', '#21b0fe', '#06d6a0']

    # set up plot
    plot_helper = PlotHelper(figure_size=(10, 8))
    fig, ax = plot_helper.plot_setting()
    df.T.plot(ax=ax, kind='line', color=LINE_COLOR, lw=3, zorder=10)

    # add scatter points
    for i, color in zip(range(len(df)), LINE_COLOR):
        ax.scatter(df.columns, df.iloc[i], fc="w", ec=color, s=60, lw=3, zorder=12)

    # # Set custom x-tick positions and labels -> percentile value will scale the x-label
    # df.columns = pd.to_numeric(df.columns, errors='coerce')
    # ax.xaxis.set_major_locator(FixedLocator(df.columns))
    # ax.xaxis.set_major_formatter(FixedFormatter(df.columns))

    plot_helper.update_plot_params(ax=ax, update_legend=True)

    # Adjust plot limits
    margin = 0.1  # Adjust margin for better visualization
    min_x = min(df.columns)
    max_x = max(df.columns)
    range_x = max_x - min_x
    ax.set_xlim(left=min_x - margin * range_x, right=max_x + margin * range_x)
    ax.set_ylim(bottom=0)  # Set y limits

    # Set axis label
    ax.set_ylabel(y_label, fontsize=font_size)
    ax.set_xlabel('%', fontsize=font_size)

    return fig, ax


# Create DataFrame to store system costs
system_costs = get_export_scenario_data(sheet_name='national_summary',
                                        index_name='Annual system cost[billion €/year]')

# Create DataFrame to store kerosene supply data
kerosene_supply = get_export_scenario_data(sheet_name='fuel_supply', index_name=None, column_name='ptj')

# Calculate exported e-kerosene in TWh
exported_e_kerosene = kerosene_supply.subtract(kerosene_supply[0], axis=0).iloc[:, 1:].div(TWH_CONVERSION)

# Calculate increase in demand in MWh
ref_demand = read_scenario_cell_value(
    f'{output_folder}/100RE_fuel_no_biojet_no_jet_has_t/summary_100RE_fuel_no_biojet_no_jet_has_t.xlsx',
    'national_summary', 'Annual kerosene demand')
increase_demand = ref_demand * MWH_CONVERSION / 100 * system_costs.columns[1:]

# Calculate export cost in billion euros
export_cost = (system_costs.subtract(system_costs[0], axis=0).iloc[:, 1:]).mul(BILLION_EURO_CONVERSION).div(
    increase_demand)

# Plot the export_cost data with y-axis label '€/MWh'
fig, ax = plot_connected_line(df=export_cost, y_label='€/MWh')
fig.savefig(f'{output_folder}/paper_plots/export_cost.png',
            dpi=300, bbox_inches='tight')

# Plot the exported_e_kerosene data with y-axis label 'TWh'
fig, ax = plot_connected_line(df=exported_e_kerosene, y_label='TWh')
fig.savefig(f'{output_folder}/paper_plots/export_e_kerosene.png',
            dpi=300, bbox_inches='tight')


# --------- Discussion: LCOF with varying biojet, carbon price, export, only e-kerosene------
def get_export_scenario_comparison_data(sheet_name, index_name=None, column_name=None):
    export_shares = [0, 50, 100, 150, 200, 400, 500]
    biojet_costs = [0.1, 0.25, 0.5, 'no_biojet_no_jet']
    biojet_cost_nice_name = dict(
        zip(biojet_costs, ['Low biokerosene cost', 'Medium biokerosene cost',
                           'High biokerosene cost', '100% e-kerosene supply']))

    export_scenario = []
    for biojet_cost in biojet_costs:
        same_biojet_row = []
        for export_share in export_shares:
            scenario_folder_name = get_scenario_folder_name(export_share, biojet_cost)
            # Read data from the scenario file
            scenario_file_path = f'{output_folder}/{scenario_folder_name}/summary_{scenario_folder_name}.xlsx'
            scenario_data = pd.read_excel(scenario_file_path, sheet_name=sheet_name, index_col=0)
            if sheet_name in ['avg_local_marginal_per_node']:
                cell_value = scenario_data['load'].mean()
            elif sheet_name in ['national_summary']:
                cell_value = scenario_data.loc[index_name, 0]
            else:
                cell_value = scenario_data.loc[index_name, column_name]
            same_biojet_row.append(cell_value)
        export_scenario.append(same_biojet_row)
    index_names = list(biojet_cost_nice_name.values())
    export_scenario_data = pd.DataFrame(export_scenario, columns=export_shares, index=index_names)
    return export_scenario_data


def get_varying_scenario_comparison_data(sheet_name, index_name=None, column_name=None):
    # create a DataFrame with two levels of index
    carbon_price = [160, 200, 260, 320, 500, 1000]
    biojet_costs = [0.1, 0.25, 0.5]
    biojet_cost_nice_name = dict(
        zip(biojet_costs, ['Low biokerosene cost', 'Medium biokerosene cost',
                           'High biokerosene cost']))

    varying_scenario = []
    for b_c in biojet_costs:
        same_biojet_row = []
        for c_p in carbon_price:
            scenario_folder_nm = f'100RE_fuel_c_price_{c_p}_b_{b_c}_has_t'
            excel_fn = f'summary_{scenario_folder_nm}.xlsx'
            scenario_data = pd.read_excel(f'{output_folder}/{scenario_folder_nm}/{excel_fn}', sheet_name=sheet_name,
                                          index_col=0)
            if sheet_name in ['avg_local_marginal_per_node']:
                cell_value = scenario_data['load'].mean()
            elif sheet_name in ['national_summary']:
                cell_value = scenario_data.loc[index_name, 0]
            else:
                cell_value = scenario_data.loc[index_name, column_name]
            same_biojet_row.append(cell_value)
        varying_scenario.append(same_biojet_row)

    index_names = list(biojet_cost_nice_name.values())

    varying_scenario_data = pd.DataFrame(varying_scenario, columns=carbon_price, index=index_names)
    return varying_scenario_data


# Get LCOE and capacity factor (cp) data
lcof_export = get_export_scenario_comparison_data(sheet_name='LCOE_per_technology', index_name='E-kerosene',
                                                  column_name='LCOE[€/MWh]')
cp_export = get_export_scenario_comparison_data(sheet_name='Full_load_hour', index_name='E-kerosene',
                                                column_name='Full load hour[h]') / 8760

e_kerosene_share_export = get_export_scenario_comparison_data(sheet_name='national_summary',
                                                              index_name='E-kerosene_share[%]')
lcof_varying = get_varying_scenario_comparison_data(sheet_name='LCOE_per_technology', index_name='E-kerosene',
                                                    column_name='LCOE[€/MWh]')
cp_varying = get_varying_scenario_comparison_data(sheet_name='Full_load_hour', index_name='E-kerosene',
                                                  column_name='Full load hour[h]') / 8760
e_kerosene_share_varying = get_varying_scenario_comparison_data(sheet_name='national_summary',
                                                                index_name='E-kerosene_share[%]')

# ---------------------Store the results in Excel-------------------------------------
# Notes:
# - '_varying': the scenarios of varying biokerosene production costs (low, medium, high) and carbon prices (160~1000)
# - '_export': the scenarios of exporting carbon-neutral kerosene with different export shart (0[no export], 50-500%),
#               biokerosene production costs (low, medium, high), only e-kerosene
results_rq2 = {'total_system_cost_billion€': df_combined_tc.rename(columns=SCENARIOS),
               'electricity_generation_TWh': df_combined_g.rename(columns=SCENARIOS),
               'capacity_difference_GW(h)': diff_text.rename(index=nice_name) / 1e3,
               'capacity_100_e_kerosene_GW(h)': k_s_df.drop('geometry',
                                                                axis=1).rename(columns=nice_name) / 1e3,
               'capacity_only_power_GW(h)': o_p_s_df.drop('geometry',
                                                              axis=1).rename(columns=nice_name) / 1e3,
               'storage_capacity_GWh': storage_diff}

results_rq3 = {'varing_share': varying_share}

results_rq4 = {'export_cost_€perMWh': export_cost,
               'export_e-kerosene_TWh': exported_e_kerosene}

discussion = {'LCOF_export_€perMWh': lcof_export,
              'LCOF_varying_€perMWh': lcof_varying,
              'capacity_factor_export': cp_export,
              'capacity_factor_varying': cp_varying,
              'e_kerosene_share_export': e_kerosene_share_export,
              'e_kerosene_share_varying': e_kerosene_share_varying}

dict_dfs = {'results_rq2': results_rq2, 'results_rq3': results_rq3,
            'results_rq4': results_rq4, 'discussion': discussion}
float_format = "%.3f"
for file_name, dict_df in dict_dfs.items():
    excel_fn = f'{output_folder}/paper_plots/summary_{file_name}.xlsx'
    open(excel_fn, 'a').close()
    with pd.ExcelWriter(excel_fn, engine='openpyxl') as writer:
        for key, df in dict_df.items():
            df.to_excel(writer, sheet_name=key, float_format=float_format)
